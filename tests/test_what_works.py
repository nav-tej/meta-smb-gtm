"""Offline checks of the operator's campaign tables, using only synthetic workspaces."""

from __future__ import annotations

from datetime import timedelta

import pytest

from scripts import cohort_report
from scripts.what_works import WhatWorks
from tests.test_cohort_report import IDS, MONDAY, FakeBackend, at, cells

SIGNUP = MONDAY + timedelta(days=1)
NOW = MONDAY + timedelta(days=22)
SUGGESTION = "sug_000000000001"
PRIVATE = "Private words | https://private.test\n## private heading"


def post(i: int, **changes) -> dict:
    return {
        "id": f"cpost_{i:012x}",
        "campaign_id": "cmp_000000000001",
        "audience_id": "aud-private",
        "channel": "instagram",
        "cell_id": "instagram.feed.sales",
        "structure_id": "scene-detail-cta",
        "goal": "sales",
        "hook_source": "suggestion",
        "caption_source": "own_words",
        "suggestion_ids": [SUGGESTION],
        "created_at": at(2),
        "status": "posted",
        "posted_at": at(3),
        **changes,
    }


def outcome(i: int, **changes) -> dict:
    return {
        "post_id": post(i)["id"],
        "campaign_id": post(i)["campaign_id"],
        "channel": "instagram_feed",
        "created_at": at(4),
        "primary_metric": "orders",
        "status": "reported",
        "measured": ["orders"],
        "orders": 1,
        **changes,
    }


def suggestion(**changes) -> dict:
    return {
        **{k: post(0)[k] for k in ("channel", "cell_id", "structure_id", "audience_id")},
        "id": SUGGESTION,
        "inspired_by": ["sim-private"],
        **changes,
    }


def markdown(posts: list[dict], **data) -> str:
    works = WhatWorks()
    works.add({"campaign_posts": posts, **data}, SIGNUP, NOW)
    return "\n".join(works.markdown())


def rows(md: str, name: str) -> dict[str, dict[str, str]]:
    assert f"### {name}\n\n" in md, f"Missing table {name}"
    table = md.split(f"### {name}\n\n", 1)[1].split("\n\n", 1)[0]
    header, _, *data = [
        [field.strip() for field in line.strip("|").split("|")] for line in table.splitlines()
    ]
    return {row[0]: dict(zip(header[1:], row[1:], strict=True)) for row in data}


class MetadataOnly(dict):
    """Reading any seller copy fails even if a later filter would remove it from output."""

    private = {
        "title",
        "notes",
        "text",
        "hook",
        "caption",
        "cta",
        "generated",
        "evidence",
        "angle_reason",
        "offer_ref",
        "destination_url",
        "photo_url",
        "business_name",
        "name",
        "example_lines",
        "source_url",
    }

    def __getitem__(self, key):
        assert key not in self.private, f"read private field {key}"
        return super().__getitem__(key)

    def get(self, key, default=None):
        assert key not in self.private, f"read private field {key}"
        return super().get(key, default)

    def values(self):
        raise AssertionError("read the entire record")

    def items(self):
        raise AssertionError("read the entire record")


