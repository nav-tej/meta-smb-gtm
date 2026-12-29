"""Track J + Growth Memory P1: Seller Voice Profile endpoints."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any, Literal

from fastapi import APIRouter, Header, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from src.models.voice import (
    MAX_RULE_LENGTH,
    MAX_VOICE_RULES,
    CaptionLengthPref,
    FormalityLevel,
    VoiceAdjustment,
    VoiceProfile,
)
from src.services.accounts import (
    load_workspace,
    resolve_account,
    save_workspace,
    trusted_mutation,
    verify_workspace_owner,
)
from src.services.brand_tone import normalize_tone
from src.services.voice_fit import detect_repeated_edit_rules
from src.services.voice_profile import (
    adjust_voice_profile,
    apply_seller_voice_edit,
    clean_voice_rules,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/voice", tags=["voice"])

_VOICE_KNOWN_KEYS = set(VoiceProfile.model_fields.keys())


class VoiceTuneRequest(BaseModel):
    rating: Literal["thumbs_up", "thumbs_down"] = "thumbs_up"
    adjustment: VoiceAdjustment | None = None
    reco_id: str | None = None


class VoiceProfileUpdateRequest(BaseModel):
    """Editable voice guide fields submitted from Profile's 'Your voice' editor."""

    tone: str | None = Field(default=None, max_length=80)
    formality: FormalityLevel | None = None
    avg_sentence_words: float | None = Field(default=None, ge=3.0, le=50.0)
    uses_emojis: bool | None = None
    common_emojis: list[str] | None = Field(default=None, max_length=20)
    uses_hashtags: bool | None = None
    avg_hashtags: int | None = Field(default=None, ge=0, le=30)
    common_hashtags: list[str] | None = Field(default=None, max_length=20)
    caption_length: CaptionLengthPref | None = None
    recurring_words: list[str] | None = Field(default=None, max_length=40)
    words_to_avoid: list[str] | None = Field(default=None, max_length=60)
    phrases_to_avoid: list[str] | None = Field(default=None, max_length=60)
    preferred_cta_style: str | None = Field(default=None, max_length=120)
    sample_lines: list[str] | None = Field(default=None, max_length=16)
    rules: list[str] | None = Field(default=None, max_length=30)
    sign_off: str | None = Field(default=None, max_length=120)
    edited_fields: list[str] = Field(default_factory=list, max_length=25)
    expected_version: int | None = None
    expected_owner: str | None = None


class VoiceProfileResponse(BaseModel):
    profile: VoiceProfile
    status: str = "ok"
    version: int | None = None
    owner_id: str | None = None
    pending_rules: list[dict[str, Any]] = Field(default_factory=list)


VoiceDraftChoice = Literal[
    "sounds_like_me", "more_casual", "more_formal", "shorter", "not_my_voice"
]


class VoiceDraftFeedbackRequest(BaseModel):
    """Seller one-tap 'Sounds like you?' feedback on a draft or suggestion in Create."""

    choice: VoiceDraftChoice
    draft_id: str | None = Field(default=None, max_length=120)
    draft_kind: Literal["campaign_post", "setup_post", "draft", "suggestion"] = "draft"
    sample_line: str | None = Field(default=None, max_length=240)
    expected_version: int | None = None
    expected_owner: str | None = None


class VoiceRuleDecisionRequest(BaseModel):
    """Accept or decline a learned rule proposed from repeated seller edits."""

    rule: str = Field(..., min_length=3, max_length=MAX_RULE_LENGTH)
    decision: Literal["accept", "decline"]
    expected_version: int | None = None
    expected_owner: str | None = None


_FEEDBACK_LEARNING_TEXT: dict[VoiceDraftChoice, str] = {
    "sounds_like_me": "Drafts in this voice feel right to the seller.",
    "more_casual": "Seller prefers a more casual, conversational voice on drafts.",
    "more_formal": "Seller prefers a more formal, measured voice on drafts.",
    "shorter": "Seller prefers shorter, tighter sentences on drafts.",
    "not_my_voice": "Seller flagged a draft as not sounding like their voice.",
}


def _collect_workspace_posts(doc: dict[str, Any]) -> list[dict[str, Any]]:
    posts: list[dict[str, Any]] = []
    raw_cposts = doc.get("campaign_posts")
    if isinstance(raw_cposts, list):
        posts.extend(p for p in raw_cposts if isinstance(p, dict))
    prefs = doc.get("preferences")
    meta = prefs.get("profile_meta") if isinstance(prefs, dict) else None
    research = meta.get("research") if isinstance(meta, dict) else None
    if isinstance(research, dict):
        for key in ("first_posts", "past_posts"):
            raw = research.get(key)
            if isinstance(raw, list):
                posts.extend(p for p in raw if isinstance(p, dict))
    return posts


