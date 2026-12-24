"""Lifecycle previews render from fixtures without config loading, networking or delivery."""

from __future__ import annotations

import runpy
import socket
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from src.clients import email
from src.services import lifecycle_email

ROOT = Path(__file__).resolve().parents[1]


def test_offline_previews(tmp_path: Path) -> None:
    with (
        patch("src.config.load_dotenv", side_effect=AssertionError("No .env in preview")),
        patch.object(socket.socket, "connect", side_effect=AssertionError("No network")),
        patch.object(email, "send", side_effect=AssertionError("No email")),
    ):
        module = runpy.run_path(str(ROOT / "scripts/lifecycle_dry_run.py"))
        files = module["render_preview"](tmp_path)
    assert len(files) == 35
    artist = (tmp_path / "artist-week2.html").read_text()
    assert "layers and materials" in artist
    assert "Starter is $12 a month" in artist
    assert "Starter is $12 a month" not in (tmp_path / "consultant-week2.html").read_text()
    assert "4 clicks" in (tmp_path / "artist-week2.txt").read_text()
    assert (
        "Log how it did: https://lifecycle-preview.invalid/progress"
        in (tmp_path / "artist-week2.txt").read_text()
    )
    # The three campaign fixtures: the Post row follows each one's campaign, and every Day-3
    # answer link names the first post the email shows (its id and the hash of its words).
    for name, words, post_id, hook in [
        (
            "campaign-art",
            "Your campaign: Gift buyers for coffee lovers on Pinterest",
            "art-post-1",
            "The mug for slow mornings",
        ),
        (
            "campaign-consultant",
            "Your campaign: Seed-stage founders on LinkedIn",
            "svc-post-1",
            "Your first GTM hire",
        ),
        (
            "campaign-author",
            "Your campaign: Cozy mystery readers on your newsletter",
            "book-post-1",
            "Chapter one opens in a storm",
        ),
    ]:
        assert words in (tmp_path / f"{name}-week2.txt").read_text()
        pack = (tmp_path / f"{name}-week2.txt").read_text()
        if name in {"campaign-art", "campaign-consultant"}:
            assert "1 order" in pack and "1 orders" not in pack
        day3 = (tmp_path / f"{name}-day3.txt").read_text()
        assert hook in day3
        links = [line for line in day3.split("\n\n") if "/api/v1/checkin?t=" in line]
        assert len(links) == 3
        with patch.object(lifecycle_email, "get_settings", return_value=module["PREVIEW_SETTINGS"]):
            for line in links:
                token = parse_qs(urlsplit(line.partition(": ")[2]).query)["t"][0]
                payload = lifecycle_email.verify_token(token)
                assert payload["post_id"] == post_id
                assert payload["title_hash"] == lifecycle_email.title_hash(hook)
    assert "Your campaign" not in artist
    for name in [
        "artist",
        "consultant",
        "author",
        "empty",
        "campaign-art",
        "campaign-consultant",
        "campaign-author",
    ]:
        day3 = (tmp_path / f"{name}-day3.html").read_text()
        assert all(answer in day3 for answer in ["Posted", "Edited and posted", "Skipped"])
        landing = (tmp_path / f"{name}-checkin.html").read_text()
        assert 'method="post"' in landing and ">Save<" in landing
        pack = (tmp_path / f"{name}-week2.html").read_text()
        assert all(f">{row}<" in pack for row in ["Changed", "Move", "Post", "Result"])
        assert "Unsubscribe" in pack and "fictional preview only" in pack
        assert "Sarabjit" not in pack and "Ek Onkar" not in pack