@pytest.mark.asyncio
async def test_build_report_uses_only_metadata_and_keeps_the_cohort_csv_contract() -> None:
    backend = FakeBackend()
    for owner in IDS:
        # Each workspace has its own post, suggestion and result, even when ids coincide.
        backend.docs[owner] = {
            "onboarding": MetadataOnly(creator_kind="art", business_name=PRIVATE),
            "campaign_posts": [
                MetadataOnly(
                    post(0),
                    hook=PRIVATE,
                    caption=PRIVATE,
                    generated={"hook": PRIVATE},
                    angle_reason=PRIVATE,
                    edited_share=0.25,
                )
            ],
            "post_suggestions": [MetadataOnly(suggestion(), text=PRIVATE, offer_ref=PRIVATE)],
            "outcomes": [MetadataOnly(outcome(0), title=PRIVATE, notes=PRIVATE)],
        }
    csv_text, md = await cohort_report.build_report(
        backend, MONDAY, MONDAY + timedelta(days=7), NOW, set()
    )
    assert cells(csv_text)[0] == ["iso_week", *cohort_report.METRICS]
    assert "## What works" in md and "What works" not in csv_text
    for value in [
        *IDS,
        PRIVATE,
        "sim-private",
        SUGGESTION,
        "aud-private",
        post(0)["id"],
        post(0)["campaign_id"],
    ]:
        assert value not in md + csv_text
    for name, label in {
        "structure_id": "scene-detail-cta",
        "cell_id": "instagram.feed.sales",
        "channel": "instagram",
        "kind": "art",
        "goal": "sales",
        "angle": "scene_or_use",
        "hook_source": "suggestion",
        "caption_source": "own_words",
        "inspired_by": "competitor",
    }.items():
        assert rows(md, name) == {
            label: {
                "Drafts": "7",
                "Posted": "7/7 (100%)",
                "Median rewrite": "25.0%",
                "Skipped": "0/7 (0%)",
                "Skip reasons": "–",
                "Result": "7/7 (100%)",
                "Goal counted": "7/7 (100%)",
                "Positive": "7/7 (100%)",
            }
        }


@pytest.mark.asyncio
async def test_signup_and_observation_window_exclude_samples_and_operators() -> None:
    backend = FakeBackend()
    for doc in backend.docs.values():
        doc["campaign_posts"] = [
            post(0, created_at=at(1)),  # exactly signup
            post(1, created_at=at(0, 23)),
            post(2, created_at=at(22)),  # exactly now
            post(3, created_at=at(8), posted_at=at(22)),  # after the signup week
        ]
    backend.docs[IDS[1]]["mode"] = "sample"
    _, md = await cohort_report.build_report(
        backend, MONDAY, MONDAY + timedelta(days=7), NOW, {IDS[0]}
    )
    group = rows(md, "channel")["instagram"]
    assert group["Drafts"] == "10"
    assert group["Posted"] == "5/10 (50%)"


def test_suppression_applies_per_group_per_denominator_and_per_skip_reason() -> None:
    posts = [post(i, edited_share=0.5, hook_source="fact") for i in range(4)]
    assert "### " not in markdown(posts)
    posts += [
        post(i, status="skipped", skipped_at=at(4), skip_reason="not_true") for i in range(4, 9)
    ]
    md = markdown(posts, outcomes=[outcome(i) for i in range(4)])
    assert set(rows(md, "hook_source")) == {"suggestion"}
    assert rows(md, "channel")["instagram"] == {
        "Drafts": "9",
        "Posted": "4/9 (44%)",
        "Median rewrite": "–",
        "Skipped": "5/9 (56%)",
        "Skip reasons": "not_true 5",
        "Result": "–",
        "Goal counted": "–",
        "Positive": "–",
    }
    posts[-1]["skip_reason"] = "wrong_audience"
    md = markdown(posts)
    assert rows(md, "channel")["instagram"]["Skip reasons"] == "–"
    assert "not_true" not in md and "wrong_audience" not in md


def test_median_uses_only_valid_observed_posted_rewrites_including_zero() -> None:
    values = [0, 0.1, 0.2, 0.9, 1, True, -1, 1.1, "0.5", None]
    posts = [post(i, edited_share=v) for i, v in enumerate(values)]
    posts.append(post(10, status="draft", edited_share=1))
    assert rows(markdown(posts), "channel")["instagram"]["Median rewrite"] == "20.0%"
    posts[0].pop("edited_share")
    assert rows(markdown(posts), "channel")["instagram"]["Median rewrite"] == "–"


