"""Server follow-ups (Dec 24) to PRs #71, #73 and #74.

1. The campaign's next change judges the latest result by the count its seller was asked for
   (`result_goal_count(result, primary_count(onboarding))`), and names that count in the Results
   page's words: an author whose goal is readers answers "How many copies sold?" and is judged
   by it, instead of being told we have no numbers.
2. A title credits a post with a result only when the post went out before the result was
   logged. A post marked posted without a readable `posted_at` is credited by its own link only.
3. A draft never repeats previously used copy. Each step without a suitable line shows
   the structure's own prompt. Saved research stays separate from the draft's wording.

Synthetic fixtures in tests/fixtures/campaigns/ (an art shop on Pinterest, a consultant on
LinkedIn, an author's newsletter). No network, no model call. Report:
docs/launch/CLAUDE_SERVER_FOLLOWUPS_DEC24.md.
"""

from __future__ import annotations

import copy
import json
import re
from collections.abc import Iterator
from datetime import UTC, datetime
from itertools import permutations
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from src.api.main import app
from src.models.campaigns import NextChange
from src.services import campaigns as service
from src.services import playbooks
from src.services.accounts import AccountSession

FIXTURES = Path(__file__).parent / "fixtures" / "campaigns"
NOW = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)
# Past every review window at NOW (a newsletter's 7 days included), after the posts were written.
POSTED = "2026-12-01T15:00:00+00:00"
OWNER = "00000000-0000-4000-8000-0000000d24a1"
HEADERS = {"Origin": "http://localhost", "X-Muse-Owner": OWNER}
CAMPAIGN = {"art": "cmp_a1b2c3d4e5f6", "services": "cmp_b1c2d3e4f5a6", "author": "cmp_d1e2f3a4b5c6"}
KEEP_WORKED = "What worked in this post"
REPEAT_CHANGE = "One thing, like the opening line or the photo"


def fixture(name: str) -> dict[str, Any]:
    return json.loads((FIXTURES / f"{name}.json").read_text())


def typed(**counts: Any) -> dict[str, Any]:
    return {"measured": list(counts), "status": "reported", **counts}


# ---------- 1. the count a result is judged by ----------


def seller(name: str, goal: str | None, result: dict[str, Any] | None) -> dict[str, Any]:
    """The fixture with only its first post posted (at POSTED) and `result` logged for it."""
    doc = fixture(name)
    if goal is None:
        doc["onboarding"].pop("goal", None)
    else:
        doc["onboarding"]["goal"] = goal
    first, *rest = service.research(doc)["first_posts"]
    for post in rest:
        post.update(posted=False, posted_at=None)
    first.update(posted=True, posted_at=POSTED)
    doc["outcomes"] = []
    if result is not None:
        doc["outcomes"].append(
            {
                "id": "out-followups-1",
                "title": "Synthetic post",
                "date": "2026-12-04",
                "channel": first["channel"],
                "post_id": first["id"],
                "created_at": "2026-12-04T18:00:00+00:00",
                **result,
            }
        )
    return doc


def change(doc: dict[str, Any]) -> NextChange:
    campaign = next(c for c in service.campaigns(doc) if c.status == "active")
    return service.view(campaign, doc, research_live=True, now=NOW).next_change


@pytest.mark.parametrize(
    ("result", "kind", "why", "to_change"),
    [
        (typed(orders=3), "repeat_with_one_change", "3 copies sold.", REPEAT_CHANGE),
        (typed(orders=1, clicks=7), "repeat_with_one_change", "1 copy sold.", REPEAT_CHANGE),
        (
            typed(clicks=12, orders=0),
            "check_path",
            "12 people clicked and nobody bought a copy.",
            "Check the link, form or checkout on a phone",
        ),
        (
            typed(orders=0),
            "measure_next_time",
            "Nobody bought a copy, but we don't know how many clicked.",
            "Count copies sold on your next post",
        ),
        (
            typed(clicks=0, orders=0),
            "measure_next_time",
            "Nobody clicked and nobody bought a copy, but we don't know how many people saw it.",
            service.COUNT_REACH,
        ),
        (
            typed(reach=300, clicks=9),
            "measure_next_time",
            "300 people saw it and 9 people clicked, but we don't know how many copies sold.",
            "Count copies sold on your next post",
        ),
        # A legacy result's numbers above 0 decide, as for every seller.
        ({"orders": 2, "reach": 0}, "repeat_with_one_change", "2 copies sold.", REPEAT_CHANGE),
    ],
)
def test_the_author_is_judged_by_the_copies_sold_they_were_asked_for(
    result: dict[str, Any], kind: str, why: str, to_change: str
) -> None:
    """The author's goal is readers, which has no single count: the Results page asks "How many
    copies sold?" and saves the answer as orders. Before Dec 24 the next change read the goal
    alone and answered every one of these with "We don't have the numbers to judge"."""
    got = change(seller("author", "readers", result))
    assert (got.kind, got.why, got.change) == (kind, why, to_change)


