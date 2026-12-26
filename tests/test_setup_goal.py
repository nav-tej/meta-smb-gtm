"""The goal a seller picks in setup reaches every page and ranking that uses a goal (Dec 26).

Setup saves `onboarding.goal`. Create's context bar, Profile's "Your context", the ranked moves and
the digest read only `preferences.goal`, which holds what a seller types there, so the setup goal
was missing from all of them: Create showed a move's angle ("Show it as a gift") as the goal. The
digest also ranked without the business type and offered a consultant custom commissions. An author
who kept setup's "more readers" was asked for copies sold, then told we had no numbers.

The browser cases run on the local 127.0.0.1 server of tests/test_campaign_posts_e2e.py.
"""

from __future__ import annotations

import json
import re
import subprocess
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import pytest

from src.services import campaigns, daily_brief, weekly_plan_email
from src.services.accounts import AccountSession
from src.services.digest_preview import build_personal_digest_preview
from src.services.seller_memory import (
    SETUP_GOAL_WORDS,
    rank_seller_recommendations,
    setup_goal,
)
from tests.test_api_calls_per_page_e2e import _find_playwright_python
from tests.test_campaign_posts_e2e import (
    _load_campaign_fixture,
    cp_server,  # noqa: F401
)
from tests.test_next_change_rules import change, seller, typed

STATIC = Path(__file__).resolve().parent.parent / "src" / "api" / "static"
INQUIRY_MOVE = "Answer one question people ask Northside Advice"
INQUIRY_REASON = "Matches your goal of more inquiries"


def ranked(business_type: str | None, goal: str | None, **kwargs: Any) -> list[dict[str, Any]]:
    return rank_seller_recommendations(
        business_name="Northside Advice", business_type=business_type, setup_goal=goal, **kwargs
    )["recommendations"]


# ---------- 1. The goal and its words ----------


def test_the_words_match_what_setup_shows() -> None:
    js = (STATIC / "welcome.js").read_text(encoding="utf-8")
    block = js.split("const GOAL_LABELS = {", 1)[1].split("};", 1)[0]
    assert dict(re.findall(r"(\w+): '([^']+)'", block)) == SETUP_GOAL_WORDS


def test_only_a_goal_we_know_is_read() -> None:
    assert setup_goal({"goal": " Leads "}) == "leads"
    for broken in (None, "leads", {}, {"goal": None}, {"goal": ["leads"]}, {"goal": "world peace"}):
        assert setup_goal(broken) is None


# ---------- 2. The ranked moves ----------


@pytest.mark.parametrize("business_type", ["services", "both"])
def test_a_leads_goal_ranks_the_inquiry_move_first(business_type: str) -> None:
    before = {m["id"]: m["score"] for m in ranked(business_type, None)}
    top = ranked(business_type, "leads")[0]
    invite = "move-services-invite" if business_type == "services" else "move-commission-invite"
    assert top["id"] == invite
    assert top["score"] == before[top["id"]] + 120
    assert "Matches your goal of more" in top["why_this_fits"]


def test_a_goal_the_seller_typed_wins_over_setup() -> None:
    from src.models.seller import SellerPreferences

    typed_goal = SellerPreferences(goal="Tell our story")
    assert ranked("services", "leads", preferences=typed_goal) == ranked(
        "services", None, preferences=typed_goal
    )


@pytest.mark.parametrize("business_type", ["products", "services", "both", None])
@pytest.mark.parametrize("goal", [g for g in SETUP_GOAL_WORDS if g != "leads"])
def test_goals_that_fit_no_single_move_change_nothing(business_type: str | None, goal: str) -> None:
    assert ranked(business_type, goal) == ranked(business_type, None)


@pytest.mark.parametrize("business_type", ["products", None])
def test_a_shop_or_the_sample_never_gets_the_inquiry_boost(business_type: str | None) -> None:
    assert ranked(business_type, "leads") == ranked(business_type, None)


def test_the_daily_brief_and_the_weekly_email_rank_by_the_setup_goal() -> None:
    doc = _load_campaign_fixture("services")
    brief = daily_brief._own_brief(doc, date(2026, 12, 9), datetime(2026, 12, 9, tzinfo=UTC))
    assert brief.focus.title == INQUIRY_MOVE and INQUIRY_REASON in brief.focus.reason
    seen: list[Any] = []
    real = weekly_plan_email.seller_memory.rank_seller_recommendations

    def spy(**kwargs: Any) -> dict[str, Any]:
        seen.append(kwargs.get("setup_goal"))
        return real(**kwargs)

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(weekly_plan_email.seller_memory, "rank_seller_recommendations", spy)
        rows = str(weekly_plan_email.plan_rows(doc))
    assert seen == ["leads"] and INQUIRY_MOVE in rows


