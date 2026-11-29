"""Weekly competitor digest by email: double opt-in, signed links, one crawl per shop per week.

Subscribers pick 1 to 3 public competitor shop links. Once a week (Vercel Cron) each watched shop
is read with the same polite, SSRF-guarded crawler as the competitor monitor and compared with
last week's snapshot: new listings, removed listings and price changes. No Muse call is made, so
the digest costs no runs. Snapshots live in the private `muse-state` bucket (local files when
Supabase is not configured). Email goes through Resend; nothing is sent without a key.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import html
import json
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlencode, urlsplit
from uuid import uuid4

from src.clients import email
from src.clients.supabase import SupabaseError, configured, get_supabase_client
from src.config import get_settings
from src.services import alerts, job_leases
from src.services import competitor_monitor as monitor

logger = logging.getLogger(__name__)

BUCKET = "muse-state"
SNAPSHOT_PREFIX = "digest"
RECHECK_AFTER = timedelta(days=6)
MAX_SHOPS_PER_RUN = 30
CHECK_TIMEOUT_SECONDS = 45.0  # 30 shops, 8 at a time, fits Vercel's 300 s limit
MAX_ITEMS_PER_KIND = 5
FetchEntries = Callable[[str], Awaitable[list[Any]]]


class DigestError(Exception):
    def __init__(self, status_code: int, detail: str) -> None:
        self.status_code = status_code
        self.detail = detail
        super().__init__(detail)


def available() -> bool:
    """Sign-ups open only when mail can be sent, links can be signed and subscribers stored."""
    return (
        postal_address_ready()
        and email.enabled()
        and bool(get_settings().email_token_secret)
        and configured()
    )


def postal_address_ready() -> bool:
    """Refuse commercial mail without a configured physical postal address."""
    if get_settings().email_postal_address.strip():
        return True
    logger.warning("Digest email disabled: EMAIL_POSTAL_ADDRESS is not set")
    return False


# ---------- input and signed links ----------


def normalize_shops(urls: list[str]) -> list[str]:
    shops: list[str] = []
    for raw in urls:
        value = (raw or "").strip()
        if not value:
            continue
        if "://" not in value:
            value = "https://" + value
        parts = urlsplit(value)
        if parts.scheme not in {"http", "https"} or not parts.hostname or len(value) > 300:
            raise DigestError(422, "Use public shop links that start with https://.")
        cleaned = f"{parts.scheme}://{parts.netloc}{parts.path}".rstrip("/") or value
        if cleaned not in shops:
            shops.append(cleaned)
    if not 1 <= len(shops) <= 3:
        raise DigestError(422, "Add 1 to 3 competitor shop links.")
    return shops


def _sign(*parts: str) -> str:
    secret = get_settings().email_token_secret.encode()
    message = "\x1f".join(parts).encode()
    return hmac.new(secret, message, hashlib.sha256).hexdigest()[:40]


def _pack(shops: list[str]) -> str:
    return base64.urlsafe_b64encode(json.dumps(shops).encode()).decode().rstrip("=")


def _unpack(value: str) -> list[str]:
    padded = value + "=" * (-len(value) % 4)
    shops = json.loads(base64.urlsafe_b64decode(padded.encode()))
    if not isinstance(shops, list) or not all(isinstance(s, str) for s in shops):
        raise ValueError("bad shop list")
    return normalize_shops(shops)


def confirm_url(subscriber_id: str, shops: list[str]) -> str:
    packed = _pack(shops)
    query = urlencode(
        {"id": subscriber_id, "c": packed, "t": _sign("confirm", subscriber_id, packed)}
    )
    return f"{get_settings().app_url.rstrip('/')}/api/v1/digest/confirm?{query}"


def unsubscribe_url(subscriber_id: str) -> str:
    query = urlencode({"id": subscriber_id, "t": _sign("unsubscribe", subscriber_id)})
    return f"{get_settings().app_url.rstrip('/')}/api/v1/digest/unsubscribe?{query}"


def verify_confirm(subscriber_id: str, packed: str, token: str) -> list[str] | None:
    if not hmac.compare_digest(_sign("confirm", subscriber_id, packed), token or ""):
        return None
    try:
        return _unpack(packed)
    except (ValueError, DigestError):
        return None


def verify_unsubscribe(subscriber_id: str, token: str) -> bool:
    return hmac.compare_digest(_sign("unsubscribe", subscriber_id), token or "")


# ---------- database ----------


async def _rpc(name: str, params: dict[str, Any]) -> dict[str, Any]:
    try:
        result = await get_supabase_client().rpc(name, params)
    except SupabaseError as err:
        raise DigestError(503, "Email digests are unavailable right now. Try again later.") from err
    if result.get("allowed") is not True:
        status = (
            result.get("status_code") if result.get("status_code") in {404, 409, 422, 429} else 503
        )
        messages = {
            "invalid_subscription": (
                "Enter an email address and 1 to 3 public shop links, then try again."
            ),
            "subscribe_rate_limit": (
                "Too many sign-ups from this network today. Try again tomorrow."
            ),
            "not_found": "This link is no longer valid.",
            "unsubscribed": "This address unsubscribed. Sign up again to restart.",
        }
        detail = messages.get(
            str(result.get("code") or ""),
            (
                "Muse couldn't update your email digest. "
                "Check your settings and try again in a minute."
            ),
        )
        logger.warning("Email digest storage refused request (HTTP %s)", status)
        raise DigestError(status, detail)
    return result


# ---------- emails ----------


def _wrap(title: str, body_html: str, footer_html: str) -> str:
    reply_to = html.escape(get_settings().email_reply_to.strip(), quote=True)
    if reply_to:
        footer_html += f' · <a href="mailto:{reply_to}">Reply to {reply_to}</a>'
    return (
        '<!doctype html><html><body style="margin:0;background:#faf8f5;font-family:-apple-system,'
        'Segoe UI,Roboto,Helvetica,Arial,sans-serif;color:#22312b">'
        '<div style="max-width:600px;margin:0 auto;padding:28px 20px">'
        '<p style="margin:0 0 4px;color:#1b6e44;font-weight:700">Muse Growth Studio</p>'
        f'<h1 style="font-size:22px;margin:0 0 16px">{html.escape(title)}</h1>{body_html}'
        '<hr style="border:0;border-top:1px solid #e3ddd3;margin:28px 0 12px">'
        f'<p style="font-size:12px;color:#6b776f;line-height:1.6">{footer_html}</p>'
        "</div></body></html>"
    )


def _company_line() -> str:
    address = get_settings().email_postal_address.strip()
    return "Muse Growth Studio · n Plus Alpha LLC" + (f" · {address}" if address else "")


def render_confirmation(subscriber_id: str, shops: list[str]) -> tuple[str, str, str]:
    """Render confirmation for delivery or an offline preview, without sending anything."""
    link = confirm_url(subscriber_id, shops)
    listed = "".join(f"<li>{html.escape(s)}</li>" for s in shops)
    body = (
        "<p>Confirm your weekly competitor digest. Each Monday we check these shops' public "
        f"pages and email you what changed:</p><ul>{listed}</ul>"
        f'<p><a href="{html.escape(link)}" style="display:inline-block;background:#1b6e44;'
        'color:#fff;padding:12px 18px;border-radius:8px;text-decoration:none;font-weight:600">'
        "Confirm my digest</a></p><p>If you did not ask for this, ignore this email; nothing "
        "will be sent.</p>"
    )
    text = (
        "Confirm your weekly competitor digest for:\n"
        + "\n".join(f"- {s}" for s in shops)
        + f"\n\nConfirm: {link}\n\nIf you did not ask for this, ignore this email."
    )
    leave = unsubscribe_url(subscriber_id)
    footer = f'<a href="{html.escape(leave)}">Unsubscribe</a> · {html.escape(_company_line())}'
    text += (
        f"\n\nUnsubscribe: {leave}\n{_company_line()}\nReply to: {get_settings().email_reply_to}"
    )
    return (
        "Confirm your weekly competitor digest",
        _wrap("One click to confirm", body, footer),
        text,
    )


async def send_confirmation(to: str, subscriber_id: str, shops: list[str]) -> bool:
    if not postal_address_ready():
        return False
    subject, body, text = render_confirmation(subscriber_id, shops)
    leave = unsubscribe_url(subscriber_id)
    return await email.send(
        to,
        subject,
        body,
        text,
        headers={
            "List-Unsubscribe": f"<{leave}>",
            "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
        },
    )


async def subscribe(email_address: str, shops: list[str], ip_hash: str) -> None:
    """Record a pending subscription and send the confirmation email when due."""
    if not available():
        raise DigestError(503, "Email digests open soon.")
    shops = normalize_shops(shops)
    result = await _rpc(
        "muse_digest_subscribe",
        {"p_email": email_address, "p_competitors": shops, "p_ip_hash": ip_hash},
    )
    to = email_address.strip().lower()
    if result.get("send_confirm") and not await send_confirmation(to, str(result["id"]), shops):
        raise DigestError(503, "We could not send the confirmation email. Try again later.")


async def confirm(subscriber_id: str, packed: str, token: str) -> bool:
    shops = verify_confirm(subscriber_id, packed, token)
    if shops is None:
        return False
    try:
        await _rpc(
            "muse_digest_set_status",
            {"p_id": subscriber_id, "p_status": "active", "p_competitors": shops},
        )
    except DigestError as err:
        if err.status_code in {404, 409}:
            return False
        raise
    return True


async def unsubscribe(subscriber_id: str, token: str) -> bool:
    if not verify_unsubscribe(subscriber_id, token):
        return False
    try:
        await _rpc("muse_digest_set_status", {"p_id": subscriber_id, "p_status": "unsubscribed"})
    except DigestError as err:
        if err.status_code == 404:
            return True  # already gone: unsubscribing is idempotent
        raise
    return True


# ---------- weekly check ----------


@dataclass
class ShopReport:
    url: str
    status: str  # changed | unchanged | first | error
    pages_seen: int = 0
    changes: list[monitor.ListingChange] = field(default_factory=list)
    counts: dict[str, int] = field(default_factory=dict)

    def to_json(self) -> dict[str, Any]:
        return {
            "url": self.url,
            "status": self.status,
            "pages_seen": self.pages_seen,
            "changes": [c.model_dump(mode="json") for c in self.changes],
            "counts": self.counts,
        }

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> ShopReport:
        return cls(
            url=data["url"],
            status=data["status"],
            pages_seen=int(data.get("pages_seen") or 0),
            changes=[monitor.ListingChange.model_validate(c) for c in data.get("changes") or []],
            counts=dict(data.get("counts") or {}),
        )


class SnapshotStore:
    """Private bucket when Supabase is configured, else files next to the monitor's."""

    async def get(self, key: str) -> dict[str, Any] | None:
        if configured():
            data = await get_supabase_client().get_object(BUCKET, f"{SNAPSHOT_PREFIX}/{key}.json")
            return json.loads(data) if data else None
        path = monitor.monitor_dir() / SNAPSHOT_PREFIX / f"{key}.json"
        return json.loads(path.read_text()) if path.is_file() else None

    async def put(self, key: str, value: dict[str, Any]) -> None:
        data = json.dumps(value, separators=(",", ":")).encode()
        if configured():
            await get_supabase_client().put_object(
                BUCKET, f"{SNAPSHOT_PREFIX}/{key}.json", data, "application/json", upsert=True
            )
            return
        path = monitor.monitor_dir() / SNAPSHOT_PREFIX / f"{key}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


