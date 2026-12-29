"""FastAPI app entry point. All feature routers are mounted under /api/v1."""

import logging
import mimetypes
from pathlib import Path
from typing import Any

from fastapi import APIRouter, FastAPI, HTTPException, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from src.api import (
    accounts,
    ad_accounts,
    analytics,
    bids,
    billing,
    campaigns,
    content_plan,
    creative,
    credits,
    daily_brief,
    digest_email,
    directives,
    growth_memory,
    intel,
    lifecycle_email,
    media,
    monitor,
    onboarding,
    outcomes,
    preferences,
    product_reference,
    profile,
    research_targets,
    seller_memory,
    setup_steps,
    starter_posts,
    voice,
    youtube_purge,
)
from src.api.cache_policy import cache_for_everyone
from src.clients.comfyui import ComfyUIError
from src.clients.meta import MetaAPIError
from src.clients.supabase import SupabaseError
from src.config import get_settings
from src.services.credits import CreditsExhaustedError, CreditsUnavailableError
from src.services.usage_meter import UsageLimitError
from src.utils.sitemap import SitemapError

# Ensure .webp and .woff2 files are served with correct Content-Type on serverless environments
mimetypes.add_type("image/webp", ".webp")
mimetypes.add_type("font/woff2", ".woff2")

logging.basicConfig(
    level=get_settings().log_level.upper(),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

API_PREFIX = "/api/v1"
# Pages must revalidate on every visit; otherwise browsers can keep old HTML that points at
# old script versions after a deploy. Static assets are versioned with ?v= instead.
PAGE_HEADERS = {"Cache-Control": "no-cache"}
NOINDEX_PAGE_HEADERS = {"Cache-Control": "no-cache", "X-Robots-Tag": "noindex, nofollow"}
# Versioned URLs (?v=..., bumped whenever a file changes) may stay on Vercel's CDN for a day.
# Anything requested without a version (some CSS, legal pages, sample images) gets five minutes,
# because Vercel's docs do not promise that a new deployment clears the CDN cache.
STATIC_CACHE_CONTROL = "public, max-age=3600, s-maxage=86400, stale-while-revalidate=604800"
UNVERSIONED_STATIC_CACHE_CONTROL = "public, max-age=0, s-maxage=300, stale-while-revalidate=60"


class CachedStaticFiles(StaticFiles):
    """Serve static and sample assets with Vercel CDN (s-maxage) cache headers."""

    async def get_response(self, path: str, scope: Any) -> Response:
        response = await super().get_response(path, scope)
        if response.status_code in (200, 304) and "cache-control" not in response.headers:
            query = scope.get("query_string", b"").decode("latin-1")
            versioned = any(part.startswith("v=") for part in query.split("&"))
            response.headers["Cache-Control"] = (
                STATIC_CACHE_CONTROL if versioned else UNVERSIONED_STATIC_CACHE_CONTROL
            )
        return response


REPO_ROOT = Path(__file__).resolve().parents[2]
STATIC_DIR = Path(__file__).resolve().parent / "static"
SAMPLES_DIR = REPO_ROOT / "data" / "samples"
OUTPUTS_DIR = Path(get_settings().output_dir)
if not OUTPUTS_DIR.is_absolute():
    OUTPUTS_DIR = REPO_ROOT / OUTPUTS_DIR
try:
    OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
except OSError as err:  # read-only filesystems (serverless) without OUTPUT_DIR=/tmp/...
    logging.getLogger(__name__).warning("Generated outputs disabled: %s", err)

app = FastAPI(
    title="Meta SMB GTM",
    description="AI growth-ops copilot for SMB sellers, built on Meta's Muse models.",
    version="0.1.0",
    # FastAPI's native OpenTelemetry is unused here. Vercel's runtime (builds from Dec 4)
    # registers its own logger provider, and FastAPI's call into it failed every request with
    # a TypeError (tests/test_host_telemetry_shim.py).
    telemetry={"tracing": False, "metrics": False, "logs": False},
)


class KeepSessionCookies:
    """Every response carries the session cookies its request's sign-in check set (Dec 9).

    `resolve_account` sets a refresh's new cookies on FastAPI's temporary response, which a route
    drops when it answers with its own JSONResponse or raises HTTPException (a 409 after a long
    idle, say). Supabase has already rotated the refresh token by then, so the browser must get
    the new one. Pure ASGI, so streamed responses pass through untouched.
    """

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_cookies(message: Any) -> None:
            if message.get("type") == "http.response.start":
                pending = (scope.get("state") or {}).get("muse_session_cookies") or []
                if pending:
                    headers = list(message.get("headers") or [])
                    present = {
                        value.split(b"=", 1)[0].strip()
                        for key, value in headers
                        if key.lower() == b"set-cookie"
                    }
                    for cookie in pending:
                        if cookie.split("=", 1)[0].strip().encode("latin-1") not in present:
                            headers.append((b"set-cookie", cookie.encode("latin-1")))
                    message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, receive, send_with_cookies)