def test_the_stored_count_wins_over_todays_goal() -> None:
    """A result keeps the question it answered (`primary_metric`): changing the goal later never
    re-judges it. Advice about the next post names the count the page asks for now."""
    art = seller("art", "sales", {**typed(signups=3), "primary_metric": "signups"})
    assert change(art) == NextChange(
        kind="repeat_with_one_change",
        why="3 people signed up.",
        keep=KEEP_WORKED,
        change=REPEAT_CHANGE,
    )
    author = seller("author", "subscribers", {**typed(orders=2), "primary_metric": "orders"})
    assert change(author).why == "2 copies sold."
    # Logged when the goal was subscribers; the goal is sales now. The why is about the last
    # post (signups), the change about the next one (orders).
    moved = change(seller("art", "sales", {**typed(clicks=12), "primary_metric": "signups"}))
    assert (moved.why, moved.change) == (
        "12 people clicked, but we don't know how many signed up.",
        "Count orders on your next post",
    )
    # Bookings follow the stored count too: they decide for a result logged as inquiries...
    asked = seller(
        "services", "sales", {**typed(clicks=4, bookings=0), "primary_metric": "inquiries"}
    )
    assert (change(asked).kind, change(asked).why) == (
        "check_path",
        "4 people clicked and nobody booked.",
    )
    # ...and for none logged as orders, even though the consultant's goal is leads today.
    ordered = seller(
        "services", "leads", {**typed(clicks=4, bookings=0), "primary_metric": "orders"}
    )
    assert (change(ordered).why, change(ordered).change) == (
        "4 people clicked, but we don't know how many ordered.",
        "Count inquiries on your next post",
    )
    # A stored value that isn't a count reads as none: today's question decides.
    for bad in ("bookings", "qualified_inquiries", ["orders"], 3):
        row = {**typed(inquiries=2), "primary_metric": bad}
        assert change(seller("services", "leads", row)).why == "It brought in 2 inquiries.", bad


ASKED_NOW = [
    ("art", "sales", "Count orders on your next post"),
    ("art", "readers", "Count orders on your next post"),
    ("art", None, "Count orders on your next post"),
    ("services", "leads", "Count inquiries on your next post"),
    ("services", "audience", "Count inquiries on your next post"),
    ("services", None, "Count inquiries on your next post"),
    ("author", "readers", "Count copies sold on your next post"),
    ("author", "sales", "Count copies sold on your next post"),
    ("author", None, "Count copies sold on your next post"),
    ("author", "subscribers", "Count new signups on your next post"),
]


@pytest.mark.parametrize(("name", "goal", "advice"), ASKED_NOW)
def test_without_numbers_we_ask_for_the_count_the_page_asks_for(
    name: str, goal: str | None, advice: str
) -> None:
    """No result, or "I don't know", leaves nothing to judge: the change names the question the
    Results page will ask (`primary_count`), never "choose one number". A stamp on the "I don't
    know" result doesn't matter: the advice is about the next post."""
    missing = change(seller(name, goal, None))
    assert (missing.kind, missing.why, missing.change) == (
        "measure_next_time",
        service.NO_RESULT_WHY,
        advice,
    )
    for stamp in (None, "signups", "inquiries"):
        unknown = {"measured": [], "status": "unknown", "primary_metric": stamp}
        got = change(seller(name, goal, unknown))
        assert (got.kind, got.why, got.change) == ("measure_next_time", service.UNKNOWN_WHY, advice)


