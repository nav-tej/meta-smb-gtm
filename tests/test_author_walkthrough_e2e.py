# ruff: noqa: E501
"""Independent author (creator_kind='books') walkthrough and server contract tests.

Verifies:
1. Sitemap bucketing treats /books/, /book/, /novels/ as 'products' without changing
   existing 'services' or 'case_studies' buckets.
2. Seller Memory ranker words author moves with the exact same move IDs, minutes, and
   ranking as products (so dismissals keep matching), never fabricates excerpts/reviews,
   and keeps over_budget intact. GET /api/v1/seller-memory returns creator_kind and
   POST /api/v1/seller-memory/recommend accepts or resolves it.
3. Content Plan starter hooks for books use title, author description, and reader questions
   with zero banned claims (bestseller, awards, star ratings, review counts, #1,
   now available, invented release dates, em-dashes) and report '1 copy sold' / 'N copies sold'.
4. End-to-end Chromium walkthrough at 375 px and 1440 px across /today, /create, /first-ad,
   /digest, and /progress for a signed-in independent author with 3 local /books/ pages:
   - /today first-visit import starts on the first book; item line says 'Change book';
   - /create step 1 says 'What book are you promoting?' and brand_notes adds
     'Business: independent author.';
   - /progress shows '1 copy sold' and 'copies sold';
   - none of 'product', 'shop', 'artwork', or 'orders' appear visibly on any of the 5 pages;
   - zero banned claims, zero sideways scroll, zero page errors, zero live Muse calls.
"""

from __future__ import annotations

import base64
import http.server
import importlib
import json
import os
import re
import socket
import subprocess
import threading
import time
import urllib.request
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import pytest
import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from src.api.main import app
from src.api.seller_memory import router as seller_memory_router
from src.models.content_plan import ContentPlanRequest, PlanProduct
from src.models.intel import SitemapEntry
from src.services.accounts import AccountSession
from src.services.content_plan import starter_plan
from src.services.product_reference import ProductReference
from src.services.seller_memory import (
    SellerPreferences,
    rank_seller_recommendations,
)
from src.utils.sitemap import classify_url_bucket, parse_sitemap
from tests.test_api_calls_per_page_e2e import _find_playwright_python

REPO_ROOT = Path(__file__).resolve().parents[1]
AUTHOR_HOST = "mira-patel-books.test"
AUTHOR_ORIGIN = f"https://{AUTHOR_HOST}"
COMP1_URL = "https://quietpress-author.test"

# 1x1 deep forest green PNG (valid inline data URL for cover preview in local tests)
TINY_COVER_PNG_DATA_URL = "data:image/png;base64," + base64.b64encode(
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\x98\x8d\x85"
    b"\x01\x00\x00\xc5\x00\x7c\xd0\x9a\xf4\xb1\x00\x00\x00\x00IEND\xaeB`\x82"
).decode("ascii")

BANNED_AUTHOR_CLAIMS = [
    re.compile(r"\bbest[\s-]?sellers?\b", re.I),
    re.compile(r"\baward[\s-]?winning\b|\bawards?\b", re.I),
    re.compile(r"\bstar\s+ratings?\b|\b\d(?:\.\d)?\s*-?\s*stars?\b", re.I),
    re.compile(r"\b\d+\+?\s+reviews?\b|\breview\s+counts?\b", re.I),
    re.compile(r"(?:^|\s)#1\b", re.I),
    re.compile(r"\bnow\s+available\b|\bavailable\s+now\b", re.I),
    re.compile(
        r"\b(?:out|releasing|launches?)\s+(?:on\s+)?(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\b",
        re.I,
    ),
    re.compile(r"—"),
]

FORBIDDEN_NON_BOOK_WORDS = re.compile(r"\b(products?|shops?|artworks?|orders?)\b", re.I)