@pytest.mark.parametrize(
    ("name", "note"),
    [
        ("services", "Goal: more client inquiries"),
        ("author", "Goal: more readers"),
        ("art", "Goal: more sales"),
    ],
)
async def test_the_digest_suggests_a_move_for_the_sellers_own_business(
    monkeypatch: pytest.MonkeyPatch, name: str, note: str
) -> None:
    doc = _load_campaign_fixture(name)

    async def load(_account: AccountSession) -> dict[str, Any]:
        return {"version": 1, "document": doc}

    monkeypatch.setattr("src.services.digest_preview.load_workspace", load)
    account = AccountSession("u-1", "owner@example.test", True, "tok", None)
    move = (await build_personal_digest_preview(account))["recommendation"]
    assert note in move["fit_note"]
    if name == "services":
        assert move["title"] == INQUIRY_MOVE
    if name != "art":
        said = f"{move['title']} {move['reason']}"
        assert not re.search(r"commission|artwork|gift|studio|collector", said, re.I), said


# ---------- 3. The next change is judged by the question they answered ----------


@pytest.mark.parametrize(
    ("counts", "kind", "why"),
    [
        ({"orders": 2}, "repeat_with_one_change", "2 copies sold."),
        ({"orders": 1}, "repeat_with_one_change", "1 copy sold."),
        ({"clicks": 9, "orders": 0}, "check_path", "9 people clicked and nobody bought a copy."),
        (
            {"clicks": 9},
            "measure_next_time",
            "9 people clicked, but we don't know how many copies sold.",
        ),
    ],
)
def test_an_author_who_wants_readers_gets_a_next_change(
    counts: dict[str, int], kind: str, why: str
) -> None:
    result = change(seller("author", "readers", typed(**counts)))
    assert (result.kind, result.why) == (kind, why)
    if kind == "measure_next_time":
        assert result.change == "Count copies sold on your next post"


def test_a_changed_goal_keeps_the_old_result_and_asks_for_the_new_count() -> None:
    """The stored count judges the result; what to count next follows the goal they have now."""
    sold = change(seller("art", "subscribers", {**typed(orders=3), "primary_metric": "orders"}))
    assert (sold.kind, sold.why) == ("repeat_with_one_change", "It brought in 3 orders.")
    clicked = change(seller("art", "subscribers", {**typed(clicks=9), "primary_metric": "orders"}))
    assert clicked.why == "9 people clicked, but we don't know how many ordered."
    assert clicked.change == "Count new signups on your next post"


def test_every_goal_and_business_has_a_count_to_bring() -> None:
    for name in ("art", "services", "author"):
        for goal in (*campaigns.GOALS, None):
            said = change(seller(name, goal, {"status": "unknown", "measured": []})).change
            assert re.fullmatch(
                r"Count (orders|copies sold|new signups|inquiries) on your next post", said
            ), (name, goal, said)


# ---------- 4. In the browser ----------

SELLERS = {
    "services": ("More client inquiries", "leads"),
    "author": ("More readers", "readers"),
    "art": ("More sales", "sales"),
}
SCRIPT = """
import json, sys
from playwright.sync_api import sync_playwright

BASE, users = json.loads(sys.stdin.read())
out = {}
FILLED = '''() => [...document.querySelectorAll('main a, main button')].filter((n) => {
  const box = n.getBoundingClientRect();
  if (!box.width || !box.height || n.matches('[data-campaign-primary]')) return false;
  return getComputedStyle(n).color === 'rgb(255, 255, 255)';
}).map((n) => n.textContent.trim())'''


def own_only(route):
    if route.request.url.startswith((BASE, "data:", "blob:")):
        route.continue_()
    else:
        route.abort()


with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    for uid, width in users:
        ctx = browser.new_context(viewport={"width": width, "height": 900})
        ctx.route("**/*", own_only)
        ctx.add_cookies([{"name": "muse_e2e_user", "value": uid, "url": BASE}])
        page = ctx.new_page()
        errors, ranks = [], []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("request", lambda r: ranks.append(r.post_data_json.get("setup_goal"))
                if r.url.endswith("/seller-memory/recommend") else None)
        seen = out[uid] = {"errors": errors, "ranks": ranks}
        page.goto(BASE + "/today", wait_until="networkidle", timeout=20000)
        page.wait_for_selector("#smStudioContextBar .ms-context-summary", timeout=15000)
        seen["bar"] = page.locator("#smStudioContextBar .ms-context-summary").inner_text()
        seen["bar_height"] = page.evaluate(
            "() => document.getElementById('smStudioContextBar').getBoundingClientRect().height")
        page.click("#smStudioContextBar .ms-context-toggle")
        seen["badges"] = page.locator("#smStudioContextBar .sm-badge").all_inner_texts()

        page.goto(BASE + "/profile", wait_until="networkidle", timeout=20000)
        page.wait_for_selector("#smContextMount #smContextPanel", state="visible", timeout=15000)
        page.wait_for_timeout(300)
        seen["filled"] = page.evaluate(FILLED)
        seen["next_steps"] = page.locator("[data-campaign-primary]").count()
        seen["panel"] = page.locator("#smContextPanel").inner_text()
        page.click("#smOpenMemoryBtn")
        page.wait_for_selector("#smSetupFacts")
        seen["facts"] = page.locator("#smSetupFacts").inner_text()
        page.keyboard.press("Escape")
        expand = page.locator("#smExpandContextBtn")
        if expand.count():
            expand.click()
        page.wait_for_selector("#smCtxGoal")
        seen["filled_open"] = page.evaluate(FILLED)
        seen["field"] = page.locator("#smCtxGoal").input_value()
        # Saving other answers with the goal untouched must not turn setup's goal into a typed one.
        page.fill("#smCtxMinutes", "45")
        with page.expect_response(
            lambda r: r.url.endswith("/seller-memory") and r.request.method == "PUT"
        ) as saved:
            page.click("#smSaveDefaultBtn")
        seen["saved"] = saved.value.status
        seen["overflow"] = page.evaluate(
            "() => document.documentElement.scrollWidth > window.innerWidth")
        ctx.close()
    browser.close()
print("RESULT " + json.dumps(out))
"""


