"""Signed lifecycle links: GET previews, explicit POST answers, authenticated daily job."""

from __future__ import annotations

import hmac
from typing import Annotated, Any
from urllib.parse import parse_qs

from fastapi import APIRouter, Header, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from src.config import get_settings
from src.services import lifecycle_email

router = APIRouter(tags=["lifecycle"])
HEADERS = {
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
    "X-Robots-Tag": "noindex, nofollow",
    "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; "
    "form-action 'self'; frame-ancestors 'none'; base-uri 'none'",
}


class CheckinForm(BaseModel):
    model_config = ConfigDict(extra="forbid")
    t: str = Field(min_length=1, max_length=4096)
    why: str = Field(default="", max_length=300)


def _enabled() -> None:
    if not get_settings().lifecycle_email_enabled:
        raise HTTPException(404, "These emails are not available yet.")


def _page(content: str, status: int = 200) -> HTMLResponse:
    return HTMLResponse(content, status_code=status, headers=HEADERS)


def _error(error: lifecycle_email.LifecycleError) -> HTMLResponse:
    # Never echo a token, address, database error or attacker-controlled detail.
    text = (
        "This link is no longer valid."
        if error.status_code == 400
        else "This page is unavailable right now. Please try again later."
    )
    return _page(
        f"<!doctype html><html lang='en'><title>Check-in</title><p>{text}</p></html>",
        error.status_code,
    )


@router.get("/checkin", include_in_schema=False)
async def checkin(t: str = "") -> HTMLResponse:
    _enabled()
    try:
        return _page(lifecycle_email.render_checkin(t))
    except lifecycle_email.LifecycleError as error:
        return _error(error)


@router.post("/checkin", include_in_schema=False)
async def save_checkin(request: Request) -> HTMLResponse:
    _enabled()
    raw = b""
    async for chunk in request.stream():
        raw += chunk
        if len(raw) > 16384:
            return _page("<p>This answer is too long. Keep the reason to 300 characters.</p>", 400)
    try:
        data = parse_qs(raw.decode("utf-8"), keep_blank_values=True, max_num_fields=4)
        if any(len(values) != 1 for values in data.values()):
            raise ValueError("Repeated form fields")
        body = CheckinForm.model_validate({key: values[0] for key, values in data.items()})
    except (ValueError, ValidationError):
        return _page(
            "<p>This answer could not be saved. Keep the reason to 300 characters.</p>", 400
        )
    try:
        saved = await lifecycle_email.save_checkin(body.t, body.why)
    except lifecycle_email.LifecycleError as error:
        return _error(error)
    text = "Thanks. Your answer is saved."
    if isinstance(saved, dict) and saved.get("marked_posted") is True:
        text += " We marked your post as posted."
    return _page(f"<html lang='en'><title>Saved</title><p>{text}</p></html>")


@router.get("/lifecycle/unsubscribe", include_in_schema=False)
async def unsubscribe_confirmation(t: str = "") -> HTMLResponse:
    _enabled()
    try:
        return _page(lifecycle_email.render_unsubscribe(t))
    except lifecycle_email.LifecycleError as error:
        return _error(error)


@router.post("/lifecycle/unsubscribe", include_in_schema=False)
async def unsubscribe(t: str = "") -> HTMLResponse:
    _enabled()
    try:
        await lifecycle_email.unsubscribe(t)
    except lifecycle_email.LifecycleError as error:
        return _error(error)
    return _page("<html lang='en'><title>Unsubscribed</title><p>You are unsubscribed.</p></html>")


@router.get("/lifecycle/run", include_in_schema=False)
async def run(authorization: Annotated[str | None, Header()] = None) -> dict[str, Any]:
    secret = get_settings().cron_secret.strip()
    if not secret:
        raise HTTPException(404, "Scheduled jobs are off until the cron secret is set.")
    if not authorization or not hmac.compare_digest(
        authorization.encode(), f"Bearer {secret}".encode()
    ):
        raise HTTPException(401, "This scheduled check needs the cron secret.")
    if not get_settings().lifecycle_email_enabled:
        return {"skipped": "disabled"}
    try:
        return await lifecycle_email.run_lifecycle()
    except lifecycle_email.LifecycleError as error:
        raise HTTPException(error.status_code, "These emails are unavailable right now.") from error
