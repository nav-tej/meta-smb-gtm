"""Cookie-based signup, sign-in, and creator workspace API."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from typing import Annotated, Any, Literal
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.clients.supabase import SupabaseError, get_supabase_client
from src.config import get_settings
from src.services import starter_posts, watchlist_store
from src.services.accounts import (
    authorize_email_send,
    bind_signup,
    clear_cookies,
    complete_google_oauth,
    email_hash,
    load_workspace,
    request_ip_hash,
    resolve_account,
    save_workspace,
    set_cookies,
    settle_signup_binding,
    snapshot,
    start_google_oauth,
    throttle_email_send,
    trusted_mutation,
    verify_token,
    verify_workspace_owner,
)


async def account_errors() -> AsyncIterator[None]:
    """Translate only sanitized provider errors, never raw credentials or bodies."""
    try:
        yield
    except SupabaseError as err:
        raise HTTPException(err.status_code, err.detail) from err


logger = logging.getLogger(__name__)
router = APIRouter(prefix="/account", tags=["accounts"], dependencies=[Depends(account_errors)])


class EmailRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    email: str = Field(min_length=3, max_length=254)

    @field_validator("email")
    @classmethod
    def valid_email(cls, value: str) -> str:
        value = value.strip().lower()
        if value.count("@") != 1 or any(char.isspace() for char in value):
            raise ValueError("Enter a valid email address.")
        return value


class VerifyCodeRequest(EmailRequest):
    code: str = Field(min_length=6, max_length=6, pattern=r"^[0-9]{6}$")


class SigninRequest(EmailRequest):
    password: str = Field(min_length=1, max_length=128, repr=False)


class SignupRequest(EmailRequest):
    password: str = Field(min_length=12, max_length=128, repr=False)


class SessionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    access_token: str = Field(min_length=1, max_length=12000, repr=False)
    refresh_token: str = Field(min_length=1, max_length=12000, repr=False)


class PasswordRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    password: str = Field(min_length=12, max_length=128, repr=False)


class WorkspaceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    document: dict[str, Any]
    expected_version: int | None = Field(default=None, ge=0, strict=True)
    expected_owner: str | None = Field(default=None, min_length=1, max_length=128)


class OAuthRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    provider: Literal["google"] = "google"
    next: str | None = Field(default="/account", max_length=64)


Mutation = Annotated[None, Depends(trusted_mutation)]


def callback_query() -> str:
    return urlencode({"redirect_to": get_settings().app_url.rstrip("/") + "/account"})


@router.get("/me")
async def me(request: Request, response: Response) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store"
    account = await resolve_account(request, response)
    return await snapshot(account)


CONFIRMATION_SENT = (
    "Check your inbox for a link to confirm your email, then sign in. "
    "Already have an account? Sign in or reset your password."
)
CONFIRMATION_RESENT = (
    "If that email is waiting for confirmation, a new link is on its way. "
    "Check spam too; the link opens your account signed in."
)
CODE_SENT = (
    "We emailed you a 6-digit code and a link. Enter the code here, or tap the link. "
    "Already have an account? Sign in or reset your password."
)
CODE_RESENT = (
    "If that email is waiting for confirmation, a new code and link are on their way. "
    "Check spam too."
)
CODE_FAILED = "That code didn't work. Check the newest email, or ask for a new code."


def _code_enabled() -> bool:
    return bool(getattr(get_settings(), "email_code_enabled", False))


@router.post("/signup")
async def signup(
    body: SignupRequest, request: Request, response: Response, _: Mutation
) -> dict[str, Any]:
    """Create an unconfirmed account; Supabase emails the confirmation link.

    The reply is the same for new and existing addresses so signup cannot be used to
    discover who has an account. Nothing here marks an email as confirmed.
    """
    response.headers["Cache-Control"] = "no-store"
    throttle_email_send(request, body.email)
    await authorize_email_send(request, body.email)
    try:
        result = await get_supabase_client().auth(
            "signup?" + callback_query(), "POST", body.model_dump()
        )
    except SupabaseError as err:
        if err.status_code != 401:
            raise
        raise HTTPException(
            422,
            "We couldn't create that account. Use a longer, less common password, "
            "or sign in if you already have one.",
        ) from err
    if result.get("access_token") and result.get("refresh_token"):
        # Only happens when the Supabase project has email confirmations turned off.
        account = await verify_token(result["access_token"])
        if account.email_verified:
            logger.warning("Supabase returned a session at signup: email confirmation is off")
            snap = await snapshot(account)
            set_cookies(response, result)
            return snap
    await bind_signup(response, result, body.email, body.password)
    if _code_enabled():
        return {"message": CODE_SENT, "authenticated": False, "code_enabled": True}
    return {"message": CONFIRMATION_SENT, "authenticated": False}


@router.post("/resend")
async def resend(body: EmailRequest, request: Request, _: Mutation) -> dict[str, Any]:
    """Send a fresh signup confirmation link, without revealing whether the account exists."""
    throttle_email_send(request, body.email)
    await authorize_email_send(request, body.email)
    try:
        await get_supabase_client().auth(
            "resend?" + callback_query(), "POST", {"type": "signup", "email": body.email}
        )
    except SupabaseError as err:
        if err.status_code != 401:
            raise
    if _code_enabled():
        return {"message": CODE_RESENT, "code_enabled": True}
    return {"message": CONFIRMATION_RESENT}


@router.post("/verify-code")
async def verify_code(
    body: VerifyCodeRequest, request: Request, response: Response, _: Mutation
) -> dict[str, Any]:
    """Confirm a sign-up with the 6-digit code from the email, in the same tab (Explee-style).

    Each guess first passes the durable cap shared by every instance (fails closed without it).
    A right code counts as the confirmation link landing here: the sign-up password survives only
    in the browser holding the latest sign-up binding, exactly as for the link.
    """
    if not _code_enabled():
        raise HTTPException(404, "Not found")
    response.headers["Cache-Control"] = "no-store"
    from src.services.usage_meter import reserve_code_attempt

    await reserve_code_attempt(request_ip_hash(request), email_hash(body.email))
    try:
        tokens = await get_supabase_client().auth(
            "verify", "POST", {"type": "email", "email": body.email, "token": body.code}
        )
    except SupabaseError as err:
        if 400 <= err.status_code < 500 and err.status_code != 429:
            raise HTTPException(400, CODE_FAILED) from err
        raise
    access = tokens.get("access_token", "") if isinstance(tokens, dict) else ""
    if not access:
        raise HTTPException(400, CODE_FAILED)
    reset = await settle_signup_binding(request, response, access, from_link=True)
    account = await verify_token(access)
    result = await snapshot(account)
    if reset:
        result["password_reset_required"] = True
    set_cookies(response, tokens)
    try:
        ws = await load_workspace(account)
        onb = ws.get("document", {}).get("onboarding") if ws.get("document") else None
        result["next_path"] = "/" if onb and onb.get("completed_at") else "/welcome"
    except Exception:
        result["next_path"] = "/welcome"
    return result


@router.post("/oauth")
async def oauth_start(
    body: OAuthRequest, request: Request, response: Response, _: Mutation
) -> dict[str, str]:
    response.headers["Cache-Control"] = "no-store"
    url = await start_google_oauth(request, response, body.next)
    return {"provider": body.provider, "url": url}


@router.get("/oauth/google")
async def oauth_google_redirect(request: Request) -> RedirectResponse:
    probe = Response()
    try:
        url = await start_google_oauth(request, probe, request.query_params.get("next"))
    except HTTPException as exc:
        err_query = urlencode({"oauth_error": str(exc.detail)})
        return RedirectResponse(
            f"/account?{err_query}", status_code=302, headers={"Cache-Control": "no-store"}
        )
    redirect = RedirectResponse(url, status_code=302, headers={"Cache-Control": "no-store"})
    for header, value in probe.raw_headers:
        if header.lower() == b"set-cookie":
            redirect.raw_headers.append((header, value))
    return redirect


@router.get("/oauth/google/callback")
async def oauth_google_callback(request: Request) -> RedirectResponse:
    target, tokens, error_msg = await complete_google_oauth(
        request,
        request.query_params.get("code"),
        request.query_params.get("state"),
        request.query_params.get("error"),
    )
    if error_msg:
        query = urlencode({"oauth_error": error_msg})
        return RedirectResponse(
            f"{target}?{query}", status_code=302, headers={"Cache-Control": "no-store"}
        )

    next_dest = "/"
    if tokens is not None:
        try:
            account = await verify_token(tokens.get("access_token", ""))
            ws = await load_workspace(account)
            onb = ws.get("document", {}).get("onboarding") if ws.get("document") else None
            if not onb or not onb.get("completed_at"):
                next_dest = target if target not in {"/account", "/"} else "/welcome"
            else:
                next_dest = target if target != "/account" else "/"
        except Exception:
            next_dest = target if target not in {"/account", "/"} else "/welcome"

    query = urlencode({"oauth": "google"})
    redirect = RedirectResponse(
        f"{next_dest}?{query}", status_code=302, headers={"Cache-Control": "no-store"}
    )
    redirect.delete_cookie("muse_oauth_state", path="/")
    if tokens is not None:
        set_cookies(redirect, tokens)
    return redirect


PASSWORD_RESET_REQUIRED = (
    "For your security, set a new password to finish creating this account. "
    "Use \u201cForgot password?\u201d to get a reset link."
)


@router.post("/signin")
async def signin(
    body: SigninRequest, request: Request, response: Response, _: Mutation
) -> dict[str, Any]:
    tokens = await get_supabase_client().auth(
        "token?grant_type=password", "POST", body.model_dump()
    )
    access = tokens.get("access_token", "")
    if await settle_signup_binding(request, response, access, from_link=False):
        raise HTTPException(401, PASSWORD_RESET_REQUIRED)
    account = await verify_token(access)
    result = await snapshot(account)
    set_cookies(response, tokens)
    response.headers["Cache-Control"] = "no-store"
    try:
        ws = await load_workspace(account)
        onb = ws.get("document", {}).get("onboarding") if ws.get("document") else None
        result["next_path"] = "/" if onb and onb.get("completed_at") else "/welcome"
    except Exception:
        result["next_path"] = "/welcome"
    return result


@router.post("/session")
async def session(
    body: SessionRequest, request: Request, response: Response, _: Mutation
) -> dict[str, Any]:
    account = await verify_token(body.access_token)
    reset = await settle_signup_binding(request, response, body.access_token, from_link=True)
    result = await snapshot(account)
    if reset:
        result["password_reset_required"] = True
    set_cookies(response, body.model_dump())
    response.headers["Cache-Control"] = "no-store"
    return result


@router.post("/signout")
async def signout(request: Request, response: Response, _: Mutation) -> dict[str, str]:
    access = request.cookies.get("muse_access")
    try:
        if access:
            await get_supabase_client().auth("logout?scope=local", "POST", access_token=access)
    except SupabaseError:
        # Local credentials must be cleared even if upstream revocation is unavailable.
        pass
    finally:
        clear_cookies(response)
    response.headers["Cache-Control"] = "no-store"
    return {"message": "Signed out."}


@router.post("/recover")
async def recover(body: EmailRequest, request: Request, _: Mutation) -> dict[str, str]:
    throttle_email_send(request, body.email)
    await authorize_email_send(request, body.email)
    try:
        await get_supabase_client().auth("recover?" + callback_query(), "POST", body.model_dump())
    except SupabaseError as err:
        if err.status_code not in {401}:
            raise
    return {"message": "If that account exists, check your email for a password reset link."}


@router.post("/password")
async def password(
    body: PasswordRequest, request: Request, response: Response, _: Mutation
) -> dict[str, str]:
    account = await resolve_account(request, response, require_verified=True)
    assert account is not None
    await get_supabase_client().auth(
        "user", "PUT", body.model_dump(), access_token=account.access_token
    )
    return {"message": "Password updated."}


def listing_import_hint(document: Any) -> dict[str, bool]:
    """Say whether the editors may bring in the seller's listings on a first visit.

    True once the account has a saved shop website. It is derived on every read, so it follows
    the seller to any device and covers accounts that finished setup before it existed. The
    editors act only on this explicit signal, never on a saved website alone.
    """
    onboarding = document.get("onboarding") if isinstance(document, dict) else None
    urls = onboarding.get("shop_urls") if isinstance(onboarding, dict) else None
    saved = isinstance(urls, list) and any(isinstance(url, str) and url.strip() for url in urls)
    return {"first_visit": saved}


@router.get("/workspace")
async def workspace(request: Request, response: Response) -> dict[str, Any]:
    account = await resolve_account(request, response, require_verified=True)
    assert account is not None
    verify_workspace_owner(account, request.headers.get("x-muse-owner"))
    response.headers["Cache-Control"] = "no-store"
    saved = await load_workspace(account)
    document = saved.get("document")
    starter = starter_posts.safe_view(document)
    return {
        **saved,
        "listing_import": listing_import_hint(document),
        # The starter post's next step for Home, derived on every read and never stored.
        "starter_next": starter.model_dump(mode="json") if starter else None,
    }


@router.put("/workspace")
async def update_workspace(
    body: WorkspaceRequest, request: Request, response: Response, _: Mutation
) -> dict[str, Any]:
    account = await resolve_account(request, response, require_verified=True)
    assert account is not None
    verify_workspace_owner(
        account,
        request.headers.get("x-muse-owner"),
        body.expected_owner,
        require_binding=True,
    )
    response.headers["Cache-Control"] = "no-store"
    # Authoritative server-owned onboarding record preservation:
    # A client PUT cannot wipe or forge an existing completed onboarding state.
    # Without the stored document nothing below can be kept, and a save with the right version
    # would replace the whole row (Codex review, Dec 22). An absent workspace reads as empty;
    # only a failed read lands here.
    try:
        existing = await load_workspace(account)
    except Exception:
        logger.warning("Workspace save refused: the stored workspace didn't read")
        raise HTTPException(
            status_code=503, detail="We couldn't save right now. Try again in a moment."
        ) from None
    existing_doc = existing.get("document") or {}
    next_doc = dict(body.document)
    # Results, campaigns, campaign posts, starter posts, post suggestions (Dec 27) and the
    # seller's voice profile (Dec 28) have their own routes, so this save never changes them. A
    # page that sends none (setup's save after a failed reload, Dec 9), an old copy (a page
    # that took a newer version without reloading, Dec 22) or its own leaves them as stored.
    for key in (
        "outcomes",
        "campaigns",
        "campaign_posts",
        "starter_posts",
        "post_suggestions",
        "voice_profile",
        "growth_memory",
    ):
        if key in existing_doc:
            next_doc[key] = existing_doc[key]
        else:
            next_doc.pop(key, None)
    if (
        "onboarding" in existing_doc
        and isinstance(existing_doc["onboarding"], dict)
        and existing_doc["onboarding"].get("completed_at")
    ):
        if "onboarding" not in next_doc or not isinstance(next_doc.get("onboarding"), dict):
            next_doc["onboarding"] = existing_doc["onboarding"]
        else:
            next_doc["onboarding"]["completed_at"] = existing_doc["onboarding"]["completed_at"]
            next_doc["onboarding"]["completed"] = True
            next_doc["onboarding"]["used_run"] = existing_doc["onboarding"].get("used_run", False)
    saved = await save_workspace(account, next_doc, body.expected_version, body.expected_owner)
    await watchlist_store.forget_dropped_sites(account.user_id, existing_doc, next_doc)
    return saved