def _key(url: str) -> str:
    return hashlib.sha256(url.encode()).hexdigest()[:32]


async def check_shop(
    url: str, store: SnapshotStore, fetch_entries: FetchEntries, now: datetime
) -> ShopReport:
    """This week's report for one shop: reused if checked in the last 6 days, else crawled."""
    try:
        previous = await store.get(_key(url))
    except (SupabaseError, ValueError, OSError):
        previous = None
    captured = monitor._parse_dt(previous.get("captured")) if previous else None
    if previous and captured and now - captured < RECHECK_AFTER and previous.get("report"):
        return ShopReport.from_json(previous["report"])
    try:
        raw = await asyncio.wait_for(fetch_entries(url), timeout=CHECK_TIMEOUT_SECONDS)
    except Exception as err:  # one shop failing must not stop the digest
        logger.warning("Digest check failed for a shop: %s", type(err).__name__)
        return ShopReport(url=url, status="error")
    current = [monitor._entry_dict(e) for e in raw]
    partial = len(current) >= monitor.CRAWL_MAX_URLS
    if previous and isinstance(previous.get("entries"), list):
        changes = monitor.diff_snapshots(previous, current, current_partial=partial)
        kept, counts = monitor._cap_changes(changes)
        report = ShopReport(url, "changed" if changes else "unchanged", len(current), kept, counts)
    else:
        report = ShopReport(url, "first", len(current))
    try:
        await store.put(
            _key(url),
            {
                "captured": now.isoformat(timespec="seconds"),
                "entries": current,
                "partial": partial,
                "report": report.to_json(),
            },
        )
    except (SupabaseError, OSError) as err:
        logger.warning("Digest snapshot not saved: %s", type(err).__name__)
    return report