def serve(monkeypatch: pytest.MonkeyPatch, doc: dict[str, Any]) -> dict[str, Any]:
    """`doc` behind POST /api/v1/outcomes and GET /api/v1/campaigns, with version-checked saves."""
    state: dict[str, Any] = {"doc": doc, "version": 7}

    async def resolve(*_args: Any, **_kwargs: Any) -> AccountSession:
        return AccountSession(OWNER, "author@example.test", True, "tok", None)

    async def load(_account: AccountSession) -> dict[str, Any]:
        return {"document": copy.deepcopy(state["doc"]), "version": state["version"]}

    async def save(_account, document, expected_version=None, expected_owner=None, **_kw):
        assert expected_version == state["version"] and expected_owner == OWNER
        state["doc"] = copy.deepcopy(document)
        state["version"] += 1
        return {"version": state["version"], "document": document, "owner_id": OWNER}

    async def free_plan(_account: Any) -> float:
        return 0.0

    for target in ("src.api.outcomes", "src.api.campaigns"):
        monkeypatch.setattr(f"{target}.resolve_account", resolve)
    monkeypatch.setattr("src.api.campaigns.load_workspace", load)
    monkeypatch.setattr("src.services.outcomes.load_workspace", load)
    monkeypatch.setattr("src.services.outcomes.save_workspace", save)
    monkeypatch.setattr("src.api.outcomes._get_account_plan_cost", free_plan)
    return state


@pytest.fixture
def author_store(monkeypatch: pytest.MonkeyPatch) -> Iterator[dict[str, Any]]:
    """The author's workspace, its first newsletter posted and nothing logged yet."""
    yield serve(monkeypatch, seller("author", "readers", None))


def test_an_author_who_logs_copies_sold_gets_a_next_change_about_them(author_store) -> None:
    """The brief's case end to end: the page asks "How many copies sold?", sends orders, the
    server stamps `primary_metric: orders`, and the campaign's next change reads it."""
    link = {"post_id": "book-post-1", "campaign_id": CAMPAIGN["author"]}
    with TestClient(app) as client:
        saved = client.post(
            "/api/v1/outcomes",
            json={
                "title": "The Cedar Lighthouse Mystery",
                "channel": "email",
                **typed(orders=4),
                **link,
            },
            headers=HEADERS,
        )
        assert saved.status_code == 200, saved.text
        assert saved.json()["outcome"]["primary_metric"] == "orders"
        listed = client.get("/api/v1/campaigns", headers={"X-Muse-Owner": OWNER}).json()
    view = next(c for c in listed["campaigns"] if c["campaign"]["id"] == CAMPAIGN["author"])
    assert view["next_change"] == {
        "kind": "repeat_with_one_change",
        "why": "4 copies sold.",
        "keep": KEEP_WORKED,
        "change": REPEAT_CHANGE,
        "check_after": None,
    }


def test_every_new_sentence_follows_the_copy_rules() -> None:
    cases = [
        ("author", "readers", typed(orders=0)),
        ("author", "readers", typed(clicks=12, orders=0)),
        ("author", "readers", typed(orders=3)),
        ("author", "readers", typed(clicks=0, orders=0)),
        ("author", None, None),
        ("services", None, typed(clicks=4, bookings=0)),
        ("services", "audience", typed(inquiries=2)),
        ("art", "sales", {**typed(clicks=12), "primary_metric": "signups"}),
    ]
    for name, goal, result in cases:
        got = change(seller(name, goal, result))
        for text in (got.why, got.keep, got.change):
            assert text and "Muse" not in text and chr(0x2014) not in text, (name, text)
            assert "goal yet" not in text and "Choose one number" not in text, (name, text)
        counts = {int(v) for v in (result or {}).values() if isinstance(v, int)}
        said = {int(n.replace(",", "")) for n in re.findall(r"\d[\d,]*", got.why)}
        assert said <= counts, (name, got.why)


# ---------- 2. a title credits only a post that went out before the result ----------

TITLE = "Speckled stoneware mug"
LOGGED_AT = "2026-12-06T10:00:00+00:00"


def setup_post(**fields: Any) -> dict[str, Any]:
    """A setup draft marked posted on Pinterest; its posting time comes from `fields`."""
    return {"id": "p1", "offer_ref": TITLE, "channel": "pinterest", "posted": True, **fields}


