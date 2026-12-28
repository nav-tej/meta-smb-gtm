"""The curated channel playbook (plan v2, playbook v2): strategy, calls to action, lengths and
structures per channel x format x goal, with the kinds of seller each cell fits. Since v2 (Dec 27)
every structure step has a seller-facing ask beside the reviewers' step (``CHANGELOG.md``).

Cells live in ``data/playbooks/*.json`` and change only through reviewed PRs; nothing here learns.
Every draft built from a cell records ``lineage_tag(...)`` so outcomes can be traced to the cell,
structure and version later.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, HttpUrl, model_validator

PLAYBOOK_DIR = Path(__file__).resolve().parents[2] / "data" / "playbooks"
PROMPT_VERSION = "posts-v1"
ASK_MAX_CHARS = 80


class PlaybookCTA(BaseModel):
    id: str = Field(min_length=1, max_length=40)
    text: str = Field(min_length=1, max_length=160)
    when: str = Field(min_length=1, max_length=200)


class PlaybookStructure(BaseModel):
    id: str = Field(min_length=1, max_length=60)
    name: str = Field(min_length=1, max_length=80)
    # The reviewers' words: the paid model and the lineage tag read these.
    steps: list[str] = Field(min_length=2, max_length=8)
    # What the seller sees for each step, in the same order (playbook v2, Dec 27). Create asks
    # with them in brackets and lists them in the campaign guide.
    asks: list[str]

    @model_validator(mode="after")
    def _one_seller_ask_per_step(self) -> PlaybookStructure:
        if len(self.asks) != len(self.steps):
            raise ValueError(f"{self.id}: {len(self.asks)} asks for {len(self.steps)} steps")
        for ask in self.asks:
            text = ask.strip()
            if not 1 <= len(text) <= ASK_MAX_CHARS:
                raise ValueError(f"{self.id}: an ask must be 1 to {ASK_MAX_CHARS} characters")
            if not text[0].isupper():
                raise ValueError(f"{self.id}: an ask starts with a capital letter: {text!r}")
            if "[" in text or "]" in text:
                raise ValueError(f"{self.id}: Create adds the brackets, not the ask: {text!r}")
        return self


class PlaybookExample(BaseModel):
    structure: str
    skeleton: str = Field(min_length=1, max_length=400)


class PlaybookSource(BaseModel):
    label: str = Field(min_length=1, max_length=240)
    url: HttpUrl
    confidence: Literal["official", "secondary", "unverified"]


class PlaybookCell(BaseModel):
    id: str
    channel: str
    format: str
    goal: Literal["sales", "leads", "audience", "readers", "subscribers", "sponsors", "local"]
    kinds: list[str] = Field(min_length=1)
    version: int = Field(ge=1)
    reviewed_at: str
    confidence: str
    strategy: str = Field(min_length=1, max_length=300)
    length: dict[str, object]
    hard_limits: dict[str, object]
    cta: list[PlaybookCTA] = Field(min_length=1)
    structures: list[PlaybookStructure] = Field(min_length=2)
    style: list[str]
    avoid: list[str] = Field(min_length=1)
    examples: list[PlaybookExample] = Field(min_length=1)
    sources: list[PlaybookSource] = Field(min_length=1)


@lru_cache(maxsize=1)
def load_cells() -> dict[str, PlaybookCell]:
    """Every curated cell by id; raises on a malformed or duplicate cell."""
    cells: dict[str, PlaybookCell] = {}
    for path in sorted(PLAYBOOK_DIR.glob("*.json")):
        cell = PlaybookCell.model_validate(json.loads(path.read_text(encoding="utf-8")))
        if cell.id in cells:
            raise ValueError(f"duplicate playbook cell {cell.id}")
        if path.name != f"{cell.channel}.{cell.format}.{cell.goal}.json":
            raise ValueError(f"{path.name} does not match its cell id {cell.id}")
        cells[cell.id] = cell
    return cells


def playbook_version() -> str:
    """One version for the whole curated set: the highest cell version."""
    return f"v{max((c.version for c in load_cells().values()), default=0)}"


def find_cell(channel: str, goal: str, kind: str | None = None) -> PlaybookCell | None:
    """The cell for a channel and goal, preferring one written for this kind of seller."""
    matches = [c for c in load_cells().values() if c.channel == channel and c.goal == goal]
    if kind:
        for cell in matches:
            if kind in cell.kinds:
                return cell
    return matches[0] if matches else None


def cells_for(kind: str) -> list[PlaybookCell]:
    """Cells written for a kind of seller (e.g. the two main channels of an artist)."""
    return [c for c in load_cells().values() if kind in c.kinds]


def default_cta(cell: PlaybookCell) -> PlaybookCTA:
    """The call to action the cell's review marks as the default. Every other one holds only when
    a fact we may not have is true (a booking link, a phone number, commissions, readers who have
    the book), so a draft built without a model call never picks one on its own."""
    return next(
        (c for c in cell.cta if c.when.strip().casefold().startswith("default")), cell.cta[0]
    )


def opening_ask(structure: PlaybookStructure) -> str:
    """The structure's first step in brackets, for the seller to fill in: "hook: a belief in the
    field" reads "[A belief in the field]". Only the cell's own reviewed words, never a claim."""
    step = re.sub(r"(?i)^hook:\s*", "", structure.steps[0].strip())
    return f"[{step[:1].upper()}{step[1:]}]" if step else ""


def next_step_asks(structure: PlaybookStructure) -> list[str]:
    """The structure's steps after the opening, each in brackets for the seller to fill in, the
    next step first: "description: why this piece fits it" reads "[Description: why this piece
    fits it]". The last step is left out: in every reviewed structure it is the call to action,
    button or link, which a draft carries on its own. Only the cell's own reviewed words, never a
    claim."""
    steps = (step.strip() for step in structure.steps[1:-1])
    return [f"[{step[:1].upper()}{step[1:]}]" for step in steps if step]


def lineage_tag(cell: PlaybookCell, structure_id: str, model_id: str) -> dict[str, str]:
    """The five fields every draft records (plan v2: built from day one)."""
    if structure_id not in {s.id for s in cell.structures}:
        raise ValueError(f"{structure_id} is not a structure of {cell.id}")
    return {
        "playbook_version": playbook_version(),
        "prompt_version": PROMPT_VERSION,
        "cell_id": cell.id,
        "variant_id": structure_id,
        "model_id": model_id,
    }
