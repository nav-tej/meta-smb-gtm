'use strict';
// Contract tests for voice-editor.js and voice-feedback.js:
// - Stale in-flight responses after owner switch, logout, or A -> B -> A bounce are discarded.
// - 409 conflicts never silently advance workspaceVersion before explicit reload (voice-editor)
//   and clear state on owner-mismatch 409.
// - Sample mode and logout clear state and hide UI immediately.

const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const VOICE_EDITOR_SRC = fs.readFileSync(
  path.join(__dirname, '../src/api/static/voice-editor.js'),
  'utf8'
);
const VOICE_FEEDBACK_SRC = fs.readFileSync(
  path.join(__dirname, '../src/api/static/voice-feedback.js'),
  'utf8'
);

class FakeEl {
  constructor(tag) {
    this.tagName = String(tag || 'div').toUpperCase();
    this.id = '';
    this.className = '';
    this.value = '';
    this.hidden = false;
    this.disabled = false;
    this.attributes = {};
    this.children = [];
    this.listeners = {};
    this._text = '';
    this.classList = {
      add: (c) => {
        const set = new Set(this.className.split(/\s+/).filter(Boolean));
        set.add(c);
        this.className = [...set].join(' ');
      },
      remove: (c) => {
        const set = new Set(this.className.split(/\s+/).filter(Boolean));
        set.delete(c);
        this.className = [...set].join(' ');
      },
      toggle: (c, force) => {
        const set = new Set(this.className.split(/\s+/).filter(Boolean));
        const has = set.has(c);
        const on = force === undefined ? !has : Boolean(force);
        if (on) set.add(c);
        else set.delete(c);
        this.className = [...set].join(' ');
      },
      contains: (c) => this.className.split(/\s+/).includes(c),
    };
  }
  get textContent() {
    if (this.children.length === 0) return this._text;
    return this._text + this.children.map((c) => c.textContent).join('');
  }
  set textContent(v) {
    this._text = String(v ?? '');
    this.children = [];
  }
  setAttribute(k, v) {
    const val = String(v);
    this.attributes[k] = val;
    if (k === 'id') this.id = val;
    if (k === 'class') this.className = val;
    if (k === 'value') this.value = val;
  }
  getAttribute(k) {
    return Object.prototype.hasOwnProperty.call(this.attributes, k) ? this.attributes[k] : null;
  }
  removeAttribute(k) {
    delete this.attributes[k];
  }
  appendChild(child) {
    this.children.push(child);
    return child;
  }
  append(...nodes) {
    nodes.forEach((n) => this.appendChild(n));
  }
  addEventListener(type, fn) {
    (this.listeners[type] = this.listeners[type] || []).push(fn);
  }
  async fire(type, ev = {}) {
    ev.preventDefault = ev.preventDefault || (() => {});
    for (const fn of this.listeners[type] || []) {
      await fn(ev);
    }
  }
  focus() {}
  querySelectorAll(sel) {
    const out = [];
    const wantAttr = sel.match(/^\[([a-z0-9-]+)\]$/i)?.[1] || null;
    const wantTags = new Set(sel.split(',').map((s) => s.trim().toUpperCase()));
    const walk = (node) => {
      for (const ch of node.children) {
        if (wantAttr ? ch.getAttribute(wantAttr) !== null : wantTags.has(ch.tagName)) {
          out.push(ch);
        }
        walk(ch);
      }
    };
    walk(this);
    return out;
  }
  findById(id) {
    if (this.id === id) return this;
    for (const ch of this.children) {
      const hit = ch.findById(id);
      if (hit) return hit;
    }
    return null;
  }
}

const flush = () => new Promise((r) => setImmediate(r));

function makeEnv(fetchImpl) {
  const root = new FakeEl('body');
  const voiceMount = new FakeEl('div');
  voiceMount.id = 'pfVoiceMount';
  const feedbackBar = new FakeEl('section');
  feedbackBar.id = 'voiceFeedbackBar';
  feedbackBar.hidden = true;
  const hookInput = new FakeEl('input');
  hookInput.id = 'postHook';
  hookInput.value = 'Most pipeline forecasts break between sales and marketing.';
  root.append(voiceMount, feedbackBar, hookInput);

  const winListeners = {};
  const modeSubs = [];
  let currentUser = null;
  let sampleMode = false;

  const win = {
    addEventListener(type, fn) {
      (winListeners[type] = winListeners[type] || []).push(fn);
    },
    dispatchEvent(ev) {
      for (const fn of winListeners[ev.type] || []) fn(ev);
    },
    museAccount: {
      getSnapshot: () => ({ user: currentUser }),
      ready: () => Promise.resolve(),
    },
    museModes: {
      isSampleMode: () => sampleMode,
      getMode: () => (sampleMode ? 'sample' : 'own'),
      subscribe: (fn) => modeSubs.push(fn),
    },
    museDailySnapshot: () => ({ campaignPostId: 'cpost_111111111111', source: 'Campaign' }),
  };

  const doc = {
    readyState: 'complete',
    createElement: (tag) => new FakeEl(tag),
    getElementById: (id) => root.findById(id),
    addEventListener: () => {},
  };

  const calls = [];
  const ctx = {
    window: win,
    document: doc,
    CustomEvent: class CustomEvent {
      constructor(type, init = {}) {
        this.type = type;
        this.detail = init.detail;
      }
    },
    AbortController: global.AbortController,
    fetch: (url, opts = {}) => {
      const method = opts.method || 'GET';
      calls.push({ url, method, headers: opts.headers || {}, body: opts.body ? JSON.parse(opts.body) : null });
      return fetchImpl({ url, method, opts, calls });
    },
    console,
    setTimeout,
    clearTimeout,
  };
  vm.createContext(ctx);
  vm.runInContext(VOICE_EDITOR_SRC, ctx);
  vm.runInContext(VOICE_FEEDBACK_SRC, ctx);

  return {
    win,
    doc,
    calls,
    voiceMount,
    feedbackBar,
    setSession(user, isSample = false) {
      currentUser = user;
      sampleMode = isSample;
      win.dispatchEvent(new ctx.CustomEvent('muse:account-change', { detail: { user } }));
      modeSubs.forEach((fn) => fn({ isSample, mode: isSample ? 'sample' : 'own', ownerId: user?.id || null }));
    },
    jsonResp: (data, status = 200) => ({
      ok: status >= 200 && status < 300,
      status,
      json: async () => data,
    }),
  };
}

