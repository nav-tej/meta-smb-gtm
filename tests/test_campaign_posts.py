"""Saved campaign post contract, using only synthetic creator fixtures."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from src.services import campaigns, playbooks

FIXTURES = Path(__file__).parent / "fixtures" / "campaigns"
# Posts in the result tests are written on a fixed day before their "2026-12-30" results.
# Written "now", a result dated before the post never counts, so these broke on Dec 31.
WRITTEN = datetime(2026, 12, 22, 12, tzinfo=UTC)
LATER = datetime(2026, 12, 23, 12, tzinfo=UTC)


def fixture(name):
    return json.loads((FIXTURES / f"{name}.json").read_text())


@pytest.mark.parametrize(
    "name,campaign_id",
    [
        ("art", "cmp_a1b2c3d4e5f6"),
        ("services", "cmp_b1c2d3e4f5a6"),
        ("author", "cmp_d1e2f3a4b5c6"),
    ],
)
def test_draft_is_saved_and_retry_is_one_post(name, campaign_id):
    doc = fixture(name)
    doc, post, created = campaigns.create_post(doc, campaign_id, "request001")
    assert created and post["campaign_id"] == campaign_id
    assert post["offer_ref"] in json.dumps(doc["campaigns"])
    # Dec 28: research is the evidence beside a draft, never its words. These fixtures save no
    # suggestion and no profile entry, so each step is its ask.
    audience = campaigns.audiences(doc)[post["audience_id"]]
    words = f"{post['hook']}\n{post['caption']}"
    assert audience["what_to_make"] not in words and audience["why_they_buy"] not in words
    evidence = {(e["kind"], e["text"]) for e in post["evidence"]}
    assert ("audience", audience["why_they_buy"]) in evidence
    assert ("audience", audience["what_to_make"]) in evidence
    assert post["line_sources"] and set(post["line_sources"]) == {"ask"}
    assert post["hook"].startswith("[") and post["generated"]["hook"] == post["hook"]
    assert post["channel"] == next(
        c.channel for c in campaigns.campaigns(doc) if c.id == campaign_id
    )
    assert post["destination_url"].startswith("https://")
    assert post["cell_match"] in {"exact", "other_kind"}
    assert len(doc["campaign_posts"]) == 1
    assert campaigns.campaign_posts(json.loads(json.dumps(doc)), campaign_id)[0] == post
    retried, same, changed = campaigns.create_post(doc, campaign_id, "request001")
    assert retried is doc and same == post and not changed


def test_rotation_and_revisit():
    doc = fixture("services")
    cid = "cmp_b1c2d3e4f5a6"
    ids = []
    for i in range(3):
        doc, post, _ = campaigns.create_post(doc, cid, f"request{i:03}")
        ids.append(post["structure_id"])
    assert ids[0] != ids[1]
    assert ids[2] == ids[0] and post["revisit"]


def test_edit_post_skip_and_posting_progress():
    doc = fixture("services")
    cid = "cmp_b1c2d3e4f5a6"
    doc, post, _ = campaigns.create_post(doc, cid, "request001")
    pid = post["id"]
    doc, edited, _ = campaigns.update_post(doc, cid, pid, {"hook": "Edited words"})
    assert edited["status"] == "draft" and edited["posted_at"] is None
    doc, skipped, _ = campaigns.update_post(doc, cid, pid, {"status": "skipped"})
    assert skipped["status"] == "skipped"
    doc, draft, _ = campaigns.update_post(doc, cid, pid, {"status": "draft"})
    assert draft["status"] == "draft"
    doc, posted, _ = campaigns.update_post(doc, cid, pid, {"status": "posted"})
    assert posted["posted_at"]
    _, repeated, changed = campaigns.update_post(doc, cid, pid, {"status": "posted"})
    assert repeated["posted_at"] == posted["posted_at"] and not changed
    with pytest.raises(campaigns.CampaignError):
        campaigns.update_post(doc, cid, pid, {"hook": "Changed after posting"})


def test_wrong_campaign_and_caps():
    doc = fixture("services")
    cid = "cmp_b1c2d3e4f5a6"
    doc, post, _ = campaigns.create_post(doc, cid, "request001")
    with pytest.raises(campaigns.CampaignError) as err:
        campaigns.update_post(doc, "cmp_c1d2e3f4a5b6", post["id"], {"status": "posted"})
    assert err.value.status_code == 404
    doc["campaign_posts"] *= campaigns.MAX_POSTS_PER_CAMPAIGN
    with pytest.raises(campaigns.CampaignError) as err:
        campaigns.create_post(doc, cid, "request002")
    assert err.value.status_code == 409


def test_campaign_post_progress_and_result():
    doc = fixture("services")
    cid = "cmp_b1c2d3e4f5a6"
    doc["outcomes"].append({"post_id": "svc-post-3", "created_at": "2026-12-20"})
    doc, post, _ = campaigns.create_post(doc, cid, "request001", now=WRITTEN)
    view = campaigns.view(campaigns.campaigns(doc)[0], doc, research_live=True)
    assert view.next_action.post_id == post["id"]
    doc, _, _ = campaigns.update_post(doc, cid, post["id"], {"status": "posted"}, now=WRITTEN)
    view = campaigns.view(campaigns.campaigns(doc)[0], doc, research_live=True)
    assert view.next_action.kind == "log_result" and view.next_action.post_id == post["id"]
    doc["outcomes"].append({"post_id": post["id"], "campaign_id": cid, "created_at": "2026-12-30"})
    view = campaigns.view(campaigns.campaigns(doc)[0], doc, research_live=True)
    assert view.next_action.kind == "next_post"


def test_missing_cell_never_borrows_other_goal(monkeypatch):
    doc = fixture("art")
    doc["campaigns"][0]["goal"] = "sponsors"
    doc, post, _ = campaigns.create_post(doc, "cmp_a1b2c3d4e5f6", "request001")
    assert post["cell_match"] == "none"
    assert post["structure_steps"] == [] and post["cta"] == ""
    assert post["structure_asks"] == []


@pytest.mark.parametrize(
    "name,campaign_id",
    [
        ("art", "cmp_a1b2c3d4e5f6"),
        ("services", "cmp_b1c2d3e4f5a6"),
        ("author", "cmp_d1e2f3a4b5c6"),
    ],
)
def test_a_new_post_stores_its_structures_seller_asks(name, campaign_id):
    """Playbook v2 (Dec 27): Create's guide lists `structure_asks`, one per step, and the prompts
    in brackets come from them. The reviewers' steps stay on the post too."""
    doc = fixture(name)
    for request_id in ("request001", "request002", "request003"):
        doc, post, _ = campaigns.create_post(doc, campaign_id, request_id)
        cell = playbooks.load_cells()[post["cell_id"]]
        structure = next(s for s in cell.structures if s.id == post["structure_id"])
        assert post["structure_asks"] == structure.asks
        assert post["structure_steps"] == structure.steps
        assert len(post["structure_asks"]) == len(post["structure_steps"])
    stored = campaigns.campaign_posts(json.loads(json.dumps(doc)), campaign_id)
    assert all(p["structure_asks"] for p in stored)
    # An edit keeps them: the post is copied, never rebuilt.
    doc, edited, _ = campaigns.update_post(doc, campaign_id, post["id"], {"hook": "My own words"})
    assert edited["structure_asks"] == structure.asks