def test_corrected_zero_unknown_unmeasured_and_positive_use_different_denominators() -> None:
    posts = [post(i) for i in range(10)]
    reports = [
        outcome(0, updated_at=at(6), orders=0),  # correction listed before its original
        outcome(0, updated_at=at(22), orders=10),  # after the cutoff
        outcome(0),
        *(outcome(i) for i in range(1, 5)),
        outcome(5, status="unknown", orders=10),
        outcome(6, measured=["clicks"], clicks=4, orders=0),
        outcome(7, primary_metric="inquiries"),
        outcome(8, created_at=at(22)),
        outcome(9, measured=None, orders=0),  # legacy blank
    ]
    group = rows(markdown(posts, outcomes=reports), "goal")["sales"]
    assert group["Result"] == "8/10 (80%)"
    assert group["Goal counted"] == "5/10 (50%)"
    assert group["Positive"] == "4/5 (80%)"


def test_only_results_for_this_post_campaign_and_channel_after_publication_count() -> None:
    reports = [
        outcome(0, channel="instagram_story"),
        outcome(1, campaign_id="another"),
        outcome(2, channel="linkedin"),
        outcome(3, created_at=at(2)),
        outcome(4, starter_goal="sales"),
        outcome(5, post_id="another"),
    ]
    md = markdown([post(i) for i in range(6)], outcomes=reports)
    assert rows(md, "goal")["sales"]["Result"] == "1/6 (17%)"


def test_old_posts_with_no_new_fields_do_not_acquire_rewrite_or_inspiration_data() -> None:
    posts = [
        {
            "id": f"legacy-{i}",
            "status": "posted",
            "created_at": at(2),
            "posted_at": at(3),
            "hook_source": "fact",
        }
        for i in range(5)
    ]
    md = markdown(posts)
    assert rows(md, "hook_source")["fact"]["Posted"] == "5/5 (100%)"
    assert rows(md, "caption_source")["unknown"]["Median rewrite"] == "–"
    assert set(rows(md, "inspired_by")) == {"none"}


@pytest.mark.parametrize("bad", [PRIVATE, [PRIVATE], {"value": PRIVATE}])
def test_malformed_labels_cannot_become_report_text_or_crash_the_join(bad) -> None:
    labels = dict.fromkeys(
        (
            "channel",
            "goal",
            "creator_kind",
            "cell_id",
            "structure_id",
            "angle",
            "hook_source",
            "caption_source",
            "skip_reason",
        ),
        bad,
    )
    posts = [post(i, **labels) for i in range(5)]
    posts += [post(i, status="skipped", **labels) for i in range(5, 10)]
    md = markdown(posts, outcomes=[outcome(i) for i in range(5)])
    assert PRIVATE not in md
    for name in (
        "channel",
        "goal",
        "kind",
        "cell_id",
        "structure_id",
        "angle",
        "hook_source",
        "caption_source",
    ):
        assert set(rows(md, name)) == {"unknown"}
    assert rows(md, "channel")["unknown"]["Skip reasons"] == "unknown 5"


@pytest.mark.parametrize(
    ("stored", "changes", "expected"),
    [
        ([suggestion()], {}, "competitor"),
        ([suggestion(inspired_by=[])], {}, "unassisted"),
        ([suggestion(channel="linkedin")], {}, "unknown"),
        ([suggestion(cell_id="other")], {}, "unknown"),
        ([suggestion(structure_id="gift-idea-cta")], {}, "unknown"),
        ([suggestion(audience_id="other")], {}, "unknown"),
        ([suggestion(id="sug_000000000002")], {}, "unknown"),
        ([suggestion(), suggestion()], {}, "unknown"),
        ([suggestion(inspired_by=[None])], {}, "unknown"),
        ([], {}, "unknown"),
        ([], {"inspired_by_competitor": True}, "competitor"),
        ([], {"inspired_by_competitor": False}, "unassisted"),
    ],
)
def test_only_matching_suggestions_or_saved_flags_can_credit_a_competitor(
    stored: list, changes: dict, expected: str
) -> None:
    md = markdown([post(i, **changes) for i in range(5)], post_suggestions=stored)
    assert set(rows(md, "inspired_by")) == {expected}