@pytest.fixture(scope="module")
def seen(cp_server: dict[str, Any]) -> dict[str, Any]:  # noqa: F811
    pw_python = _find_playwright_python()
    if pw_python is None:
        pytest.skip("Playwright + Chromium not installed in this environment")
    users = []
    for name in SELLERS:
        for width in (375, 1440):
            uid = f"u-goal-{name}-{width}"
            users.append((uid, width))
            cp_server["stores"][uid] = {
                "document": _load_campaign_fixture(name),
                "version": 1,
                "owner_id": uid,
            }
    done = subprocess.run(
        [pw_python, "-c", SCRIPT],
        input=json.dumps([cp_server["base_url"], users]),
        capture_output=True,
        text=True,
        timeout=240,
    )
    assert done.returncode == 0, done.stdout + done.stderr
    pages = json.loads(done.stdout.split("RESULT ", 1)[1])
    for uid, page in pages.items():
        page["stored"] = cp_server["stores"][uid]["document"]
    return pages


@pytest.mark.parametrize("width", [375, 1440])
@pytest.mark.parametrize("name", SELLERS)
def test_create_and_profile_show_the_goal_from_setup(
    seen: dict[str, Any], name: str, width: int
) -> None:
    page, (words, key) = seen[f"u-goal-{name}-{width}"], SELLERS[name]
    assert page["errors"] == [] and not page["overflow"]
    assert page["bar"].startswith(f"Using: {words}") or words in page["bar"].split("\n"), page
    assert page["bar_height"] < 96
    assert f"Goal: {words}" in page["badges"], page["badges"]
    assert set(page["ranks"]) == {key}
    assert words.lower() in page["panel"].lower(), page["panel"]
    assert words.lower() in page["facts"].lower(), page["facts"]
    assert page["field"] == words.lower() or page["field"] == words[0].lower() + words[1:]


@pytest.mark.parametrize("width", [375, 1440])
@pytest.mark.parametrize("name", SELLERS)
def test_saving_the_context_keeps_the_setup_goal_setups(
    seen: dict[str, Any], name: str, width: int
) -> None:
    page = seen[f"u-goal-{name}-{width}"]
    assert page["saved"] == 200
    prefs = page["stored"]["preferences"]
    assert prefs["access"]["minutes_per_week"] == 45
    assert not prefs.get("goal")
    assert not [e for e in prefs.get("memory_entries", []) if e["key"] == "goal"]
    assert page["stored"]["onboarding"]["goal"] == SELLERS[name][1]


@pytest.mark.parametrize("width", [375, 1440])
@pytest.mark.parametrize("name", SELLERS)
def test_profile_fills_only_a_campaigns_next_step(
    seen: dict[str, Any], name: str, width: int
) -> None:
    """Each campaign card keeps its one next step filled (the contract); "Edit setup" and "Save
    default" no longer compete with it, with the context panel closed or open."""
    page = seen[f"u-goal-{name}-{width}"]
    assert page["next_steps"] >= 1
    assert page["filled"] == [] and page["filled_open"] == [], page