def title_only(**fields: Any) -> dict[str, Any]:
    """A result saved without its link, logged at LOGGED_AT unless `fields` say otherwise."""
    return {"title": TITLE, "channel": "pinterest", "created_at": LOGGED_AT, **fields}


@pytest.mark.parametrize("posted_at", ["missing", None, "", "  ", "not a date", 20261205, ["x"]])
def test_a_post_without_a_readable_posting_time_is_never_credited_by_title(posted_at: Any) -> None:
    """Decision: a missing posting time means we don't know the post went out before the result
    was logged, so the title can't credit it (before Dec 24 it skipped the time check)."""
    post = setup_post() if posted_at == "missing" else setup_post(posted_at=posted_at)
    assert service.logged_posts([post], [title_only()]) == {}


def test_a_title_credits_only_a_post_that_went_out_before_the_result() -> None:
    result = title_only()
    before = setup_post(posted_at="2026-12-05T10:00:00+00:00")
    assert service.logged_posts([before], [result]) == {"p1": result}
    # The same instant counts; a minute after doesn't.
    assert set(service.logged_posts([setup_post(posted_at=LOGGED_AT)], [result])) == {"p1"}
    assert service.logged_posts([setup_post(posted_at="2026-12-06T10:01:00+00:00")], [result]) == {}
    # A post without a time is passed over for the next one that went out before.
    timeless = setup_post()
    later = {**before, "id": "p2"}
    assert service.logged_posts([timeless, later], [result]) == {"p2": result}


@pytest.mark.parametrize("created_at", ["missing", None, "", "yesterday", 5])
def test_a_result_without_a_readable_logging_time_is_never_credited_by_title(
    created_at: Any,
) -> None:
    result = title_only()
    if created_at == "missing":
        result.pop("created_at")
    else:
        result["created_at"] = created_at
    assert service.logged_posts([setup_post(posted_at="2026-12-05T10:00:00+00:00")], [result]) == {}


def test_its_own_link_still_credits_a_post_without_a_posting_time() -> None:
    """Decision: a link is the seller's own statement, checked against their records when it was
    saved, so a post marked posted without a time keeps the result that names it."""
    linked = title_only(post_id="p1")
    assert service.logged_posts([setup_post()], [linked]) == {"p1": linked}
    unstamped = title_only(post_id="p1", created_at=None)
    assert service.logged_posts([setup_post()], [unstamped]) == {"p1": unstamped}


def art_with_a_timeless_post() -> dict[str, Any]:
    """The art fixture (post 1 posted with its own result) with post 2 marked posted and no
    posting time saved, as page-written research can hold it."""
    doc = fixture("art")
    second = service.research(doc)["first_posts"][1]
    second["posted"] = True
    second.pop("posted_at", None)
    return doc


def test_a_result_saved_without_its_link_is_never_credited_later_by_title() -> None:
    """PR #74's open item: a result saved without its link was credited by title to a post
    marked posted afterwards without a time, hiding that post's own log prompt."""
    doc = fixture("art")
    doc["outcomes"].append({"id": "out-unlinked", **title_only(**typed(orders=1))})
    second = service.research(doc)["first_posts"][1]
    assert "art-post-2" not in service.logged_for(doc)
    second["posted"] = True  # marked posted later, with no time saved
    assert "art-post-2" not in service.logged_for(doc)
    second["posted_at"] = "2026-12-07T10:00:00+00:00"  # went out after the result
    assert "art-post-2" not in service.logged_for(doc)
    second["posted_at"] = "2026-12-05T10:00:00+00:00"  # went out before it
    assert service.logged_for(doc)["art-post-2"]["id"] == "out-unlinked"