def test_total_cap_and_safe_photo():
    doc = fixture("art")
    cid = "cmp_a1b2c3d4e5f6"
    doc, post, _ = campaigns.create_post(doc, cid, "request001")
    with pytest.raises(campaigns.CampaignError) as err:
        campaigns.update_post(doc, cid, post["id"], {"photo_url": "https://other.test/photo.jpg"})
    assert err.value.status_code == 422
    doc["campaign_posts"] = [{**post, "campaign_id": f"cmp_{i:012x}"} for i in range(120)]
    with pytest.raises(campaigns.CampaignError) as err:
        campaigns.create_post(doc, cid, "request002")
    assert err.value.status_code == 409


def test_title_result_before_creation_does_not_count():
    post = {
        "id": "cpost_123456789abc",
        "offer_ref": "Mug",
        "channel": "pinterest",
        "posted_at": "2026-12-10",
        "created_at": "2026-12-09",
    }
    result = {"title": "Mug", "channel": "pinterest", "created_at": "2026-12-08"}
    assert campaigns.logged_posts([post], [result]) == {}


def test_skip_does_not_hold_up_next_post():
    doc = fixture("services")
    cid = "cmp_b1c2d3e4f5a6"
    doc["outcomes"].append({"post_id": "svc-post-3", "created_at": "2026-12-20"})
    doc, post, _ = campaigns.create_post(doc, cid, "request001")
    doc, _, _ = campaigns.update_post(doc, cid, post["id"], {"status": "skipped"})
    campaign = campaigns.campaigns(doc)[0]
    assert campaigns.view(campaign, doc, research_live=True).next_action.kind == "next_post"
    doc, _, _ = campaigns.update_post(doc, cid, post["id"], {"status": "draft"})
    assert campaigns.view(campaign, doc, research_live=True).next_action.post_id == post["id"]


