"""Legal accuracy tests: processor drift guard and local browser layout/footer check.

Pins the third-party processors named in `src/api/static/legal/privacy.html` against the
integrations actually present in `src/`, verifies key factual disclosures across all three
legal pages, and checks in local Chromium at 375 and 1440 px that every legal page and every
page footer legal link loads cleanly with no sideways overflow.
"""

from __future__ import annotations

import re
import socket
import subprocess
import threading
import time
from pathlib import Path

import pytest
import uvicorn

from src.api.main import app
from tests.test_api_calls_per_page_e2e import _find_playwright_python

REPO_ROOT = Path(__file__).resolve().parents[1]
LEGAL_DIR = REPO_ROOT / "src/api/static/legal"

# Each integration detected in the codebase mapped to the processor name required in the
# "Service providers we rely on" section of privacy.html.
CODE_PROCESSORS: dict[str, tuple[str, str]] = {
    "Supabase": ("src/clients/supabase.py", "supabase"),
    "Stripe": ("src/api/billing.py", "stripe"),
    "Google": ("src/services/accounts.py", "accounts.google.com"),
    "YouTube": ("src/clients/youtube.py", "www.googleapis.com/youtube/v3"),
    "PostHog": ("src/clients/posthog.py", "posthog"),
    "Resend": ("src/clients/email.py", "api.resend.com"),
    "Vercel": ("src/config.py", "VERCEL"),
    "Meta": ("src/clients/meta.py", "api.meta.ai"),
}


def _service_providers_section(privacy_html: str) -> str:
    match = re.search(
        r"<h2>2\.\s*Service providers we rely on</h2>(.*?)<h2>3\.",
        privacy_html,
        flags=re.DOTALL,
    )
    assert match is not None, "Could not locate Section 2 (Service providers) in privacy.html"
    return match.group(1)


def test_privacy_policy_names_every_code_processor() -> None:
    """Every third-party processor used in code must be disclosed in privacy.html Section 2."""
    privacy_html = (LEGAL_DIR / "privacy.html").read_text(encoding="utf-8")
    providers_section = _service_providers_section(privacy_html)

    for processor, (rel_path, code_marker) in CODE_PROCESSORS.items():
        source = (REPO_ROOT / rel_path).read_text(encoding="utf-8")
        assert code_marker in source, (
            f"Expected code marker {code_marker!r} in {rel_path}; update CODE_PROCESSORS if removed"
        )
        assert f"<strong>{processor}" in providers_section, (
            f"Processor {processor!r} is used in {rel_path} but missing from "
            "privacy.html Section 2 (Service providers we rely on)"
        )

    # Also ensure Meta Ad Library API and YouTube oEmbed are reflected alongside Meta & Google.
    assert "Ad Library" in providers_section
    assert "YouTube" in providers_section


def test_legal_pages_factual_disclosures_and_no_em_dashes() -> None:
    """Pin key factual disclosures verified against the codebase and forbid em-dashes."""
    privacy = (LEGAL_DIR / "privacy.html").read_text(encoding="utf-8")
    terms = (LEGAL_DIR / "terms.html").read_text(encoding="utf-8")
    refunds = (LEGAL_DIR / "refunds.html").read_text(encoding="utf-8")

    updated = {
        "privacy": "December 31, 2026",
        "terms": "November 28, 2026",
        "refunds": "November 28, 2026",
    }
    for name, html in (("privacy", privacy), ("terms", terms), ("refunds", refunds)):
        assert "—" not in html, f"Unexpected em-dash in {name}.html"
        assert f"Last updated {updated[name]}." in html, name

    # Privacy: auth cookies, workspace caps, /tmp caches, cookieless Europe, legal basis.
    for token in (
        "muse_access",
        "muse_refresh",
        "muse_signup",
        "muse_oauth_state",
        "3 MB",
        "12 saved competitor briefs",
        "/tmp",
        "without cookies or device storage",
        "Turn off analytics",
        "Legal basis and where data is processed",
        "United States",
        # Retention (Nav, Nov 28): kept while the account is open, deleted on request.
        "for as long as your account is open",
        "until you ask us to delete them",
        "We complete deletion requests within 30 days.",
        # Go-live wording (Nav approved the exact text, Dec 31).
        "your voice settings, what we’ve learned from your posts and results",
        "Setup check-in and weekly plan emails:",
        "removing a site stops its checks and deletes them",
        "On paid plans, we also send those changes and the results you logged",
        "weekly site checks",
        "setup check-ins and weekly plan emails",
    ):
        assert token in privacy, f"Missing factual disclosure {token!r} in privacy.html"

    # Refunds & Terms: Manage subscription self-serve cancel + automatic run restoration.
    assert "automatically restored" in refunds
    assert "20 minutes" in refunds
    assert "Account, Manage subscription" in refunds
    assert "Account, Manage subscription" in terms
    assert "request account deletion by emailing" in terms


@pytest.fixture
def legal_local_server(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.setenv("META_MODEL_API_KEY", "")
    monkeypatch.setenv("DEMO_KEY", "")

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
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(timeout=5)


def test_legal_pages_and_footer_links_load_cleanly_e2e(legal_local_server: str) -> None:
    """Every legal page renders with zero overflow at 375/1440 px and footer links resolve."""
    python_bin = _find_playwright_python()
    if not python_bin:
        pytest.skip("Playwright runtime not installed")

    script = f"""
from playwright.sync_api import sync_playwright

BASE = {legal_local_server!r}
LEGAL_PAGES = [
    ("/static/legal/terms.html", "Terms of Service"),
    ("/static/legal/privacy.html", "Privacy Policy"),
    ("/static/legal/refunds.html", "Cancellation & Refund Policy"),
]
APP_PAGES_WITH_FOOTER = ["/", "/today", "/create", "/digest"]

with sync_playwright() as p:
    browser = p.chromium.launch()
    try:
        for width in (375, 1440):
            ctx = browser.new_context(viewport={{"width": width, "height": 900}})
            page = ctx.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))

            for path, heading in LEGAL_PAGES:
                resp = page.goto(BASE + path, wait_until="networkidle", timeout=20000)
                assert resp is not None and resp.status == 200, (path, resp and resp.status)
                h1 = page.locator("h1").inner_text()
                assert h1 == heading, (path, h1)
                sw, iw = page.evaluate(
                    "[document.documentElement.scrollWidth, window.innerWidth]"
                )
                assert sw <= iw + 1, f"{{path}}@{{width}} overflow: {{sw}} > {{iw}}"

            if width == 1440:
                checked_hrefs = set()
                for app_path in APP_PAGES_WITH_FOOTER:
                    resp = page.goto(BASE + app_path, wait_until="domcontentloaded", timeout=20000)
                    assert resp is not None and resp.status == 200, app_path
                    hrefs = page.locator("footer a").evaluate_all(
                        "els => els.map(e => e.getAttribute('href') || '')"
                        ".filter(h => h.startsWith('/static/legal/'))"
                    )
                    assert len(hrefs) == 3, (app_path, hrefs)
                    for href in hrefs:
                        checked_hrefs.add(href)
                for href in sorted(checked_hrefs):
                    r = page.goto(BASE + href, wait_until="domcontentloaded", timeout=20000)
                    assert r is not None and r.status == 200, (href, r and r.status)

            assert not errors, f"Page errors at {{width}}: {{errors}}"
            ctx.close()
    finally:
        browser.close()
print("LEGAL_BROWSER_OK")
"""
    proc = subprocess.run(
        [python_bin, "-c", script],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert proc.returncode == 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    assert "LEGAL_BROWSER_OK" in proc.stdout
