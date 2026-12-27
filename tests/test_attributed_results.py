"""A stale Results link cannot count a draft's older, non-editable answer twice."""

import pytest

from src.services import campaigns, outcomes
from tests import test_review_fixes_dec26 as review
from tests.test_result_guarantees import CAMPAIGN, doc, post, stored, typed
from tests.test_review_fixes_dec26 import CPOST, OLD, campaign_post, posted, setup_posts

server = review.server
client = review.client
clock = review.clock

FIRST = "art-post-1"
BY_ID = {**OLD, "post_id": FIRST, "reach": 140, "clicks": 6, "orders": 0, "revenue": 0.0}
BY_TITLE = {**OLD, **typed(reach=140, clicks=6), "primary_metric": "orders"}
NEW = {"post_id": FIRST, "request_id": "stale-form-01", **typed(reach=140, clicks=6, orders=1)}


@pytest.mark.parametrize("existing", [BY_ID, BY_TITLE], ids=["legacy-by-id", "typed-by-title"])
@pytest.mark.parametrize("via_campaign", [False, True])
def test_old_link_cannot_add_a_second_result(server, client, clock, existing, via_campaign):
    posted(setup_posts(server)[FIRST], 9)
    doc(server)["outcomes"] = [existing.copy()]
    assert campaigns.logged_for(doc(server))[FIRST] == existing
    response = post(client, {**NEW, "campaign_id": CAMPAIGN if via_campaign else None})
    assert response.status_code == 409, response.text
    assert response.json()["detail"] == outcomes.POST_ANSWERED
    assert stored(server) == [existing] and server["saves"] == 0


def test_posted_campaign_draft_blocks_a_second_key_but_allows_a_retry(server, client, clock):
    doc(server)["campaign_posts"] = [campaign_post("sales")]
    body = {"campaign_id": CAMPAIGN, "post_id": CPOST, "reach": 140, "request_id": "first-key"}
    assert post(client, body).status_code == 200
    assert post(client, body).json()["already_saved"] is True
    response = post(client, {**NEW, "campaign_id": CAMPAIGN, "post_id": CPOST})
    assert response.status_code == 409
    assert response.json()["detail"] == outcomes.POST_ANSWERED
    assert len(stored(server)) == server["saves"] == 1


def test_one_title_match_does_not_block_a_second_post_or_its_retry(server, client, clock):
    drafts = setup_posts(server)
    posted(drafts[FIRST], 10)
    posted(drafts["art-post-2"], 9)
    doc(server)["outcomes"] = [BY_TITLE.copy()]
    assert list(campaigns.logged_for(doc(server))) == [FIRST]
    body = {**NEW, "post_id": "art-post-2", "campaign_id": CAMPAIGN}
    assert post(client, body).status_code == 200
    assert post(client, body).json()["already_saved"] is True
    assert campaigns.logged_for(doc(server))[FIRST] == BY_TITLE
    assert len(stored(server)) == 2 and server["saves"] == 1


@pytest.mark.parametrize(
    "case", ["unposted", "regenerated", "different-title", "different-channel", "unkeyed"]
)
def test_only_attributed_answers_block_a_new_key(server, client, clock, case):
    draft = setup_posts(server)[FIRST]
    posted(draft, 9)
    prior = BY_TITLE.copy()
    body = NEW.copy()
    if case == "unposted":
        draft.update(posted=False, posted_at=None)
        prior = BY_ID.copy()
    elif case == "regenerated":
        prior = BY_ID.copy()
        draft["written_at"] = clock.at.isoformat()
        posted(draft, 4)
    elif case == "different-title":
        prior["title"] = "A different offer"
    elif case == "different-channel":
        prior["channel"] = "instagram_feed"
    else:
        body.pop("request_id")
    doc(server)["outcomes"] = [prior]
    assert post(client, body).status_code == 200
    assert len(stored(server)) == 2 and server["saves"] == 1
