"""Lifecycle previews render from fixtures without config loading, networking or delivery."""

from __future__ import annotations

import runpy
import socket
from pathlib import Path
from unittest.mock import patch

from src.clients import email

ROOT = Path(__file__).resolve().parents[1]


def test_offline_previews(tmp_path: Path) -> None:
    with (
        patch("src.config.load_dotenv", side_effect=AssertionError("No .env in preview")),
        patch.object(socket.socket, "connect", side_effect=AssertionError("No network")),
        patch.object(email, "send", side_effect=AssertionError("No email")),
    ):
        module = runpy.run_path(str(ROOT / "scripts/lifecycle_dry_run.py"))
        files = module["render_preview"](tmp_path)
    assert len(files) == 20
    artist = (tmp_path / "artist-week2.html").read_text()
    assert "layers and materials" in artist
    assert "Starter is $12 a month" in artist
    assert "Starter is $12 a month" not in (tmp_path / "consultant-week2.html").read_text()
    for name in ["artist", "consultant", "author", "empty"]:
        day3 = (tmp_path / f"{name}-day3.html").read_text()
        assert all(answer in day3 for answer in ["Posted", "Edited and posted", "Skipped"])
        landing = (tmp_path / f"{name}-checkin.html").read_text()
        assert 'method="post"' in landing and ">Save<" in landing
        pack = (tmp_path / f"{name}-week2.html").read_text()
        assert all(f">{row}<" in pack for row in ["Changed", "Move", "Post", "Result"])
        assert "Unsubscribe" in pack and "fictional preview only" in pack
        assert "Sarabjit" not in pack and "Ek Onkar" not in pack
