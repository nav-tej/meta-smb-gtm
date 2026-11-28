#!/usr/bin/env python3
"""Render fictional digest emails to local files. No mail, environment loading or network.

Run: python scripts/digest_dry_run.py --output outputs/digest-preview
All addresses, links and signing material are preview fixtures, never deployment settings.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.config import Settings  # noqa: E402
from src.models.intel import SitemapEntry  # noqa: E402
from src.services import digest_email  # noqa: E402

PREVIEW_SETTINGS = Settings(
    app_url="https://muse-dry-run.invalid",
    email_token_secret="public-fictional-preview-signing-material",
    email_postal_address="123 Fixture Lane, Example City, CA 00000 (fictional preview only)",
    email_reply_to="reply@example.invalid",
)
FIXTURE = Path(__file__).parent / "fixtures/digest_subscribers.json"


class FixtureStore(digest_email.SnapshotStore):
    def __init__(self, data: dict[str, Any]) -> None:
        self.data = data

    async def get(self, key: str) -> dict[str, Any] | None:
        return self.data.get(key)

    async def put(self, key: str, value: dict[str, Any]) -> None:
        self.data[key] = value


async def render_preview(output: Path) -> list[dict[str, str]]:
    """Read fixed crawl fixtures and render confirmation, weekly and pause previews."""
    fixture = json.loads(FIXTURE.read_text())
    now = datetime(2026, 11, 28, 12, tzinfo=UTC)
    store = FixtureStore(
        {
            digest_email._key(url): {
                "captured": (now - timedelta(days=7)).isoformat(),
                "entries": data["before"],
                "partial": False,
            }
            for url, data in fixture["shops"].items()
        }
    )

    async def fetch(url: str) -> list[SitemapEntry]:
        return [SitemapEntry.model_validate(entry) for entry in fixture["shops"][url]["after"]]

    reports = {
        url: await digest_email.check_shop(url, store, fetch, now) for url in fixture["shops"]
    }
    manifest = []
    for index, subscriber in enumerate(fixture["subscribers"], start=1):
        subscriber_id = subscriber["id"]
        variants = {
            "confirmation": digest_email.render_confirmation(subscriber_id, subscriber["shops"]),
            "weekly": digest_email.render_digest(
                [reports[url] for url in subscriber["shops"]], subscriber_id, "Nov 28", runs_left=3
            ),
            "paused": digest_email.render_paused_email(subscriber_id, PREVIEW_SETTINGS.app_url),
        }
        for kind, (subject, body, text) in variants.items():
            stem = f"subscriber-{index}-{kind}"
            (output / f"{stem}.html").write_text(body)
            (output / f"{stem}.txt").write_text(text)
            manifest.append(
                {
                    "kind": kind,
                    "subject": subject,
                    "html": f"{stem}.html",
                    "text": f"{stem}.txt",
                    "reply_to": PREVIEW_SETTINGS.email_reply_to,
                    "postal_address": PREVIEW_SETTINGS.email_postal_address,
                }
            )
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "outputs/digest-preview")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    # Guard even accidental future network/send calls; never inspect ambient deployment keys.
    with (
        patch.object(digest_email, "get_settings", return_value=PREVIEW_SETTINGS),
        patch.object(
            digest_email.email, "send", side_effect=RuntimeError("Dry run cannot send mail")
        ),
        patch("socket.socket.connect", side_effect=RuntimeError("Dry run cannot use network")),
        patch("socket.socket.connect_ex", side_effect=RuntimeError("Dry run cannot use network")),
        patch("socket.getaddrinfo", side_effect=RuntimeError("Dry run cannot resolve hosts")),
    ):
        manifest = asyncio.run(render_preview(args.output))
    print(f"Rendered {len(manifest)} fictional email previews in {args.output.resolve()}; sent 0")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