def _safe_link(url: str | None) -> str | None:
    if not url:
        return None
    parts = urlsplit(url)
    return url if parts.scheme in {"http", "https"} and parts.hostname else None


LABELS = {
    "new_listing": "New listings",
    "price_change": "Price changes",
    "removed_listing": "Removed listings",
}


def render_paused_email(subscriber_id: str, app_url: str) -> tuple[str, str, str]:
    """Subject, HTML and text for a single pause notification when runs hit zero."""
    subject = "Your weekly competitor digest is paused (0 runs remaining)"
    app = app_url.rstrip("/")
    leave = unsubscribe_url(subscriber_id)
    body = (
        '<p style="margin:0 0 12px;color:#22312b">'
        "Your weekly competitor digest is paused because your account has "
        "<strong>0 runs remaining</strong> this month."
        "</p>"
        '<p style="margin:16px 0">'
        f'<a href="{html.escape(app)}/#pricing" style="display:inline-block;background:#1b6e44;'
        'color:#fff;padding:12px 18px;border-radius:8px;text-decoration:none;font-weight:600">'
        "Get more runs →</a></p>"
        '<p style="margin:12px 0 0;color:#536259;font-size:14px">'
        "Your digest will resume automatically once your monthly runs reset "
        "or when you upgrade your plan."
        "</p>"
    )
    footer = (
        "You get this email because you confirmed a competitor digest at Muse Growth Studio. "
        f'<a href="{html.escape(leave)}" style="color:#6b776f">Unsubscribe</a> · '
        f"{html.escape(_company_line())}"
    )
    text = (
        f"{subject}\n\n"
        "Your weekly competitor digest is paused because your account has "
        "0 runs remaining this month.\n\n"
        f"Get more runs: {app}/#pricing\n\n"
        "Your digest will resume automatically once your monthly runs reset "
        "or when you upgrade your plan.\n\n"
        f"Unsubscribe: {leave}\n"
        f"{_company_line()}\nReply to: {get_settings().email_reply_to}"
    )
    return subject, _wrap("Digest paused", body, footer), text


