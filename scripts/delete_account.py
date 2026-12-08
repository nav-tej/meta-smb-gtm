#!/usr/bin/env python3
"""Operator account deletion. Dry run unless --apply and a matching --confirm are supplied.

Uses process credentials only. Importing this module opens no dotenv files or connections.
Never invoke against a hosted service as an agent; tests inject local/fake adapters.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import re
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol
from uuid import UUID

import httpx
from pydantic import BaseModel, Field, ValidationError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.config import Settings, get_operator_settings  # noqa: E402

# Every application table is classified, including non-owner tables to expose future omissions.
TABLE_POLICIES = {
    "muse_private.lifecycle_emails": "delete owner lifecycle delivery, answers and opt-outs",
    "muse_private.setup_daily_spend": "keep global daily total, no owner data",
    "muse_private.setup_runs": "delete owner setup budget and completion",
    "muse_private.account_scan_reservations": "delete account scan reservations",
    "public.muse_workspaces": "delete owner workspace",
    "muse_private.operations": "delete owner usage",
    "muse_private.provider_reservations": "delete through owner operations",
    "muse_private.entitlements": "delete owner quota",
    "muse_private.digest_subscribers": "delete matching email hash",
    "muse_private.watchlist_checks": "delete owner checks",
    "muse_private.watchlist_schedule": "delete owner schedule",
    "muse_private.ad_account_connections": "delete owner encrypted connections",
    "muse_private.research_cache": "delete owner cache; keep unowned shared cache",
    "muse_private.public_work_reservations": "delete address hash; keep unlinked IP limits",
    "muse_private.email_code_attempts": "delete address hash; keep unlinked IP limits",
    "muse_private.billing_customers": "keep billing; unlink owner",
    "muse_private.billing_subscriptions": "keep billing; unlink owner",
    "muse_private.billing_payments": "keep tax records; unlink owner",
    "muse_private.billing_periods": "keep billing periods",
    "muse_private.billing_events": "keep global financial event history",
    "muse_private.credit_pool": "keep global spending total; never refund provider costs",
    "muse_private.workspace_storage_budget": "keep global counter; workspace trigger adjusts it",
    "muse_private.job_leases": "keep global monitor/purge leases; delete owner lifecycle leases",
}
STORAGE_POLICIES = {
    "muse-media": "delete recursively under exact owner UUID prefix",
    "muse-state": "keep shared public-shop monitor/digest snapshots; no owner prefix",
}
DELETE_TABLES = {name for name, policy in TABLE_POLICIES.items() if policy.startswith("delete")}
# Mixed ownership: count/delete only lifecycle names; retain global job rows.
INVENTORY_TABLES = DELETE_TABLES | {"muse_private.job_leases"}
KEEP_TABLES = {name for name in TABLE_POLICIES if ".billing_" in name}
HASH_RE = re.compile(r"^[a-f0-9]{64}$")


class DeletionError(Exception):
    """Constant operator-facing message, never an upstream response or identity."""


class Inventory(BaseModel):
    allowed: bool
    counts: dict[str, int]
    kept: dict[str, int]
    customers: list[str] = Field(default_factory=list, repr=False)
    blocked: str | None = None
    applied: bool = False


class MediaObject(BaseModel):
    name: str = Field(repr=False)
    size: int = Field(ge=0)


class Backend(Protocol):
    async def user(self, user_id: str | None, email: str | None) -> dict[str, Any] | None: ...
    async def inventory(self, user_id: str, email_hash: str | None, apply: bool) -> Inventory: ...
    async def email_owner(self, email_hash: str) -> str | None: ...
    async def account_subscriptions(self, user_id: str) -> list[str]: ...
    async def subscriptions(self, customer: str) -> list[str]: ...
    async def media(self, user_id: str) -> list[MediaObject]: ...
    async def ban(self, user_id: str) -> None: ...
    async def delete_media(self, names: list[str]) -> None: ...
    async def delete_auth(self, user_id: str) -> None: ...


class OperatorBackend:
    def __init__(self, settings: Settings, http: httpx.AsyncClient) -> None:
        self.settings, self.http = settings, http
        if not settings.supabase_url or not settings.supabase_secret_key:
            raise DeletionError("Set the existing Supabase operator credentials in the process.")
        url = httpx.URL(settings.supabase_url)
        if url.scheme != "https" and url.host not in {"localhost", "127.0.0.1", "::1"}:
            raise DeletionError("Use HTTPS for operator credentials.")
        if url.username or url.password or url.query or url.fragment:
            raise DeletionError("Use a plain Supabase origin.")
        self.origin = str(url).rstrip("/")

    async def request(self, method: str, path: str, *, missing: bool = False, **kwargs: Any) -> Any:
        key = self.settings.supabase_secret_key
        headers = {"apikey": key, "Accept": "application/json"}
        if key.startswith("eyJ"):
            headers["Authorization"] = f"Bearer {key}"
        try:
            response = await self.http.request(
                method, self.origin + path, headers=headers, **kwargs
            )
            if missing and response.status_code == 404:
                return None
            if not response.is_success:
                raise DeletionError("Account service refused the request; check the runbook.")
            return response.json() if response.content else {}
        except (httpx.HTTPError, ValueError) as from_error:
            raise DeletionError(
                "Account service unavailable; keep the receipt and retry."
            ) from from_error

    async def user(self, user_id: str | None, email: str | None) -> dict[str, Any] | None:
        if user_id:
            return await self.request("GET", f"/auth/v1/admin/users/{user_id}", missing=True)
        return await self.find_email_hash(identity_hash(email or ""))

    async def email_owner(self, email_hash: str) -> str | None:
        user = await self.find_email_hash(email_hash)
        return checked_uuid(user.get("id")) if user else None

    async def find_email_hash(self, email_hash: str) -> dict[str, Any] | None:
        page = 1
        seen: set[str] = set()
        while True:
            result = await self.request(
                "GET", "/auth/v1/admin/users", params={"page": page, "per_page": 1000}
            )
            users = result.get("users")
            if not isinstance(users, list):
                raise DeletionError("Account lookup returned an invalid page.")
            for user in users:
                if identity_hash(str(user.get("email", "")).strip().lower()) == email_hash:
                    return user
            ids = {str(user.get("id")) for user in users}
            if len(users) < 1000:
                return None
            if not ids - seen:
                raise DeletionError("Account lookup pagination did not advance.")
            seen |= ids
            page += 1

    async def inventory(self, user_id: str, email_hash: str | None, apply: bool) -> Inventory:
        raw = await self.request(
            "POST",
            "/rest/v1/rpc/muse_account_deletion",
            json={
                "p_user_id": user_id,
                "p_email_hash": email_hash,
                "p_expected_tables": sorted(TABLE_POLICIES),
                "p_apply": apply,
            },
        )
        try:
            value = Inventory.model_validate(raw)
            if (
                not value.allowed
                or set(value.counts) != INVENTORY_TABLES
                or set(value.kept) != KEEP_TABLES
                or any(n < 0 for n in [*value.counts.values(), *value.kept.values()])
            ):
                raise ValueError()
            return value
        except (ValidationError, ValueError):
            raise DeletionError(
                "Deletion schema is missing or unhandled; apply/review the migration first."
            ) from None

    async def account_subscriptions(self, user_id: str) -> list[str]:
        return await self.subscription_pages(user_id=user_id)

    async def subscriptions(self, customer: str) -> list[str]:
        return await self.subscription_pages(customer=customer)

    async def subscription_pages(
        self, *, customer: str | None = None, user_id: str | None = None
    ) -> list[str]:
        if not self.settings.stripe_secret_key:
            raise DeletionError(
                "Stripe lookup is required for this account; set the existing read credential."
            )
        params = {"status": "all", "limit": "100"}
        if customer:
            params["customer"] = customer
        statuses: list[str] = []
        seen: set[str] = set()
        while True:
            try:
                response = await self.http.get(
                    "https://api.stripe.com/v1/subscriptions",
                    params=params,
                    headers={"Authorization": "Bearer " + self.settings.stripe_secret_key},
                )
                if not response.is_success:
                    raise DeletionError("Stripe lookup failed; nothing further will be deleted.")
                result = response.json()
                rows = result["data"]
                if not isinstance(rows, list):
                    raise ValueError()
                statuses.extend(
                    row["status"]
                    for row in rows
                    if user_id is None or (row.get("metadata") or {}).get("user_id") == user_id
                )
                if result.get("has_more") is False:
                    return statuses
                last = rows[-1]["id"] if rows else None
                if not last or last in seen or result.get("has_more") is not True:
                    raise ValueError()
                seen.add(last)
                params["starting_after"] = last
            except (httpx.HTTPError, KeyError, TypeError, ValueError):
                raise DeletionError(
                    "Stripe lookup incomplete; nothing further will be deleted."
                ) from None

    async def media(self, user_id: str) -> list[MediaObject]:
        result: list[MediaObject] = []
        pending = [user_id]
        while pending:
            prefix = pending.pop()
            offset = 0
            seen: set[str] = set()
            while True:
                rows = await self.request(
                    "POST",
                    "/storage/v1/object/list/muse-media",
                    json={
                        "prefix": prefix,
                        "limit": 100,
                        "offset": offset,
                        "sortBy": {"column": "name", "order": "asc"},
                    },
                )
                if not isinstance(rows, list):
                    raise DeletionError("Media inventory is incomplete.")
                for row in rows:
                    leaf = row.get("name")
                    if (
                        not isinstance(leaf, str)
                        or not leaf
                        or "/" in leaf
                        or leaf in {".", ".."}
                        or leaf in seen
                    ):
                        raise DeletionError("Media inventory contains an unsafe or repeated name.")
                    seen.add(leaf)
                    name = prefix + "/" + leaf
                    if row.get("id") is None:
                        if name.count("/") > 32:
                            raise DeletionError("Media folder nesting exceeds the supported limit.")
                        pending.append(name)
                    else:
                        size = row.get("metadata", {}).get("size")
                        if not isinstance(size, int) or size < 0:
                            raise DeletionError("Media byte inventory is unavailable.")
                        result.append(MediaObject(name=name, size=size))
                if len(rows) < 100:
                    break
                offset += len(rows)
        return result

    async def ban(self, user_id: str) -> None:
        await self.request(
            "PUT", f"/auth/v1/admin/users/{user_id}", json={"ban_duration": "876000h"}
        )

    async def delete_media(self, names: list[str]) -> None:
        for offset in range(0, len(names), 100):
            await self.request(
                "DELETE",
                "/storage/v1/object/muse-media",
                json={"prefixes": names[offset : offset + 100]},
            )

    async def delete_auth(self, user_id: str) -> None:
        await self.request("DELETE", f"/auth/v1/admin/users/{user_id}", missing=True)


def identity_hash(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def checked_uuid(value: str) -> str:
    try:
        return str(UUID(value))
    except (ValueError, TypeError):
        raise DeletionError("Enter a valid account UUID; no deletion was started.") from None


def save_receipt(directory: Path, receipt: dict[str, Any]) -> Path:
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = directory / f"deletion-{receipt['account_hash']}-{datetime.now(UTC):%Y-%m-%d}.json"
    if path.is_file():
        prior = json.loads(path.read_text())
        if prior.get("account_hash") != receipt["account_hash"]:
            raise DeletionError("Receipt identity does not match; choose a new receipt directory.")
        if prior.get("started_at") != receipt["started_at"]:
            receipt["previous_attempts"] = prior.get("previous_attempts", []) + [
                {key: prior[key] for key in ("started_at", "status", "counts", "completed_phases")}
            ]
    handle, temporary = tempfile.mkstemp(dir=directory, prefix=".deletion-", suffix=".json")
    try:
        with os.fdopen(handle, "w") as stream:
            json.dump(receipt, stream, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)
    return path


def previous_identity(directory: Path, account_hash: str) -> str | None:
    for path in sorted(directory.glob(f"deletion-{account_hash}-*.json"), reverse=True):
        try:
            receipt = json.loads(path.read_text())
            digest_hash = receipt.get("digest_identity_hash")
            if (
                receipt.get("account_hash") == account_hash
                and isinstance(digest_hash, str)
                and HASH_RE.fullmatch(digest_hash)
            ):
                return digest_hash
        except (OSError, ValueError, TypeError):
            continue
    return None


async def execute(args: argparse.Namespace, backend: Backend) -> dict[str, Any]:
    if args.apply and not args.confirm:
        raise DeletionError("Apply requires --confirm with the same account UUID.")
    requested = checked_uuid(args.user_id) if args.user_id else None
    if args.apply and requested and checked_uuid(args.confirm) != requested:
        raise DeletionError("Confirmation must match the account UUID; nothing was deleted.")
    email = args.email.strip().lower() if args.email else None
    user = await backend.user(requested, email)
    if user:
        user_id = checked_uuid(user.get("id"))
        if requested and requested != user_id:
            raise DeletionError("Account lookup returned a different identity.")
        account_email = user.get("email")
        if not isinstance(account_email, str) or "@" not in account_email:
            raise DeletionError("The account email could not be verified.")
        if email and email != account_email.strip().lower():
            raise DeletionError("The supplied email and account UUID do not match.")
        email = account_email.strip().lower()
    elif requested:
        user_id = requested
    else:
        raise DeletionError(
            "No Auth account found; use its UUID and verified email to resume a partial deletion."
        )
    if args.apply and checked_uuid(args.confirm) != user_id:
        raise DeletionError("Confirmation must match the account UUID; nothing was deleted.")
    account_hash = identity_hash(user_id)
    email_hash = (
        identity_hash(email) if email else previous_identity(args.receipt_dir, account_hash)
    )
    if not email_hash:
        raise DeletionError(
            "Supply the verified email with the UUID, or the prior receipt directory,"
            "to finish digest cleanup."
        )
    if not user:
        current_owner = await backend.email_owner(email_hash)
        if current_owner and current_owner != user_id:
            raise DeletionError(
                "This email now belongs to a different account; review the request."
            )
    plan = await backend.inventory(user_id, email_hash, False)
    media = await backend.media(user_id)
    if any(not obj.name.startswith(user_id + "/") for obj in media):
        raise DeletionError("Media inventory escaped the owner prefix.")
    blocked_reason = None
    owner_statuses = await backend.account_subscriptions(user_id)
    if any(status not in {"canceled", "incomplete_expired"} for status in owner_statuses):
        blocked_reason = "Cancel the active or unsettled Stripe subscription first."
    for customer in plan.customers:
        if any(
            status not in {"canceled", "incomplete_expired"}
            for status in await backend.subscriptions(customer)
        ):
            blocked_reason = "Cancel the active or unsettled Stripe subscription first."
    if plan.blocked:
        blocked_reason = "Cancel the active subscription or wait for running jobs, then retry."
    if args.apply and blocked_reason:
        raise DeletionError(blocked_reason)
    now = datetime.now(UTC).isoformat()
    receipt: dict[str, Any] = {
        "account_hash": account_hash,
        "digest_identity_hash": email_hash,
        "started_at": now,
        "updated_at": now,
        "mode": "apply" if args.apply else "dry_run",
        "status": "planned" if args.apply else ("blocked_dry_run" if blocked_reason else "dry_run"),
        "blocked_reason": blocked_reason,
        "counts": {
            "auth_user": int(user is not None),
            **plan.counts,
            "stored_media_objects": len(media),
            "stored_media_bytes": sum(obj.size for obj in media),
        },
        "kept": plan.kept,
        "retention_reason": (
            "Billing/payment/tax audit history is retained; Auth owner links are cleared on apply."
        ),
        "outside_scope": [
            "Vercel logs",
            "PostHog events",
            "shared public-shop snapshots",
            "unlinked network limits",
        ],
        "completed_phases": [],
    }
    save_receipt(
        args.receipt_dir, receipt
    )  # ensure a writable durable receipt before any remote mutation
    if args.apply:
        try:
            if user:
                await backend.ban(user_id)
            receipt["completed_phases"].append("auth_blocked_or_already_gone")
            save_receipt(args.receipt_dir, receipt)
            result = await backend.inventory(user_id, email_hash, True)
            if result.blocked or not result.applied:
                raise DeletionError("Cleanup refused after preflight; keep the receipt and retry.")
            receipt["deleted_database_counts"] = result.counts
            receipt["completed_phases"].append("database_cleaned_billing_unlinked")
            save_receipt(args.receipt_dir, receipt)
            await backend.delete_media([obj.name for obj in media])
            if await backend.media(user_id):
                raise DeletionError(
                    "Media remains; Auth deletion was postponed. Retry from the receipt."
                )
            receipt["completed_phases"].append("media_removed")
            save_receipt(args.receipt_dir, receipt)
            # Read-only recheck catches a changed Stripe state before deleting Auth.
            if any(
                status not in {"canceled", "incomplete_expired"}
                for status in await backend.account_subscriptions(user_id)
            ):
                raise DeletionError("Stripe status changed; Auth deletion was postponed.")
            for customer in plan.customers:
                if any(
                    s not in {"canceled", "incomplete_expired"}
                    for s in await backend.subscriptions(customer)
                ):
                    raise DeletionError("Stripe status changed; Auth deletion was postponed.")
            await backend.delete_auth(user_id)
            if await backend.user(user_id, None):
                raise DeletionError("Auth deletion is not confirmed; retry from the receipt.")
            verify = await backend.inventory(user_id, email_hash, False)
            if any(verify.counts.values()) or await backend.media(user_id):
                raise DeletionError("Some account data remains; retry from the receipt.")
            receipt["completed_phases"].append("auth_removed_and_database_verified")
            receipt["status"] = "completed"
        except Exception:
            receipt["status"] = "incomplete"
            raise
        finally:
            receipt["updated_at"] = datetime.now(UTC).isoformat()
            save_receipt(args.receipt_dir, receipt)
    return receipt


class SafeParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        self.exit(2, "Invalid arguments. Use --help for the supported options.\n")


def parser() -> argparse.ArgumentParser:
    result = SafeParser(description=__doc__)
    result.add_argument("--user-id")
    result.add_argument("--email")
    result.add_argument("--apply", action="store_true")
    result.add_argument("--confirm")
    result.add_argument("--receipt-dir", type=Path, default=Path("outputs/deletion-receipts"))
    return result


async def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    if not args.user_id and not args.email:
        print("Supply --user-id or --email.", file=sys.stderr)
        return 2
    try:
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(30, connect=5), follow_redirects=False
        ) as http:
            receipt = await execute(args, OperatorBackend(get_operator_settings(), http))
        # Only kinds, counts and constant status; identity hashes remain in the private receipt.
        print(
            json.dumps(
                {
                    key: receipt[key]
                    for key in (
                        "mode",
                        "status",
                        "counts",
                        "kept",
                        "retention_reason",
                        "blocked_reason",
                    )
                },
                indent=2,
            )
        )
        return 0
    except Exception as error:
        message = (
            str(error)
            if isinstance(error, DeletionError)
            else "Deletion stopped; keep the receipt and consult the runbook."
        )
        print(message, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
