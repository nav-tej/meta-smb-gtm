"""Check Create's review decision against the campaign playbook's prompts in brackets.

Since playbook v2 (Dec 27) a new draft asks with its structure's seller-facing asks
(`structure_asks`); a draft made before then holds the v1 prompts built from the steps. Create's
`reviewed()` runs under node here with both kinds of post. Copy text, Get post and Share stop on
a prompt and offer to go ahead anyway, once per post; "I posted this" never stops there.
"""

import json
import re
import subprocess
from pathlib import Path

from src.services import playbooks

SCRIPT = Path("src/api/static/today.js")
PROMPT = "Replace the prompt in brackets with your own words first."


def review_region() -> str:
    """`reviewed()` and the helpers after it, up to the next function the page defines."""
    script = SCRIPT.read_text()
    return script[script.index("  function reviewed(") : script.index("  async function makeClip(")]


def v1_prompts(structure: playbooks.PlaybookStructure) -> list[str]:
    """The prompts a draft made before Dec 27 holds (playbook v1 asked with the steps), plus the
    field labels a newsletter's prompts can be shortened to while editing."""
    steps = [re.sub(r"(?i)^hook:\s*", "", structure.steps[0].strip())]
    steps += [step.strip() for step in structure.steps[1:-1]]
    prompts = [f"[{step[:1].upper()}{step[1:]}]" for step in steps if step]
    for label in ("Subject", "Preheader"):
        if any(prompt.startswith(f"[{label}:") for prompt in prompts):
            prompts.append(f"[{label}]")
    return prompts


def cases() -> list[dict]:
    return [
        {
            "id": f"{cell.id}/{structure.id}",
            "asks": structure.asks,
            "steps": structure.steps,
            "prompts": [playbooks.opening_ask(structure), *playbooks.next_step_asks(structure)],
            "older": v1_prompts(structure),
        }
        for cell in playbooks.load_cells().values()
        for structure in cell.structures
    ]


# The page's names `reviewed()` reads, stubbed: the review box is ticked unless `ticked` is
# false, `notice` records what it was asked to show (and its action button, `offered`) and
# `$(id).focus()` which field took the focus.
HARNESS = r"""
const assert = require('node:assert/strict');
const PROMPT = 'Replace the prompt in brackets with your own words first.';
const state = {format: 'text', channel: 'email'};
let campaignPostState = null, focused = '', warning = '', offered = null, ticked = true;
const $ = id => ({checked: id === 'reviewed' ? ticked : true, focus: () => { focused = id; }});
const notice = (message, error = false, busy = false, action = null) => {
  warning = message; offered = action;
};
const captionText = () => words.caption;
const promptPhotoUpload = () => {};
const isBooks = () => false;
const offersServices = () => false;
const isCampaignPostReadOnly = () => campaignPostState?.serverPost.status === 'posted';
let words;
const currentCopy = () => words;
const currentCampaignPostWords = () => words;
const FIELDS = {hook: 'postHook', caption: 'postCaption', cta: 'campaignPostCta'};
const CASES = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
"""


def run_node(body: str) -> None:
    subprocess.run(
        ["node", "-e", review_region() + HARNESS + body],
        input=json.dumps(cases()),
        text=True,
        check=True,
    )


