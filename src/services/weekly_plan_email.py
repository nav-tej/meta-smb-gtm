"""Pure rendering of an owner's saved weekly plan; no sample data or delivery."""

from __future__ import annotations

import html
from typing import Any
from urllib.parse import urlencode

from pydantic import ValidationError

from src.config import get_settings
from src.models.campaigns import CampaignView
from src.models.outcome import read_result
from src.services import campaigns, digest_email, growth_memory, seller_memory, starter_posts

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
# The counts the Result row names, in order, with their singular and plural words.
RESULT_WORDS = (
    ("orders", "order", "orders"),
    ("signups", "signup", "signups"),
    ("inquiries", "inquiry", "inquiries"),
    ("bookings", "booking", "bookings"),
    ("clicks", "click", "clicks"),
)


def _result_numbers(outcome: dict[str, Any], onboarding: dict[str, Any]) -> str:
    """The Result row's numbers. A typed result names every count the seller reported, 0
    included, and nothing they didn't count. A legacy result names only numbers above 0, as
    before, because the old form saved a blank as 0. Orders use Results' words: an author's
    orders are copies sold unless the result was logged as a sale."""
    reading = read_result(outcome)
    if reading["status"] == "unknown":
        return " · numbers not known yet"
    text = ""
    for key, one, many in RESULT_WORDS:
        value = reading[key]
        if value is None or (reading["legacy"] and not value):
            continue
        if key == "orders":
            words = campaigns._goal_words("orders", onboarding, outcome.get("starter_goal"))
            one, many = words.one, words.many
        whole = int(value) if float(value).is_integer() else value
        text += f" · {whole} {one if whole == 1 else many}"
    return text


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
    drafts = campaigns.first_posts(document) + view.posts
    post = next((p for p in drafts if str(p.get("id")) == action.post_id), None)
    if post and action.kind in {"finish_draft", "add_photo"}:
        lines.extend(str(post[k]) for k in ("hook", "caption", "cta") if post.get(k))
    elif post and action.kind == "log_result" and post.get("hook"):
        lines.append(str(post["hook"]))
    href = action.href if action.href.startswith("/") else "/today"
    return ("Post", "\n\n".join(lines), POST_ACTIONS.get(action.kind, "Open in Create"), app + href)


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
                setup_goal=seller_memory.setup_goal(onboarding),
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
    views = active_campaigns(document)
    if views:
        post_row = _campaign_post_row(views[0], document, app)
        log_link = next(
            (link for link in (campaigns.log_link(v.campaign, document) for v in views) if link),
            None,
        )
        if log_link:
            result_link = app + log_link

    outcomes = document.get("outcomes")
    outcomes = (
        [o for o in outcomes if isinstance(o, dict) and o.get("title")]
        if isinstance(outcomes, list)
        else []
    )
    newest = max(reversed(outcomes), key=starter_posts.logged_at, default=None)
    if not views:
        latest = campaigns._latest_posted(first_posts(document))
        latest_time = campaigns._when((latest or {}).get("posted_at")) or campaigns._EARLIEST
        # Match Home. Correcting an older answer updates the recap without hiding
        # an unrelated setup post that still needs its first report.
        last_created = max(
            (
                campaigns._when(o.get("created_at"))
                or campaigns._when(o.get("date"))
                or campaigns._EARLIEST
                for o in outcomes
            ),
            default=campaigns._EARLIEST,
        )
        # Home already suppresses a starter when a later post or unrelated result exists.
        starter = starter_posts.safe_view(document)
        if starter and (target := starter.recheck_href or starter.log_href):
            result_link = app + target
        elif (
            latest
            and (not newest or latest_time > last_created)
            and not any(
                latest.get("id")
                and o.get("post_id") == latest["id"]
                and starter_posts.logged_at(o) >= latest_time
                for o in outcomes
            )
        ):
            title = campaigns._link_title(
                str(latest.get("offer_ref") or latest.get("hook") or "your post").strip()
            )
            params = {"title": title}
            if channel := campaigns._channel_id(latest.get("channel"), ""):
                params["channel"] = channel
            if post_id := campaigns._safe_id(latest.get("id")):
                params["post"] = post_id
            result_link += "?" + urlencode(params)
    result = "No results logged yet. Log how it did after you post."
    if newest:
        result = "Last logged: " + str(newest["title"])
        if newest.get("date"):
            result += " · " + str(newest["date"])
        onboarding = document.get("onboarding")
        result += _result_numbers(newest, onboarding if isinstance(onboarding, dict) else {})
    return [
        ("Changed", change_text, "Review sites", app + "/profile#competitors"),
        ("Move", move_text, "Review profile", app + "/profile"),
        post_row,
        ("Result", result, "Log how it did", result_link),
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
    if own_document(document):
        mem = growth_memory.read_memory(document)
        kind_rank = {
            "works": 0,
            "doesnt_work": 1,
            "voice": 2,
            "audience": 3,
            "market_trend": 4,
            "competitor_pattern": 5,
            "open_question": 6,
        }
        conf_rank = {"strong": 0, "repeated": 1, "early": 2}
        active_learnings = sorted(
            (item for item in mem.learnings if item.status == "active"),
            key=lambda item: (kind_rank.get(item.kind, 9), conf_rank.get(item.confidence, 9)),
        )
        learned_lines: list[str] = []
        if active_learnings:
            learned_lines.append(active_learnings[0].text)
        if mem.next_experiments:
            learned_lines.append(f"Next test: {mem.next_experiments[0].reason}")
        if learned_lines:
            learned_text = "\n".join(learned_lines)
            learned_link = get_settings().app_url.rstrip("/") + "/profile#learned"
            body.append(
                "<section><h2>What we learned</h2>"
                f'<p style="white-space:pre-wrap">{html.escape(learned_text)}</p>'
                f'<p><a href="{html.escape(learned_link, quote=True)}">'
                "Review what we learned</a></p></section>"
            )
            text.append(f"What we learned\n{learned_text}\nReview what we learned: {learned_link}")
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
