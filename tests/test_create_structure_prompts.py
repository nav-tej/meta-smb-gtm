"""Check Create's review decision against the actual campaign playbook prompts."""

import json
import re
import subprocess
from pathlib import Path

from src.services import playbooks


def test_campaign_review_requires_replacing_structure_prompts() -> None:
    cases = [
        {
            "steps": structure.steps,
            "prompts": [playbooks.opening_ask(structure), *playbooks.next_step_asks(structure)],
        }
        for cell in playbooks.load_cells().values()
        for structure in cell.structures
    ]
    assert any("[Subject]" in case["prompts"] for case in cases)
    script = Path("src/api/static/today.js").read_text()
    review = script[
        script.index("  function reviewed(") : script.index("  async function makeClip(")
    ]
    subprocess.run(
        [
            "node",
            "-e",
            review
            + r"""
const assert = require('node:assert/strict');
const state = {format: 'text', channel: 'email'};
let campaignPostState = null, focused = '', warning = '';
const $ = id => ({checked: true, focus: () => { focused = id; }});
const notice = message => { warning = message; };
const isCampaignPostReadOnly = () => campaignPostState?.serverPost.status === 'posted';
let words;
const currentCopy = () => words;
const currentCampaignPostWords = () => words;
for (const {steps, prompts} of JSON.parse(require('node:fs').readFileSync(0, 'utf8'))) {
  campaignPostState = {serverPost: {status: 'draft', structure_steps: steps}};
  if (steps[0].startsWith('subject:')) prompts.push('[Subject]', '[Preheader]');
  for (const prompt of prompts) {
    for (const [field, id] of Object.entries({
      hook: 'postHook', caption: 'postCaption', cta: 'campaignPostCta'
    })) {
      words = {hook: 'New [edition]', caption: 'Read [chapter 2]', cta: 'Order today'};
      words[field] = 'Before ' + prompt + ' after';
      focused = warning = '';
      assert.equal(reviewed(), false, words[field]);
      assert.equal(focused, id);
      assert.ok(warning);
      words[field] = 'Before [a real aside] after';
      assert.equal(reviewed(), true);
    }
  }
}
words = {hook: '[Subject]', caption: 'A caption', cta: 'Join'};
campaignPostState = {serverPost: {structure_steps: ['hook: an opening', 'call to action']}};
assert.equal(reviewed(), true);
campaignPostState = {serverPost: {structure_steps: ['subject', 'link'], status: 'posted'}};
assert.equal(reviewed(), true);
campaignPostState = null;
assert.equal(reviewed(), true);
// "I posted this" skips the prompts, and only them (Dec 26): the post is already out.
campaignPostState = {serverPost: {status: 'draft', structure_steps: [
  'hook: the problem', 'what changed', 'call to action',
]}};
words = {hook: '[The problem]', caption: '[What changed]', cta: 'Join'};
assert.equal(reviewed({needPhoto: false}), false);
assert.equal(reviewed({needPhoto: false, prompts: false}), true);
words = {hook: '', caption: '[What changed]', cta: 'Join'};
assert.equal(reviewed({needPhoto: false, prompts: false}), false);
""",
        ],
        input=json.dumps(cases),
        text=True,
        check=True,
    )


def test_only_i_posted_this_skips_the_prompts() -> None:
    """Copy text, Get post and Share keep the prompt check; "I posted this" never runs it."""
    script = Path("src/api/static/today.js").read_text()
    mark = script[script.index("  $('markPosted').addEventListener(") :][:200]
    assert "reviewed({ needPhoto: false, prompts: false })" in mark, mark
    assert len(re.findall(r"reviewed\([^)]*prompts:\s*false", script)) == 1
    copy = script[script.index("  $('copyOnly').addEventListener(") :][:200]
    assert "reviewed({ needPhoto: false })" in copy, copy
    for name in ("getPost", "sharePost"):
        body = script[script.index(f"  async function {name}(") :][:200]
        assert "reviewed()" in body, (name, body)
