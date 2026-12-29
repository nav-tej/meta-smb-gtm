'use strict';
// Contract tests for src/api/static/growth-memory.js:
// - Immediate clear of form, memory, version & pending owner state on mode/account/logout/unverified changes.
// - Rejects stale responses (delayed / ABA) and mismatching owner_id responses.
// - Blocks writes until loaded for the active verified owner and blocks stale DOM edits.
// - No blind retry on 409: reloads latest server state and surfaces conflict notice.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const code = fs.readFileSync(
  path.join(__dirname, '../src/api/static/growth-memory.js'),
  'utf8'
);

const copy = (v) => JSON.parse(JSON.stringify(v));
const flush = async () => {
  await new Promise((r) => setImmediate(r));
  await new Promise((r) => setImmediate(r));
  await new Promise((r) => setImmediate(r));
};

function makeHarness(initialHandler) {
  const calls = [];
  const dispatched = [];
  const winListeners = new Map();
  const modeListeners = new Set();

  class Element {
    constructor(tag) {
      this.tagName = String(tag).toLowerCase();
      this.children = [];
      this.handlers = new Map();
      this.attributes = {};
      this._text = '';
      this.id = '';
      this.className = '';
      this.hidden = false;
      this.disabled = false;
      this.value = '';
    }
    get textContent() {
      if (this.children.length) {
        return this.children.map((c) => c.textContent || '').join('');
      }
      return this._text;
    }
    set textContent(val) {
      this._text = String(val ?? '');
      this.children = [];
    }
    setAttribute(name, value) {
      const str = String(value);
      this.attributes[name] = str;
      if (name === 'id') this.id = str;
      if (name === 'class') this.className = str;
      if (name === 'hidden') this.hidden = true;
      if (name === 'disabled') this.disabled = true;
    }
    append(...nodes) {
      this.children.push(...nodes);
    }
    appendChild(node) {
      this.children.push(node);
      return node;
    }
    addEventListener(type, fn) {
      if (!this.handlers.has(type)) this.handlers.set(type, []);
      this.handlers.get(type).push(fn);
    }
    async fire(type, ev = {}) {
      const list = this.handlers.get(type) || [];
      const event = { preventDefault() {}, ...ev };
      for (const fn of list) {
        await fn(event);
      }
      await flush();
    }
    find(predicate) {
      if (predicate(this)) return this;
      for (const child of this.children) {
        if (child && typeof child.find === 'function') {
          const hit = child.find(predicate);
          if (hit) return hit;
        }
      }
      return null;
    }
    findAll(predicate, out = []) {
      if (predicate(this)) out.push(this);
      for (const child of this.children) {
        if (child && typeof child.findAll === 'function') {
          child.findAll(predicate, out);
        }
      }
      return out;
    }
    querySelectorAll(selector) {
      const tags = new Set(
        String(selector)
          .split(',')
          .map((s) => s.trim().toLowerCase())
          .filter(Boolean)
      );
      return this.findAll((el) => el !== this && tags.has(el.tagName));
    }
  }

  const section = new Element('section');
  section.setAttribute('id', 'pfLearnedSection');
  section.hidden = true;
  const mount = new Element('div');
  mount.setAttribute('id', 'pfLearnedMount');
  section.appendChild(mount);

  let accountSnap = {
    configured: true,
    user: null,
    usage: null,
    live_available: false,
    auth_status: 'signed_out',
    auth_error: null,
  };
  let sampleMode = false;
  let revision = 1;
  let fetchHandler = initialHandler;

  function computeMode() {
    const authStatus = accountSnap.auth_status || (accountSnap.user ? 'authenticated' : 'signed_out');
    const ownerId = accountSnap.user?.id || null;
    let state = 'guest_entry';
    let mode = 'own';
    if (authStatus === 'loading') {
      state = 'loading';
      mode = 'loading';
    } else if (authStatus === 'error') {
      state = 'error';
      mode = 'error';
    } else if (authStatus === 'expired') {
      state = 'expired';
      mode = 'expired';
    } else if (ownerId) {
      state = sampleMode ? 'account_sample' : 'account_own';
      mode = sampleMode ? 'sample' : 'own';
    } else {
      state = sampleMode ? 'guest_sample' : 'guest_entry';
      mode = sampleMode ? 'sample' : 'own';
    }
    return Object.freeze({
      state,
      mode,
      isSample: state === 'account_sample' || state === 'guest_sample',
      isLoading: state === 'loading',
      isError: state === 'error',
      isExpired: state === 'expired',
      isAuthenticated: Boolean(ownerId) && (state === 'account_own' || state === 'account_sample'),
      isOwnWorkspace: state === 'account_own',
      ownerId,
      user: ownerId ? copy(accountSnap.user) : null,
      authStatus,
      revision,
      snapshot: copy(accountSnap),
    });
  }

  const win = {
    location: { search: '', pathname: '/profile', href: 'http://localhost/profile' },
    addEventListener(type, fn) {
      if (!winListeners.has(type)) winListeners.set(type, []);
      winListeners.get(type).push(fn);
    },
    dispatchEvent(ev) {
      dispatched.push(ev);
      const list = winListeners.get(ev.type) || [];
      for (const fn of list) fn(ev);
    },
    museAccount: {
      getSnapshot: () => copy(accountSnap),
    },
    museModes: {
      current: () => computeMode(),
      isSampleMode: () => computeMode().isSample,
      subscribe: (fn) => {
        modeListeners.add(fn);
        return () => modeListeners.delete(fn);
      },
      resolve: async () => computeMode(),
    },
  };

  class MockCustomEvent {
    constructor(type, opts = {}) {
      this.type = type;
      this.detail = opts.detail;
    }
  }

  function emitModeAndAccount() {
    revision += 1;
    const m = computeMode();
    for (const fn of modeListeners) fn(m);
    win.dispatchEvent(new MockCustomEvent('muse:mode-change', { detail: m }));
    win.dispatchEvent(new MockCustomEvent('muse:account-change', { detail: copy(accountSnap) }));
  }

  const doc = {
    createElement: (tag) => new Element(tag),
    createTextNode: (text) => ({ textContent: String(text ?? ''), children: [] }),
    getElementById: (id) => section.find((el) => el.id === id),
  };

  async function mockFetch(url, init = {}) {
    const method = String(init.method || 'GET').toUpperCase();
    const headers = { ...(init.headers || {}) };
    const body = init.body ? JSON.parse(init.body) : null;
    const rec = { url, method, headers, body, aborted: false };
    if (init.signal) {
      if (init.signal.aborted) rec.aborted = true;
      else init.signal.addEventListener('abort', () => { rec.aborted = true; });
    }
    calls.push(rec);
    return fetchHandler(rec, init);
  }

  const context = {
    console,
    URLSearchParams,
    AbortController,
    CustomEvent: MockCustomEvent,
    document: doc,
    window: win,
    fetch: mockFetch,
  };
  win.window = win;
  vm.runInNewContext(code, context);

  return {
    section,
    mount,
    calls,
    dispatched,
    doc,
    win,
    CustomEvent: MockCustomEvent,
    setFetchHandler: (fn) => {
      fetchHandler = fn;
    },
    setSession: ({
      ownerId = null,
      verified = true,
      authStatus = null,
      sample = false,
    } = {}) => {
      sampleMode = Boolean(sample);
      accountSnap = {
        configured: true,
        user: ownerId
          ? { id: ownerId, email: `${ownerId}@example.test`, email_verified: verified }
          : null,
        usage: null,
        live_available: Boolean(ownerId && verified),
        auth_status: authStatus || (ownerId ? 'authenticated' : 'signed_out'),
        auth_error: null,
      };
      emitModeAndAccount();
    },
    jsonResp: (data, status = 200) => ({
      ok: status >= 200 && status < 300,
      status,
      json: async () => copy(data),
    }),
  };
}