def test_seller_page_photo_is_known_but_pasted_or_dismissed_is_not():
    doc = fixture("art")
    cid = "cmp_a1b2c3d4e5f6"
    doc.setdefault("preferences", {})["memory_entries"] = [
        {"key": "offer.item.mug", "image": "https://artshop.test/mug.jpg", "status": "accepted"},
        {"key": "offer.item.old", "image": "https://artshop.test/old.jpg", "status": "dismissed"},
        {"key": "offer.item.bad", "image": "javascript:alert(1)", "status": "accepted"},
    ]
    doc, post, _ = campaigns.create_post(doc, cid, "request001")
    doc, chosen, _ = campaigns.update_post(
        doc, cid, post["id"], {"photo_url": "https://artshop.test/mug.jpg"}
    )
    assert chosen["photo_url"] == "https://artshop.test/mug.jpg"
    assert chosen["photo_source"] == "seller"
    for refused in (
        "https://artshop.test/old.jpg",
        "javascript:alert(1)",
        "https://elsewhere.test/photo.jpg",
    ):
        with pytest.raises(campaigns.CampaignError) as err:
            campaigns.update_post(doc, cid, post["id"], {"photo_url": refused})
        assert err.value.status_code == 422


def test_words_lose_control_characters_but_keep_line_breaks():
    doc = fixture("services")
    cid = "cmp_b1c2d3e4f5a6"
    doc, post, _ = campaigns.create_post(doc, cid, "request001")
    doc, edited, _ = campaigns.update_post(
        doc, cid, post["id"], {"hook": "Hi\x00 there\x1b", "caption": "Line one\nLine two\x07"}
    )
    assert edited["hook"] == "Hi there"
    assert edited["caption"] == "Line one\nLine two"


def test_null_fields_change_nothing():
    doc = fixture("services")
    cid = "cmp_b1c2d3e4f5a6"
    doc, post, _ = campaigns.create_post(doc, cid, "request001")
    _, same, changed = campaigns.update_post(doc, cid, post["id"], {"status": None, "hook": None})
    assert not changed and same["status"] == "draft"


def test_title_matching_never_picks_a_campaign_post():
    doc = fixture("services")
    cid = "cmp_b1c2d3e4f5a6"
    doc, post, _ = campaigns.create_post(doc, cid, "request001")
    doc, posted, _ = campaigns.update_post(doc, cid, post["id"], {"status": "posted"})
    result = {
        "title": posted["offer_ref"],
        "channel": posted["channel"],
        "created_at": "2099-01-01T00:00:00+00:00",
    }
    own = campaigns.campaign_posts(doc)
    assert posted["id"] not in campaigns.logged_posts(own, [result])
    assert posted["id"] in campaigns.logged_posts(own, [{**result, "post_id": posted["id"]}])


def test_post_belongs_to_its_own_campaign_only():
    doc = fixture("services")
    assert campaigns.post_belongs(doc, "cmp_b1c2d3e4f5a6", "svc-post-1")
    assert not campaigns.post_belongs(doc, "cmp_c1d2e3f4a5b6", "svc-post-1")
    assert not campaigns.post_belongs(doc, "cmp_000000000000", "svc-post-1")


def test_next_draft_takes_the_link_of_the_post_that_went_out_last():
    from datetime import UTC, datetime

    doc = fixture("services")
    cid = "cmp_b1c2d3e4f5a6"
    doc, first, _ = campaigns.create_post(doc, cid, "request001")
    doc, second, _ = campaigns.create_post(doc, cid, "request002")
    went_out = ((second, "https://b-shop.test/b", 1), (first, "https://a-shop.test/a", 2))
    for post, link, day in went_out:
        doc, _, _ = campaigns.update_post(
            doc,
            cid,
            post["id"],
            {"destination_url": link, "status": "posted"},
            now=datetime(2099, 1, day, tzinfo=UTC),
        )
    doc, third, _ = campaigns.create_post(doc, cid, "request003")
    assert third["destination_url"] == "https://a-shop.test/a"
    assert third["destination_source"] == "previous_post"


def test_author_cta_names_the_book():
    doc = fixture("author")
    doc, post, _ = campaigns.create_post(doc, "cmp_d1e2f3a4b5c6", "request001")
    assert post["cell_match"] in {"exact", "other_kind"}
    assert "[book]" not in post["cta"] and post["offer_ref"] in post["cta"]


def test_log_href_names_the_posted_post_while_a_later_one_waits():
    doc = fixture("services")
    cid = "cmp_b1c2d3e4f5a6"
    doc["outcomes"].append({"post_id": "svc-post-3", "created_at": "2026-12-20"})
    doc, first, _ = campaigns.create_post(doc, cid, "request001", now=WRITTEN)
    doc, _, _ = campaigns.update_post(doc, cid, first["id"], {"status": "posted"}, now=WRITTEN)
    doc, second, _ = campaigns.create_post(doc, cid, "request002", now=LATER)
    view = campaigns.view(campaigns.campaigns(doc)[0], doc, research_live=True)
    assert view.next_action.post_id == second["id"]
    assert view.log_href and f"post={first['id']}" in view.log_href
    assert f"campaign={cid}" in view.log_href
    doc["outcomes"].append({"post_id": first["id"], "campaign_id": cid, "created_at": "2026-12-30"})
    assert campaigns.view(campaigns.campaigns(doc)[0], doc, research_live=True).log_href is None


