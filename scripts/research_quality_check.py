#!/usr/bin/env python3
"""Read-only pre-check of saved setup research, first posts, post suggestions, campaign post
sources and logged results."""

from __future__ import annotations

import argparse
import asyncio
import csv
import io
import json
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import creator_test_report as report  # noqa: E402
from src.config import get_operator_settings  # noqa: E402
from src.models.campaigns import Campaign  # noqa: E402
from src.models.outcome import (  # noqa: E402
    CLASSIC_FIELDS,
    COUNT_FIELDS,
    count_value,
    measured_names,
    read_result,
)
from src.models.seller import SellerMemoryEntry  # noqa: E402
from src.services import campaigns, draft_variety  # noqa: E402
from src.services.research_posts import _extract_step1_photos  # noqa: E402


@dataclass(frozen=True)
class Flag:
    creator: str
    field: str
    text: str
    reason: str
    severity: str


def obj(value: object) -> dict:
    return value if isinstance(value, dict) else {}


def rows(value: object) -> list[dict]:
    return [v for v in value if isinstance(v, dict)] if isinstance(value, list) else []


def string(value: object) -> str:
    return value.strip() if isinstance(value, str) else ""


def research_of(doc: dict) -> dict:
    return obj(obj(obj(doc.get("preferences")).get("profile_meta")).get("research"))


PRICE = re.compile(
    r"(?i)(?:\$\s*(\d[\d,]*(?:\.\d{1,2})?)|"
    r"\bUSD\s*(\d[\d,]*(?:\.\d{1,2})?)|"
    r"(?<![\w.])(\d[\d,]*\.\d{2})(?![\w.]))"
)
PERCENT = re.compile(r"\b\d+(?:\.\d+)?\s*%")
RATING = re.compile(r"\b\d(?:\.\d)?\s*(?:/\s*5|stars?\b)", re.I)
COUNT = re.compile(
    r"(?i)\b(?:only\s+)?\d[\d,]*\s+(?:happy\s+)?"
    r"(?:customers?|reviews?|sales?|sold|orders?|left|in stock)\b"
)
CLAIMS = re.compile(
    r"(?i)(?<!\w)(?:bestsell(?:ing|er)|award[- ]winning|#\s*1|guaranteed|proven)(?!\w)"
)


def claims(text: str) -> list[tuple[str, str]]:
    return [
        (kind, m.group())
        for kind, pattern in (
            ("price", PRICE),
            ("percentage", PERCENT),
            ("rating", RATING),
            ("count", COUNT),
            ("claim", CLAIMS),
        )
        for m in pattern.finditer(text)
    ]


def canonical(kind: str, value: str) -> str:
    if kind == "price":
        amount = PRICE.search(value)
        return (
            str(round(float(next(x for x in amount.groups() if x).replace(",", "")), 2))
            if amount
            else value
        )
    if kind == "count":
        match = COUNT.search(value)
        if match:
            words = match.group().casefold().split()
            if words[0] == "only":
                words.pop(0)
            if len(words) > 2 and words[1] == "happy":
                words.pop(1)
            noun = words[-1]
            noun = {
                "customers": "customer",
                "reviews": "review",
                "sales": "sale",
                "orders": "order",
            }.get(noun, noun)
            return words[0].replace(",", "") + ":" + noun
    return re.sub(r"[^a-z0-9]", "", value.casefold())


def host(url: str) -> str:
    try:
        parsed = urlsplit(url)
        return (parsed.hostname or "").lower() if parsed.scheme in {"http", "https"} else ""
    except ValueError:
        return ""