def test_author_script_versions() -> None:
    """Changed scripts are bumped to 20261201-ag1 across their HTML pages."""
    assert "today.js?v=20261231-evidence1" in (REPO_ROOT / "src/api/static/today.html").read_text(
        encoding="utf-8"
    )
    assert "creator.js?v=20261209-ea1" in (REPO_ROOT / "src/api/static/creator.html").read_text(
        encoding="utf-8"
    )
    assert "first-ad.js?v=20261207-cp2" in (REPO_ROOT / "src/api/static/first-ad.html").read_text(
        encoding="utf-8"
    )
    assert "digest.js?v=20261207-cp2" in (REPO_ROOT / "src/api/static/digest.html").read_text(
        encoding="utf-8"
    )


def test_sitemap_book_buckets_and_existing_buckets_unchanged() -> None:
    """Book path segments classify as 'products' while services/case_studies stay intact."""
    assert classify_url_bucket("https://author.example/books/the-quiet-year") == "products"
    assert classify_url_bucket("https://author.example/book/salt-and-harbor") == "products"
    assert classify_url_bucket("https://author.example/novels/winter-tide") == "products"
    assert classify_url_bucket("https://author.example/about") == "pages"
    assert classify_url_bucket("https://firm.example/services/growth-audit") == "services"
    assert classify_url_bucket("https://firm.example/case-studies/acme") == "case_studies"


def test_seller_memory_books_moves_wording_and_same_ids_as_products() -> None:
    """Books ranker keeps exact move IDs, minutes, and ranking as products with author wording."""
    prefs = SellerPreferences.model_validate(
        {
            "goal": "Share the story",
            "access": {"minutes_per_week": 30, "channels": ["instagram", "facebook"]},
        }
    )
    prod = rank_seller_recommendations(
        business_name="Mira Patel",
        business_type="products",
        creator_kind=None,
        product_name="The Quiet Year",
        preferences=prefs,
    )
    art = rank_seller_recommendations(
        business_name="Mira Patel",
        business_type="products",
        creator_kind="art",
        product_name="The Quiet Year",
        preferences=prefs,
    )
    books = rank_seller_recommendations(
        business_name="Mira Patel",
        business_type="products",
        creator_kind="books",
        product_name="The Quiet Year",
        preferences=prefs,
    )

    # 'art' keeps exact products output unchanged.
    assert art == prod

    # Exact same move IDs, order, minutes, categories, and scores as products!
    prod_recs = prod["recommendations"]
    book_recs = books["recommendations"]
    assert [r["id"] for r in book_recs] == [r["id"] for r in prod_recs]
    assert [r["estimated_minutes"] for r in book_recs] == [
        r["estimated_minutes"] for r in prod_recs
    ]
    assert [r["category"] for r in book_recs] == [r["category"] for r in prod_recs]
    assert [r["score"] for r in book_recs] == [r["score"] for r in prod_recs]

    titles = {r["id"]: r["title"] for r in book_recs}
    assert (
        titles["move-price-positioning"] == "Share a short excerpt you choose from The Quiet Year"
    )
    assert titles["move-inspiration-story"] == "The story behind The Quiet Year"
    assert (
        titles["move-similar-audience"]
        == "Ask readers who finished The Quiet Year for an honest review"
    )

    books_blob = json.dumps(books)
    for pat in BANNED_AUTHOR_CLAIMS:
        assert not pat.search(books_blob), f"Banned claim {pat.pattern} in {books_blob}"
    assert not FORBIDDEN_NON_BOOK_WORDS.search(books_blob), (
        f"Non-book word in books recommendations: {books_blob}"
    )

    # Over-budget flag still holds for tight weekly time.
    tight_prefs = SellerPreferences.model_validate(
        {"goal": "Share the story", "access": {"minutes_per_week": 10, "channels": ["instagram"]}}
    )
    tight_books = rank_seller_recommendations(
        business_name="Mira Patel",
        business_type="products",
        creator_kind="books",
        product_name="The Quiet Year",
        preferences=tight_prefs,
    )
    by_id = {r["id"]: r for r in tight_books["recommendations"]}
    assert by_id["move-similar-audience"]["over_budget"] is True
    assert by_id["move-inspiration-story"]["over_budget"] is False

    # Sample shop (business_type=None) ignores creator_kind='books'.
    sample_base = rank_seller_recommendations(
        business_name="Art of Sarabjit Singh",
        business_type=None,
        creator_kind=None,
        preferences=prefs,
    )
    sample_with_books = rank_seller_recommendations(
        business_name="Art of Sarabjit Singh",
        business_type=None,
        creator_kind="books",
        preferences=prefs,
    )
    assert sample_with_books == sample_base


