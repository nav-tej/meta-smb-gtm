// Execute the shipped research UI with a delayed, entirely synthetic response.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

const elements = {};
function element() {
  return {
    items: [], classList: { toggle() {} }, setAttribute() {}, addEventListener(event, fn) { this[event] = fn; },
    replaceChildren(...items) { this.items = items; }, append(...items) { this.items.push(...items); },
  };
}
let owner = 'a', sample = false, switchMode, headers;
const pending = [];
const saved = new Map();
const current = () => ({ ownerId: owner, isSample: sample });
const window = {
  addEventListener() {},
  museAccount: { getSnapshot: () => ({ user: { id: owner, email_verified: true } }) },
  museModes: {
    current, isSampleMode: () => sample, subscribe(fn) { switchMode = fn; },
    bindAsyncGuard() {
      const start = current();
      return { ...start, isCurrent: () => owner === start.ownerId && sample === start.isSample };
    },
  },
};
const context = {
  window, location: { search: '' }, URL, URLSearchParams, AbortController,
  setTimeout: (fn, ms) => { const t = setTimeout(fn, ms); t.unref?.(); return t; },
  clearTimeout,
  document: { getElementById: id => elements[id] ||= element(), createElement: element },
  localStorage: { getItem: key => saved.get(key), setItem: (key, value) => saved.set(key, value) },
  fetch(url, options) {
    if (url.endsWith('/readiness')) return Promise.resolve({ json: async () => ({}) });
    headers = options.headers;
    return new Promise(resolve => {
      pending.push(data => resolve({ ok: true, json: async () => data }));
    });
  },
};
vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../src/api/static/research.js'), 'utf8'), context);

(async () => {
  const submit = () => elements.researchForm.submit({ preventDefault() {} });
  const result = { business_summary: 'private', targets: [{ name: 'Peer', url: 'https://peer.test' }] };
  const stale = submit();
  assert.equal(headers['X-Muse-Owner'], 'a');
  const finishA = pending.shift();
  owner = 'b';
  switchMode(current());
  // Account B must not be locked out while Account A's request is still in flight.
  assert.equal(elements.discoverTargets.disabled, false);
  const valid = submit();
  assert.equal(pending.length, 1);
  assert.equal(headers['X-Muse-Owner'], 'b');
  const finishB = pending.shift();
  // Account A's late response must neither render nor unlock Account B's active request.
  finishA(result);
  await stale;
  assert.equal(saved.size, 0);
  assert.equal(elements.researchTargets.items.length, 0);
  assert.equal(elements.discoverTargets.disabled, true);
  finishB(result);
  await valid;
  assert.equal(elements.discoverTargets.disabled, false);
  assert.ok(saved.has('muse-research:b'));
  const card = elements.researchTargets.items.find(node => node.className === 'research-target');
  const lateBrief = card.items.at(-1).click();
  const finishBrief = pending.shift();
  sample = true;
  switchMode(current());
  finishBrief({ summary: 'private brief' });
  await lateBrief;
  assert.equal(elements.researchBrief.items.length, 0);
  const example = submit();
  assert.equal(headers['X-Muse-Owner'], undefined);
  pending.shift()({ business_summary: 'sample', targets: [] });
  await example;
  assert.ok(saved.has('muse-research:sample'));
})().catch(error => { console.error(error); process.exitCode = 1; });