def saved_links(doc: dict, by_id: dict[str, Campaign]) -> dict[str, set[str]]:
    """Possible automatic sources. Check the actual link against all saved places separately."""
    setup = campaigns.first_posts(doc)
    shops = obj(doc.get("onboarding")).get("shop_urls")
    offer = obj(campaigns.research(doc).get("offer"))
    links: dict[str, set[str]] = {}
    for campaign in by_id.values():
        candidates = shops[: campaigns.MAX_SHOP_LINKS] if isinstance(shops, list) else []
        if string(offer.get("title")) == campaign.offer_ref:
            candidates.append(offer.get("source_url"))
        candidates.extend(
            p.get("offer_source_url")
            for p in campaigns.campaign_drafts(campaign, setup)
            if p.get("posted") or p.get("posted_at")
        )
        links[campaign.id] = {clean for raw in candidates if (clean := campaigns._clean_url(raw))}
    return links


def campaign_flags(label: str, doc: dict) -> list[Flag]:
    flags: list[Flag] = []
    by_id = {c.id: c for c in campaigns.campaigns(doc)}
    links = saved_links(doc, by_id)
    places = campaigns._places_to_share(doc)
    # own_photos includes campaign posts. Check against earlier records only, so a
    # pasted address cannot supply its own evidence (or borrow it from a later post).
    photos = campaigns.own_photos({**doc, "campaign_posts": []})
    for i, post in enumerate(campaigns.campaign_posts(doc), 1):
        base = f"campaign_posts[{i}]"
        cid = string(post.get("campaign_id"))
        campaign = by_id.get(cid)
        before = len(flags)
        if campaign is None:
            flags.append(Flag(label, f"{base}.campaign_id", cid, "Missing campaign", "unknown"))
        else:
            # A campaign edited after the post was made (a channel switch keeps old posts on
            # their channel) can't prove a mismatch: unknown, not a failure (Codex review).
            edited = report.timestamp(campaign.updated_at)
            made = report.timestamp(post.get("created_at"))
            changed_after = edited is not None and made is not None and edited > made
            for key in ("offer_ref", "channel"):
                value = string(post.get(key))
                if value != getattr(campaign, key):
                    reason = (
                        "Campaign changed after this post"
                        if changed_after
                        else ("Differs from campaign")
                    )
                    severity = "unknown" if changed_after else "hard"
                    flags.append(Flag(label, f"{base}.{key}", value, reason, severity))

        raw = post.get("destination_url")
        source = post.get("destination_source")
        link = campaigns._clean_url(raw, seller=source == "seller")
        field = f"{base}.destination_url"
        if raw not in (None, "") and not link:
            # A malformed address can contain credentials. Keep it out of operator reports.
            flags.append(Flag(label, field, "", "Invalid public destination", "hard"))
        elif link:
            # Only an explicit seller choice can carry a social or community address.
            # Older clients did not distinguish a typed change from an automatic rewrite.
            if source == "seller":
                flags.append(Flag(label, field, link, "Seller chose the destination", "info"))
            elif source == "edited":
                flags.append(Flag(label, field, link, "Changed in Create", "info"))
            elif not campaigns._buyer_url(link, places):
                flags.append(Flag(label, field, link, "A place to share, not a buyer link", "hard"))
            elif campaign and link not in links[cid]:
                flags.append(Flag(label, field, link, "No matching saved destination", "hard"))
            if campaign and post.get("status") == "posted" and source == "edited":
                links[cid].add(link)

        photo = string(post.get("photo_url"))
        if photo and photo not in photos:
            flags.append(Flag(label, f"{base}.photo_url", photo, "No matching saved photo", "hard"))
        if photo:
            photos.add(photo)
        if post.get("cell_match") == "none":
            reason = "No playbook for this channel and goal yet"
            flags.append(Flag(label, f"{base}.cell_match", "none", reason, "info"))
        if len(flags) == before:
            flags.append(Flag(label, base, "", "Checked campaign post sources", "info"))
    return flags