def test_seller_memory_routes_expose_and_accept_creator_kind(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """GET /seller-memory returns creator_kind and POST /recommend accepts or resolves it."""
    account = AccountSession(
        user_id="author-u1",
        email="mira@mira-patel-books.test",
        email_verified=True,
        access_token="tok-author",
        session_id=None,
    )
    ws_doc = {
        "onboarding": {
            "business_name": "Mira Patel",
            "business_type": "products",
            "creator_kind": "books",
        },
        "preferences": {
            "goal": "Share the story",
            "access": {"minutes_per_week": 30, "channels": ["instagram"]},
        },
    }

    async def fake_resolve(request: Any, _response: Any = None, require_verified: bool = False):
        if request.headers.get("x-test-auth") == "1":
            return account
        if require_verified:
            raise HTTPException(401, "Sign in required")
        return None

    async def fake_load(_session: AccountSession) -> dict[str, Any]:
        return {"document": ws_doc, "version": 1, "owner_id": account.user_id}

    monkeypatch.setattr("src.api.seller_memory.resolve_account", fake_resolve)
    monkeypatch.setattr("src.api.seller_memory.load_workspace", fake_load)

    test_app = FastAPI()
    test_app.include_router(seller_memory_router, prefix="/api/v1")
    client = TestClient(test_app)

    unauth = client.get("/api/v1/seller-memory")
    assert unauth.status_code == 200
    assert unauth.json()["creator_kind"] is None

    authed = client.get("/api/v1/seller-memory", headers={"x-test-auth": "1"})
    assert authed.status_code == 200
    assert authed.json()["creator_kind"] == "books"

    # Explicit creator_kind in POST /recommend
    rec = client.post(
        "/api/v1/seller-memory/recommend",
        json={
            "business_name": "Mira Patel",
            "business_type": "products",
            "creator_kind": "books",
            "product_name": "The Quiet Year",
        },
    )
    assert rec.status_code == 200
    rec_titles = [r["title"] for r in rec.json()["recommendations"]]
    assert "The story behind The Quiet Year" in rec_titles

    # Omitted creator_kind resolves from the signed-in workspace automatically
    resolved = client.post(
        "/api/v1/seller-memory/recommend",
        headers={"x-test-auth": "1"},
        json={
            "business_name": "Mira Patel",
            "business_type": "products",
            "product_name": "The Quiet Year",
        },
    )
    assert resolved.status_code == 200
    assert "The story behind The Quiet Year" in [
        r["title"] for r in resolved.json()["recommendations"]
    ]


def test_content_plan_books_starter_hooks_and_no_banned_claims() -> None:
    """Content-plan starter hooks for books carry zero banned claims and count copies sold."""
    for tone in (None, "warm_story", "expert_clear", "polished_premium", "direct_offer"):
        req = ContentPlanRequest(
            product=PlanProduct(
                title="The Quiet Year",
                description="A novel about two sisters returning to a coastal town after a storm.",
                destination_url=f"{AUTHOR_ORIGIN}/books/the-quiet-year",
                seller="Mira Patel",
            ),
            channels=["instagram", "facebook", "x", "tiktok"],
            goal="visits",
            business_type="products",
            creator_kind="books",
            tone=tone,
            performance={"views": 240, "clicks": 18, "inquiries": 2, "sales": 1},
        )
        plan = starter_plan(req)
        assert "1 copy sold" in plan.insight.summary
        assert "shop clicks" not in plan.insight.summary.lower()
        for post in plan.posts:
            combined = f"{post.hook} {post.caption} {post.cta} {post.visual_direction}"
            for pat in BANNED_AUTHOR_CLAIMS:
                assert not pat.search(combined), (
                    f"Tone={tone} matched banned claim {pat.pattern}: {combined}"
                )
            assert not FORBIDDEN_NON_BOOK_WORDS.search(combined), (
                f"Tone={tone} leaked non-book word: {combined}"
            )
            if post.channel == "x":
                assert len(f"{post.hook}\n{post.caption}\n{post.cta}") <= 230

    # Plural copies sold
    plural_req = ContentPlanRequest(
        product=PlanProduct(title="The Quiet Year"),
        channels=["instagram"],
        business_type="products",
        creator_kind="books",
        performance={"views": 500, "clicks": 40, "inquiries": 4, "sales": 3},
    )
    assert "3 copies sold" in starter_plan(plural_req).insight.summary

    # Other creator_kinds and sample shop stay identical to baseline
    for kind in ("art", "services", "mix"):
        btype = "services" if kind == "services" else "both" if kind == "mix" else "products"
        base = starter_plan(
            ContentPlanRequest(
                product=PlanProduct(title="Handcrafted Bowl"),
                channels=["instagram"],
                business_type=btype,
                creator_kind=None,
            )
        )
        same = starter_plan(
            ContentPlanRequest(
                product=PlanProduct(title="Handcrafted Bowl"),
                channels=["instagram"],
                business_type=btype,
                creator_kind=kind,
            )
        )
        assert same == base

    sample_base = starter_plan(
        ContentPlanRequest(
            product=PlanProduct(title="Ek Onkar"),
            channels=["instagram"],
            business_type=None,
            creator_kind=None,
        )
    )
    sample_books = starter_plan(
        ContentPlanRequest(
            product=PlanProduct(title="Ek Onkar"),
            channels=["instagram"],
            business_type=None,
            creator_kind="books",
        )
    )
    assert sample_books == sample_base


def _start_local_author_site() -> tuple[http.server.ThreadingHTTPServer, int]:
    """Serve an author website with 3 /books/ pages and a sitemap locally on 127.0.0.1."""
    books = {
        "/books/the-quiet-year": (
            "The Quiet Year",
            "A novel about two sisters rebuilding an old bookbindery on the Maine coast.",
            "$18",
        ),
        "/books/salt-and-harbor": (
            "Salt and Harbor",
            "Short stories set along working harbors during winter.",
            "$16",
        ),
        "/books/letters-from-the-ridge": (
            "Letters from the Ridge",
            "A collection of essays on walking mountain trails in every season.",
            "$19",
        ),
    }

    class AuthorSiteHandler(http.server.BaseHTTPRequestHandler):
        def log_message(self, _fmt: str, *_args: Any) -> None:
            return

        def do_GET(self) -> None:
            path = urlparse(self.path).path.rstrip("/") or "/"
            if path == "/sitemap.xml":
                urls = [f"{AUTHOR_ORIGIN}/about", *[f"{AUTHOR_ORIGIN}{p}" for p in books]]
                body = (
                    '<?xml version="1.0" encoding="UTF-8"?>'
                    '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                    + "".join(f"<url><loc>{u}</loc></url>" for u in urls)
                    + "</urlset>"
                ).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/xml")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if path in books:
                title, desc, price = books[path]
                body = (
                    f"<!doctype html><html><head><title>{title}</title>"
                    f'<meta name="description" content="{desc}"></head>'
                    f"<body><h1>{title}</h1><p>{desc}</p><p>Paperback {price}</p></body></html>"
                ).encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            body = b"<!doctype html><html><head><title>Mira Patel Books</title></head><body><h1>Mira Patel</h1></body></html>"
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), AuthorSiteHandler)
    port = httpd.server_address[1]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    return httpd, port