async def get_subscriber_runs(email_address: str) -> int:
    """Look up runs remaining for a subscriber. Default is 3 (demo/starter trial)."""
    if not configured():
        return 3
    try:
        res = await get_supabase_client().rpc(
            "muse_usage_status_for_email",
            {"p_email": email_address.strip().lower()},
        )
        if res.get("allowed") and res.get("remaining") is not None:
            return int(res["remaining"])
    except Exception:
        pass
    return 3


def render_digest(
    reports: list[ShopReport],
    subscriber_id: str,
    week: str,
    runs_left: int | None = None,
) -> tuple[str, str, str]:
    """Subject, HTML and text for one subscriber's weekly email."""
    total = sum(sum(r.counts.values()) for r in reports)
    subject = (
        f"Competitor digest: {total} change{'s' if total != 1 else ''} this week"
        if total
        else "Competitor digest: no changes at your shops this week"
    )
    body: list[str] = []
    text: list[str] = [subject, ""]
    for report in reports:
        host = urlsplit(report.url).hostname or report.url
        body.append(f'<h2 style="font-size:17px;margin:22px 0 6px">{html.escape(host)}</h2>')
        text.append(host.upper())
        if report.status == "error":
            line = (
                "We could not read this shop's public pages this week (it may block automated "
                "checks). We will try again next week."
            )
        elif report.status == "first":
            line = (
                f"We started watching this shop: {report.pages_seen} public pages recorded. "
                "Changes show up from next week."
            )
        elif report.status == "unchanged":
            line = (
                f"No new listings, removals or price changes ({report.pages_seen} pages checked)."
            )
        else:
            line = ""
        if line:
            body.append(f'<p style="margin:0;color:#536259">{html.escape(line)}</p>')
            text += [line, ""]
            continue
        for kind, label in LABELS.items():
            items = [c for c in report.changes if c.kind == kind][:MAX_ITEMS_PER_KIND]
            if not items:
                continue
            count = report.counts.get(kind, len(items))
            body.append(f'<p style="margin:10px 0 4px;font-weight:600">{label} ({count})</p><ul>')
            text.append(f"{label} ({count})")
            for change in items:
                title = html.escape(change.title or change.url or "Listing")
                if change.kind == "price_change":
                    title += (
                        f" — {html.escape(str(change.before))} → {html.escape(str(change.after))}"
                    )
                link = _safe_link(change.url)
                body.append(
                    f'<li><a href="{html.escape(link)}" style="color:#1b6e44">{title}</a></li>'
                    if link
                    else f"<li>{title}</li>"
                )
                text.append(f"- {html.unescape(title)}" + (f" {link}" if link else ""))
            body.append("</ul>")
            text.append("")
    app = get_settings().app_url.rstrip("/")
    if runs_left is not None:
        body.append(
            f'<p style="margin:16px 0 6px;font-size:13px;color:#6b776f">'
            f'Runs remaining this month: <strong style="color:#22312b">{runs_left}</strong>'
            "</p>"
        )
        text.append(f"Runs remaining this month: {runs_left}")
    body.append(
        f'<p style="margin-top:22px"><a href="{html.escape(app)}/create" style="color:#1b6e44;'
        'font-weight:600">Turn this into a post in Muse →</a></p>'
    )
    leave = unsubscribe_url(subscriber_id)
    footer = (
        "You get this weekly because you confirmed a competitor digest at Muse Growth Studio. "
        "We only read public pages. "
        f'<a href="{html.escape(leave)}" style="color:#6b776f">Unsubscribe</a> · '
        f"{html.escape(_company_line())}"
    )
    text += [
        "",
        f"Make a post: {app}/create",
        "",
        f"Unsubscribe: {leave}",
        _company_line(),
        f"Reply to: {get_settings().email_reply_to}",
    ]
    return subject, _wrap(f"Your shops this week ({week})", "".join(body), footer), "\n".join(text)