app.add_middleware(KeepSessionCookies)

health_router = APIRouter(tags=["health"])


@health_router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@health_router.get("/readiness")
async def readiness(response: Response) -> dict[str, str | bool | int]:
    """Report configuration only; this check never calls a billed provider."""
    # Server configuration, the same for every visitor; /health stays uncached for monitors.
    cache_for_everyone(response)
    settings = get_settings()
    guarded = settings.demo_mode or settings.hosted_environment
    from src.clients.supabase import configured as accounts_configured

    return {
        "default_mode": "saved" if guarded else "live",
        "live_unlock_configured": bool(settings.demo_key.strip()),
        "provider_key_configured": bool(settings.meta_model_api_key.strip()),
        "provider_verified": False,
        "accounts_required": settings.accounts_required,
        "accounts_configured": accounts_configured(),
        "ad_connect_enabled": settings.ad_connect_enabled,
        "trial_runs": settings.trial_runs,
    }


@app.get("/create", include_in_schema=False)
async def creator_studio() -> FileResponse:
    """Serve the guided product-to-post creator journey."""
    return FileResponse(STATIC_DIR / "creator.html", headers=PAGE_HEADERS)


@app.get("/creator", include_in_schema=False)
async def creator_alias(request: Request) -> RedirectResponse:
    """Send the commonly mistyped /creator to /create, keeping workspace/idea params."""
    query = request.url.query
    return RedirectResponse(f"/create?{query}" if query else "/create", status_code=307)


@app.get("/first-ad", include_in_schema=False)
async def first_ad_workflow() -> FileResponse:
    """Serve the bounded 4-step 'Run your first ad' guided workflow."""
    return FileResponse(STATIC_DIR / "first-ad.html", headers=NOINDEX_PAGE_HEADERS)


@app.get("/today", include_in_schema=False)
async def daily_studio() -> FileResponse:
    """Serve the compact item-to-post daily workspace."""
    return FileResponse(STATIC_DIR / "today.html", headers=PAGE_HEADERS)


@app.get("/digest", include_in_schema=False)
async def weekly_digest_page() -> FileResponse:
    """Serve the weekly market digest; it reads /api/v1/weekly-digest in the browser."""
    return FileResponse(STATIC_DIR / "digest.html", headers=PAGE_HEADERS)


@app.get("/welcome", include_in_schema=False)
async def welcome_onboarding_page() -> FileResponse:
    """Serve the 4-step signed-in shop onboarding flow."""
    return FileResponse(STATIC_DIR / "welcome.html", headers=NOINDEX_PAGE_HEADERS)


@app.get("/", include_in_schema=False)
@app.get("/portal", include_in_schema=False)
async def customer_portal() -> FileResponse:
    """Serve the Lovable-style SMB Customer Growth Portal."""
    return FileResponse(STATIC_DIR / "index.html", headers=PAGE_HEADERS)


@app.get("/account", include_in_schema=False)
async def account_landing() -> FileResponse:
    """Land email-confirmation links; the account dialog completes sign-in."""
    return FileResponse(STATIC_DIR / "index.html", headers=NOINDEX_PAGE_HEADERS)


@app.get("/robots.txt", include_in_schema=False)
async def robots_txt() -> FileResponse:
    """Serve robots.txt search directives."""
    return FileResponse(STATIC_DIR / "robots.txt", media_type="text/plain", headers=PAGE_HEADERS)


