"""Server-side resumable storage for Setup Research Runs, idempotency keys, and onboarding pool.

Stores runs as atomic JSON files under ``SETTINGS.setup_runs_dir`` (``data/setup_runs`` locally,
``/tmp/muse-setup-runs`` on Vercel) with a 7-day TTL, unguessable run IDs, scoped idempotency keys,
single-claim ownership, and an isolated daily trial pool for onboarding Muse calls.

Structured cleanly so Claude's Supabase ``muse_private.setup_runs`` migration can back the same
interface without changing callers.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import logging
import os
import re
import secrets
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from src.config import get_settings
from src.models.setup_run import SetupRunRecord

logger = logging.getLogger(__name__)

RUN_TTL_DAYS = 7
MAX_ONBOARDING_MUSE_CALLS = 2
_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{12,80}$")


class RunAccessError(Exception):
    """Raised when a caller cannot access or claim a setup run."""

    def __init__(self, status_code: int, detail: str) -> None:
        self.status_code = status_code
        self.detail = detail
        super().__init__(detail)


class OnboardingBudgetError(Exception):
    """Raised when an onboarding run would cross the call cap, ceiling, or daily trial pool."""

    def __init__(self, code: str, detail: str) -> None:
        self.code = code
        self.detail = detail
        super().__init__(detail)


def setup_runs_dir() -> Path:
    root = Path(get_settings().setup_runs_dir)
    if not root.is_absolute():
        root = Path(__file__).resolve().parents[2] / root
    root.mkdir(parents=True, exist_ok=True)
    return root


def new_run_id() -> str:
    """Unguessable URL-safe run token (192 bits of entropy)."""
    return secrets.token_urlsafe(24)


def hash_ip(raw_ip: str) -> str:
    cleaned = (raw_ip or "").strip()
    if not cleaned:
        return "local"
    return hashlib.sha256(f"setup-run:{cleaned}".encode()).hexdigest()[:32]


def _run_path(run_id: str) -> Path:
    if not _SAFE_ID_RE.fullmatch(run_id or ""):
        raise RunAccessError(404, "That research run could not be found. Start a fresh check.")
    return setup_runs_dir() / f"run_{run_id}.json"


def _idempotency_path(caller_scope: str, key: str) -> Path:
    digest = hashlib.sha256(f"{caller_scope}\0{key.strip()}".encode()).hexdigest()[:40]
    return setup_runs_dir() / f"idem_{digest}.json"


def _pool_path(day_iso: str) -> Path:
    clean_day = re.sub(r"[^0-9-]", "", day_iso)[:10]
    return setup_runs_dir() / f"pool_{clean_day}.json"


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(f".{secrets.token_hex(6)}.tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def _is_expired(expires_at: str) -> bool:
    try:
        dt = datetime.fromisoformat(expires_at.replace("Z", "+00:00"))
        return dt <= datetime.now(UTC)
    except Exception:
        return False


def make_timestamps(*, now: datetime | None = None) -> tuple[str, str]:
    current = now or datetime.now(UTC)
    return current.isoformat(), (current + timedelta(days=RUN_TTL_DAYS)).isoformat()


def save_run(run: SetupRunRecord) -> SetupRunRecord:
    run.updated_at = datetime.now(UTC).isoformat()
    run.cost_usd = round(run.cost_micros / 1_000_000, 6)
    _atomic_write_json(_run_path(run.run_id), run.model_dump(mode="json"))
    return run


def load_run(run_id: str) -> SetupRunRecord | None:
    try:
        path = _run_path(run_id)
    except RunAccessError:
        return None
    if not path.is_file():
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        record = SetupRunRecord.model_validate(raw)
    except Exception as err:
        logger.warning("Setup run load failed for %s (%s)", run_id[:8], type(err).__name__)
        return None
    if _is_expired(record.expires_at):
        with contextlib.suppress(OSError):
            path.unlink(missing_ok=True)
        return None
    return record


def lookup_idempotent_run(caller_scope: str, idempotency_key: str) -> SetupRunRecord | None:
    cleaned = (idempotency_key or "").strip()
    if not cleaned:
        return None
    path = _idempotency_path(caller_scope, cleaned)
    if not path.is_file():
        return None
    try:
        meta = json.loads(path.read_text(encoding="utf-8"))
        if _is_expired(str(meta.get("expires_at") or "")):
            path.unlink(missing_ok=True)
            return None
        run_id = str(meta.get("run_id") or "")
        return load_run(run_id) if run_id else None
    except Exception:
        return None


def bind_idempotency_key(caller_scope: str, idempotency_key: str, run: SetupRunRecord) -> None:
    cleaned = (idempotency_key or "").strip()
    if not cleaned:
        return
    _atomic_write_json(
        _idempotency_path(caller_scope, cleaned),
        {
            "run_id": run.run_id,
            "caller_scope": caller_scope,
            "created_at": run.created_at,
            "expires_at": run.expires_at,
        },
    )


def assert_can_access(run: SetupRunRecord, *, user_id: str | None) -> None:
    """Enforce owner isolation once a run is claimed or created by an account."""
    if run.owner_id is not None and run.owner_id != user_id:
        raise RunAccessError(
            403,
            "This research run belongs to another account. Start a fresh check for your business.",
        )


def claim_run_for_account(run_id: str, account_user_id: str) -> SetupRunRecord:
    """Attach an unclaimed guest run to the verified account (one claim per run)."""
    run = load_run(run_id)
    if run is None:
        raise RunAccessError(
            404,
            "That research run expired or could not be found. Start a fresh check.",
        )
    if run.owner_id is None:
        run.owner_id = account_user_id
        save_run(run)
        return run
    if run.owner_id == account_user_id:
        return run
    raise RunAccessError(
        403,
        "This research run was already claimed by another account.",
    )


# ---------------------------------------------------------------------------
# Isolated daily trial pool + per-run onboarding spend cap ($0.25 target / $0.50 ceiling)
# ---------------------------------------------------------------------------


def _today_utc_iso() -> str:
    return datetime.now(UTC).date().isoformat()


def read_daily_pool_micros(day_iso: str | None = None) -> int:
    path = _pool_path(day_iso or _today_utc_iso())
    if not path.is_file():
        return 0
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return max(0, int(data.get("spent_micros") or 0))
    except Exception:
        return 0


def check_onboarding_call_allowed(run: SetupRunRecord, estimated_micros: int) -> None:
    """Enforce at most 2 Muse calls/run, <= $0.50 ceiling/run, and daily onboarding trial pool."""
    settings = get_settings()
    if run.muse_calls_used >= MAX_ONBOARDING_MUSE_CALLS:
        raise OnboardingBudgetError(
            "call_limit",
            "This research run already used its 2 AI steps. Re-runs use deterministic updates.",
        )
    ceiling_micros = int(round(max(0.05, settings.onboarding_ceiling_usd) * 1_000_000))
    if run.cost_micros + estimated_micros > ceiling_micros:
        raise OnboardingBudgetError(
            "run_ceiling",
            "This setup research run reached its cost ceiling; falling back to free local notes.",
        )
    daily_cap_micros = int(round(max(0.10, settings.onboarding_daily_pool_usd) * 1_000_000))
    if read_daily_pool_micros() + estimated_micros > daily_cap_micros:
        raise OnboardingBudgetError(
            "daily_pool",
            "Today's free onboarding pool is full; using free local notes instead.",
        )


def record_onboarding_spend(
    run: SetupRunRecord, *, cost_micros: int, model_id: str, step: str
) -> SetupRunRecord:
    """Record one onboarding Muse call's spend on both the run and the isolated daily pool."""
    charge = max(0, int(cost_micros))
    run.muse_calls_used = min(MAX_ONBOARDING_MUSE_CALLS, run.muse_calls_used + 1)
    run.cost_micros += charge
    run.cost_usd = round(run.cost_micros / 1_000_000, 6)
    save_run(run)

    day = _today_utc_iso()
    path = _pool_path(day)
    cur = read_daily_pool_micros(day)
    _atomic_write_json(
        path,
        {
            "date": day,
            "spent_micros": cur + charge,
            "spent_usd": round((cur + charge) / 1_000_000, 6),
            "updated_at": datetime.now(UTC).isoformat(),
        },
    )
    logger.info(
        "Onboarding call: run=%s step=%s model=%s call=%d/2 cost_usd=%.5f total_usd=%.5f",
        run.run_id[:8],
        step,
        model_id,
        run.muse_calls_used,
        charge / 1_000_000,
        run.cost_usd,
    )
    return run
