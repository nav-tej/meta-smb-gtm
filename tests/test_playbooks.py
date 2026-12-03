"""Playbook v1 (plan v2): six curated cells that load, stay honest about their sources, and give
every draft a lineage tag."""

from __future__ import annotations

import json
import re

import pytest

from src.services import playbooks

BANNED = re.compile(
    r"\b(best[\s-]?sell\w*|award[\s-]?winning|#1|guaranteed|only today|last chance)\b", re.I
)


def test_six_v1_cells_load_and_cover_the_three_first_kinds() -> None:
    cells = playbooks.load_cells()
    assert set(cells) == {
        "instagram.feed.sales",
        "pinterest.pin.sales",
        "email.newsletter.readers",
        "instagram.feed.readers",
        "linkedin.post.leads",
        "google_business.post.local",
    }
    for kind in ("art", "books", "services"):
        assert len(playbooks.cells_for(kind)) >= 2, kind
    assert playbooks.playbook_version() == "v1"


def test_cells_cite_sources_and_examples_make_no_banned_claims() -> None:
    for cell in playbooks.load_cells().values():
        assert all(str(s.url).startswith("https://") for s in cell.sources), cell.id
        structure_ids = {s.id for s in cell.structures}
        for example in cell.examples:
            assert example.structure in structure_ids, (cell.id, example.structure)
            assert not BANNED.search(example.skeleton), (cell.id, example.skeleton)
        for cta in cell.cta:
            assert not BANNED.search(cta.text), (cell.id, cta.text)


def test_find_cell_prefers_the_sellers_kind() -> None:
    assert playbooks.find_cell("instagram", "readers", "books").id == "instagram.feed.readers"
    assert playbooks.find_cell("instagram", "sales", "art").id == "instagram.feed.sales"
    assert playbooks.find_cell("tiktok", "sales", "art") is None


def test_lineage_tag_has_the_five_fields_and_rejects_unknown_structures() -> None:
    cell = playbooks.find_cell("linkedin", "leads", "services")
    tag = playbooks.lineage_tag(cell, "problem-change-lesson", "muse-spark-1.3")
    assert tag == {
        "playbook_version": "v1",
        "prompt_version": playbooks.PROMPT_VERSION,
        "cell_id": "linkedin.post.leads",
        "variant_id": "problem-change-lesson",
        "model_id": "muse-spark-1.3",
    }
    with pytest.raises(ValueError):
        playbooks.lineage_tag(cell, "made-up", "muse-spark-1.3")


def test_a_malformed_cell_fails_loudly(tmp_path, monkeypatch) -> None:
    good = json.loads((playbooks.PLAYBOOK_DIR / "linkedin.post.leads.json").read_text())
    good["structures"] = good["structures"][:1]  # fewer than two structures
    (tmp_path / "linkedin.post.leads.json").write_text(json.dumps(good))
    monkeypatch.setattr(playbooks, "PLAYBOOK_DIR", tmp_path)
    playbooks.load_cells.cache_clear()
    try:
        with pytest.raises(ValueError):
            playbooks.load_cells()
    finally:
        playbooks.load_cells.cache_clear()


def test_playbooks_ship_with_the_deployment() -> None:
    vercel = json.loads((playbooks.PLAYBOOK_DIR.parents[1] / "vercel.json").read_text())
    include = json.dumps(vercel)
    assert "data/playbooks" in include, "data/playbooks must be in vercel.json includeFiles"