@app.get("/sitemap.xml", include_in_schema=False)
async def sitemap_xml() -> FileResponse:
    """Serve sitemap.xml search index."""
    return FileResponse(
        STATIC_DIR / "sitemap.xml", media_type="application/xml", headers=PAGE_HEADERS
    )


@app.get("/llms.txt", include_in_schema=False)
async def llms_txt() -> FileResponse:
    """Serve llms.txt plain-text documentation for LLMs."""
    return FileResponse(STATIC_DIR / "llms.txt", media_type="text/plain", headers=PAGE_HEADERS)


@app.get("/progress", include_in_schema=False)
async def progress_page() -> FileResponse:
    """Serve the Track F/K progress, move tracking, and ROI timeline page."""
    return FileResponse(STATIC_DIR / "progress.html", headers=NOINDEX_PAGE_HEADERS)


@app.get("/profile", include_in_schema=False)
async def profile_page() -> FileResponse:
    """Serve the seller's own Profile page (what we know and who you watch)."""
    return FileResponse(STATIC_DIR / "profile.html", headers=NOINDEX_PAGE_HEADERS)


MUSE_UNAVAILABLE = (
    "We couldn't finish this request right now. Your inputs are safe and saved demo results "
    "still work. Please try again in a minute."
)
# MetaAPIError messages that are written for the seller (input limits), safe to show as-is.
_USER_FACING_PREFIXES = (
    "Use ",
    "Choose ",
    "Upload ",
    "This request has too much text",
    "This image request exceeds",
    "This trial supports",
    "Uploaded image exceeds",
    "Image exceeds",
    "Unsupported image format",
    "At least one image",
    "The new plan was for a channel",
)


def public_meta_error(exc: MetaAPIError) -> tuple[int, str]:
    """(status, message) for a Muse failure, never exposing upstream or validation details."""
    message = str(exc)
    if message.startswith(_USER_FACING_PREFIXES) and len(message) <= 240:
        return status.HTTP_422_UNPROCESSABLE_CONTENT, message
    if "META_MODEL_API_KEY" in message:
        return status.HTTP_503_SERVICE_UNAVAILABLE, (
            "Live AI isn't available here. Saved demo results still work."
        )
    return status.HTTP_502_BAD_GATEWAY, MUSE_UNAVAILABLE


@app.exception_handler(MetaAPIError)
async def meta_api_error_handler(request: Request, exc: MetaAPIError) -> JSONResponse:
    logger.error("Meta Model API failure on %s: %s", request.url.path, exc)
    code, message = public_meta_error(exc)
    return JSONResponse(status_code=code, content={"detail": message, "code": "muse_unavailable"})


@app.exception_handler(ComfyUIError)
async def comfyui_error_handler(request: Request, exc: ComfyUIError) -> JSONResponse:
    logger.error("ComfyUI failure on %s: %s", request.url.path, exc)
    return JSONResponse(
        status_code=status.HTTP_502_BAD_GATEWAY,
        content={
            "detail": "The image variant workflow is unavailable right now. Try again later.",
            "code": "workflow_unavailable",
        },
    )


@app.exception_handler(CreditsExhaustedError)
async def credits_exhausted_handler(request: Request, exc: CreditsExhaustedError) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_402_PAYMENT_REQUIRED,
        content={
            "detail": (
                "You're out of runs. Saved results are still free to view. "
                "Pick a plan to add more runs."
            ),
            "code": "credits_exhausted",
            "balance": exc.balance,
        },
    )


@app.exception_handler(CreditsUnavailableError)
async def credits_unavailable_handler(
    request: Request, exc: CreditsUnavailableError
) -> JSONResponse:
    logger.error("Credit ledger unavailable on %s: %s", request.url.path, exc)
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={
            "detail": "Run credits can't be checked right now, so live runs are paused. "
            "Saved demo results still work.",
            "code": "credits_unavailable",
        },
    )


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    fields = sorted(
        {".".join(str(p) for p in err.get("loc", ())[1:]) or "request" for err in exc.errors()}
    )
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        content={
            "detail": "Some details need fixing: " + ", ".join(fields[:5])[:200] + ".",
            "code": "invalid_request",
            "fields": fields[:20],
        },
    )


