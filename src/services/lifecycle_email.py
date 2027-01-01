"""Off-by-default signed account check-ins and fenced lifecycle delivery."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import html
import json
import logging
import re
import time
from datetime import UTC, datetime, timedelta
from typing import Any, Literal
from urllib.parse import urlencode
from uuid import UUID, uuid4

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from src.clients import email
from src.clients.supabase import SupabaseError, configured, get_supabase_client
from src.config import get_settings
from src.services import accounts, campaigns, digest_email, job_leases, weekly_plan_email

logger = logging.getLogger(__name__)
KINDS = {"day3_checkin": 3, "week2_pack": 7}
ANSWERS = {"posted": "Posted", "edited_and_posted": "Edited and posted", "skipped": "Skipped"}
# Only these answers say the post went out; "Skipped" never changes the workspace.
POSTED_ANSWERS = frozenset({"posted", "edited_and_posted"})
TOKEN_LIFETIME = timedelta(days=14)
MAX_PER_RUN = 50
DAY3_SUBJECT = "Did you share your first post?"
BAD_LINK = "This link is invalid or has expired."
POST_UNAVAILABLE = "Your post can't be updated right now. Try the link again later."
# A first post's id in the one shape a link may carry (campaigns.SAFE_ID, progress.html).
POST_ID_PATTERN = r"^[A-Za-z0-9_.:-]{1,120}$"
_POST_ID = re.compile(POST_ID_PATTERN)
TITLE_HASH_PATTERN = r"^[0-9a-f]{16}$"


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
    # The first post a Day-3 check-in named (Dec 9), so the answer marks the post the seller
    # saw. Links sent before it carry none, and their answers mark nothing.
    post_id: str | None = Field(default=None, pattern=POST_ID_PATTERN)
    # A short hash of the words the email showed for that post. "Run again" in setup reuses
    # draft ids for new posts, so the answer marks the post only while its words still match.
    title_hash: str | None = Field(default=None, pattern=TITLE_HASH_PATTERN)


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
    if (value.post_id is None) != (value.title_hash is None):
        raise ValueError("Invalid post")
    if value.post_id is not None and (value.kind != "day3_checkin" or value.answer not in ANSWERS):
        raise ValueError("Invalid purpose")
    # A link without a post keeps its original canonical bytes, so it still verifies.
    return value.model_dump(exclude_none=True)


def checkin_title(post: dict[str, Any]) -> str:
    """The words a Day-3 email shows for a first post ("" when it has none)."""
    return str(post.get("title") or post.get("hook") or "")


def title_hash(title: str) -> str:
    """A short, stable fingerprint of those words; the token's signature protects it."""
    return hashlib.sha256(title.encode("utf-8", "surrogatepass")).hexdigest()[:16]


def link_post(post: dict[str, Any]) -> tuple[str, str] | None:
    """The (id, title hash) a check-in link carries for this first post, or None.

    None when the post has no usable id or no words to show: such a link marks nothing.
    """
    post_id, title = post.get("id"), checkin_title(post)
    if not (isinstance(post_id, str) and _POST_ID.fullmatch(post_id) and title):
        return None
    return post_id, title_hash(title)


def sign_token(
    user_id: str,
    kind: str,
    answer: str,
    *,
    post: tuple[str, str] | None = None,
    expires: int | None = None,
    now: datetime | None = None,
) -> str:
    """Sign canonical JSON; offline previews may be generated while delivery is off.

    `post` is the (id, title hash) pair of the first post a Day-3 answer is about.
    """
    secret = _secret()
    now = now or datetime.now(UTC)
    fields: dict[str, Any] = {
        "user_id": user_id,
        "kind": kind,
        "answer": answer,
        "expires": expires if expires is not None else int((now + TOKEN_LIFETIME).timestamp()),
    }
    try:
        if post is not None:
            fields["post_id"], fields["title_hash"] = post
        payload = _checked_payload(fields)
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
    return digest_email._wrap(DAY3_SUBJECT, body, "")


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