const MEM_A = {
  version: 1,
  objective: 'Account A objective',
  objective_source: 'seller',
  learnings: [
    {
      id: 'lrn_aaaaaaaaaaaa',
      kind: 'works',
      text: 'Account A private learning',
      evidence: ['cpost_a1'],
      confidence: 'early',
      status: 'active',
      first_seen: '2026-12-28T10:00:00Z',
      last_confirmed: '2026-12-28T10:00:00Z',
    },
  ],
  next_experiments: [],
  history: [],
};

const MEM_B = {
  version: 1,
  objective: 'Account B objective',
  objective_source: 'seller',
  learnings: [
    {
      id: 'lrn_bbbbbbbbbbbb',
      kind: 'works',
      text: 'Account B private learning',
      evidence: ['cpost_b1'],
      confidence: 'repeated',
      status: 'active',
      first_seen: '2026-12-28T11:00:00Z',
      last_confirmed: '2026-12-28T11:00:00Z',
    },
  ],
  next_experiments: [],
  history: [],
};

(async () => {
  // 1. Immediate clear on mode change (sample), unverified account, logout, loading/error/expired.
  {
    const h = makeHarness((req) => {
      if (req.url === '/api/v1/growth-memory' && req.headers['X-Muse-Owner'] === 'acct-a') {
        return h.jsonResp({ owner_id: 'acct-a', version: 3, memory: MEM_A });
      }
      throw new Error(`Unexpected request: ${req.method} ${req.url}`);
    });
    await flush();
    assert.equal(h.section.hidden, true);
    assert.equal(h.calls.length, 0);

    h.setSession({ ownerId: 'acct-a', verified: true });
    await flush();
    assert.equal(h.section.hidden, false);
    const input = h.doc.getElementById('gmObjectiveInput');
    const form = h.doc.getElementById('gmObjectiveForm');
    assert.equal(input.value, 'Account A objective');
    input.value = 'Unsaved secret draft for A';

    // Switch to sample mode -> form, DOM, and state cleared synchronously.
    h.setSession({ ownerId: 'acct-a', verified: true, sample: true });
    assert.equal(h.section.hidden, true);
    assert.equal(h.mount.textContent, '');
    assert.equal(input.value, '');
    const callsBeforeStale = h.calls.length;
    await form.fire('submit');
    assert.equal(h.calls.length, callsBeforeStale, 'Stale form must not write in sample mode');

    // Return to verified own mode -> reloads A.
    h.setSession({ ownerId: 'acct-a', verified: true, sample: false });
    await flush();
    assert.equal(h.section.hidden, false);
    const input2 = h.doc.getElementById('gmObjectiveInput');
    assert.equal(input2.value, 'Account A objective');
    input2.value = 'Unsaved draft before unverified';

    // Transition to unverified email -> cleared immediately, zero GET sent.
    const callsBeforeUnverified = h.calls.length;
    h.setSession({ ownerId: 'acct-a', verified: false });
    assert.equal(h.section.hidden, true);
    assert.equal(h.mount.textContent, '');
    assert.equal(input2.value, '');
    await flush();
    assert.equal(h.calls.length, callsBeforeUnverified);

    // Return to verified A, then logout -> cleared immediately.
    h.setSession({ ownerId: 'acct-a', verified: true });
    await flush();
    assert.equal(h.section.hidden, false);
    const dismissBtn = h.mount.find((el) => el.attributes['data-dismiss-learning'] === 'lrn_aaaaaaaaaaaa');
    h.setSession({ ownerId: null, authStatus: 'signed_out' });
    assert.equal(h.section.hidden, true);
    assert.equal(h.mount.textContent, '');
    const callsBeforeLogoutClick = h.calls.length;
    await dismissBtn.fire('click');
    assert.equal(h.calls.length, callsBeforeLogoutClick, 'Stale dismiss after logout must be blocked');

    // Return to verified A, then expired/error/loading -> cleared immediately each time.
    for (const badStatus of ['expired', 'error', 'loading']) {
      h.setSession({ ownerId: 'acct-a', verified: true });
      await flush();
      assert.equal(h.section.hidden, false);
      const inp = h.doc.getElementById('gmObjectiveInput');
      inp.value = `Draft before ${badStatus}`;
      h.setSession({ ownerId: 'acct-a', verified: true, authStatus: badStatus });
      assert.equal(h.section.hidden, true, `Must hide immediately on ${badStatus}`);
      assert.equal(h.mount.textContent, '', `Must clear mount immediately on ${badStatus}`);
      assert.equal(inp.value, '', `Must clear input immediately on ${badStatus}`);
    }
  }

  // 2. Account A -> B with delayed load, in-flight stale A edit, mismatched owner_id, and stale DOM edit.
  {
    let releasePutA = null;
    let releaseGetB = null;
    let bGetMode = 'mismatch';

    const h = makeHarness((req) => {
      const owner = req.headers['X-Muse-Owner'];
      if (req.method === 'GET' && req.url === '/api/v1/growth-memory' && owner === 'acct-a') {
        return h.jsonResp({ owner_id: 'acct-a', version: 3, memory: MEM_A });
      }
      if (req.method === 'PUT' && req.url === '/api/v1/growth-memory/objective' && owner === 'acct-a') {
        return new Promise((resolve) => {
          releasePutA = () =>
            resolve(
              h.jsonResp({
                owner_id: 'acct-a',
                version: 4,
                memory: { ...MEM_A, objective: 'Stale A saved objective' },
              })
            );
        });
      }
      if (req.method === 'GET' && req.url === '/api/v1/growth-memory' && owner === 'acct-b') {
        return new Promise((resolve) => {
          releaseGetB = () => {
            if (bGetMode === 'mismatch') {
              resolve(h.jsonResp({ owner_id: 'acct-a', version: 9, memory: MEM_A }));
            } else {
              resolve(h.jsonResp({ owner_id: 'acct-b', version: 7, memory: MEM_B }));
            }
          };
        });
      }
      if (req.method === 'PUT' && req.url === '/api/v1/growth-memory/objective' && owner === 'acct-b') {
        return h.jsonResp({
          owner_id: 'acct-b',
          version: 8,
          memory: { ...MEM_B, objective: req.body.objective },
        });
      }
      throw new Error(`Unexpected request: ${req.method} ${req.url} (${owner})`);
    });

    h.setSession({ ownerId: 'acct-a', verified: true });
    await flush();
    assert.equal(h.section.hidden, false);
    const formA = h.doc.getElementById('gmObjectiveForm');
    const inputA = h.doc.getElementById('gmObjectiveInput');
    const dismissA = h.mount.find((el) => el.attributes['data-dismiss-learning'] === 'lrn_aaaaaaaaaaaa');
    assert.equal(inputA.value, 'Account A objective');

    // Start an in-flight edit on Account A (held before response).
    inputA.value = 'Stale A edit in flight';
    const pendingSubmitA = formA.fire('submit');
    await flush();
    assert(releasePutA, 'Account A PUT should be in flight');
    const putACall = h.calls.find((c) => c.method === 'PUT' && c.headers['X-Muse-Owner'] === 'acct-a');

    // Switch to Account B while A's PUT is in flight and B's GET is delayed!
    h.setSession({ ownerId: 'acct-b', verified: true });
    // Immediately cleared before B's GET settles; A's in-flight PUT aborted!
    assert.equal(putACall.aborted, true, 'Switching owner must abort in-flight write');
    assert.equal(h.section.hidden, true);
    assert.equal(h.mount.textContent, '');
    assert.equal(inputA.value, '');

    // Foreign workspace-version event while B is unloaded must NOT enable writes.
    h.win.dispatchEvent(
      new h.CustomEvent('muse:workspace-version', {
        detail: { owner: 'acct-b', version: 7 },
      })
    );

    // Attempt stale form submit & dismiss from A while B is still loading -> 0 new writes!
    const writesWhileLoading = h.calls.filter((c) => c.method !== 'GET').length;
    inputA.value = 'Sneak A text into B';
    await formA.fire('submit');
    await dismissA.fire('click');
    assert.equal(
      h.calls.filter((c) => c.method !== 'GET').length,
      writesWhileLoading,
      'Writes must be blocked while B has not finished loading'
    );

    // Release Account A's stale PUT response -> MUST be rejected (zero render, zero version broadcast).
    const versionEventsBefore = h.dispatched.filter((e) => e.type === 'muse:workspace-version').length;
    releasePutA();
    await pendingSubmitA;
    await flush();
    assert.equal(h.section.hidden, true);
    assert.equal(h.mount.textContent, '');
    assert.equal(
      h.dispatched.filter((e) => e.type === 'muse:workspace-version').length,
      versionEventsBefore
    );

    // Release B's delayed GET with MISMATCHING owner_id ('acct-a') -> MUST be rejected!
    assert(releaseGetB, 'B GET should be pending');
    releaseGetB();
    releaseGetB = null;
    await flush();
    assert.equal(h.section.hidden, true, 'Mismatched owner_id GET must stay hidden');
    assert.equal(h.mount.textContent, '', 'Mismatched owner_id GET must not render A data');

    // Reload B cleanly (logout -> B) with valid matching owner_id 'acct-b'.
    bGetMode = 'valid';
    h.setSession({ ownerId: null, authStatus: 'signed_out' });
    h.setSession({ ownerId: 'acct-b', verified: true });
    await flush();
    assert(releaseGetB);
    releaseGetB();
    await flush();
    assert.equal(h.section.hidden, false);
    assert.equal(h.doc.getElementById('gmObjectiveInput').value, 'Account B objective');
    assert(!h.mount.textContent.includes('Account A'));

    // Even AFTER B is loaded, firing A's stale form/button MUST NOT write to B!
    const writesAfterBLoad = h.calls.filter((c) => c.method !== 'GET').length;
    inputA.value = 'Stale A form overwrite';
    await formA.fire('submit');
    await dismissA.fire('click');
    assert.equal(
      h.calls.filter((c) => c.method !== 'GET').length,
      writesAfterBLoad,
      'Stale A form/button must never write into B'
    );

    // Real edit on B's own form succeeds with expected_owner='acct-b' and expected_version=7.
    const formB = h.doc.getElementById('gmObjectiveForm');
    const inputB = h.doc.getElementById('gmObjectiveInput');
    inputB.value = 'Account B updated goal';
    await formB.fire('submit');
    const putB = h.calls.filter((c) => c.method === 'PUT' && c.headers['X-Muse-Owner'] === 'acct-b');
    assert.equal(putB.length, 1);
    assert.deepEqual(putB[0].body, {
      objective: 'Account B updated goal',
      expected_owner: 'acct-b',
      expected_version: 7,
    });
    assert.equal(h.doc.getElementById('gmObjectiveInput').value, 'Account B updated goal');
  }

  // 3. Account A -> B with FAILED load (HTTP 500 + network error) clears A and blocks writes.
  {
    let failMode = '500';
    const h = makeHarness((req) => {
      const owner = req.headers['X-Muse-Owner'];
      if (req.method === 'GET' && owner === 'acct-a') {
        return h.jsonResp({ owner_id: 'acct-a', version: 3, memory: MEM_A });
      }
      if (req.method === 'GET' && owner === 'acct-b') {
        if (failMode === '500') return h.jsonResp({ detail: 'Server unavailable' }, 500);
        return Promise.reject(new Error('Network down'));
      }
      throw new Error(`Unexpected write on failed load: ${req.method} ${req.url}`);
    });

    h.setSession({ ownerId: 'acct-a', verified: true });
    await flush();
    assert.equal(h.section.hidden, false);
    const formA = h.doc.getElementById('gmObjectiveForm');
    const inputA = h.doc.getElementById('gmObjectiveInput');

    // Switch A -> B (500 failure)
    h.setSession({ ownerId: 'acct-b', verified: true });
    await flush();
    assert.equal(h.section.hidden, true);
    assert.equal(h.mount.textContent, '');
    assert.equal(inputA.value, '');
    inputA.value = 'Should not write after 500';
    await formA.fire('submit');
    assert.equal(h.calls.filter((c) => c.method !== 'GET').length, 0);

    // Switch B -> A -> B (network error failure)
    failMode = 'network';
    h.setSession({ ownerId: 'acct-a', verified: true });
    await flush();
    assert.equal(h.section.hidden, false);
    const formA2 = h.doc.getElementById('gmObjectiveForm');
    h.setSession({ ownerId: 'acct-b', verified: true });
    await flush();
    assert.equal(h.section.hidden, true);
    assert.equal(h.mount.textContent, '');
    await formA2.fire('submit');
    assert.equal(h.calls.filter((c) => c.method !== 'GET').length, 0);
  }

  // 4. 409 conflict on PUT and POST: NO blind retry; reloads from server and shows conflict.
  {
    let serverVersion = 7;
    let serverMemory = copy(MEM_B);
    let force409 = true;
    let forceOwner409 = false;

    const h = makeHarness((req) => {
      if (req.method === 'GET' && req.url === '/api/v1/growth-memory') {
        return h.jsonResp({ owner_id: 'acct-b', version: serverVersion, memory: serverMemory });
      }
      if (req.method === 'PUT' && req.url === '/api/v1/growth-memory/objective') {
        if (force409) {
          force409 = false;
          serverVersion = 8;
          serverMemory = { ...serverMemory, objective: 'Updated in another tab' };
          return h.jsonResp(
            {
              detail: 'Your workspace changed in another tab. Reload before updating what we learned.',
              server_version: 8,
              server_memory: serverMemory,
            },
            409
          );
        }
        assert.equal(req.body.expected_version, serverVersion);
        serverVersion += 1;
        serverMemory = { ...serverMemory, objective: req.body.objective };
        return h.jsonResp({ owner_id: 'acct-b', version: serverVersion, memory: serverMemory });
      }
      if (req.method === 'POST' && req.url.endsWith('/dismiss')) {
        if (forceOwner409) {
          return h.jsonResp(
            { detail: 'The account changed while saving. Reload your workspace before saving.' },
            409
          );
        }
        serverVersion = 10;
        return h.jsonResp(
          {
            detail: 'Your workspace changed in another tab. Reload before updating what we learned.',
            server_version: 10,
            server_memory: serverMemory,
          },
          409
        );
      }
      throw new Error(`Unexpected request: ${req.method} ${req.url}`);
    });

    h.setSession({ ownerId: 'acct-b', verified: true });
    await flush();
    assert.equal(h.doc.getElementById('gmObjectiveInput').value, 'Account B objective');

    // Submit edit -> hits 409 -> MUST send only 1 PUT (no blind retry) + 1 reload GET!
    const staleForm = h.doc.getElementById('gmObjectiveForm');
    const staleInput = h.doc.getElementById('gmObjectiveInput');
    staleInput.value = 'My stale edit';
    // Another component saved the workspace. Its broadcast did not load that
    // version of memory into this form.
    h.win.dispatchEvent(new h.CustomEvent('muse:workspace-version', {
      detail: { owner: 'acct-b', version: 8 },
    }));
    await staleForm.fire('submit');

    const putsAfter409 = h.calls.filter((c) => c.method === 'PUT');
    const getsAfter409 = h.calls.filter((c) => c.method === 'GET');
    assert.equal(putsAfter409[0].body.expected_version, 7);
    assert.equal(putsAfter409.length, 1, 'Must NOT blind-retry PUT on 409');
    assert.equal(getsAfter409.length, 2, 'Must reload via GET after 409');
    assert.equal(h.doc.getElementById('gmObjectiveInput').value, 'Updated in another tab');
    const status = h.doc.getElementById('gmStatus');
    assert(status, 'Conflict status notice must render');
    assert.equal(status.attributes['data-gm-conflict'], 'true');
    assert(status.className.includes('is-error'));
    assert(/another tab/i.test(status.textContent) && /latest version/i.test(status.textContent));

    staleInput.value = 'Queued edit from old form';
    await staleForm.fire('submit');
    assert.equal(h.calls.filter((c) => c.method === 'PUT').length, 1);
    // User can now review and explicitly save against reloaded version 8.
    h.doc.getElementById('gmObjectiveInput').value = 'My reviewed edit';
    await h.doc.getElementById('gmObjectiveForm').fire('submit');
    const putsAfterReview = h.calls.filter((c) => c.method === 'PUT');
    assert.equal(putsAfterReview.length, 2);
    assert.equal(putsAfterReview[1].body.expected_version, 8);
    assert.equal(h.doc.getElementById('gmObjectiveInput').value, 'My reviewed edit');

    // 409 on dismiss -> NO blind retry POST, reloads GET and shows conflict.
    const dismissBtn = h.mount.find((el) => el.attributes['data-dismiss-learning'] === 'lrn_bbbbbbbbbbbb');
    await dismissBtn.fire('click');
    assert.equal(h.calls.filter((c) => c.method === 'POST').length, 1, 'No blind retry POST on 409');
    assert.equal(h.calls.filter((c) => c.method === 'GET').length, 3, 'Reloads via GET on POST 409');
    assert.equal(h.doc.getElementById('gmStatus').attributes['data-gm-conflict'], 'true');

    // 409 owner mismatch -> immediately clears all state & hides section without reloading.
    forceOwner409 = true;
    const dismissBtn2 = h.mount.find((el) => el.attributes['data-dismiss-learning'] === 'lrn_bbbbbbbbbbbb');
    await dismissBtn2.fire('click');
    assert.equal(h.section.hidden, true, 'Owner-mismatch 409 must clear and hide panel');
    assert.equal(h.mount.textContent, '');
    assert.equal(h.calls.filter((c) => c.method === 'GET').length, 3, 'No reload GET after owner-mismatch 409');
  }

  // 5. A -> B -> A bounce rejects delayed first A load even though owner_id matches 'acct-a'.
  {
    let aCalls = 0;
    let releaseA1 = null;
    const h = makeHarness((req) => {
      const owner = req.headers['X-Muse-Owner'];
      if (req.method === 'GET' && owner === 'acct-a') {
        aCalls += 1;
        if (aCalls === 1) {
          return new Promise((resolve) => {
            releaseA1 = () =>
              resolve(
                h.jsonResp({
                  owner_id: 'acct-a',
                  version: 1,
                  memory: { ...MEM_A, objective: 'STALE A1' },
                })
              );
          });
        }
        return h.jsonResp({
          owner_id: 'acct-a',
          version: 2,
          memory: { ...MEM_A, objective: 'FRESH A2' },
        });
      }
      if (req.method === 'GET' && owner === 'acct-b') {
        return h.jsonResp({ detail: 'Unavailable' }, 500);
      }
      throw new Error(`Unexpected request: ${req.method} ${req.url}`);
    });

    h.setSession({ ownerId: 'acct-a', verified: true });
    await flush();
    assert(releaseA1);
    h.setSession({ ownerId: 'acct-b', verified: true });
    await flush();
    h.setSession({ ownerId: 'acct-a', verified: true });
    await flush();
    assert.equal(h.doc.getElementById('gmObjectiveInput').value, 'FRESH A2');

    // Now release the stale first A response -> must NOT overwrite FRESH A2!
    releaseA1();
    await flush();
    assert.equal(h.doc.getElementById('gmObjectiveInput').value, 'FRESH A2');
  }

  console.log('GROWTH MEMORY UI CONTRACT PASSED');
})().catch((err) => {
  console.error(err);
  process.exitCode = 1;
});