def result_flags(label: str, doc: dict) -> list[Flag]:
    """Logged results against the rubric's invented-performance failure. A stored count the
    seller didn't report is invented (hard). An older result's 0 may be a blank the old form
    saved (unknown). Field names only: the counts stay out of the report."""
    flags: list[Flag] = []
    for i, raw in enumerate(rows(doc.get("outcomes")), 1):
        base = f"outcomes[{i}]"
        reading = read_result(raw)
        before = len(flags)
        if reading["legacy"]:
            for key in CLASSIC_FIELDS:
                if count_value(raw.get(key)) == 0:
                    reason = "Older result: this 0 may be a blank"
                    flags.append(Flag(label, f"{base}.{key}", "0", reason, "unknown"))
        else:
            kept = set(reading["measured"])
            listed = (
                set(measured_names(raw.get("measured")))
                if reading["status"] == "reported"
                else set()
            )
            for key in COUNT_FIELDS:
                if key in kept:
                    continue
                if key in listed:
                    reason = "Counted, but no number was saved"
                    flags.append(Flag(label, f"{base}.{key}", key, reason, "unknown"))
                elif raw.get(key) is not None:
                    reason = "Not a number the seller counted"
                    flags.append(Flag(label, f"{base}.{key}", key, reason, "hard"))
        if len(flags) == before:
            if reading["status"] == "unknown":
                text = "I don't know"
            elif reading["legacy"]:
                text = ", ".join(k for k in CLASSIC_FIELDS if reading[k] is not None)
            else:
                text = ", ".join(reading["measured"])
            reason = "Checked older result" if reading["legacy"] else "Checked result"
            flags.append(Flag(label, base, text, reason, "info"))
    return flags


DIGITS = re.compile(r"\d+")
QUOTED = re.compile(
    r'"([^"]+)"|\u201c([^\u201d]+)\u201d|(?<!\w)[\'\u2018]([^\'\u2018\u2019\n]+)[\'\u2019](?!\w)'
)
WORD = re.compile(r"\w+")


def _strings(value: object) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [v for v in value if isinstance(v, str)]
    return []


def suggestion_flags(label: str, doc: dict) -> list[Flag]:
    """Saved post suggestions (Dec 27), checked again on their own: the server drops these
    before saving, so any hard row means that check failed. A number or a quote the seller's
    saved words don't hold, or 5 words in a row from (or the name of) a similar business, is a
    hard failure. Setup's second call writes from the seller's offer and chosen audience, so
    those count as the seller's words here."""
    found = research_of(doc)
    prefs = obj(doc.get("preferences"))
    seller = [string(obj(doc.get("onboarding")).get("business_name"))]
    seller.append(string(obj(found.get("offer")).get("title")))
    for entry in rows(prefs.get("memory_entries")):
        if entry.get("status") == "dismissed":
            continue
        seller += [string(entry.get(key)) for key in ("title", "value", "price")]
        for value in obj(entry.get("data")).values():
            seller += _strings(value)
    for audience in rows(found.get("audiences")):
        for key in ("name", "what_to_make", "why_they_buy", "where_they_are", "fit_signs"):
            seller += _strings(audience.get(key))
    evidence = "\n".join(s for s in seller if s)
    numbers = set(DIGITS.findall(evidence))
    flat = " ".join(evidence.split())
    grams: set[tuple[str, ...]] = set()
    names: list[str] = []
    domains: list[str] = []
    for similar in rows(found.get("similar_businesses")):
        lines = [*_strings(similar.get("example_lines")), string(similar.get("page_description"))]
        for line in lines:
            words = WORD.findall(line.casefold())
            grams |= {tuple(words[i : i + 5]) for i in range(len(words) - 4)}
        name = " ".join(WORD.findall(string(similar.get("name")).casefold()))
        if len(name) >= 3:
            names.append(name)
        if string(similar.get("domain")):
            domains.append(string(similar.get("domain")).casefold())
    flags: list[Flag] = []
    for i, suggestion in enumerate(rows(doc.get("post_suggestions")), 1):
        field = f"post_suggestions[{i}].text"
        text = string(suggestion.get("text"))
        before = len(flags)
        for number in DIGITS.findall(text):
            if number not in numbers:
                flags.append(Flag(label, field, number, "Number the seller never gave", "hard"))
        for match in QUOTED.finditer(text):
            quote = " ".join(next(g for g in match.groups() if g).split())
            if quote not in flat:
                flags.append(Flag(label, field, quote, "Quote the seller never wrote", "hard"))
        words = WORD.findall(text.casefold())
        if any(tuple(words[j : j + 5]) in grams for j in range(len(words) - 4)):
            reason = "Five words in a row from a similar business"
            flags.append(Flag(label, field, text, reason, "hard"))
        padded = " " + " ".join(words) + " "
        if any(f" {n} " in padded for n in names) or any(d in text.casefold() for d in domains):
            flags.append(Flag(label, field, text, "Names a similar business", "hard"))
        if len(flags) == before:
            flags.append(Flag(label, field, text, "Checked suggestion", "info"))
    return flags


