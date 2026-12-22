# Campaign emails, part 2 (Dec 22)

Work on `codex/campaign-emails-2-dec22`. All previews and checks were offline. No email was
sent, and no hosted setting, SQL, or flag changed.

## What changed

- `campaigns.log_link` selects the first posted campaign draft without a result across
  `first_posts` and `past_posts`. It shares the Results href builder with `campaigns.view`.
  The weekly email uses it directly, even when a later draft needs finishing.
- Day-3 names the first draft of the first active campaign with drafts, in the same order as
  the weekly plan. Without one, it names `first_posts[0]`. A Posted answer finds its signed
  id and title hash in either post list and marks only that post once.
- Without an active campaign, the Result link names the latest posted setup post only when
  its `posted_at` is newer than the newest result's `created_at` or `date`. Its title uses
  `campaigns._link_title`. Other Result links remain plain `/progress`.
- The Result row uses singular `order` and `click` for a value of one.
- `scripts/lifecycle_dry_run.py` already rendered the three campaign fixtures and documents
  without campaigns. Its offline test now checks the Result output too.

## Fixture rows before and after

These are the committed synthetic fixtures. The campaign's first draft is also
`first_posts[0]` in each, so Day-3's displayed words do not change in these fixtures. A
separate test moves the campaign draft into `past_posts` and verifies that Day-3 still names
it instead of a newer setup post.

| Fixture | Day-3 before → after | Result before → after |
|---|---|---|
| Art | “The mug for slow mornings” → same | “1 orders · 6 clicks” → “1 order · 6 clicks”; plain `/progress` in both |
| Consultant | “Your first GTM hire” → same | “1 orders · 3 clicks” → “1 order · 3 clicks”; `/progress?title=GTM+audit&channel=linkedin&post=svc-post-3&campaign=cmp_b1c2d3e4f5a6` in both |
| Author | “Chapter one opens in a storm” → same | “No results logged yet”; plain `/progress` in both |

The no-campaign `artist` preview still says “Inside the new print” on Day-3 and links to
plain `/progress`: its only setup post has not been posted. The focused Result test covers a
newer posted post, an older posted post, and `1 order · 1 click`.

## Checks

- Eight requested pytest modules: **219 passed** after the preview assertion fix.
- Offline dry run: **35 files rendered**, including Day-3 and week-2 HTML/text for all three
  campaign fixtures and a no-campaign document. No email sent.
- `ruff check .` and `ruff format --check .`: passed.

## Mutations for Claude to run after commit

| Mutation | Test expected to fail |
|---|---|
| M1: Day-3 always names `first_posts[0]` | `test_day3_names_first_active_campaign_draft_from_past_posts` |
| M2: `posted_document` reads only `first_posts` | `test_posted_document_marks_only_named_past_post_and_keeps_its_time` |
| M3: `log_link` reads only `first_posts` | `test_log_link_reads_past_posts_even_when_a_new_draft_needs_finishing`, `test_result_link_reads_past_posts_after_a_rerun` |
| M4: the Result row says “1 orders” | `test_without_campaign_only_a_newer_post_gets_a_named_result_link`, `test_offline_previews` |
| M5: the no-campaign link names a post older than the newest result | `test_without_campaign_only_a_newer_post_gets_a_named_result_link` |
| M6: `posted_document` moves an already posted post's `posted_at` | `test_posted_document_marks_only_named_past_post_and_keeps_its_time`, `test_posted_answer_marks_the_named_post_once` |

## Unfinished

`git add` could not create this worktree's `index.lock` (`Operation not permitted`), so the
changes remain uncommitted for the coordinator to commit.

Mutation runs, the full release gate, launch audits, Node contracts, preview release check,
and PR creation belong to the coordinator. This branch does not enable lifecycle emails.