def _research_texts(doc, campaign_id):
    campaign = next(c for c in campaigns.campaigns(doc) if c.id == campaign_id)
    audience = campaigns.audiences(doc)[campaign.audience_id]
    offer = campaigns.research(doc).get("offer") or {}
    texts = [audience["what_to_make"], audience["why_they_buy"]]
    texts += [b["text"] if isinstance(b, dict) else b for b in offer.get("bullets") or []]
    return texts


@pytest.mark.parametrize(
    "name,campaign_id",
    [("art", "cmp_a1b2c3d4e5f6"), ("services", "cmp_b1c2d3e4f5a6"), ("author", "cmp_d1e2f3a4b5c6")],
)
def test_the_next_draft_never_repeats_the_first_ones_words(name, campaign_id):
    """Dec 22 growth review: two drafts had identical words despite a structure change. Dec 28:
    neither one is research pasted into a post."""
    doc = fixture(name)
    doc, first, _ = campaigns.create_post(doc, campaign_id, "request001")
    doc, _, _ = campaigns.update_post(doc, campaign_id, first["id"], {"status": "posted"})
    doc, second, _ = campaigns.create_post(doc, campaign_id, "request002")
    assert first["structure_id"] != second["structure_id"]
    assert (first["hook"], first["caption"]) != (second["hook"], second["caption"])
    for post in (first, second):
        words = f"{post['hook']}\n{post['caption']}"
        for text in _research_texts(doc, campaign_id):
            assert text not in words, text

    # Asks may repeat (the author's two structures share one); written lines never do.
    def written(post):
        lines = {post["hook"], *post["caption"].split("\n\n")}
        return {line for line in lines if line and not line.startswith("[")}

    assert written(second).isdisjoint(written(first))


@pytest.mark.parametrize("eligibility", ["not_allowed", "unknown", "allowed"])
def test_a_place_to_share_never_becomes_the_buyer_link(eligibility):
    doc = fixture("art")
    cid = "cmp_a1b2c3d4e5f6"
    doc["campaigns"][0]["destinations"] = [
        {
            "id": "dst_abcdef123456",
            "kind": "community",
            "url": "https://forum.test/rules",
            "eligibility": eligibility,
            "added_at": "2026-12-22",
        }
    ]
    _, post, _ = campaigns.create_post(doc, cid, "request001")
    assert post["destination_url"] != "https://forum.test/rules"
    assert post["destination_source"] in {"previous_post", "offer", "shop"}


def test_an_earlier_post_carries_its_link_only_when_it_was_a_buyer_link():
    doc = fixture("services")
    cid = "cmp_b1c2d3e4f5a6"
    doc, first, _ = campaigns.create_post(doc, cid, "request001")
    doc, _, _ = campaigns.update_post(doc, cid, first["id"], {"status": "posted"})
    stale = doc["campaign_posts"][-1]
    stale.update(
        destination_url="https://forum.test/group", destination_source="campaign_destination"
    )
    _, second, _ = campaigns.create_post(doc, cid, "request002")
    assert second["destination_url"] != "https://forum.test/group"


def test_no_buyer_link_anywhere_leaves_it_blank():
    doc = fixture("services")
    cid = "cmp_b1c2d3e4f5a6"
    campaigns.research(doc)["offer"].pop("source_url", None)
    doc.get("onboarding", {}).pop("shop_urls", None)
    for post in campaigns.research(doc).get("first_posts") or []:
        post.pop("offer_source_url", None)
    _, post, _ = campaigns.create_post(doc, cid, "request001")
    assert post["destination_url"] == "" and post["destination_source"] == "none"


def test_the_offer_pages_bullet_is_evidence_never_words_and_never_another_offers():
    doc = fixture("art")
    cid = "cmp_a1b2c3d4e5f6"
    bullet = campaigns.research(doc)["offer"]["bullets"][0]
    for i in range(3):
        doc, post, _ = campaigns.create_post(doc, cid, f"request00{i}")
        assert bullet["text"] not in post["hook"] and bullet["text"] not in post["caption"]
        assert {"kind": "fact", **bullet} in post["evidence"]
    # A campaign on another offer never borrows this offer's bullets, even as evidence.
    other = fixture("art")
    other["campaigns"][0]["offer_ref"] = "A different offer"
    for i in range(3):
        other, post, _ = campaigns.create_post(other, cid, f"request00{i}")
        assert bullet["text"] not in json.dumps(post)