@app.exception_handler(Exception)
async def unexpected_error_handler(request: Request, exc: Exception) -> JSONResponse:
    if isinstance(exc, HTTPException):  # pragma: no cover - handled by FastAPI first
        raise exc
    logger.exception("Unhandled error on %s", request.url.path)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "detail": "Something went wrong on our side. Your work is safe; please try again.",
            "code": "server_error",
        },
    )


SITE_BLOCKS_READING = (
    "That site doesn't allow automated reading, so we can't read it. "
    "Try the business's own website or another page."
)
SITE_UNREADABLE = (
    "We couldn't read that site's public pages. "
    "Check the address, or try the business's own website."
)


@app.exception_handler(SitemapError)
async def sitemap_error_handler(request: Request, exc: SitemapError) -> JSONResponse:
    # The exception text is for logs: it can carry robots.txt rules, resolver output or the
    # full address, none of which helps a seller.
    blocked = "robots" in str(exc).lower()
    logger.info("Site read refused on %s (%s)", request.url.path, "robots" if blocked else "fetch")
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        content={"detail": SITE_BLOCKS_READING if blocked else SITE_UNREADABLE},
    )


@app.exception_handler(UsageLimitError)
async def usage_limit_handler(request: Request, exc: UsageLimitError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})


@app.exception_handler(SupabaseError)
async def supabase_error_handler(request: Request, exc: SupabaseError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})


app.include_router(health_router)
app.include_router(health_router, prefix=API_PREFIX)
app.include_router(accounts.router, prefix=API_PREFIX)
app.include_router(media.router, prefix=API_PREFIX)
app.include_router(analytics.router, prefix=API_PREFIX)
app.include_router(billing.router, prefix=API_PREFIX)
app.include_router(intel.router, prefix=API_PREFIX)
app.include_router(creative.router, prefix=API_PREFIX)
app.include_router(bids.router, prefix=API_PREFIX)
app.include_router(content_plan.router, prefix=API_PREFIX)
app.include_router(product_reference.router, prefix=API_PREFIX)
app.include_router(research_targets.router, prefix=API_PREFIX)
app.include_router(daily_brief.router, prefix=API_PREFIX)
app.include_router(credits.router, prefix=API_PREFIX)
app.include_router(monitor.router, prefix=API_PREFIX)
app.include_router(digest_email.router, prefix=API_PREFIX)
app.include_router(lifecycle_email.router, prefix=API_PREFIX)
app.include_router(directives.router, prefix=API_PREFIX)
app.include_router(onboarding.router, prefix=API_PREFIX)
app.include_router(preferences.router, prefix=API_PREFIX)
app.include_router(outcomes.router, prefix=API_PREFIX)
app.include_router(campaigns.router, prefix=API_PREFIX)
app.include_router(campaigns.market_router, prefix=API_PREFIX)
app.include_router(profile.router, prefix=API_PREFIX)
app.include_router(seller_memory.router, prefix=API_PREFIX)
app.include_router(setup_steps.router, prefix=API_PREFIX)
app.include_router(starter_posts.router, prefix=API_PREFIX)
app.include_router(voice.router, prefix=API_PREFIX)
app.include_router(growth_memory.router, prefix=API_PREFIX)
app.include_router(youtube_purge.router, prefix=API_PREFIX)
app.include_router(
    ad_accounts.router,
    prefix=API_PREFIX,
    include_in_schema=get_settings().ad_connect_enabled,
)
# Short aliases: /api/credits, /api/monitor, /api/weekly-digest
app.include_router(credits.router, prefix="/api", include_in_schema=False)
app.include_router(monitor.router, prefix="/api", include_in_schema=False)


if SAMPLES_DIR.is_dir():
    app.mount("/samples", CachedStaticFiles(directory=str(SAMPLES_DIR)), name="samples")
if OUTPUTS_DIR.is_dir():
    app.mount("/outputs", StaticFiles(directory=str(OUTPUTS_DIR)), name="outputs")
if STATIC_DIR.is_dir():
    app.mount("/static", CachedStaticFiles(directory=str(STATIC_DIR)), name="static")
