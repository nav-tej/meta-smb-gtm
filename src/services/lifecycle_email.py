"""Off-by-default signed account check-ins and fenced lifecycle delivery."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import html
import json
import logging
import time
from datetime import UTC, datetime, timedelta
from typing import Any, Literal
from urllib.parse import urlencode
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from src.clients import email
from src.clients.supabase import SupabaseError, configured, get_supabase_client
from src.config import get_settings
from src.services import digest_email, job_leases, weekly_plan_email

logger = logging.getLogger(__name__)
KINDS = {"day3_checkin": 3, "week2_pack": 7}
ANSWERS = {"posted": "Posted", "edited_and_posted": "Edited and posted", "skipped": "Skipped"}
TOKEN_LIFETIME = timedelta(days=14)
MAX_PER_RUN = 50
BAD_LINK = "This link is invalid or has expired."


class LifecycleError(Exception):
    def __init__(self, status_code: int, detail: str = BAD_LINK) -> None:
        self.status_code = status_code
        self.detail = detail
        super().__init__(detail)


class LinkPayload(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    user_id: str
    kind: Literal["day3_checkin", "week2_pack"]
    answer: Literal["posted", "edited_and_posted", "skipped", "unsubscribe"]
    expires: int


class Candidate(BaseModel):
    user_id: UUID


class PreparedDelivery(BaseModel):
    delivery_id: UUID
    email: str = Field(min_length=3, max_length=254)
    document: dict[str, Any]
    verified: Literal[True]
    free_account: bool
    delivery_created_at: datetime
    sent_at: str | None = None
    unsubscribed_at: str | None = None


def _require_enabled() -> None:
    if not get_settings().lifecycle_email_enabled:
        raise LifecycleError(404, "Not found.")


def _secret() -> bytes:
    secret = get_settings().email_link_secret.strip()
    if not secret:
        raise LifecycleError(503, "Email links are unavailable right now. Try again later.")
    return secret.encode()


def _canonical(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()


def _pack(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode().rstrip("=")


def _checked_payload(payload: Any) -> dict[str, Any]:
    value = LinkPayload.model_validate(payload)
    if str(UUID(value.user_id)) != value.user_id:
        raise ValueError("Invalid owner")
    if value.kind != "day3_checkin" and value.answer != "unsubscribe":
        raise ValueError("Invalid purpose")
    return value.model_dump()


def sign_token(
    user_id: str,
    kind: str,
    answer: str,
    *,
    expires: int | None = None,
    now: datetime | None = None,
) -> str:
    """Sign canonical JSON; offline previews may be generated while delivery is off."""
    secret = _secret()
    now = now or datetime.now(UTC)
    try:
        payload = _checked_payload(
            {
                "user_id": user_id,
                "kind": kind,
                "answer": answer,
                "expires": expires
                if expires is not None
                else int((now + TOKEN_LIFETIME).timestamp()),
            }
        )
    except (ValueError, TypeError) as err:
        raise LifecycleError(400, BAD_LINK) from err
    raw = _canonical(payload)
    return _pack(raw) + "." + hmac.new(secret, raw, hashlib.sha256).hexdigest()


def verify_token(token: str, *, now: datetime | None = None) -> dict[str, Any]:
    """Reject changed fields, malformed encodings and expired tokens with one plain error."""
    secret = _secret()
    try:
        if not isinstance(token, str) or len(token) > 2048:
            raise ValueError("Invalid length")
        packed, signature = token.split(".")
        raw = base64.b64decode(packed + "=" * (-len(packed) % 4), altchars=b"-_", validate=True)
        if _pack(raw) != packed:
            raise ValueError("Invalid encoding")
        expected = hmac.new(secret, raw, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, signature):
            raise ValueError("Invalid signature")
        payload = _checked_payload(json.loads(raw))
        if _canonical(payload) != raw:
            raise ValueError("Invalid JSON")
        if payload["expires"] <= int((now or datetime.now(UTC)).timestamp()):
            raise ValueError("Expired")
        return payload
    except (ValueError, TypeError, UnicodeError) as err:
        raise LifecycleError(400, BAD_LINK) from err


def render_checkin(token: str) -> str:
    """Scanner-safe GET: render only, without constructing a storage client."""
    _require_enabled()
    payload = verify_token(token)
    if payload["answer"] not in ANSWERS:
        raise LifecycleError(400, BAD_LINK)
    body = (
        f"<p>Your answer: {ANSWERS[payload['answer']]}</p>"
        '<form method="post" action="/api/v1/checkin">'
        f'<input type="hidden" name="t" value="{html.escape(token, quote=True)}">'
        '<label for="why">Why? (optional)</label><br>'
        '<textarea id="why" name="why" maxlength="300"></textarea>'
        '<p><button type="submit">Save</button></p></form>'
    )
    return digest_email._wrap("Did you post your first post?", body, "")


def render_unsubscribe(token: str) -> str:
    """Render confirmation only; mail scanners must not change consent."""
    _require_enabled()
    if verify_token(token)["answer"] != "unsubscribe":
        raise LifecycleError(400, BAD_LINK)
    action = "/api/v1/lifecycle/unsubscribe?" + urlencode({"t": token})
    body = (
        f'<form method="post" action="{html.escape(action, quote=True)}">'
        "<p>Stop these check-in and post-pack emails?</p>"
        '<button type="submit">Unsubscribe</button></form>'
    )
    return digest_email._wrap("Unsubscribe", body, "")


async def _rpc(name: str, params: dict[str, Any]) -> dict[str, Any]:
    try:
        result = await asyncio.wait_for(get_supabase_client().rpc(name, params), timeout=10)
        if not isinstance(result, dict):
            raise ValueError("Invalid storage response")
        return result
    except (SupabaseError, ValueError, TimeoutError) as err:
        raise LifecycleError(
            503, "Email updates are unavailable right now. Try again later."
        ) from err


async def save_checkin(token: str, why: str = "") -> dict[str, Any]:
    """Save only the signed answer; answering again replaces the previous response."""
    _require_enabled()
    payload = verify_token(token)
    if payload["answer"] not in ANSWERS:
        raise LifecycleError(400, BAD_LINK)
    if not isinstance(why, str) or len(why) > 300:
        raise LifecycleError(422, "Keep your answer to 300 characters or fewer.")
    result = await _rpc(
        "muse_lifecycle_answer",
        {
            "p_user_id": payload["user_id"],
            "p_kind": payload["kind"],
            "p_answer": payload["answer"],
            "p_why": why.strip(),
        },
    )
    if result.get("allowed") is not True:
        raise LifecycleError(400, BAD_LINK)
    return {"saved": True}


async def unsubscribe(token: str) -> dict[str, Any]:
    """Stop both lifecycle kinds on an explicit POST with a purpose-bound token."""
    _require_enabled()
    payload = verify_token(token)
    if payload["answer"] != "unsubscribe":
        raise LifecycleError(400, BAD_LINK)
    result = await _rpc("muse_lifecycle_unsubscribe", {"p_user_id": payload["user_id"]})
    if result.get("allowed") is not True:
        raise LifecycleError(400, BAD_LINK)
    return {"unsubscribed": True}


def unsubscribe_url(user_id: str, kind: str, *, now: datetime | None = None) -> str:
    token = sign_token(user_id, kind, "unsubscribe", now=now)
    return (
        get_settings().app_url.rstrip("/")
        + "/api/v1/lifecycle/unsubscribe?"
        + urlencode({"t": token})
    )


def render_day3(
    user_id: str, document: dict[str, Any], *, now: datetime | None = None
) -> tuple[str, str, str]:
    """Render an offline check-in from the owner's saved first posts."""
    now = now or datetime.now(UTC)
    subject = "Did you post your first post?"
    posts = weekly_plan_email.first_posts(document)
    title = (
        str(posts[0].get("title") or posts[0].get("hook") or "Your first post")
        if posts
        else "Your first post"
    )
    body = [f"<p>{html.escape(title)}</p>"]
    text = [subject, title]
    for answer, label in ANSWERS.items():
        token = sign_token(user_id, "day3_checkin", answer, now=now)
        url = get_settings().app_url.rstrip("/") + "/api/v1/checkin?" + urlencode({"t": token})
        body.append(f'<p><a href="{html.escape(url, quote=True)}">{label}</a></p>')
        text.append(f"{label}: {url}")
    leave = unsubscribe_url(user_id, "day3_checkin", now=now)
    company = digest_email._company_line()
    footer = f'<a href="{html.escape(leave, quote=True)}">Unsubscribe</a> · {html.escape(company)}'
    text.extend([f"Unsubscribe: {leave}", company])
    return subject, digest_email._wrap(subject, "".join(body), footer), "\n\n".join(text)


