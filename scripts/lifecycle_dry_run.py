#!/usr/bin/env python3
"""Render fictional lifecycle emails and confirmation pages offline, never send.

Usage: python scripts/lifecycle_dry_run.py --output outputs/lifecycle-preview
No deployment settings or .env files are loaded. Signing material is public fixture data.
The `campaign-*` previews read the synthetic campaign fixtures in tests/fixtures/campaigns/.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.config import Settings  # noqa: E402
from src.services import digest_email, lifecycle_email, weekly_plan_email  # noqa: E402

FIXTURE = Path(__file__).parent / "fixtures/lifecycle_workspaces.json"
CAMPAIGN_FIXTURES = ROOT / "tests/fixtures/campaigns"
PREVIEW_SETTINGS = Settings(
    lifecycle_email_enabled=True,
    email_link_secret="public-fictional-lifecycle-preview-material",
    app_url="https://lifecycle-preview.invalid",
    email_postal_address="123 Fixture Lane, Example City (fictional preview only)",
    email_reply_to="reply@example.invalid",
)


def fixture_document(fixture: dict[str, Any]) -> dict[str, Any]:
    """A fixture's workspace: inline, or one of the campaign fixtures (never copied here)."""
    if "document_file" not in fixture:
        return fixture["document"]
    path = (ROOT / fixture["document_file"]).resolve()
    if not path.is_relative_to(CAMPAIGN_FIXTURES.resolve()):
        raise ValueError("Preview workspaces come from tests/fixtures/campaigns only.")
    return json.loads(path.read_text())


def render_preview(output: Path) -> list[str]:
    """Render fixed fixture HTML/text only; never start the delivery job or load settings."""
    output.mkdir(parents=True, exist_ok=True)
    paths: list[str] = []
    now = datetime.now(UTC)
    with (
        patch.object(lifecycle_email, "get_settings", return_value=PREVIEW_SETTINGS),
        patch.object(weekly_plan_email, "get_settings", return_value=PREVIEW_SETTINGS),
        patch.object(digest_email, "get_settings", return_value=PREVIEW_SETTINGS),
    ):
        for fixture in json.loads(FIXTURE.read_text()):
            slug, user_id = fixture["slug"], fixture["user_id"]
            document = fixture_document(fixture)
            for kind, rendered in (
                ("day3", lifecycle_email.render_day3(user_id, document, now=now)),
                (
                    "week2",
                    lifecycle_email.render_week2(
                        user_id, document, free_account=fixture["free_account"], now=now
                    ),
                ),
            ):
                subject, html, plain = rendered
                for suffix, content in (("html", html), ("txt", subject + "\n\n" + plain)):
                    path = output / f"{slug}-{kind}.{suffix}"
                    path.write_text(content)
                    paths.append(str(path))
            token = lifecycle_email.sign_token(user_id, "day3_checkin", "posted", now=now)
            page = output / f"{slug}-checkin.html"
            page.write_text(lifecycle_email.render_checkin(token))
            paths.append(str(page))
    (output / "manifest.json").write_text(
        json.dumps({"preview_only": True, "files": paths}, indent=2)
    )
    return paths


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "outputs/lifecycle-preview")
    args = parser.parse_args()
    paths = render_preview(args.output)
    print(f"Rendered {len(paths)} preview files; no email sent.")


if __name__ == "__main__":
    main()
