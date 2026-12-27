"""Check Create's review decision against the actual campaign playbook prompts."""

import json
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
""",
        ],
        input=json.dumps(cases),
        text=True,
        check=True,
    )