def _record_voice_learning(
    doc: dict[str, Any],
    *,
    choice: VoiceDraftChoice,
    draft_id: str | None,
    now_iso: str,
) -> None:
    """Save a 'Sounds like you?' answer as a voice learning in growth_memory with draft evidence."""
    raw_gm = doc.get("growth_memory")
    gm: dict[str, Any] = dict(raw_gm) if isinstance(raw_gm, dict) else {}
    raw_learnings = gm.get("learnings")
    learnings: list[dict[str, Any]] = (
        [dict(item) for item in raw_learnings if isinstance(item, dict)]
        if isinstance(raw_learnings, list)
        else []
    )
    learning_id = f"voice-feedback-{choice}"
    ev_id = (draft_id or "").strip()[:120]
    existing = next((item for item in learnings if item.get("id") == learning_id), None)
    if existing is not None:
        evidence = list(existing.get("evidence") or [])
        if ev_id and ev_id not in evidence:
            evidence.append(ev_id)
        count = max(1, len(evidence))
        existing["evidence"] = evidence[:12]
        existing["confidence"] = "strong" if count >= 4 else ("repeated" if count >= 2 else "early")
        existing["status"] = "active"
        existing["last_confirmed"] = now_iso
    else:
        evidence = [ev_id] if ev_id else []
        learnings.append(
            {
                "id": learning_id,
                "kind": "voice",
                "text": _FEEDBACK_LEARNING_TEXT[choice],
                "evidence": evidence,
                "confidence": "early",
                "status": "active",
                "first_seen": now_iso,
                "last_confirmed": now_iso,
            }
        )
    gm["learnings"] = learnings[:40]
    gm["updated_at"] = now_iso
    doc["growth_memory"] = gm


def _load_voice_with_tone_fallback(doc: dict[str, Any]) -> VoiceProfile:
    raw = doc.get("voice_profile")
    profile = VoiceProfile.model_validate(raw) if raw and isinstance(raw, dict) else VoiceProfile()
    if not profile.tone:
        prefs = doc.get("preferences")
        taste = prefs.get("taste") if isinstance(prefs, dict) else None
        raw_tone = taste.get("tone") if isinstance(taste, dict) else None
        norm = normalize_tone(raw_tone)
        if norm:
            profile.tone = norm
    return profile


def _dump_voice_preserving_extras(existing_raw: Any, updated: VoiceProfile) -> dict[str, Any]:
    dumped = updated.model_dump(mode="json")
    if isinstance(existing_raw, dict):
        for key, value in existing_raw.items():
            if key not in _VOICE_KNOWN_KEYS and key not in dumped:
                dumped[key] = value
    return dumped


@router.get("/profile", response_model=VoiceProfileResponse)
async def get_voice_profile(
    request: Request,
    response: Response,
    x_muse_owner: str | None = Header(default=None),
) -> VoiceProfileResponse:
    """Retrieve seller's VoiceProfile from workspace or return default profile."""
    response.headers["Cache-Control"] = "no-store"
    account = await resolve_account(request, response, require_verified=False)
    if not account:
        return VoiceProfileResponse(profile=VoiceProfile())

    verify_workspace_owner(account, x_muse_owner)
    try:
        ws = await load_workspace(account)
        doc = ws.get("document") or {}
        profile = _load_voice_with_tone_fallback(doc)
        pending_rules = detect_repeated_edit_rules(_collect_workspace_posts(doc), profile)
        return VoiceProfileResponse(
            profile=profile,
            status="ok",
            version=int(ws.get("version") or 0),
            owner_id=account.user_id,
            pending_rules=pending_rules,
        )
    except Exception as err:
        logger.debug("Failed loading voice profile from workspace: %s", err)

    return VoiceProfileResponse(profile=VoiceProfile(), owner_id=account.user_id)


