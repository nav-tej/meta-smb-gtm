"""Pure rendering of an owner's saved weekly plan; no sample data or delivery."""

from __future__ import annotations

import html
from typing import Any
from urllib.parse import urlencode

from pydantic import ValidationError

from src.config import get_settings
from src.models.campaigns import CampaignView
from src.services import campaigns, digest_email, seller_memory

# How the Post row names a campaign's channel (Create's channel ids).
CHANNEL_NAMES = {
    "instagram": "Instagram",
    "facebook": "Facebook",
    "x": "X",
    "tiktok": "TikTok",
    "linkedin": "LinkedIn",
    "email": "your newsletter",
    "pinterest": "Pinterest",
    "google_business": "your Google Business Profile",
}
POST_ACTIONS = {"log_result": "Log how it did", "review": "Review your research"}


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


def _research_live() -> bool:
    return bool(getattr(get_settings(), "research_run_live", False))


def active_campaigns(document: dict[str, Any]) -> list[CampaignView]:
    """The seller's active campaigns with their next action, in stored order.

    A campaign whose audience left the research only asks for a review, so a campaign with a
    post to finish or log goes first.
    """
    live = _research_live()
    views = [
        campaigns.view(campaign, document, research_live=live)
        for campaign in campaigns.campaigns(document)
        if campaign.status == "active"
    ]
    return sorted(views, key=lambda view: view.next_action.kind == "review")


def _campaign_post_row(
    view: CampaignView, document: dict[str, Any], app: str
) -> tuple[str, str, str, str]:
    """The Post row from the campaign's next action: its words, its link, its draft's text."""
    campaign, action = view.campaign, view.next_action
    where = CHANNEL_NAMES.get(campaign.channel, campaign.channel)
    name = campaign.audience_name.strip()
    header = f"Your campaign: {name} on {where}" if name else f"Your campaign on {where}"
    lines = [header + "\n" + action.label]
    post = next(
        (p for p in campaigns.first_posts(document) if str(p["id"]) == action.post_id), None
    )
    if post and action.kind in {"finish_draft", "add_photo"}:
        lines.extend(str(post[k]) for k in ("hook", "caption", "cta") if post.get(k))
    elif post and action.kind == "log_result" and post.get("hook"):
        lines.append(str(post["hook"]))
    href = action.href if action.href.startswith("/") else "/today"
    return ("Post", "\n\n".join(lines), POST_ACTIONS.get(action.kind, "Open in Create"), app + href)


def _posted_only(document: dict[str, Any]) -> dict[str, Any]:
    """A copy of the document whose first posts are only the posted ones."""
    research = campaigns.research(document)
    posts = [
        p
        for p in research.get("first_posts") or []
        if isinstance(p, dict) and (p.get("posted") or p.get("posted_at"))
    ]
    preferences = document.get("preferences")
    meta = preferences.get("profile_meta") if isinstance(preferences, dict) else None
    if not isinstance(meta, dict):
        return document
    meta = {**meta, "research": {**research, "first_posts": posts}}
    return {**document, "preferences": {**preferences, "profile_meta": meta}}


def _campaign_log_link(view: CampaignView, document: dict[str, Any]) -> str | None:
    """The campaign's results link for its first posted draft that has no result yet.

    `campaigns.view` finishes a waiting draft before it logs an earlier one, so it is asked
    again with only the posted drafts in the document. Its answer is then the same link the
    campaign card gives, whichever way the campaign links its drafts.
    """
    if view.next_action.kind == "log_result":
        return view.next_action.href
    if view.next_action.kind not in {"finish_draft", "add_photo"}:
        return None
    earlier = campaigns.view(
        view.campaign, _posted_only(document), research_live=_research_live()
    ).next_action
    return earlier.href if earlier.kind == "log_result" else None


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
    post_row = ("Post", post_text, "Open in Create", post_link)
    result_link = app + "/progress"
    # With an active campaign, Post follows its next action and Result names the post to log.
    # Without one, both rows stay exactly as they were before campaigns.
    views = active_campaigns(document)
    if views:
        post_row = _campaign_post_row(views[0], document, app)
        log_link = next(
            (link for link in (_campaign_log_link(v, document) for v in views) if link), None
        )
        if log_link:
            result_link = app + log_link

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
        post_row,
        ("Result", result, "Log a result", result_link),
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