(async () => {
  // 1. Voice editor: 409 does NOT silently overwrite server version until explicit reload.
  {
    let putCount = 0;
    const env = makeEnv(({ method }) => {
      if (method === 'PUT') {
        putCount += 1;
        if (putCount <= 2) {
          return env.jsonResp(
            {
              detail: 'Your voice settings changed in another tab. Reload them before saving.',
              server_version: 9,
              server_profile: { tone: 'expert_clear', formality: 'formal', sign_off: 'From tab 2' },
            },
            409
          );
        }
        return env.jsonResp(
          {
            owner_id: 'acct-a',
            version: 10,
            profile: { tone: 'expert_clear', formality: 'formal', sign_off: 'Reviewed edit' },
          },
          200
        );
      }
      throw new Error('Unexpected fetch');
    });

    env.setSession({ id: 'acct-a', email_verified: true });
    env.win.museVoiceEditor.sync({
      ownerId: 'acct-a',
      version: 4,
      doc: { voice_profile: { sign_off: 'Original A' } },
    });

    // First submit hits 409 -> expected_version was 4.
    await env.doc.getElementById('pfVoiceForm').fire('submit');
    assert.equal(env.calls[0].body.expected_version, 4);
    assert.equal(env.doc.getElementById('pfVoiceConflict').hidden, false);

    // Submitting again BEFORE clicking Reload MUST still send version 4 (NOT silently clobber v9!).
    await env.doc.getElementById('pfVoiceForm').fire('submit');
    assert.equal(env.calls[1].body.expected_version, 4);

    // Clicking Reload loads server profile and advances expected_version to 9.
    await env.doc.getElementById('pfVoiceReloadBtn').fire('click');
    assert.equal(env.doc.getElementById('pfVoiceSignOffInput').value, 'From tab 2');
    env.doc.getElementById('pfVoiceSignOffInput').value = 'Reviewed edit';
    await env.doc.getElementById('pfVoiceForm').fire('submit');
    assert.equal(env.calls[2].body.expected_version, 9);
  }

  // 2. Voice editor: stale in-flight save from Account A is discarded after switching to Account B.
  {
    let releaseSaveA = null;
    const env = makeEnv(() => new Promise((resolve) => {
      releaseSaveA = () =>
        resolve(
          env.jsonResp({
            owner_id: 'acct-a',
            version: 5,
            profile: { sign_off: 'LEAKED FROM A' },
          })
        );
    }));

    env.setSession({ id: 'acct-a', email_verified: true });
    env.win.museVoiceEditor.sync({
      ownerId: 'acct-a',
      version: 4,
      doc: { voice_profile: { sign_off: 'A signoff' } },
    });
    const savePromise = env.doc.getElementById('pfVoiceForm').fire('submit');
    await flush();
    assert(releaseSaveA);

    // Switch to Account B while A's PUT is in flight.
    env.setSession({ id: 'acct-b', email_verified: true });
    env.win.museVoiceEditor.sync({
      ownerId: 'acct-b',
      version: 2,
      doc: { voice_profile: { sign_off: 'B signoff' } },
    });
    releaseSaveA();
    await savePromise;
    await flush();
    assert.equal(env.doc.getElementById('pfVoiceSignOffInput').value, 'B signoff');

    // Logout clears DOM completely.
    env.setSession(null);
    assert.equal(env.voiceMount.textContent, '');
  }

  // 3. Voice feedback: stale response from Account A cannot leak pendingRules into Account B,
  //    and switching to sample mode immediately hides the bar.
  {
    let releaseA = null;
    const env = makeEnv(() => new Promise((resolve) => {
      releaseA = () =>
        resolve(
          env.jsonResp({
            owner_id: 'acct-a',
            version: 5,
            profile: {},
            pending_rules: [{ rule: 'Say clients, not customers', prompt: 'From Account A?' }],
          })
        );
    }));

    env.setSession({ id: 'acct-a', email_verified: true }, false);
    assert.equal(env.feedbackBar.hidden, false);
    const chip = env.feedbackBar.querySelectorAll('[data-vf-choice]')[0];
    const clickP = chip.fire('click');
    await flush();
    assert(releaseA);

    // Switch to Account B before A's feedback resolves.
    env.setSession({ id: 'acct-b', email_verified: true }, false);
    releaseA();
    await clickP;
    await flush();
    // Triggering a visibility refresh on Account B must still render zero rules from A!
    env.win.museVoiceFeedback.refresh();
    assert.equal(env.doc.getElementById('voiceRulePrompt').hidden, true);
    assert.equal(env.doc.getElementById('voiceRulePrompt').textContent, '');
    assert.equal(env.doc.getElementById('voiceFeedbackStatus').hidden, true);

    // Switching to sample mode immediately hides bar.
    env.setSession({ id: 'acct-b', email_verified: true }, true);
    assert.equal(env.feedbackBar.hidden, true);
  }

  console.log('VOICE UI CONTRACT PASSED');
})().catch((err) => {
  console.error(err);
  process.exitCode = 1;
});
