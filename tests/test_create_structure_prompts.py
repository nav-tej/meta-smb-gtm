"""Check Create's review decision against the campaign playbook's prompts in brackets.

Since playbook v2 (Dec 27) a new draft asks with its structure's seller-facing asks
(`structure_asks`); a draft made before then holds the v1 prompts built from the steps. Create's
`reviewed()` runs under node here with both kinds of post.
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
            "asks": structure.asks,
            "steps": structure.steps,
            "prompts": [playbooks.opening_ask(structure), *playbooks.next_step_asks(structure)],
            "older": v1_prompts(structure),
        }
        for cell in playbooks.load_cells().values()
        for structure in cell.structures
    ]


# The page's names `reviewed()` reads, stubbed: the review box is ticked, `notice` records what
# it was asked to show and `$(id).focus()` which field took the focus.
HARNESS = r"""
const assert = require('node:assert/strict');
const PROMPT = 'Replace the prompt in brackets with your own words first.';
const state = {format: 'text', channel: 'email'};
let campaignPostState = null, focused = '', warning = '', offered = null;
const $ = id => ({checked: true, focus: () => { focused = id; }});
const notice = (message, error = false, busy = false, action = null) => {
  warning = message; offered = action;
};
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


def test_only_i_posted_this_skips_the_prompts() -> None:
    """Copy text, Get post and Share keep the prompt check; "I posted this" never runs it."""
    script = SCRIPT.read_text()
    mark = script[script.index("  $('markPosted').addEventListener(") :][:200]
    assert "reviewed({ needPhoto: false, prompts: false })" in mark, mark
    assert len(re.findall(r"reviewed\([^)]*prompts:\s*false", script)) == 1
    copy = script[script.index("  $('copyOnly').addEventListener(") :][:200]
    assert "reviewed({ needPhoto: false })" in copy, copy
    for name in ("getPost", "sharePost"):
        body = script[script.index(f"  async function {name}(") :][:200]
        assert "reviewed()" in body, (name, body)