def test_ambiguous_post_ids_and_future_skip_times_do_not_inflate_counts() -> None:
    posts = [
        post(0),
        post(0),
        post(1, id=None),
        post(2, status="archived"),
        post(3, posted_at=at(1)),
        post(4, posted_at=at(22)),
        post(5, posted_at=None),
        post(6, status="skipped", skipped_at=at(22)),
        post(7, status="skipped", skipped_at=at(3)),
    ]
    group = rows(markdown(posts), "channel")["instagram"]
    assert (group["Drafts"], group["Posted"], group["Skipped"]) == (
        "5",
        "0/5 (0%)",
        "1/5 (20%)",
    )


def test_post_kind_and_angle_survive_later_changes_to_the_workspace() -> None:
    posts = [
        post(
            i,
            creator_kind="craft",
            angle="proof_or_result",
            goal="leads",
            channel="linkedin",
            cell_id="linkedin.post.leads",
            structure_id="myth-reality",
        )
        for i in range(5)
    ]
    reports = [
        outcome(
            i,
            channel="linkedin",
            measured=["inquiries"],
            primary_metric="inquiries",
            inquiries=0,
            orders=10,
        )
        for i in range(5)
    ]
    md = markdown(posts, outcomes=reports, onboarding={"creator_kind": "art", "goal": "sales"})
    assert set(rows(md, "kind")) == {"craft"}
    assert set(rows(md, "angle")) == {"proof_or_result"}
    assert rows(md, "goal")["leads"]["Positive"] == "0/5 (0%)"


def test_reused_ids_in_another_workspace_cannot_borrow_results_or_inspiration() -> None:
    works = WhatWorks()
    posts = [post(i) for i in range(5)]
    works.add(
        {
            "campaign_posts": posts,
            "post_suggestions": [suggestion()],
            "outcomes": [outcome(i) for i in range(5)],
        },
        SIGNUP,
        NOW,
    )
    works.add({"campaign_posts": posts}, SIGNUP, NOW)
    groups = rows("\n".join(works.markdown()), "inspired_by")
    assert groups["competitor"]["Result"] == "5/5 (100%)"
    assert groups["unknown"]["Result"] == "0/5 (0%)"


def test_competitor_angles_need_an_explicit_citation_and_never_come_from_post_copy():
    posts = [post(i, angle="scene_or_use") for i in range(5)]
    assert "### competitor_angle" not in markdown(posts, post_suggestions=[suggestion()])
    labels = ["question", "question", "gift_idea", PRIVATE, {}, None]
    item = MetadataOnly(suggestion(inspired_by_angles=labels), text=PRIVATE)
    md = markdown(posts, post_suggestions=[item])
    assert PRIVATE not in md
    grouped = rows(md, "competitor_angle")
    assert set(grouped) == {"question", "gift_idea"}
    assert all(row["Drafts"] == "5" for row in grouped.values())
    for change in ({"inspired_by": []}, {"channel": "linkedin"}, {"audience_id": None}):
        item.update(change)
        assert "### competitor_angle" not in markdown(posts, post_suggestions=[item])


@pytest.mark.parametrize(
    ("goal", "metric", "coverage"),
    [
        ("local", "inquiries", 5),
        ("readers", "orders", 5),
        ("local", None, 0),
        ("sales", "inquiries", 0),
        ("readers", "clicks", 0),
        (PRIVATE, "orders", 0),
    ],
)
def test_broad_goal_counts_only_the_recorded_question(goal, metric, coverage):
    md = markdown(
        [post(i, goal=goal) for i in range(5)],
        outcomes=[
            outcome(
                i,
                primary_metric=metric,
                measured=["orders", "inquiries", "clicks"],
                inquiries=4,
                clicks=9,
            )
            for i in range(5)
        ],
    )
    assert rows(md, "channel")["instagram"]["Goal counted"].startswith(f"{coverage}/5 ")
