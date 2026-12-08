"""Pure rendering of an owner's saved weekly plan; no sample data or delivery."""

from __future__ import annotations

import html
from typing import Any
from urllib.parse import urlencode

from pydantic import ValidationError

from src.config import get_settings
from src.services import digest_email, seller_memory


def own_document(document: dict[str, Any]) -> bool:
    """Reject explicitly sample workspaces rather than borrowing their recommendations."""
    return not (
        document.get("mode") in {"sample", "demo"}
        or document.get("workspace_mode") in {"sample", "demo"}
        or document.get("is_sample") is True
    )


def first_posts(document: dict[str, Any]) -> list[dict[str, Any]]:
    """Return only the saved setup posts, in their original order."""
    if not own_document(document):
        return []
    preferences = document.get("preferences")
    meta = preferences.get("profile_meta") if isinstance(preferences, dict) else None
    research = meta.get("research") if isinstance(meta, dict) else None
    posts = research.get("first_posts") if isinstance(research, dict) else None
    return [p for p in posts if isinstance(p, dict)] if isinstance(posts, list) else []


def plan_rows(document: dict[str, Any]) -> list[tuple[str, str, str, str]]:
    """Compute Changed, Move, Post, Result from this document alone."""
    if not own_document(document):
        document = {}
    app = get_settings().app_url.rstrip("/")
    pref = document.get("preferences")
    pref = pref if isinstance(pref, dict) else {}
    checks = pref.get("competitor_checks")
    checks = list(checks.values()) if isinstance(checks, dict) else []
    checks = [c for c in checks if isinstance(c, dict)]
    changed = [
        str(c.get("name") or c.get("url") or "a watched site")
        for c in checks
        if c.get("status") == "changed"
    ]
    if changed:
        change_text = "New or updated pages at " + ", ".join(changed) + "."
    elif any(c.get("status") == "unchanged" for c in checks):
        change_text = "No changes in your saved checks."
    elif any(c.get("status") == "first_check" for c in checks):
        change_text = "Your first checks are saved. Check again to see what changed."
    else:
        change_text = "No completed checks yet. Add a site or check the sites you watch."

    onboarding = document.get("onboarding")
    onboarding = onboarding if isinstance(onboarding, dict) else {}
    move_text = "Add your business details to choose your next move."
    # The ranker's None business_type is reserved for the sample shop.
    business_type = onboarding.get("business_type")
    if business_type in {"products", "services", "both"}:
        try:
            preferences, voice, competitors, signals = seller_memory._extract_profile_parts(
                document
            )
            ranked = seller_memory.rank_seller_recommendations(
                business_name=str(onboarding.get("business_name") or "Your business"),
                business_type=business_type,
                creator_kind=onboarding.get("creator_kind"),
                preferences=preferences,
                voice_profile=voice,
                competitor_entries=competitors,
                dismiss_signals=signals,
            )
            top = next(iter(ranked.get("recommendations") or []), None)
            if top:
                parts = [str(top.get("title") or "Your next move"), str(top.get("action") or "")]
                if top.get("estimated_minutes") is not None:
                    parts.append(f"About {top['estimated_minutes']} minutes.")
                if top.get("over_budget"):
                    parts.append("Heads up: more than your weekly time.")
                move_text = "\n".join(p for p in parts if p)
        except (ValidationError, ValueError, TypeError):
            move_text = "Review your profile to choose your next move."

    post = next(
        (p for p in first_posts(document) if not p.get("posted") and not p.get("posted_at")), None
    )
    post_text = "Open Create to draft your next post."
    post_link = app + "/today"
    if post:
        post_text = "\n\n".join(str(post[k]) for k in ("hook", "caption", "cta") if post.get(k))
        if not post_text:
            post_text = "Open Create to review your next post."
        if post.get("id"):
            post_link += "?" + urlencode({"from": "setup", "post": str(post["id"])})

    outcomes = document.get("outcomes")
    outcomes = (
        [o for o in outcomes if isinstance(o, dict) and o.get("title")]
        if isinstance(outcomes, list)
        else []
    )
    newest = max(outcomes, key=lambda o: str(o.get("date") or ""), default=None)
    result = "No results logged yet. Log a result after you post."
    if newest:
        result = "Last logged: " + str(newest["title"])
        if newest.get("date"):
            result += " · " + str(newest["date"])
        for key in ("orders", "clicks"):
            value = newest.get(key)
            if type(value) in {int, float} and value > 0:
                result += f" · {value} {key}"
    return [
        ("Changed", change_text, "Review sites", app + "/profile#competitors"),
        ("Move", move_text, "Review profile", app + "/profile"),
        ("Post", post_text, "Open in Create", post_link),
        ("Result", result, "Log a result", app + "/progress"),
    ]


def render_weekly_plan(
    document: dict[str, Any], unsubscribe_url: str, *, free_account: bool = False
) -> tuple[str, str, str]:
    """Return subject, HTML and plain text for previews or a claimed lifecycle send."""
    subject = "This week's plan"
    body: list[str] = []
    text = [subject]
    for label, content, action, link in plan_rows(document):
        body.append(
            f'<section><h2>{label}</h2><p style="white-space:pre-wrap">{html.escape(content)}</p>'
            f'<p><a href="{html.escape(link, quote=True)}">{action}</a></p></section>'
        )
        text.append(f"{label}\n{content}\n{action}: {link}")
    if free_account:
        line = "3 free runs used? Starter is $12 a month"
        link = get_settings().app_url.rstrip("/") + "/?plans=1"
        body.append(f'<p><a href="{html.escape(link, quote=True)}">{line}</a></p>')
        text.append(f"{line}: {link}")
    company = digest_email._company_line()
    footer = (
        f'<a href="{html.escape(unsubscribe_url, quote=True)}">Unsubscribe</a> · '
        + html.escape(company)
    )
    text.extend([f"Unsubscribe: {unsubscribe_url}", company])
    if get_settings().email_reply_to:
        text.append(f"Reply to: {get_settings().email_reply_to}")
    return subject, digest_email._wrap(subject, "".join(body), footer), "\n\n".join(text)
