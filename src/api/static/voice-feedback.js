'use strict';
/**
 * Create "Sounds like you?" voice feedback bar (/today), Growth Memory Voice P1 (Dec 29).
 *
 * Zero network calls on page load (stays within the /today API-calls budget).
 * Hidden in sample mode and when signed out.
 * Saves one-tap feedback with the active draft id as evidence via POST /api/v1/voice/feedback,
 * and surfaces repeated-edit learned rule confirmations via POST /api/v1/voice/rules/decide.
 * Never sends starter-post words off-device.
 */
(() => {
  const CHOICES = [
    { value: 'sounds_like_me', label: 'Sounds like me' },
    { value: 'more_casual', label: 'More casual' },
    { value: 'more_formal', label: 'More formal' },
    { value: 'shorter', label: 'Shorter' },
    { value: 'not_my_voice', label: 'Not my voice' },
  ];

  const CONFIRM_COPY = {
    sounds_like_me: 'Saved. We will keep leaning toward this voice.',
    more_casual: 'Saved. We will write in a more casual voice next time.',
    more_formal: 'Saved. We will write in a more formal voice next time.',
    shorter: 'Saved. We will keep your next drafts shorter.',
    not_my_voice: 'Noted. You can tune your words and rules in your voice guide.',
  };

  let sessionGen = 0;
  let activeOwner = '';
  let workspaceVersion = null;
  let selectedChoice = '';
  let pendingRules = [];
  let busy = false;
  let mounted = false;
  let writeAbort = null;

  function abortWrite() {
    if (!writeAbort) return;
    try {
      writeAbort.abort();
    } catch (_) {}
    writeAbort = null;
  }

  function isCurrentSession(owner, gen) {
    return Boolean(owner && activeOwner === owner && gen === sessionGen && !isSampleMode());
  }

  function clearSessionState() {
    sessionGen += 1;
    abortWrite();
    activeOwner = '';
    workspaceVersion = null;
    selectedChoice = '';
    pendingRules = [];
    busy = false;
    setStatus('');
    const bar = $('voiceFeedbackBar');
    if (bar) bar.hidden = true;
    updateChipStates();
  }

  function $(id) {
    return document.getElementById(id);
  }

  function el(tag, attrs = {}, text = '') {
    const node = document.createElement(tag);
    Object.entries(attrs).forEach(([k, v]) => {
      if (v === false || v === null || v === undefined) return;
      if (v === true) node.setAttribute(k, '');
      else node.setAttribute(k, String(v));
    });
    if (text) node.textContent = text;
    return node;
  }

  function isSampleMode() {
    if (window.museModes?.isSampleMode?.()) return true;
    const mode = window.museModes?.getMode?.();
    return mode === 'sample';
  }

  function verifiedOwnerId() {
    const snap = window.museAccount?.getSnapshot?.();
    const user = snap?.user;
    if (!user || !user.id || !user.email_verified) return '';
    return String(user.id);
  }

  function setStatus(text, isError = false) {
    const node = $('voiceFeedbackStatus');
    if (!node) return;
    if (!text) {
      node.hidden = true;
      node.textContent = '';
      node.classList.remove('is-error');
      return;
    }
    node.hidden = false;
    node.textContent = text;
    node.classList.toggle('is-error', Boolean(isError));
  }

  function emitVersion(owner, version) {
    if (!owner || !Number.isFinite(Number(version))) return;
    workspaceVersion = Number(version);
    try {
      window.dispatchEvent(
        new CustomEvent('muse:workspace-version', {
          detail: { owner, version: workspaceVersion },
        })
      );
    } catch (_) {
      /* ignore custom event errors */
    }
  }

  function activeDraftMeta() {
    const snap = window.museDailySnapshot?.() || {};
    const isStarter = snap.source === 'From your starter post';
    const draftId = snap.campaignPostId || snap.setupPostId || snap.idea_id || null;
    const draftKind = snap.campaignPostId
      ? 'campaign_post'
      : snap.setupPostId
        ? 'setup_post'
        : 'draft';
    const rawHook = $('postHook')?.value || '';
    const cleanedHook = String(rawHook).replace(/\s+/g, ' ').trim();
    const sampleLine =
      !isStarter && cleanedHook.length >= 15 && cleanedHook.length <= 200 ? cleanedHook : null;
    return {
      draft_id: draftId ? String(draftId).slice(0, 120) : null,
      draft_kind: draftKind,
      sample_line: sampleLine,
    };
  }

  function renderPendingRule() {
    const wrap = $('voiceRulePrompt');
    if (!wrap) return;
    wrap.textContent = '';
    const first = Array.isArray(pendingRules) && pendingRules.length ? pendingRules[0] : null;
    if (!first || !first.rule) {
      wrap.hidden = true;
      return;
    }
    wrap.hidden = false;
    const promptText =
      first.prompt || `Remember this rule from your recent edits: "${first.rule}"?`;
    wrap.appendChild(el('p', { class: 'vf-rule-text', id: 'vfRulePromptText' }, promptText));
    const actions = el('div', { class: 'vf-rule-actions' });
    const yesBtn = el(
      'button',
      {
        type: 'button',
        id: 'vfRuleAcceptBtn',
        class: 'vf-chip vf-rule-btn',
        disabled: busy,
      },
      'Yes, remember'
    );
    yesBtn.addEventListener('click', () => decideRule(first.rule, 'accept'));
    const noBtn = el(
      'button',
      {
        type: 'button',
        id: 'vfRuleDeclineBtn',
        class: 'vf-chip vf-chip-quiet vf-rule-btn',
        disabled: busy,
      },
      'No thanks'
    );
    noBtn.addEventListener('click', () => decideRule(first.rule, 'decline'));
    actions.append(yesBtn, noBtn);
    wrap.appendChild(actions);
  }

  function updateChipStates() {
    const bar = $('voiceFeedbackBar');
    if (!bar) return;
    bar.querySelectorAll('[data-vf-choice]').forEach((btn) => {
      const val = btn.getAttribute('data-vf-choice');
      btn.setAttribute('aria-pressed', val === selectedChoice ? 'true' : 'false');
      btn.disabled = busy;
    });
    renderPendingRule();
  }

  async function submitFeedback(choice) {
    if (!activeOwner || busy || isSampleMode()) return;
    const ownerAtStart = activeOwner;
    const genAtStart = sessionGen;
    busy = true;
    selectedChoice = choice;
    updateChipStates();
    setStatus('Saving your voice feedback...');

    const meta = activeDraftMeta();
    const payload = {
      choice,
      draft_id: meta.draft_id,
      draft_kind: meta.draft_kind,
      sample_line: choice === 'sounds_like_me' ? meta.sample_line : null,
      expected_owner: ownerAtStart,
    };
    if (workspaceVersion !== null) payload.expected_version = workspaceVersion;

    abortWrite();
    const ctrl = typeof AbortController === 'function' ? new AbortController() : null;
    writeAbort = ctrl;

    try {
      const resp = await fetch('/api/v1/voice/feedback', {
        method: 'POST',
        credentials: 'same-origin',
        headers: {
          'Content-Type': 'application/json',
          'X-Muse-Owner': ownerAtStart,
        },
        body: JSON.stringify(payload),
        signal: ctrl ? ctrl.signal : undefined,
      });
      const data = await resp.json().catch(() => ({}));
      if (!isCurrentSession(ownerAtStart, genAtStart)) return;
      if (resp.status === 409) {
        if (Number.isFinite(Number(data?.server_version))) {
          emitVersion(ownerAtStart, Number(data.server_version));
          setStatus('Your voice settings changed in another tab. Tap again to save.', true);
        } else if (/account changed/i.test(String(data?.detail || ''))) {
          clearSessionState();
        } else {
          setStatus(data?.detail || 'Your voice settings changed in another tab. Reload before saving.', true);
        }
        return;
      }
      if (!resp.ok) {
        setStatus(data?.detail || 'We could not save your voice feedback right now.', true);
        return;
      }
      if (data?.owner_id && data.owner_id !== ownerAtStart) {
        clearSessionState();
        return;
      }
      if (Number.isFinite(Number(data?.version))) {
        emitVersion(ownerAtStart, Number(data.version));
      }
      pendingRules = Array.isArray(data?.pending_rules) ? data.pending_rules : [];
      setStatus(CONFIRM_COPY[choice] || 'Saved to your voice guide.');
    } catch (err) {
      if (err && err.name === 'AbortError') return;
      if (!isCurrentSession(ownerAtStart, genAtStart)) return;
      setStatus('We could not reach the server to save your voice feedback.', true);
    } finally {
      if (writeAbort === ctrl) writeAbort = null;
      if (isCurrentSession(ownerAtStart, genAtStart)) {
        busy = false;
        updateChipStates();
      }
    }
  }

  async function decideRule(rule, decision) {
    if (!activeOwner || busy || !rule || isSampleMode()) return;
    const ownerAtStart = activeOwner;
    const genAtStart = sessionGen;
    busy = true;
    updateChipStates();
    setStatus(decision === 'accept' ? 'Saving rule...' : 'Dismissing suggestion...');

    const payload = {
      rule,
      decision,
      expected_owner: ownerAtStart,
    };
    if (workspaceVersion !== null) payload.expected_version = workspaceVersion;

    abortWrite();
    const ctrl = typeof AbortController === 'function' ? new AbortController() : null;
    writeAbort = ctrl;

    try {
      const resp = await fetch('/api/v1/voice/rules/decide', {
        method: 'POST',
        credentials: 'same-origin',
        headers: {
          'Content-Type': 'application/json',
          'X-Muse-Owner': ownerAtStart,
        },
        body: JSON.stringify(payload),
        signal: ctrl ? ctrl.signal : undefined,
      });
      const data = await resp.json().catch(() => ({}));
      if (!isCurrentSession(ownerAtStart, genAtStart)) return;
      if (resp.status === 409) {
        if (Number.isFinite(Number(data?.server_version))) {
          emitVersion(ownerAtStart, Number(data.server_version));
          setStatus('Your voice settings changed in another tab. Try that choice again.', true);
        } else if (/account changed/i.test(String(data?.detail || ''))) {
          clearSessionState();
        } else {
          setStatus(data?.detail || 'Your voice settings changed in another tab. Reload before saving.', true);
        }
        return;
      }
      if (!resp.ok) {
        setStatus(data?.detail || 'We could not save that rule right now.', true);
        return;
      }
      if (data?.owner_id && data.owner_id !== ownerAtStart) {
        clearSessionState();
        return;
      }
      if (Number.isFinite(Number(data?.version))) {
        emitVersion(ownerAtStart, Number(data.version));
      }
      pendingRules = Array.isArray(data?.pending_rules) ? data.pending_rules : [];
      setStatus(
        decision === 'accept'
          ? `Added rule to your voice guide: ${rule}.`
          : 'Got it. We will not suggest that rule again.'
      );
    } catch (err) {
      if (err && err.name === 'AbortError') return;
      if (!isCurrentSession(ownerAtStart, genAtStart)) return;
      setStatus('We could not reach the server to update that rule.', true);
    } finally {
      if (writeAbort === ctrl) writeAbort = null;
      if (isCurrentSession(ownerAtStart, genAtStart)) {
        busy = false;
        updateChipStates();
      }
    }
  }

  function mountBar() {
    const bar = $('voiceFeedbackBar');
    if (!bar || mounted) return;
    mounted = true;
    bar.textContent = '';

    const head = el('div', { class: 'vf-head' });
    head.append(
      el('span', { class: 'vf-title' }, 'Sounds like you?'),
      el('a', { href: '/profile#voice', class: 'vf-guide-link' }, 'Edit voice guide')
    );

    const chips = el('div', {
      class: 'vf-chips',
      role: 'group',
      'aria-label': 'Draft voice feedback',
    });
    CHOICES.forEach((opt) => {
      const btn = el(
        'button',
        {
          type: 'button',
          class: 'vf-chip',
          'data-vf-choice': opt.value,
          'aria-pressed': 'false',
        },
        opt.label
      );
      btn.addEventListener('click', () => submitFeedback(opt.value));
      chips.appendChild(btn);
    });

    const status = el('p', {
      id: 'voiceFeedbackStatus',
      class: 'vf-status',
      role: 'status',
      'aria-live': 'polite',
      hidden: true,
    });

    const rulePrompt = el('div', {
      id: 'voiceRulePrompt',
      class: 'vf-rule-prompt',
      hidden: true,
    });

    bar.append(head, chips, status, rulePrompt);
  }

  function refreshVisibility() {
    const bar = $('voiceFeedbackBar');
    if (!bar) return;
    mountBar();
    const owner = verifiedOwnerId();
    const show = Boolean(owner) && !isSampleMode();
    if (!show) {
      if (activeOwner || selectedChoice || pendingRules.length || busy) {
        clearSessionState();
      } else {
        bar.hidden = true;
      }
      return;
    }
    if (owner !== activeOwner) {
      sessionGen += 1;
      abortWrite();
      activeOwner = owner;
      workspaceVersion = null;
      selectedChoice = '';
      pendingRules = [];
      busy = false;
      setStatus('');
    }
    bar.hidden = false;
    updateChipStates();
  }

  function init() {
    refreshVisibility();
    window.museAccount?.ready?.().then(refreshVisibility).catch(() => {});
    window.museModes?.subscribe?.(() => refreshVisibility());
    window.addEventListener('muse:account-change', refreshVisibility);
    window.addEventListener('muse:workspace-mode', refreshVisibility);
    window.addEventListener('muse:mode-change', refreshVisibility);
    window.addEventListener('muse:workspace-version', (ev) => {
      const owner = ev?.detail?.owner;
      const v = Number(ev?.detail?.version);
      if (activeOwner && owner === activeOwner && Number.isFinite(v)) {
        if (workspaceVersion === null || v > workspaceVersion) workspaceVersion = v;
      }
    });
  }

  window.museVoiceFeedback = Object.freeze({
    refresh: refreshVisibility,
    showPendingRules(rules) {
      pendingRules = Array.isArray(rules) ? rules : [];
      renderPendingRule();
    },
  });

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init, { once: true });
  } else {
    init();
  }
})();