def posted_document(
    document: dict[str, Any], post_id: str, expected_title: str, posted_at: str
) -> dict[str, Any] | None:
    """A copy of the owner's document with the named setup post marked, or None.

    The post must still have the id and the words (`expected_title`, a `title_hash`) the email
    showed. None when it is gone, when "Run again" put a different post under that id, or when
    it is already posted: a post's `posted` and `posted_at` are never moved once set.
    """
    if not weekly_plan_email.own_document(document):
        return None
    preferences = document.get("preferences")
    meta = preferences.get("profile_meta") if isinstance(preferences, dict) else None
    research = meta.get("research") if isinstance(meta, dict) else None
    if not isinstance(research, dict):
        return None
    for key in ("first_posts", "past_posts"):
        posts = research.get(key)
        if not isinstance(posts, list):
            continue
        for index, post in enumerate(posts):
            if (
                isinstance(post, dict)
                and str(post.get("id") or "") == post_id
                and title_hash(checkin_title(post)) == expected_title
            ):
                if post.get("posted") or post.get("posted_at"):
                    return None
                marked = [*posts]
                marked[index] = {**post, "posted": True, "posted_at": posted_at}
                updated = {**research, key: marked}
                preferences = {**preferences, "profile_meta": {**meta, "research": updated}}
                return {**document, "preferences": preferences}
    return None


def _link_owner(user_id: str) -> accounts.AccountSession:
    """The signed link's owner. An email link has no browser session, so this one carries no
    token: `load_workspace` and `save_workspace` read only its `user_id`."""
    return accounts.AccountSession(
        user_id=user_id, email="", email_verified=True, access_token="", session_id=None
    )


async def mark_posted(
    user_id: str, post_id: str, expected_title: str, answered_at: datetime
) -> bool:
    """Mark the owner's first post posted at the answer's time, through a compare-and-set save.

    The rule of `POST /api/v1/setup/posts/{id}/posted`: only the owner's own workspace, saved
    at the version it was read at. Another save winning the race gets one fresh read; an older
    version is never written over. Returns whether a post changed.
    """
    owner = _link_owner(user_id)
    stamp = answered_at.astimezone(UTC).isoformat()
    try:
        for _ in range(2):
            workspace = await asyncio.wait_for(accounts.load_workspace(owner), timeout=10)
            document = workspace.get("document")
            updated = (
                posted_document(document, post_id, expected_title, stamp)
                if isinstance(document, dict)
                else None
            )
            if updated is None:
                return False
            try:
                await asyncio.wait_for(
                    accounts.save_workspace(
                        owner,
                        updated,
                        expected_version=workspace.get("version"),
                        expected_owner=user_id,
                    ),
                    timeout=10,
                )
                return True
            except HTTPException as err:
                if err.status_code != 409:
                    raise
    except (HTTPException, SupabaseError, TimeoutError) as err:
        raise LifecycleError(503, POST_UNAVAILABLE) from err
    raise LifecycleError(503, POST_UNAVAILABLE)


async def save_checkin(token: str, why: str = "", *, now: datetime | None = None) -> dict[str, Any]:
    """Save the signed answer; "Posted" and "Edited and posted" also mark the post it names.

    Answering again replaces the previous response but never moves the post's `posted_at`.
    """
    _require_enabled()
    payload = verify_token(token)
    if payload["answer"] not in ANSWERS:
        raise LifecycleError(400, BAD_LINK)
    if not isinstance(why, str) or len(why) > 300:
        raise LifecycleError(422, "Keep your answer to 300 characters or fewer.")
    answered_at = now or datetime.now(UTC)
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
    marked = False
    if payload["answer"] in POSTED_ANSWERS and payload.get("post_id"):
        marked = await mark_posted(
            payload["user_id"], payload["post_id"], payload["title_hash"], answered_at
        )
    return {"saved": True, "marked_posted": marked}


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
    """Render an offline check-in for the first active campaign draft, when present."""
    now = now or datetime.now(UTC)
    subject = DAY3_SUBJECT
    posts = weekly_plan_email.first_posts(document)
    named = None
    for view in weekly_plan_email.active_campaigns(document):
        drafts = campaigns.campaign_drafts(view.campaign, campaigns.first_posts(document))
        if drafts:
            named = drafts[0]
            break
    if named is None and posts:
        named = posts[0]
    title = (checkin_title(named) if named else "") or "Your first post"
    # Each answer link names the post shown here (its id and words), so "Posted" marks that
    # post and no other.
    post = link_post(named) if named else None
    body = [f"<p>{html.escape(title)}</p>"]
    text = [subject, title]
    for answer, label in ANSWERS.items():
        token = sign_token(user_id, "day3_checkin", answer, post=post, now=now)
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
