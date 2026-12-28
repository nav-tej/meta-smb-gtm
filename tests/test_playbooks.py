"""Playbook v2 (plan v2): six curated cells that load, stay honest about their sources, give
every draft a lineage tag, and (v2, Dec 27) ask the seller for each step in plain words.

The asks are Nav's wording and may still change, so these check rules, with one pinned example.
"""

from __future__ import annotations

import json
import re

import pytest

from src.services import playbooks

BANNED = re.compile(
    r"\b(best[\s-]?sell\w*|award[\s-]?winning|#1|guaranteed|only today|last chance)\b", re.I
)
# Words for our reviewers or about our product, never in what a seller reads (Nav, Dec 27).
REVIEWER_WORDS = re.compile(r"\b(seller|author|maker|muse|hook|preheader)s?\b|call to action", re.I)


def structures() -> list[tuple[str, playbooks.PlaybookStructure]]:
    return [(c.id, s) for c in playbooks.load_cells().values() for s in c.structures]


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
    # v2 (Dec 27): the seller-facing asks. Every cell moved together.
    assert playbooks.playbook_version() == "v2"
    assert {c.version for c in cells.values()} == {2}


def test_every_step_has_one_ask_in_the_sellers_words() -> None:
    """One ask per step, in order, in plain words a seller reads: no reviewer or product terms, no
    character counts, no dashes, short, a capital first letter and no brackets of its own."""
    found = structures()
    assert len(found) == 13
    assert sum(len(s.asks) - 1 for _, s in found) == 34  # the bracket prompts (the last is the CTA)
    for cell_id, structure in found:
        where = (cell_id, structure.id)
        assert len(structure.asks) == len(structure.steps), where
        assert len(set(structure.asks)) == len(structure.asks), where
        for ask in structure.asks:
            assert ask == ask.strip() and 1 <= len(ask) <= 80, (where, ask)
            assert ask[0].isupper(), (where, ask)
            assert not REVIEWER_WORDS.search(ask), (where, ask)
            assert not re.search(r"\d", ask), (where, ask)
            assert chr(0x2013) not in ask and chr(0x2014) not in ask, (where, ask)  # en, em
            assert "[" not in ask and "]" not in ask, (where, ask)
            assert not BANNED.search(ask), (where, ask)


def test_the_bracket_prompts_are_the_asks_and_the_last_one_is_never_asked() -> None:
    """`opening_ask` and `next_step_asks` read the asks, never the reviewers' steps. The last ask
    is the call to action: Create lists it, a draft never asks for it in brackets."""
    for cell_id, structure in structures():
        opening, later = playbooks.opening_ask(structure), playbooks.next_step_asks(structure)
        assert opening == f"[{structure.asks[0]}]", (cell_id, structure.id)
        assert later == [f"[{ask}]" for ask in structure.asks[1:-1]], (cell_id, structure.id)
        assert f"[{structure.asks[-1]}]" not in [opening, *later], (cell_id, structure.id)
    myth = next(s for c, s in structures() if (c, s.id) == ("linkedin.post.leads", "myth-reality"))
    assert playbooks.opening_ask(myth) == "[Something people in your field often believe]"


@pytest.mark.parametrize(
    "change",
    [
        "one ask too few",
        "one ask too many",
        "an empty ask",
        "an ask over 80 characters",
        "a lowercase ask",
        "an ask with brackets",
        "no asks at all",
    ],
)
def test_a_cell_with_a_bad_ask_fails_loudly(tmp_path, monkeypatch, change: str) -> None:
    cell = json.loads((playbooks.PLAYBOOK_DIR / "linkedin.post.leads.json").read_text())
    asks = cell["structures"][1]["asks"]
    if change == "one ask too few":
        asks.pop()
    elif change == "one ask too many":
        asks.append("One more line")
    elif change == "an empty ask":
        asks[1] = "   "
    elif change == "an ask over 80 characters":
        asks[1] = "What you see instead " + "and more " * 8
    elif change == "a lowercase ask":
        asks[1] = asks[1].lower()
    elif change == "an ask with brackets":
        asks[1] = "What you see instead [from your own work]"
    else:
        del cell["structures"][1]["asks"]
    (tmp_path / "linkedin.post.leads.json").write_text(json.dumps(cell))
    monkeypatch.setattr(playbooks, "PLAYBOOK_DIR", tmp_path)
    playbooks.load_cells.cache_clear()
    try:
        with pytest.raises(ValueError):
            playbooks.load_cells()
    finally:
        playbooks.load_cells.cache_clear()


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
        "playbook_version": "v2",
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