def test_campaign_review_requires_replacing_structure_prompts() -> None:
    found = cases()
    assert len(found) == 13 and sum(len(case["prompts"]) for case in found) == 34
    assert any("[Subject]" in case["older"] for case in found)
    run_node(
        r"""
// Every prompt, in any field, stops the copy and focuses that field. The seller's own
// bracketed aside, and an ask's words outside brackets, pass.
function caught(post, prompt) {
  for (const [field, id] of Object.entries(FIELDS)) {
    campaignPostState = {serverPost: post};
    words = {hook: 'New [edition]', caption: 'Read [chapter 2]', cta: 'Order today'};
    words[field] = 'Before ' + prompt + ' after';
    focused = warning = '';
    assert.equal(reviewed(), false, words[field]);
    assert.equal(focused, id);
    assert.equal(warning, PROMPT);
    words[field] = 'Before [a real aside] after';
    assert.equal(reviewed(), true, words[field]);
    words[field] = prompt.slice(1, -1) + ': my own words';
    assert.equal(reviewed(), true, words[field]);
  }
}
for (const {asks, steps, prompts, older} of CASES) {
  const fresh = {status: 'draft', structure_asks: asks, structure_steps: steps};
  const old = {status: 'draft', structure_steps: steps};
  // The page builds exactly the server's prompts (never the last ask, the call to action),
  // then the ones a draft made before Dec 27 holds.
  assert.deepEqual(campaignPostPrompts(fresh), [...prompts, ...older]);
  assert.deepEqual(campaignPostPrompts(old), older);
  assert.ok(!campaignPostPrompts(fresh).includes(`[${asks.at(-1)}]`));
  for (const prompt of prompts) caught(fresh, prompt);
  for (const prompt of older) caught(old, prompt);
}
words = {hook: '[Subject]', caption: 'A caption', cta: 'Join'};
campaignPostState = {serverPost: {structure_steps: ['hook: an opening', 'call to action']}};
assert.equal(reviewed(), true);
campaignPostState = {serverPost: {structure_steps: ['subject', 'link'], status: 'posted'}};
assert.equal(reviewed(), true);
campaignPostState = {serverPost: {structure_asks: ['An opening', 'A link'], status: 'posted'}};
words = {hook: '[An opening]', caption: 'A caption', cta: 'Join'};
assert.equal(reviewed(), true);
campaignPostState = null;
assert.equal(reviewed(), true);
// "I posted this" skips the prompts, and only them (Dec 26): the post is already out.
for (const post of [
  {status: 'draft', structure_steps: ['hook: the problem', 'what changed', 'call to action']},
  {status: 'draft', structure_asks: ['The problem', 'What changed', 'An invitation']},
]) {
  campaignPostState = {serverPost: post};
  words = {hook: '[The problem]', caption: '[What changed]', cta: 'Join'};
  assert.equal(reviewed({needPhoto: false}), false);
  assert.equal(reviewed({needPhoto: false, prompts: false}), true);
  words = {hook: '', caption: '[What changed]', cta: 'Join'};
  assert.equal(reviewed({needPhoto: false, prompts: false}), false);
}
"""
    )