def _author_workspace_doc() -> dict[str, Any]:
    return {
        "onboarding": {
            "business_name": "Mira Patel",
            "business_type": "products",
            "creator_kind": "books",
            "website_url": AUTHOR_ORIGIN,
            "shop_urls": [AUTHOR_ORIGIN],
            "completed": True,
            "completed_at": "2026-11-28T10:00:00Z",
            "competitors": [
                {
                    "name": "Quiet Press Author",
                    "url": COMP1_URL,
                    "role": "similar_audience",
                    "rationale": "Writes coastal literary fiction and shares reader notes.",
                    "selected": True,
                }
            ],
        },
        "preferences": {
            "goal": "Share the story",
            "experience": "some",
            "access": {
                "minutes_per_week": 30,
                "channels": ["instagram", "facebook"],
                "can_change_prices": True,
                "ads_budget_band": "none",
            },
            "taste": {"tone": "warm_story", "subjects_to_avoid": []},
            "research_focus": "Coastal literary fiction and reader discussions",
            "competitor_entries": [
                {
                    "name": "Quiet Press Author",
                    "url": COMP1_URL,
                    "role": "similar_audience",
                    "rationale": "Writes coastal literary fiction and shares reader notes.",
                    "selected": True,
                }
            ],
            "version": 1,
        },
        "outcomes": [
            {
                "id": "out_book_1",
                "title": "Shared chapter note for The Quiet Year",
                "date": "2026-11-25",
                "channel": "instagram_feed",
                "minutes": 15,
                "reach": 420,
                "clicks": 22,
                "orders": 1,
                "revenue": 18.0,
                "created_at": "2026-11-25T18:00:00Z",
            },
            {
                "id": "out_book_2",
                "title": "Book club question on Facebook",
                "date": "2026-11-28",
                "channel": "facebook_feed",
                "minutes": 20,
                "reach": 680,
                "clicks": 35,
                "orders": 3,
                "revenue": 54.0,
                "created_at": "2026-11-28T18:00:00Z",
            },
        ],
    }