def test_a_dropped_link_is_saved_with_its_note_and_credits_no_post(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The save's title check and later reads agree: before Dec 24 this save was refused (409),
    because the title would have credited post 2 despite its unknown posting time."""
    from src.services import outcomes as results

    state = serve(monkeypatch, art_with_a_timeless_post())
    stale = {"title": TITLE, "channel": "pinterest", **typed(orders=1), "post_id": "art-post-gone"}
    with TestClient(app) as client:
        saved = client.post("/api/v1/outcomes", json=stale, headers=HEADERS)
        listed = client.get("/api/v1/campaigns", headers={"X-Muse-Owner": OWNER}).json()
    assert saved.status_code == 200, saved.text
    assert saved.json()["link_note"] == results.POST_NOT_FOUND
    assert "post_id" not in state["doc"]["outcomes"][-1]
    view = next(c for c in listed["campaigns"] if c["campaign"]["id"] == CAMPAIGN["art"])
    assert view["results_logged"] == 1  # post 1's own result
    assert "post=art-post-2" in view["log_href"]  # post 2 still waits for its own


def test_a_link_to_a_post_without_a_posting_time_is_kept_and_credits_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    serve(monkeypatch, art_with_a_timeless_post())
    link = {"post_id": "art-post-2", "campaign_id": CAMPAIGN["art"]}
    body = {"title": TITLE, "channel": "pinterest", **typed(orders=2), **link}
    with TestClient(app) as client:
        saved = client.post("/api/v1/outcomes", json=body, headers=HEADERS)
        listed = client.get("/api/v1/campaigns", headers={"X-Muse-Owner": OWNER}).json()
    assert saved.status_code == 200 and saved.json()["link_note"] is None
    view = next(c for c in listed["campaigns"] if c["campaign"]["id"] == CAMPAIGN["art"])
    assert (view["results_logged"], view["log_href"]) == (2, None)


# ---------- 3. a new caption never repeats the previous draft ----------


def make_drafts(doc: dict[str, Any], cid: str, count: int) -> tuple[dict[str, Any], list[dict]]:
    """`count` drafts in a row, each posted before the next is made."""
    made = []
    for _ in range(count):
        request_id = f"request{len(doc.get('campaign_posts') or []):03}"
        doc, draft, _ = service.create_post(doc, cid, request_id)
        doc, _, _ = service.update_post(doc, cid, draft["id"], {"status": "posted"})
        made.append(draft)
    return doc, made


def facts_of(doc: dict[str, Any], cid: str) -> list[str]:
    """The research a draft may cite separately (`create_post`)."""
    campaign = next(c for c in service.campaigns(doc) if c.id == cid)
    audience = service.audiences(doc)[campaign.audience_id]
    offer = service.research(doc).get("offer") or {}
    facts = [audience.get("what_to_make"), audience.get("why_they_buy")]
    if offer.get("title") == campaign.offer_ref:
        facts += [b["text"] if isinstance(b, dict) else b for b in offer.get("bullets") or []]
    return [fact for fact in facts if fact]


def saved(name: str, how_many: str) -> dict[str, Any]:
    """The fixture with all its saved facts (the art shop has three, the others two), two, one
    or none."""
    doc = fixture(name)
    audience = service.research(doc)["audiences"][0]
    if how_many != "all":
        service.research(doc)["offer"]["bullets"] = []
    if how_many in ("one", "none"):
        audience.pop("why_they_buy")
    if how_many == "none":
        audience.pop("what_to_make")
    return doc


def next_steps(post: dict[str, Any]) -> list[str]:
    cell = playbooks.load_cells()[post["cell_id"]]
    structure = next(s for s in cell.structures if s.id == post["structure_id"])
    return playbooks.next_step_asks(structure)


def ask(cell_id: str, structure_id: str, step: int) -> str:
    """A step's seller-facing ask in brackets, as a draft shows it (playbook v2, Dec 27). Read
    from the cell, so Nav can still reword a line; tests/test_playbooks.py pins one example."""
    cell = playbooks.load_cells()[cell_id]
    return f"[{next(s for s in cell.structures if s.id == structure_id).asks[step]}]"


def parts(text: str) -> list[str]:
    return [part for part in text.split("\n\n") if part]


@pytest.mark.parametrize("how_many", ["all", "two", "one", "none"])
@pytest.mark.parametrize("name", ["art", "services", "author"])
def test_a_new_caption_never_repeats_the_previous_drafts_words(name: str, how_many: str) -> None:
    """Only the newsletter preheader prompt is shared between consecutive structures."""
    cid = CAMPAIGN[name]
    doc, made = make_drafts(saved(name, how_many), cid, 8)
    facts = facts_of(doc, cid)
    for before, draft in zip(made, made[1:], strict=False):
        assert draft["caption"] != before["caption"], draft["caption"]
        said = {before["hook"], *parts(before["caption"])}
        shared = said.intersection(parts(draft["caption"]))
        assert shared == ({next_steps(draft)[0]} if name == "author" else set())
    for draft in made:
        assert parts(draft["caption"]) == next_steps(draft)
        assert set(facts).isdisjoint(parts(draft["caption"]))
        assert set(facts) <= {e["text"] for e in draft["evidence"]}


# The second structure of each fixture's cell, and the step its caption asks for.
SECOND_ASKS = {
    "art": ("pinterest.pin.sales", "room-idea", 1),
    "services": ("linkedin.post.leads", "myth-reality", 1),
    "author": ("email.newsletter.readers", "behind-the-book", 1),
}


@pytest.mark.parametrize("name", ["art", "services", "author"])
def test_with_two_saved_facts_the_second_draft_asks_instead_of_swapping_them(name: str) -> None:
    """Both structures must use their own asks instead of swapping two research notes."""
    doc, (first, second) = make_drafts(saved(name, "two"), CAMPAIGN[name], 2)
    facts = facts_of(doc, CAMPAIGN[name])
    assert len(facts) == 2
    assert first["hook"] != second["hook"]
    assert parts(second["caption"])[0] == ask(*SECOND_ASKS[name])
    for post in (first, second):
        assert post["hook"] == ask(post["cell_id"], post["structure_id"], 0)
        assert parts(post["caption"]) == next_steps(post)
        assert not any(fact in post[k] for fact in facts for k in ("hook", "caption"))


def _save_description(doc: dict[str, Any], line: str) -> None:
    doc["preferences"]["memory_entries"] = [
        {
            "key": "offer.item.1",
            "title": doc["campaigns"][0]["offer_ref"],
            "status": "accepted",
            "data": {"description": line},
        }
    ]


def _art_with_description() -> dict[str, Any]:
    doc = fixture("art")
    _save_description(doc, "I mix the blue glaze by hand.")
    return doc


def test_a_caption_uses_an_accepted_description_only_once() -> None:
    doc, made = make_drafts(_art_with_description(), CAMPAIGN["art"], 5)
    assert made[0]["caption"] == "I mix the blue glaze by hand."
    assert made[0]["caption_source"] == "own_words"
    for draft in made[1:]:
        assert parts(draft["caption"]) == next_steps(draft)
        assert draft["caption_source"] == "ask"
    for draft in made:
        assert set(facts_of(doc, CAMPAIGN["art"])).isdisjoint(parts(draft["caption"]))


def test_the_previous_drafts_words_are_read_as_saved_edits_included() -> None:
    """An edit cannot free up the original words. New lines in the edit count too."""
    cid = CAMPAIGN["art"]
    doc, first, _ = service.create_post(_art_with_description(), cid, "request001")
    assert first["caption"] == "I mix the blue glaze by hand."
    edits = {"hook": "My own opening", "caption": "Our own words about the mug"}
    edited, _, _ = service.update_post(doc, cid, first["id"], edits)
    # The first structure has a description slot. The second asks for a room idea instead.
    edited, second, _ = service.create_post(edited, cid, "request002")
    assert second["structure_id"] == "room-idea"
    _, revisit, _ = service.create_post(edited, cid, "request003")
    assert revisit["structure_id"] == first["structure_id"] == "what-style-use"
    assert revisit["caption"] == next_steps(revisit)[0]
    # Offer a new line under a fresh id. A matching edit still rules it out.
    entry = edited["preferences"]["memory_entries"][0]
    entry["id"] = "new-offer"
    entry["data"]["description"] = "I hand paint each mug."
    _, fresh, _ = service.create_post(edited, cid, "request003")
    assert fresh["caption"] == "I hand paint each mug."
    kept, _, _ = service.update_post(
        edited, cid, first["id"], {"caption": "A new batch\n\nI HAND paint   each mug!"}
    )
    _, revisit, _ = service.create_post(kept, cid, "request004")
    assert revisit["caption"] == next_steps(revisit)[0]


def test_a_new_campaign_for_the_same_offer_keeps_the_old_lines_used() -> None:
    """The same structure can recur on another campaign, but its earlier copy stays used."""
    doc = _art_with_description()
    doc, first, _ = service.create_post(doc, CAMPAIGN["art"], "request001")
    doc["campaigns"][0]["status"] = "paused"
    again = copy.deepcopy(doc["campaigns"][0])
    again.update(id="cmp_0f0e0d0c0b0a", status="active", request_id="fixture-art-0002")
    doc["campaigns"].append(again)
    _, second, _ = service.create_post(doc, again["id"], "request001")
    assert first["structure_id"] == second["structure_id"] == "what-style-use"
    assert first["caption"] == "I mix the blue glaze by hand."
    assert second["caption"] == next_steps(second)[0]
    assert second["hook"] != first["hook"]


def test_without_a_cell_only_unused_seller_lines_are_available() -> None:
    """No reviewed structure, so no step to ask for and no research pasted as copy."""
    doc = _art_with_description()
    doc["campaigns"][0]["goal"] = "sponsors"
    _, made = make_drafts(doc, CAMPAIGN["art"], 4)
    assert [d["cell_match"] for d in made] == ["none"] * 4
    assert made[0]["caption"] == "I mix the blue glaze by hand."
    assert made[0]["line_sources"] == ["own_words", "own_words"]
    for post in made[1:]:
        assert post["hook"] == post["caption"] == ""
        assert post["line_sources"] == []


def test_each_structure_asks_its_own_next_steps() -> None:
    """Captions ask with the cells' seller-facing asks (playbook v2, Dec 27). Whatever one
    structure's caption asked, another structure of the same cell still has another step to ask
    for. The newsletter's two structures share only their preview line. The last step (the call to
    action, button or link the draft carries on its own) is never asked for."""
    for cell in playbooks.load_cells().values():
        for one, other in permutations(cell.structures, 2):
            for asked in playbooks.next_step_asks(one):
                left = [a for a in playbooks.next_step_asks(other) if a != asked]
                assert left, (cell.id, one.id, other.id, asked)
        for structure in cell.structures:
            assert re.search(r"call to action|button|link", structure.steps[-1]), structure.id
            asks = playbooks.next_step_asks(structure)
            assert asks and all(re.fullmatch(r"\[[^\[\]]{3,178}\]", a) for a in asks), asks
            assert asks == [f"[{a}]" for a in structure.asks[1:-1]], structure.id
            assert f"[{structure.asks[-1]}]" not in asks, asks
    # The reviewers' wording is gone from what a seller reads.
    linkedin = playbooks.load_cells()["linkedin.post.leads"].structures
    assert "[What the seller sees instead, from their own work]" not in playbooks.next_step_asks(
        linkedin[1]
    )


@pytest.mark.parametrize(
    ("line", "repeat"),
    [
        ("Hand-thrown  in small batches", True),
        ("Thrown in small batch", False),
        ("Thrown in big batches", False),
    ],
)
def test_a_repeat_is_word_for_word_never_part_of_another_word(line: str, repeat: bool) -> None:
    cid = CAMPAIGN["art"]
    doc, first, _ = service.create_post(fixture("art"), cid, "request001")
    doc, _, _ = service.update_post(
        doc, cid, first["id"], {"caption": "Every mug is hand-thrown in small batches here."}
    )
    _save_description(doc, line)
    doc, _, _ = service.create_post(doc, cid, "request002")
    _, revisit, _ = service.create_post(doc, cid, "request003")
    assert revisit["structure_id"] == "what-style-use"
    assert revisit["caption"] == (next_steps(revisit)[0] if repeat else " ".join(line.split()))


def test_legacy_opening_counts_even_when_it_was_cut_to_180_characters() -> None:
    """A seller edited the hook of a draft made before Dec 28. Only opened_with remembers it."""
    line = ("Hand thrown in small batches " * 8).strip()
    cid = CAMPAIGN["art"]
    doc, _, _ = service.create_post(fixture("art"), cid, "request001")
    old = doc["campaign_posts"][-1]
    for field in ("generated", "line_sources", "own_word_ids", "evidence", "angle_reason"):
        old.pop(field)
    old.update(hook="My own opening", hook_source="fact", opened_with=line[:180])
    _save_description(doc, line)
    doc, _, _ = service.create_post(doc, cid, "request002")
    _, revisit, _ = service.create_post(doc, cid, "request003")
    assert revisit["structure_id"] == "what-style-use"
    assert revisit["caption"] == next_steps(revisit)[0]
    # A new description of this length really does fit in this slot.
    del doc["campaign_posts"][0]["opened_with"]
    _, fresh, _ = service.create_post(doc, cid, "request003")
    assert fresh["caption"] == line