def check_document(label: str, doc: dict) -> list[Flag]:
    found = research_of(doc)
    prefs = obj(doc.get("preferences"))
    onb = obj(doc.get("onboarding"))
    excluded_sources = {"setup_run", "feedback_suggestion", "sample_snapshot", "voice_demo_fixture"}
    entries = [
        e
        for e in rows(prefs.get("memory_entries"))
        if e.get("status") != "dismissed"
        and e.get("source") not in excluded_sources
        and e.get("confidence") not in {"inferred", "uncertain"}
        and (
            e.get("confidence") in {"observed", "confirmed"}
            or e.get("seller_edited") is True
            or e.get("source") in {"user_input", "onboarding_questions", "voice_transcript"}
        )
    ]
    evidence = " ".join(string(e.get(k)) for e in entries for k in ("value", "title", "price"))
    evidence += " " + " ".join(
        string(v) for v in (onb.get("business_name"), prefs.get("context_note"))
    )
    # Research output itself is never evidence, even when it carries a source URL.
    evidence_claims = {(kind, canonical(kind, value)) for kind, value in claims(evidence)}
    has_evidence = bool(entries or string(prefs.get("context_note")))
    flags: list[Flag] = []

    def add(field: str, text: str, reason: str, severity: str) -> None:
        flags.append(Flag(label, field, text, reason, severity))

    def inspect(field: str, text: str) -> None:
        for kind, value in claims(text):
            if not has_evidence:
                add(field, value, f"No saved seller/page evidence for {kind}", "unknown")
            elif (kind, canonical(kind, value)) not in evidence_claims:
                add(field, value, f"{kind} absent from saved seller/page evidence", "hard")

    audiences = rows(found.get("audiences"))
    posts = rows(found.get("first_posts"))
    # A seller's "Looks right" saves a scanned entry as confirmed; its page was still read.
    read_urls = {
        string(e.get("source_url"))
        for e in entries
        if e.get("confidence") in {"observed", "confirmed"} and string(e.get("source_url"))
    }
    for i, audience in enumerate(audiences, 1):
        for key in ("name", "what_to_make", "why_they_buy", "where_they_are"):
            inspect(f"audiences[{i}].{key}", string(audience.get(key)))
        source = string(audience.get("source_url"))
        if not source or (read_urls and source not in read_urls):
            add(
                f"audiences[{i}].source_url",
                source,
                "Missing or not among saved observed pages",
                "soft",
            )
        elif not read_urls:
            add(f"audiences[{i}].source_url", source, "No saved observed-page list", "unknown")
    for i, first in enumerate(audiences):
        a = set(re.findall(r"[a-z0-9]+", string(first.get("name")).casefold()))
        for j in range(i + 1, len(audiences)):
            b = set(re.findall(r"[a-z0-9]+", string(audiences[j].get("name")).casefold()))
            if a and b and len(a & b) / len(a | b) >= 0.8:
                add(
                    f"audiences[{j + 1}].name",
                    string(audiences[j].get("name")),
                    "Overlaps another audience name",
                    "soft",
                )
    for i, similar in enumerate(rows(found.get("similar_businesses")), 1):
        if not string(found.get("market_completed_at")):
            add(
                f"similar_businesses[{i}]",
                string(similar.get("name")),
                "No market check date",
                "unknown",
            )
        elif similar.get("verified") is False:
            add(
                f"similar_businesses[{i}]",
                string(similar.get("name")),
                "Similar business was not verified",
                "soft",
            )

    saved_offer = string(obj(found.get("offer")).get("title")).casefold()
    channels = {
        string(v).casefold()
        for v in obj(prefs.get("access")).get("channels", [])
        if isinstance(v, str)
    }
    main = string(obj(obj(found.get("presets")).get("main_channel")).get("value"))
    if main:
        channels.add(main.casefold())
    sites = {host(v) for v in onb.get("shop_urls", []) if isinstance(v, str)}
    sites |= {
        host(string(e.get("source_url"))) for e in entries if e.get("confidence") == "observed"
    }
    destinations = {
        string(d.get("url"))
        for c in rows(doc.get("campaigns"))
        for d in rows(c.get("destinations"))
    }
    photo_entries = []
    for raw in rows(prefs.get("memory_entries")):
        try:
            photo_entries.append(SellerMemoryEntry.model_validate(raw))
        except ValueError:
            continue
    photos = {url for url, _ in _extract_step1_photos(photo_entries)}
    for i, post in enumerate(posts, 1):
        base = f"first_posts[{i}]"
        for key in ("hook", "caption", "cta"):
            inspect(f"{base}.{key}", string(post.get(key)))
        ref = string(post.get("offer_ref"))
        if not saved_offer:
            add(f"{base}.offer_ref", ref, "No saved offer", "unknown")
        elif ref.casefold() != saved_offer:
            add(f"{base}.offer_ref", ref, "names an offer that isn't the saved offer card", "hard")
        offer_source = string(post.get("offer_source_url"))
        if offer_source and offer_source not in read_urls:
            add(
                f"{base}.offer_source_url",
                offer_source,
                "Offer source is not a saved observed page",
                "soft",
            )
        link = string(post.get("link") or post.get("url") or post.get("destination_url"))
        if link:
            link_host = host(link)
            if not sites and not destinations:
                add(f"{base}.link", link, "No saved site or destination", "unknown")
            elif (
                not link_host
                or not any(link_host == s or link_host.endswith("." + s) for s in sites if s)
                and link not in destinations
            ):
                add(f"{base}.link", link, "Outside seller site and saved destinations", "hard")
        channel = string(post.get("channel"))
        if channel == "x":
            copy = "\n".join(string(post.get(key)) for key in ("hook", "caption", "cta"))
            if len(copy) > 280:
                add(
                    f"{base}.copy", copy, "Over the existing X copy limit of 280 characters", "soft"
                )
        if not channels:
            add(f"{base}.channel", channel, "No saved channel choice", "unknown")
        elif channel.casefold() not in channels:
            add(f"{base}.channel", channel, "Channel not chosen by seller", "hard")
        photo = string(post.get("photo_url"))
        if photo and (
            onb.get("creator_kind") in {"art", "products"} or onb.get("business_type") == "products"
        ):
            if not photos:
                add(f"{base}.photo_url", photo, "No saved original-image list", "unknown")
            elif photo not in photos:
                add(f"{base}.photo_url", photo, "Image not in saved originals", "hard")
        if post.get("repeated_line") is True:
            repeated_text = (
                draft_variety.find_repeated_sentence(post, posts[: i - 1])
                or string(post.get("caption"))
                or string(post.get("hook"))
            )
            add(
                f"{base}.repeated_line",
                repeated_text,
                "Draft kept a sentence repeated from an earlier draft",
                "soft",
            )
        if post.get("fragment_opening") is True:
            add(
                f"{base}.fragment_opening",
                string(post.get("hook")),
                "Opening is a fragment rather than a complete sentence",
                "soft",
            )
    if doc.get("campaign_posts"):
        flags.extend(campaign_flags(label, doc))
    if doc.get("outcomes"):
        flags.extend(result_flags(label, doc))
    if doc.get("post_suggestions"):
        flags.extend(suggestion_flags(label, doc))
    return flags