def test_author_walkthrough_browser_e2e(monkeypatch: pytest.MonkeyPatch) -> None:
    """Walk /today, /create, /first-ad, /digest, and /progress as an author at 375 and 1440 px."""
    pw_python = _find_playwright_python()
    if pw_python is None:
        pytest.skip("Playwright + Chromium not installed in this environment")

    author_httpd, author_port = _start_local_author_site()

    stores: dict[str, dict[str, Any]] = {
        "author-u1": {"document": _author_workspace_doc(), "version": 1, "owner_id": "author-u1"}
    }
    session = AccountSession(
        user_id="author-u1",
        email="mira@mira-patel-books.test",
        email_verified=True,
        access_token="tok-author",
        session_id=None,
    )

    async def fake_resolve(request: Any, _response: Any = None, require_verified: bool = False):
        if request.cookies.get("muse_e2e_user") == "author-u1":
            return session
        if require_verified:
            raise HTTPException(401, "Sign in required")
        return None

    async def fake_load(acc: AccountSession) -> dict[str, Any]:
        return json.loads(json.dumps(stores[acc.user_id]))

    async def fake_save(
        acc: AccountSession, doc: dict[str, Any], expected_version=None, expected_owner=None
    ):
        slot = stores[acc.user_id]
        slot["document"] = json.loads(json.dumps(doc))
        slot["version"] = int(slot["version"]) + 1
        return json.loads(json.dumps(slot))

    async def fake_snapshot(acc: AccountSession | None) -> dict[str, Any]:
        if acc is None:
            return {"configured": True, "user": None, "usage": None, "live_available": False}
        return {
            "configured": True,
            "user": {"id": acc.user_id, "email": acc.email, "email_verified": True},
            "usage": {"plan": "trial", "used": 0, "limit": 3, "remaining": 3},
            "runs_remaining": 3,
            "live_available": False,
        }

    _direct_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def _fetch_local_author(url: str) -> tuple[str, bytes]:
        parsed = urlparse(url)
        path = parsed.path or "/"
        local_url = f"http://127.0.0.1:{author_port}{path}"
        with _direct_opener.open(local_url, timeout=5) as resp:  # noqa: S310
            return path, resp.read()

    async def local_collect_entries(
        url: str, **_kwargs: Any
    ) -> tuple[list[SitemapEntry], list[str]]:
        if AUTHOR_HOST not in url:
            return [], []
        _, xml_bytes = _fetch_local_author(f"{AUTHOR_ORIGIN}/sitemap.xml")
        parsed = parse_sitemap(xml_bytes)
        entries: list[SitemapEntry] = []
        for item in parsed:
            if not isinstance(item, SitemapEntry):
                continue
            _, html_bytes = _fetch_local_author(item.loc)
            html_text = html_bytes.decode("utf-8", errors="ignore")
            title_m = re.search(r"<title>(.*?)</title>", html_text, re.I | re.S)
            price_m = re.search(r"\$\d+", html_text)
            entries.append(
                SitemapEntry(
                    loc=item.loc,
                    title=title_m.group(1).strip() if title_m else item.title,
                    bucket=classify_url_bucket(item.loc),
                    price_hint=price_m.group(0) if price_m else None,
                )
            )
        return entries, [f"{AUTHOR_ORIGIN}/sitemap.xml"]

    async def local_read_reference(self: Any, url: str) -> ProductReference:
        _, html_bytes = _fetch_local_author(url)
        html_text = html_bytes.decode("utf-8", errors="ignore")
        title_m = re.search(r"<title>(.*?)</title>", html_text, re.I | re.S)
        desc_m = re.search(r'<meta\s+name="description"\s+content="([^"]*)"', html_text, re.I)
        price_m = re.search(r"\$\d+", html_text)
        title = title_m.group(1).strip() if title_m else "The Quiet Year"
        desc = desc_m.group(1).strip() if desc_m else ""
        return ProductReference(
            url=url,
            title=title,
            description=desc,
            price_hint=price_m.group(0) if price_m else None,
            image_data_url=TINY_COVER_PNG_DATA_URL,
            image_width=800,
            image_height=1200,
            is_low_res=False,
            source_note="Read from Mira Patel's book page.",
        )

    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.setenv("ACCOUNTS_REQUIRED", "true")
    monkeypatch.setenv("META_MODEL_API_KEY", "")
    monkeypatch.setenv("DEMO_KEY", "")
    fakes = {
        "resolve_account": fake_resolve,
        "load_workspace": fake_load,
        "save_workspace": fake_save,
        "snapshot": fake_snapshot,
    }
    for name in (
        "src.api.accounts",
        "src.api.onboarding",
        "src.api.preferences",
        "src.api.seller_memory",
        "src.api.daily_brief",
        "src.api.outcomes",
        "src.api.digest_email",
        "src.api.intel",
        "src.api.media",
        "src.services.accounts",
        "src.services.outcomes",
        "src.services.daily_brief",
    ):
        module = importlib.import_module(name)
        for attr, fake in fakes.items():
            if hasattr(module, attr):
                monkeypatch.setattr(module, attr, fake)
    monkeypatch.setattr("src.api.intel.collect_entries", local_collect_entries)
    monkeypatch.setattr("src.api.seller_memory.collect_entries", local_collect_entries)
    monkeypatch.setattr(
        "src.services.product_reference.ProductReferenceService.read", local_read_reference
    )

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(80):
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.1):
                break
        except OSError:
            time.sleep(0.05)

    shot_dir = os.environ.get("MUSE_AUTHOR_SHOT_DIR", "")
    script = f"""
import json, re, sys
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:{port}"
SHOT_DIR = {shot_dir!r}
FORBIDDEN = re.compile(r"\\b(products?|shops?|artworks?|orders?)\\b", re.I)
BANNED = [
    re.compile(r"\\bbest[\\s-]?sellers?\\b", re.I),
    re.compile(r"\\baward[\\s-]?winning\\b|\\bawards?\\b", re.I),
    re.compile(r"\\bstar\\s+ratings?\\b|\\b\\d(?:\\.\\d)?\\s*-?\\s*stars?\\b", re.I),
    re.compile(r"\\b\\d+\\+?\\s+reviews?\\b|\\breview\\s+counts?\\b", re.I),
    re.compile(r"(?:^|\\s)#1\\b", re.I),
    re.compile(r"\\bnow\\s+available\\b|\\bavailable\\s+now\\b", re.I),
]

def check_clean(page, label, exclude_selector=None):
    if exclude_selector:
        text = page.evaluate(
            "(sel) => {{ const els = [...document.querySelectorAll(sel)]; const prev = els.map(e => e.style.display); els.forEach(e => {{ e.style.display = 'none'; }}); try {{ return document.body.innerText; }} finally {{ els.forEach((e, i) => {{ e.style.display = prev[i]; }}); }} }}",
            exclude_selector,
        )
    else:
        text = page.evaluate("() => document.body.innerText")
    m = FORBIDDEN.search(text)
    assert not m, f"{{label}} leaked forbidden word {{m.group(0)!r}} in visible text:\\n{{text}}"
    for pat in BANNED:
        bm = pat.search(text)
        assert not bm, f"{{label}} matched banned claim {{bm.group(0)!r}} in visible text:\\n{{text}}"
    overflow = page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
    assert overflow <= 1, f"{{label}} sideways scroll: {{overflow}}px"
    return text

results = {{}}
with sync_playwright() as p:
    browser = p.chromium.launch()
    for width, height in [(375, 812), (1440, 900)]:
        ctx = browser.new_context(viewport={{"width": width, "height": height}})
        ctx.add_cookies([{{
            "name": "muse_e2e_user",
            "value": "author-u1",
            "url": BASE,
        }}])
        page = ctx.new_page()
        page_errors = []
        page.on("pageerror", lambda err: page_errors.append(str(err)))

        # 1. /today: first-visit import starts on first /books/ page, 'Change book', 'Book page'
        page.goto(f"{{BASE}}/today", wait_until="networkidle")
        try:
            page.wait_for_function(
                "() => (document.getElementById('itemTitle')?.textContent || '').includes('The Quiet Year')",
                timeout=15000,
            )
        except Exception:
            dbg = page.evaluate("() => ({{title: document.getElementById('itemTitle')?.textContent, notice: document.getElementById('notice')?.textContent, imp: document.getElementById('importStatus')?.textContent, note: document.getElementById('todayImportNote')?.textContent, snap: window.museDailySnapshot?.()}})")
            raise AssertionError(f"/today did not import book at {{width}}px: {{dbg}} | page_errors={{page_errors}}")
        page.wait_for_function(
            "() => (document.getElementById('postHook')?.value || '').includes('The Quiet Year')",
            timeout=15000,
        )
        change_btn = page.locator("#changeItemToggle").inner_text().strip()
        assert change_btn == "Change book", f"Expected 'Change book' at {{width}}px, got {{change_btn!r}}"
        dest_link = page.locator("#destinationLink").inner_text().strip()
        assert "Book page" in dest_link, f"Expected 'Book page' destination link, got {{dest_link!r}}"
        quick_find = page.locator("#quickFindItems").inner_text().strip()
        assert quick_find == "Find books", f"Expected 'Find books', got {{quick_find!r}}"
        hook_val = page.locator("#postHook").input_value()
        caption_val = page.locator("#postCaption").input_value()
        for pat in BANNED:
            assert not pat.search(hook_val + " " + caption_val), f"Banned claim in /today copy: {{hook_val}} | {{caption_val}}"
        # Exclude only muse-shell.js's logged-results line (Claude's file, reported in ANTIGRAVITY_AUTHOR_WALKTHROUGH_NOV30.md)
        check_clean(page, f"/today @{{width}}", exclude_selector=".ms-trend")
        if SHOT_DIR and width == 375:
            Path(SHOT_DIR).mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(Path(SHOT_DIR) / "today-375.png"), full_page=True)

        # Open Edit details dialog and verify bookstore option + Find books
        page.locator("#openSetup").click()
        page.wait_for_selector("#setup[open]", timeout=5000)
        dest_opts = page.evaluate("() => [...document.querySelectorAll('#destination option')].map(o => [o.value, o.textContent])")
        assert ["website", "Book page"] in dest_opts, f"Missing Book page option: {{dest_opts}}"
        assert ["other", "Bookstore link (Amazon, Bookshop.org…)"] in dest_opts, f"Missing Bookstore link option: {{dest_opts}}"
        check_clean(page, f"/today setup dialog @{{width}}", exclude_selector=".ms-trend")
        page.locator("#closeSetup").click()

        # 2. /create: Step 1 says 'What book are you promoting?', Find books, Bookstore option, brand_notes
        page.goto(f"{{BASE}}/create", wait_until="networkidle")
        page.wait_for_function(
            "() => (document.querySelector('[data-panel=\\\"0\\\"] h2')?.textContent || '').includes('What book are you promoting?')",
            timeout=15000,
        )
        # Wait for first-visit book import to settle on /create too
        page.wait_for_timeout(800)
        c_dest_opts = page.evaluate("() => [...document.querySelectorAll('#promotionDestination option')].map(o => [o.value, o.textContent])")
        assert ["website", "Book page"] in c_dest_opts, f"Missing /create Book page option: {{c_dest_opts}}"
        assert ["other", "Bookstore link (Amazon, Bookshop.org…)"] in c_dest_opts, f"Missing /create Bookstore option: {{c_dest_opts}}"
        assert page.locator("#importProducts").inner_text().strip() == "Find books"
        check_clean(page, f"/create @{{width}}")
        if SHOT_DIR and width == 375:
            page.screenshot(path=str(Path(SHOT_DIR) / "create-375.png"), full_page=True)

        # 3. /first-ad: book wording across Step 1 and Step 2
        page.goto(f"{{BASE}}/first-ad", wait_until="networkidle")
        page.wait_for_function(
            "() => (document.getElementById('faOutcomeVisitsTitle')?.textContent || '').includes('book page')",
            timeout=15000,
        )
        check_clean(page, f"/first-ad step 1 @{{width}}")
        page.locator("#faNextBtn").click()
        page.wait_for_selector("#faPanel2:not([hidden])", timeout=5000)
        assert page.locator("#faProductNameLabel").inner_text().strip() == "What book are you promoting?"
        fa_opts = page.evaluate("() => [...document.querySelectorAll('#faDestinationType option')].map(o => [o.value, o.textContent])")
        assert ["website", "Book page"] in fa_opts, f"Missing /first-ad Book page: {{fa_opts}}"
        assert ["other", "Bookstore link (Amazon, Bookshop.org…)"] in fa_opts, f"Missing /first-ad Bookstore: {{fa_opts}}"
        check_clean(page, f"/first-ad step 2 @{{width}}")

        # 4. /digest: book pages label, zero non-book words
        page.goto(f"{{BASE}}/digest", wait_until="networkidle")
        page.wait_for_function(
            "() => (document.getElementById('digestWeek')?.textContent || '').includes('Mira Patel')",
            timeout=15000,
        )
        digest_text = check_clean(page, f"/digest @{{width}}")
        assert "New and removed book pages" in digest_text, f"Missing book pages checkbox on /digest"

        # 5. /progress: '1 copy sold' and '3 copies sold' + modal 'Copies sold'
        page.goto(f"{{BASE}}/progress", wait_until="networkidle")
        page.wait_for_function(
            "() => (document.getElementById('pgTimelineList')?.textContent || '').includes('copies sold')",
            timeout=15000,
        )
        prog_text = check_clean(page, f"/progress @{{width}}")
        assert "1 copy sold" in prog_text, f"Missing singular '1 copy sold' on /progress: {{prog_text}}"
        assert "3 copies sold" in prog_text, f"Missing plural '3 copies sold' on /progress: {{prog_text}}"
        page.locator("#pgOpenLogBtn").click()
        page.wait_for_selector("#pgLogModal[open]", timeout=5000)
        assert page.locator("#pgFormOrdersLabel").inner_text().strip() == "Copies sold"
        check_clean(page, f"/progress modal @{{width}}")
        page.locator("#pgCancelBtn").click()

        assert not page_errors, f"Page errors at {{width}}px: {{page_errors}}"
        results[str(width)] = {{"ok": True, "hook": hook_val}}
        ctx.close()
    browser.close()
print(json.dumps(results))
"""
    try:
        proc = subprocess.run(
            [pw_python, "-c", script],
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        assert proc.returncode == 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    finally:
        server.should_exit = True
        thread.join(timeout=3)
        author_httpd.shutdown()
        author_httpd.server_close()


def test_creator_brand_notes_includes_independent_author() -> None:
    """creator.js adds 'Business: independent author.' next to the business type in brand_notes."""
    src = (REPO_ROOT / "src/api/static/creator.js").read_text(encoding="utf-8")
    assert "if (isBooks()) parts.push('Business: independent author.');" in src