@router.put("/profile", response_model=VoiceProfileResponse)
async def update_voice_profile(
    body: VoiceProfileUpdateRequest,
    request: Request,
    response: Response,
    x_muse_owner: str | None = Header(default=None),
) -> VoiceProfileResponse | JSONResponse:
    """Save seller edits to their VoiceProfile. Seller edits always win over read/learned traits."""
    trusted_mutation(request)
    response.headers["Cache-Control"] = "no-store"
    account = await resolve_account(request, response, require_verified=True)
    assert account is not None
    verify_workspace_owner(account, x_muse_owner, body.expected_owner, require_binding=True)

    ws = await load_workspace(account)
    ws_version = int(ws.get("version") or 0)
    doc = dict(ws.get("document") or {})
    current_profile = _load_voice_with_tone_fallback(doc)

    if body.expected_version is not None and body.expected_version != ws_version:
        return JSONResponse(
            status_code=409,
            content={
                "detail": (
                    "Your voice settings changed in another tab. Reload them before saving."
                ),
                "server_version": ws_version,
                "server_profile": current_profile.model_dump(mode="json"),
            },
        )

    updates: dict[str, Any] = {}
    for field_name in (
        "tone",
        "formality",
        "avg_sentence_words",
        "uses_emojis",
        "common_emojis",
        "uses_hashtags",
        "avg_hashtags",
        "common_hashtags",
        "caption_length",
        "recurring_words",
        "words_to_avoid",
        "phrases_to_avoid",
        "preferred_cta_style",
        "sample_lines",
        "rules",
        "sign_off",
    ):
        if field_name in body.model_fields_set:
            updates[field_name] = getattr(body, field_name)

    try:
        updated_profile = apply_seller_voice_edit(
            current_profile,
            updates,
            edited_fields=set(body.edited_fields),
        )
    except ValueError as err:
        raise HTTPException(status_code=422, detail=str(err)) from None

    doc["voice_profile"] = _dump_voice_preserving_extras(doc.get("voice_profile"), updated_profile)

    # Mirror seller-edited brand tone into preferences.taste.tone so Create/Brief/Digest align.
    if "tone" in updates:
        raw_prefs = doc.get("preferences")
        prefs = dict(raw_prefs) if isinstance(raw_prefs, dict) else {}
        raw_taste = prefs.get("taste")
        taste = dict(raw_taste) if isinstance(raw_taste, dict) else {}
        if updated_profile.tone:
            taste["tone"] = updated_profile.tone
        else:
            taste.pop("tone", None)
        prefs["taste"] = taste
        doc["preferences"] = prefs

    saved = await save_workspace(
        account,
        doc,
        expected_version=ws.get("version"),
        expected_owner=account.user_id,
    )
    new_version = int(saved.get("version") or ws_version + 1)
    return VoiceProfileResponse(
        profile=updated_profile,
        status="saved",
        version=new_version,
        owner_id=account.user_id,
    )


@router.post("/tune", response_model=VoiceProfileResponse)
async def tune_voice_profile(
    body: VoiceTuneRequest,
    request: Request,
    response: Response,
    x_muse_owner: str | None = Header(default=None),
) -> VoiceProfileResponse:
    """Apply seller feedback (thumbs up/down, more casual, more formal, shorter)."""
    response.headers["Cache-Control"] = "no-store"
    account = await resolve_account(request, response, require_verified=False)
    if not account:
        default_prof = VoiceProfile()
        if body.adjustment:
            default_prof = adjust_voice_profile(default_prof, body.adjustment)
        return VoiceProfileResponse(profile=default_prof, status="tuned_locally")

    verify_workspace_owner(account, x_muse_owner)
    ws = await load_workspace(account)
    doc = dict(ws.get("document") or {})

    current_profile = _load_voice_with_tone_fallback(doc)

    if body.adjustment:
        current_profile = adjust_voice_profile(current_profile, body.adjustment)

    doc["voice_profile"] = _dump_voice_preserving_extras(doc.get("voice_profile"), current_profile)
    saved = await save_workspace(
        account,
        doc,
        expected_version=ws.get("version"),
        expected_owner=account.user_id,
    )
    new_version = int(saved.get("version") or int(ws.get("version") or 0) + 1)
    return VoiceProfileResponse(
        profile=current_profile,
        status="saved",
        version=new_version,
        owner_id=account.user_id,
    )