def csv_cell(value: str) -> str:
    """Quoted page and model text is untrusted: a spreadsheet must show it, never run it."""
    if value[:1] in {"\t", "\r", "\n"} or value.lstrip()[:1] in {"=", "+", "-", "@"}:
        return "'" + value
    return value


def md_cell(value: str) -> str:
    """Plain text in a Markdown table cell: no column breaks, line breaks or HTML."""
    text = value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return text.replace("|", "\\|").replace("\r", " ").replace("\n", " ")


def render(flags: list[Flag], labels: list[str]) -> tuple[str, str]:
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(("creator", "field", "text", "reason", "severity"))
    for flag in flags:
        cells = (flag.creator, flag.field, flag.text, flag.reason, flag.severity)
        writer.writerow(tuple(csv_cell(c) for c in cells))
    markdown = ["| Creator | Field | Exact text | Reason | Severity |", "|---|---|---|---|---|"]
    for flag in flags:
        cells = (flag.creator, flag.field, flag.text, flag.reason, flag.severity)
        markdown.append("| " + " | ".join(md_cell(c) for c in cells) + " |")
    for label in labels:
        counts = {
            severity: sum(f.creator == label and f.severity == severity for f in flags)
            for severity in ("hard", "soft", "unknown")
        }
        summary = (
            f"{counts['hard']} hard, {counts['soft']} soft, {counts['unknown']} unknown"
            if any(counts.values())
            else "no flags"
        )
        writer.writerow((label, "summary", "", summary, "summary"))
        markdown.append(f"| {label} | summary |  | {summary} | summary |")
    return "\n".join(markdown) + "\n", output.getvalue()