def test_copy_get_post_and_share_go_ahead_anyway_once_per_post() -> None:
    """Dec 27 (Nav: avoid friction). The notice keeps its words and the focus, and offers the
    action anyway. Pressing it accepts the prompts for this post only (a flag on its state, never
    saved) and runs the action once; later calls pass for that post. Another post asks again, and
    the photo, review box, empty words and X length checks still apply after acceptance."""
    run_node(
        r"""
const {asks, steps, prompts, older} = CASES.find(c => c.id === 'linkedin.post.leads/myth-reality');
const draft = (fields = {structure_asks: asks, structure_steps: steps}) =>
  ({serverPost: {status: 'draft', ...fields}});
let copies = 0;
function copyPost() {
  const anyway = {text: 'Copy anyway', run: copyPost};
  if (state.busy || !reviewed({needPhoto: false, anyway})) return;
  copies += 1;
}
const reset = () => { warning = focused = ''; offered = null; };

// 1. Copy text stops on the opening prompt, focuses it and offers "Copy anyway".
campaignPostState = draft();
const first = campaignPostState;
words = {hook: prompts[0], caption: 'My own caption', cta: 'Get in touch'};
reset();
copyPost();
assert.equal(copies, 0);
assert.equal(warning, PROMPT);
assert.equal(focused, 'postHook');
assert.equal(offered.text, 'Copy anyway');
const copyAnyway = offered;

// 2. A busy page runs nothing and accepts nothing.
state.busy = true;
copyAnyway.onClick();
assert.equal(copies, 0);
assert.ok(!first.promptsAccepted);
state.busy = false;

// 3. Pressing it copies, once; a second press does nothing.
copyAnyway.onClick();
assert.equal(copies, 1);
copyAnyway.onClick();
assert.equal(copies, 1);
assert.equal(first.promptsAccepted, true);
assert.ok(!('promptsAccepted' in state), 'acceptance is never saved with the draft');

// 4. Later Copy text, Get post and Share on this post pass without asking.
reset();
copyPost();
assert.equal(copies, 2);
assert.equal(warning, '');
for (const text of ['Get post anyway', 'Share anyway']) {
  assert.equal(reviewed({anyway: {text, run: () => {}}}), true);
}

// 5. Every other check still applies to the accepted post.
state.format = 'image';
assert.equal(reviewed({anyway: {text: 'Get post anyway', run: () => {}}}), false);
assert.match(warning, /photo first/);
assert.equal(offered.text, 'Add photo');
state.image = 'data:image/png;base64,AA';
assert.equal(reviewed({anyway: {text: 'Get post anyway', run: () => {}}}), true);
state.format = 'text'; state.image = undefined;
ticked = false;
assert.equal(reviewed({needPhoto: false}), false);
assert.match(warning, /tick the review box/);
ticked = true;
words = {hook: '', caption: prompts[1], cta: ''};
assert.equal(reviewed({needPhoto: false}), false);
assert.match(warning, /opening line and caption/);
state.channel = 'x';
words = {hook: prompts[0], caption: 'x'.repeat(281), cta: ''};
assert.equal(reviewed({needPhoto: false}), false);
assert.match(warning, /280 characters/);
state.channel = 'email';

// 6. Another post asks again, and a button left from the post before runs nothing: it accepts
//    neither post and doesn't run the action (no copy, no new notice).
const stale = (() => {
  campaignPostState = draft();
  words = {hook: prompts[0], caption: 'My own caption', cta: 'Get in touch'};
  reset();
  copyPost();
  return offered;
})();
const before = campaignPostState;
campaignPostState = draft();
const second = campaignPostState;
reset();
copyPost();
assert.equal(copies, 2);
assert.equal(warning, PROMPT);
assert.equal(offered.text, 'Copy anyway');
reset();
stale.onClick();
assert.equal(copies, 2);
assert.equal(warning, '');
assert.ok(!second.promptsAccepted && !before.promptsAccepted);

// 7. A draft made before Dec 27 (steps only) offers it too, for Get post and Share as well.
for (const text of ['Copy anyway', 'Get post anyway', 'Share anyway']) {
  campaignPostState = draft({structure_steps: steps});
  words = {hook: 'My own opening', caption: older[1], cta: 'Get in touch'};
  reset();
  let ran = 0;
  const anyway = {text, run: () => {
    ran += 1;
    assert.equal(reviewed({needPhoto: false, anyway}), true);
  }};
  assert.equal(reviewed({needPhoto: false, anyway}), false);
  assert.equal(focused, 'postCaption');
  assert.equal(offered.text, text);
  offered.onClick();
  assert.equal(ran, 1);
}

// 8. "I posted this" never asks, accepted or not.
campaignPostState = draft();
words = {hook: prompts[0], caption: prompts[1], cta: 'Get in touch'};
reset();
assert.equal(reviewed({needPhoto: false, prompts: false}), true);
assert.equal(warning, '');
"""
    )


def test_only_i_posted_this_skips_the_prompts() -> None:
    """Only "I posted this" never runs the prompt check: the post is already out (Dec 26). Copy
    text, Get post and Share run it, and its notice offers each of them anyway (Dec 27)."""
    script = SCRIPT.read_text()
    mark = script[script.index("  $('markPosted').addEventListener(") :][:200]
    assert "reviewed({ needPhoto: false, prompts: false })" in mark, mark
    assert len(re.findall(r"reviewed\([^)]*prompts:\s*false", script)) == 1
    assert "  $('copyOnly').addEventListener('click', copyPost);" in script
    for name, call in (
        (
            "copyPost",
            "reviewed({ needPhoto: false, anyway: { text: 'Copy anyway', run: copyPost } })",
        ),
        ("getPost", "reviewed({ anyway: { text: 'Get post anyway', run: getPost } })"),
        ("sharePost", "reviewed({ anyway: { text: 'Share anyway', run: sharePost } })"),
    ):
        body = script[script.index(f"  async function {name}(") :][:200]
        assert f"if (state.busy || !{call}" in body, (name, body)
    # These four are every call: a new one decides about the prompts too.
    assert len(re.findall(r"(?<!function )\breviewed\(", script)) == 4