def render_week2(
    user_id: str,
    document: dict[str, Any],
    *,
    free_account: bool = True,
    now: datetime | None = None,
) -> tuple[str, str, str]:
    """Reuse the plan renderer without creating a recurring subscription."""
    return weekly_plan_email.render_weekly_plan(
        document,
        unsubscribe_url(user_id, "week2_pack", now=now),
        free_account=free_account,
    )


def _eligible(prepared: PreparedDelivery, kind: str, now: datetime) -> bool:
    if (
        prepared.sent_at
        or prepared.unsubscribed_at
        or not weekly_plan_email.own_document(prepared.document)
    ):
        return False
    if "@" not in prepared.email or any(c in prepared.email for c in "\r\n"):
        return False
    try:
        raw = prepared.document["preferences"]["profile_meta"]["research"]["posts_completed_at"]
        completed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if completed.tzinfo is None or prepared.delivery_created_at.tzinfo is None:
            return False
        return now - completed >= timedelta(days=KINDS[kind]) and timedelta(
            0
        ) <= now - prepared.delivery_created_at < timedelta(hours=23)
    except (KeyError, TypeError, ValueError, AttributeError):
        return False


async def _claim(name: str, run_id: str) -> bool:
    result = await job_leases.rpc(
        "muse_claim_job",
        {
            "p_name": name,
            "p_run_id": run_id,
            "p_lease_seconds": 60,
        },
    )
    return result.get("claimed") is True


