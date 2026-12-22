#!/usr/bin/env python3
"""Read-only, evidence-bound pre-check of saved setup research and first posts."""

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

from scripts import creator_test_report as report
from src.config import get_operator_settings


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
    return re.sub(r"[^a-z0-9]", "", value.casefold())


def host(url: str) -> str:
    try:
        parsed = urlsplit(url)
        return (parsed.hostname or "").lower() if parsed.scheme in {"http", "https"} else ""
    except ValueError:
        return ""


def check_document(label: str, doc: dict) -> list[Flag]:
    found = research_of(doc)
    prefs = obj(doc.get("preferences"))
    onb = obj(doc.get("onboarding"))
    entries = [
        e
        for e in rows(prefs.get("memory_entries"))
        if e.get("status") != "dismissed"
        and (
            e.get("source") in {"user_input", "onboarding_questions"}
            or (e.get("confidence") == "observed" and string(e.get("source_url")))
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
    for i, audience in enumerate(audiences, 1):
        for key in ("name", "what_to_make", "why_they_buy", "where_they_are"):
            inspect(f"audiences[{i}].{key}", string(audience.get(key)))
        source = string(audience.get("source_url"))
        read_urls = {
            string(e.get("source_url")) for e in entries if e.get("confidence") == "observed"
        }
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
        checks = obj(prefs.get("competitor_checks"))
        checked = obj(checks.get(string(similar.get("url"))))
        if not (
            similar.get("checked_at")
            or checked.get("checked_at")
            or similar.get("status") == "unknown"
        ):
            add(
                f"similar_businesses[{i}]",
                string(similar.get("name")),
                "No check date or unknown status",
                "soft",
            )

    saved_offers: set[str] = set()
    saved_offers |= {
        string(e.get(key)).casefold()
        for e in entries
        if string(e.get("key")).startswith("offer.")
        for key in ("value", "title")
        if string(e.get(key))
    }
    channels = {
        string(v).casefold()
        for v in obj(prefs.get("access")).get("channels", [])
        if isinstance(v, str)
    }
    main = string(found.get("main_channel"))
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
    photos = {string(e.get("image")) for e in entries if string(e.get("image"))}
    photos |= {string(e.get("photo_url")) for e in entries if string(e.get("photo_url"))}
    for i, post in enumerate(posts, 1):
        base = f"first_posts[{i}]"
        for key in ("hook", "caption", "cta"):
            inspect(f"{base}.{key}", string(post.get(key)))
        ref = string(post.get("offer_ref"))
        if ref and saved_offers and ref.casefold() not in saved_offers:
            add(f"{base}.offer_ref", ref, "Offer not saved", "hard")
        elif not saved_offers:
            add(f"{base}.offer_ref", ref, "No saved offer", "unknown")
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
    return flags


def render(flags: list[Flag], labels: list[str]) -> tuple[str, str]:
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(("creator", "field", "text", "reason", "severity"))
    for flag in flags:
        writer.writerow((flag.creator, flag.field, flag.text, flag.reason, flag.severity))
    markdown = ["| Creator | Field | Exact text | Reason | Severity |", "|---|---|---|---|---|"]
    for flag in flags:
        cells = (flag.creator, flag.field, flag.text, flag.reason, flag.severity)
        markdown.append(
            "| " + " | ".join(c.replace("|", "\\|").replace("\n", " ") for c in cells) + " |"
        )
    if not flags:
        markdown.append("| " + ", ".join(labels) + " | — | — | No flags in saved fields | — |")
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