async def run_weekly(
    *,
    fetch_entries: FetchEntries | None = None,
    store: SnapshotStore | None = None,
    now: datetime | None = None,
    runs_lookup: Callable[[str], Awaitable[int]] | None = None,
) -> dict[str, int | str]:
    """Claim due subscribers before crawling or sending; retain retry delivery identities."""
    summary = {"due": 0, "sent": 0, "paused": 0, "failed": 0, "shops": 0}
    if not available():
        return summary
    now = now or datetime.now(UTC)
    store = store or SnapshotStore()
    fetcher = fetch_entries or monitor.crawl_entries
    try:
        claims = await job_leases.claim_digest(str(uuid4()))
    except job_leases.ClaimsUnavailable:
        logger.warning("DIGEST_SEND_CLAIMS_UNAVAILABLE")
        await alerts.alert("Weekly digest claims unavailable", "DIGEST_SEND_CLAIMS_UNAVAILABLE")
        return {**summary, "skipped": "send_claims_unavailable"}
    due = [claim.model_dump(mode="json") for claim in claims]
    summary["due"] = len(due)
    shops = list(dict.fromkeys(url for sub in due for url in sub.get("competitors") or []))
    shops = shops[:MAX_SHOPS_PER_RUN]
    summary["shops"] = len(shops)
    semaphore = asyncio.Semaphore(8)

    async def checked(url: str) -> tuple[str, ShopReport]:
        async with semaphore:
            return url, await check_shop(url, store, fetcher, now)

    reports = dict(await asyncio.gather(*(checked(url) for url in shops)))
    week = now.strftime("%b %d")
    app_url = get_settings().app_url.rstrip("/")

    for sub, claim in zip(due, claims, strict=True):
        sub_id = str(sub["id"])
        sub_email = sub.get("email", "").strip().lower()

        # Determine subscriber run balance
        if runs_lookup is not None:
            runs_left = await runs_lookup(sub_email)
        else:
            runs_left = await get_subscriber_runs(sub_email)

        # Revision 4 rule: Zero runs -> exactly ONE pause notification email, then pause
        if runs_left <= 0:
            if claim.pause_notified:
                await _settle_claim(claim, "skipped")
                continue

            # Send single pause notification
            subject, body, text = render_paused_email(sub_id, app_url)
            leave = unsubscribe_url(sub_id)
            ok = await _send_claimed(
                claim,
                sub_email,
                subject,
                body,
                text,
                headers={
                    "List-Unsubscribe": f"<{leave}>",
                    "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
                },
                idempotency_key=f"digest-pause-{sub_id}-{claim.delivery_id}",
            )
            if ok:
                summary["paused"] += 1
                await _settle_claim(claim, "paused")
            else:
                summary["failed"] += 1
                await _settle_claim(claim, "failed")
            continue

        mine = [reports[u] for u in sub.get("competitors") or [] if u in reports]
        if not mine:
            await _settle_claim(claim, "skipped")
            continue  # over this run's shop cap: picked up by the next run
        subject, body, text = render_digest(mine, sub_id, week, runs_left=runs_left)
        leave = unsubscribe_url(sub_id)
        ok = await _send_claimed(
            claim,
            sub_email,
            subject,
            body,
            text,
            headers={
                "List-Unsubscribe": f"<{leave}>",
                "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
            },
            idempotency_key=f"digest-{sub_id}-{claim.delivery_id}",
        )
        if ok:
            summary["sent"] += 1
            await _settle_claim(claim, "sent")
        else:
            summary["failed"] += 1
            await _settle_claim(claim, "failed")
    return summary


async def _settle_claim(claim: job_leases.DigestClaim, outcome: str) -> None:
    try:
        await job_leases.settle_digest(claim, outcome)
    except job_leases.ClaimsUnavailable:
        # Retain delivery_id and let expiry recover an ambiguous completion with the same key.
        logger.warning("Digest claim settlement unavailable; retry identity retained")


async def _send_claimed(
    claim: job_leases.DigestClaim,
    to: str,
    subject: str,
    body: str,
    text: str,
    *,
    headers: dict[str, str],
    idempotency_key: str,
) -> bool:
    try:
        if not await job_leases.renew_digest(claim):
            return False
        return await asyncio.wait_for(
            email.send(to, subject, body, text, headers=headers, idempotency_key=idempotency_key),
            timeout=20,
        )
    except (job_leases.ClaimsUnavailable, TimeoutError):
        logger.warning("Digest send refused or timed out; claim may be retried")
        return False