@router.post("/feedback", response_model=VoiceProfileResponse)
async def record_draft_voice_feedback(
    body: VoiceDraftFeedbackRequest,
    request: Request,
    response: Response,
    x_muse_owner: str | None = Header(default=None),
) -> VoiceProfileResponse | JSONResponse:
    """Save 'Sounds like you?' feedback on a draft with the draft as evidence."""
    trusted_mutation(request)
    response.headers["Cache-Control"] = "no-store"
    account = await resolve_account(request, response, require_verified=True)
    assert account is not None
    verify_workspace_owner(account, x_muse_owner, body.expected_owner, require_binding=True)

    ws = await load_workspace(account)
    ws_version = int(ws.get("version") or 0)
    doc = dict(ws.get("document") or {})
    current_profile = _load_voice_with_tone_fallback(doc)

    if body.expected_version is not None and body.expected_version != ws_version:
        return JSONResponse(
            status_code=409,
            content={
                "detail": "Your voice settings changed in another tab. Reload before saving.",
                "server_version": ws_version,
                "server_profile": current_profile.model_dump(mode="json"),
            },
        )

    now_iso = datetime.now(UTC).isoformat()
    updated = current_profile.model_copy(deep=True)
    choice_to_adj: dict[VoiceDraftChoice, VoiceAdjustment] = {
        "more_casual": "casual",
        "more_formal": "formal",
        "shorter": "shorter",
    }
    if body.choice in choice_to_adj:
        updated = adjust_voice_profile(updated, choice_to_adj[body.choice])

    if body.choice == "sounds_like_me" and body.sample_line:
        line = " ".join(body.sample_line.split()).strip()[:200]
        if 15 <= len(line) <= 200 and line.lower() not in {s.lower() for s in updated.sample_lines}:
            updated.sample_lines = [*updated.sample_lines, line][:8]
            sources = dict(updated.field_sources)
            if sources.get("sample_lines") != "seller":
                sources["sample_lines"] = "learned"
            updated.field_sources = sources

    entry = {
        "choice": body.choice,
        "draft_id": (body.draft_id or "").strip()[:120] or None,
        "draft_kind": body.draft_kind,
        "at": now_iso,
    }
    updated.feedback_log = [*updated.feedback_log, entry][-30:]

    doc["voice_profile"] = _dump_voice_preserving_extras(doc.get("voice_profile"), updated)
    _record_voice_learning(doc, choice=body.choice, draft_id=body.draft_id, now_iso=now_iso)

    saved = await save_workspace(
        account,
        doc,
        expected_version=ws.get("version"),
        expected_owner=account.user_id,
    )
    new_version = int(saved.get("version") or ws_version + 1)
    pending_rules = detect_repeated_edit_rules(_collect_workspace_posts(doc), updated)
    return VoiceProfileResponse(
        profile=updated,
        status="saved",
        version=new_version,
        owner_id=account.user_id,
        pending_rules=pending_rules,
    )


@router.post("/rules/decide", response_model=VoiceProfileResponse)
async def decide_learned_voice_rule(
    body: VoiceRuleDecisionRequest,
    request: Request,
    response: Response,
    x_muse_owner: str | None = Header(default=None),
) -> VoiceProfileResponse | JSONResponse:
    """Confirm or decline a learned voice rule proposed from repeated seller edits."""
    trusted_mutation(request)
    response.headers["Cache-Control"] = "no-store"
    account = await resolve_account(request, response, require_verified=True)
    assert account is not None
    verify_workspace_owner(account, x_muse_owner, body.expected_owner, require_binding=True)

    ws = await load_workspace(account)
    ws_version = int(ws.get("version") or 0)
    doc = dict(ws.get("document") or {})
    current_profile = _load_voice_with_tone_fallback(doc)

    if body.expected_version is not None and body.expected_version != ws_version:
        return JSONResponse(
            status_code=409,
            content={
                "detail": "Your voice settings changed in another tab. Reload before saving.",
                "server_version": ws_version,
                "server_profile": current_profile.model_dump(mode="json"),
            },
        )

    cleaned_rule = " ".join(body.rule.split()).strip()[:MAX_RULE_LENGTH]
    if not cleaned_rule:
        raise HTTPException(status_code=422, detail="Enter a short writing rule.")

    updated = current_profile.model_copy(deep=True)
    if body.decision == "accept":
        existing_lower = {r.lower() for r in updated.rules}
        if cleaned_rule.lower() not in existing_lower and len(updated.rules) >= MAX_VOICE_RULES:
            raise HTTPException(
                status_code=422,
                detail=(
                    f"You already have {MAX_VOICE_RULES} writing rules. "
                    "Remove one in Profile first."
                ),
            )
        updated.rules = clean_voice_rules([*updated.rules, cleaned_rule])
        updated.declined_rules = [
            r for r in updated.declined_rules if r.lower() != cleaned_rule.lower()
        ]
        sources = dict(updated.field_sources)
        if sources.get("rules") != "seller":
            sources["rules"] = "learned"
        updated.field_sources = sources
    else:
        if cleaned_rule.lower() not in {r.lower() for r in updated.declined_rules}:
            updated.declined_rules = [*updated.declined_rules, cleaned_rule][-30:]

    doc["voice_profile"] = _dump_voice_preserving_extras(doc.get("voice_profile"), updated)
    saved = await save_workspace(
        account,
        doc,
        expected_version=ws.get("version"),
        expected_owner=account.user_id,
    )
    new_version = int(saved.get("version") or ws_version + 1)
    pending_rules = detect_repeated_edit_rules(_collect_workspace_posts(doc), updated)
    return VoiceProfileResponse(
        profile=updated,
        status="saved",
        version=new_version,
        owner_id=account.user_id,
        pending_rules=pending_rules,
    )