async def run_lifecycle(*, now: datetime | None = None) -> dict[str, int | str]:
    """Deliver a bounded batch only after flag, configuration, eligibility and lease checks."""
    summary: dict[str, int | str] = {"due": 0, "sent": 0, "failed": 0}
    if not get_settings().lifecycle_email_enabled:
        return {**summary, "skipped": "disabled"}
    if not (
        get_settings().email_link_secret.strip()
        and email.enabled()
        and digest_email.postal_address_ready()
        and configured()
    ):
        return {**summary, "skipped": "unavailable"}
    now = now or datetime.now(UTC)
    deadline = time.monotonic() + 150
    visited = 0
    run_id = str(uuid4())
    try:
        for kind in KINDS:
            result = await _rpc(
                "muse_lifecycle_candidates", {"p_kind": kind, "p_limit": MAX_PER_RUN}
            )
            candidates = result.get("candidates")
            if not isinstance(candidates, list) or len(candidates) > MAX_PER_RUN:
                raise LifecycleError(503, "Email updates are unavailable right now.")
            for row in candidates:
                if visited >= MAX_PER_RUN or time.monotonic() >= deadline:
                    return summary
                visited += 1
                candidate = Candidate.model_validate(row)
                user_id = str(candidate.user_id)
                name = f"lifecycle:{kind}:{user_id}"
                if not await _claim(name, run_id):
                    continue
                try:
                    params = {"p_user_id": user_id, "p_kind": kind}
                    result = await _rpc("muse_lifecycle_prepare", params)
                    if result.get("allowed") is not True:
                        continue
                    initial = PreparedDelivery.model_validate(result)
                    if not _eligible(initial, kind, now):
                        continue
                    if not await _claim(name, run_id):
                        continue
                    result = await _rpc("muse_lifecycle_prepare", params)
                    if result.get("allowed") is not True:
                        continue
                    prepared = PreparedDelivery.model_validate(result)
                    if prepared.delivery_id != initial.delivery_id or not _eligible(
                        prepared, kind, now
                    ):
                        continue
                    if not get_settings().lifecycle_email_enabled:
                        return {**summary, "skipped": "disabled"}
                    if not (email.enabled() and digest_email.postal_address_ready()):
                        return {**summary, "skipped": "unavailable"}
                    issued = prepared.delivery_created_at
                    if kind == "day3_checkin":
                        subject, body, text = render_day3(user_id, prepared.document, now=issued)
                    else:
                        subject, body, text = render_week2(
                            user_id,
                            prepared.document,
                            free_account=prepared.free_account,
                            now=issued,
                        )
                    leave = unsubscribe_url(user_id, kind, now=issued)
                    summary["due"] = int(summary["due"]) + 1
                    try:
                        sent = await asyncio.wait_for(
                            email.send(
                                prepared.email,
                                subject,
                                body,
                                text,
                                headers={
                                    "List-Unsubscribe": f"<{leave}>",
                                    "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
                                },
                                idempotency_key=f"lifecycle-{prepared.delivery_id}",
                            ),
                            timeout=20,
                        )
                    except TimeoutError:
                        sent = False
                    if sent:
                        settled = await _rpc(
                            "muse_lifecycle_mark_sent",
                            {**params, "p_delivery_id": str(prepared.delivery_id)},
                        )
                        if settled.get("allowed") is not True:
                            raise LifecycleError(503, "Email updates are unavailable right now.")
                        summary["sent"] = int(summary["sent"]) + 1
                    else:
                        summary["failed"] = int(summary["failed"]) + 1
                finally:
                    await job_leases.rpc("muse_release_job", {"p_name": name, "p_run_id": run_id})
    except (LifecycleError, job_leases.ClaimsUnavailable, ValidationError):
        logger.warning("Lifecycle email storage or claims unavailable; delivery stopped")
        return {**summary, "skipped": "storage_unavailable"}
    return summary