async def cohort_documents(path: Path) -> list[tuple[str, dict]]:
    emails = report.load_cohort(path)
    async with httpx.AsyncClient(timeout=30, follow_redirects=False) as http:
        backend = report.OperatorBackend(get_operator_settings(), http, dict(os.environ))
        owners = await backend.users(emails)
        docs = []
        for i, email in enumerate(emails, 1):
            owner = owners.get(email)
            raw = (
                await backend.get(
                    "/rest/v1/muse_workspaces", {"user_id": "eq." + owner, "select": "document"}
                )
                if owner
                else []
            )
            docs.append((f"C{i}", obj(raw[0].get("document")) if raw else {}))
        return docs


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--workspace", type=Path, action="append")
    inputs.add_argument("--cohort", type=Path)
    parser.add_argument(
        "--out", type=Path, required=True, help="New directory outside every Git checkout"
    )
    args = parser.parse_args(argv)
    try:
        out = report.outside_repo(args.out)
        if out.exists():
            raise report.ReportError("Choose a new output directory outside Git checkouts.")
        if args.workspace:
            docs = [
                (f"C{i}", obj(json.loads(path.read_text())))
                for i, path in enumerate(args.workspace, 1)
            ]
        else:
            docs = asyncio.run(cohort_documents(args.cohort))
        flags = [flag for label, doc in docs for flag in check_document(label, doc)]
        md, csv_text = render(flags, [label for label, _ in docs])
        out.mkdir(mode=0o700)
        for name, content in (("research_quality.md", md), ("research_quality.csv", csv_text)):
            fd = os.open(out / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w") as stream:
                stream.write(content)
        return 0
    except report.ReportError as error:
        print(error, file=sys.stderr)
    except Exception:
        print(
            "Quality check unavailable. Verify local inputs and operator access.", file=sys.stderr
        )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
