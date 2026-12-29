'use strict';
/**
 * Profile "What we've learned" panel (/profile#learned).
 *
 * Contract: docs/launch/GROWTH_MEMORY_PLAN_DEC28.md (P1).
 * - DOM-only text rendering; zero HTML injection.
 * - Outlined/quiet buttons only (preserves Profile's single-filled-button rule).
 * - Hidden in guest/sample mode; owner-bound compare-and-set writes with 409 recovery.
 * - Broadcasts and listens for `muse:workspace-version`.
 */
(() => {
  const KIND_LABELS = {
    works: 'What works',
    doesnt_work: "Didn't fit",
    audience: 'Audience',
    voice: 'Voice',
    competitor_pattern: 'Similar business',
    market_trend: 'Market trend',
    open_question: 'Open question',
  };

  const CONFIDENCE_LABELS = {
    early: 'Early sign',
    repeated: 'Repeated',
    strong: 'Strong',
  };

  let activeOwner = null;
  let loadSeq = 0;
  let workspaceVersion = 0;
  let memoryState = null;
  let statusMessage = '';
  let statusIsError = false;
  let busy = false;

  function el(tag, attrs = {}, text = '') {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (v === false || v === null || v === undefined) continue;
      if (v === true) node.setAttribute(k, '');
      else node.setAttribute(k, String(v));
    }
    if (text) node.textContent = text;
    return node;
  }

  function publishVersion(version) {
    const num = Number(version);
    if (!Number.isFinite(num) || num < 0) return;
    workspaceVersion = num;
    if (activeOwner) {
      window.dispatchEvent(
        new CustomEvent('muse:workspace-version', {
          detail: { owner: activeOwner, version: num },
        })
      );
    }
  }

  function isCurrentOwner(owner) {
    return Boolean(owner && activeOwner && owner === activeOwner);
  }

  function sectionEl() {
    return document.getElementById('pfLearnedSection');
  }

  function mountEl() {
    return document.getElementById('pfLearnedMount');
  }

  function render() {
    const section = sectionEl();
    const mount = mountEl();
    if (!section || !mount) return;
    mount.textContent = '';

    if (!activeOwner || !memoryState) {
      section.hidden = true;
      return;
    }

    section.hidden = false;
    const root = el('div', { class: 'gm-root', id: 'gmRoot' });

    if (statusMessage) {
      root.appendChild(
        el(
          'p',
          {
            class: `gm-status${statusIsError ? ' is-error' : ''}`,
            id: 'gmStatus',
            role: 'status',
            'aria-live': 'polite',
          },
          statusMessage
        )
      );
    }

    // 1. Editable objective
    const objForm = el('form', { class: 'gm-objective-form', id: 'gmObjectiveForm', novalidate: true });
    objForm.appendChild(el('label', { class: 'gm-label', for: 'gmObjectiveInput' }, 'Your goal in your own words'));
    const objRow = el('div', { class: 'gm-objective-row' });
    const objInput = el('input', {
      type: 'text',
      id: 'gmObjectiveInput',
      class: 'pf-input gm-objective-input',
      maxlength: '240',
      placeholder: 'For example: Book two discovery calls a month from LinkedIn.',
    });
    objInput.value = String(memoryState.objective || '');
    const objBtn = el(
      'button',
      {
        type: 'submit',
        class: 'pf-btn pf-btn-outline gm-action-btn',
        id: 'gmSaveObjectiveBtn',
        disabled: busy,
      },
      'Save objective'
    );
    objRow.append(objInput, objBtn);
    objForm.appendChild(objRow);
    objForm.addEventListener('submit', (ev) => {
      ev.preventDefault();
      saveObjective(objInput.value);
    });
    root.appendChild(objForm);

    // 2. Active learnings
    const allLearnings = Array.isArray(memoryState.learnings) ? memoryState.learnings : [];
    const active = allLearnings.filter((item) => item && item.status === 'active');
    const dismissed = allLearnings.filter((item) => item && item.status === 'seller_dismissed');

    if (active.length) {
      const ul = el('ul', { class: 'gm-list', id: 'gmActiveLearnings' });
      active.forEach((item) => {
        const li = el('li', {
          class: 'gm-item',
          'data-learning-id': item.id || '',
          'data-learning-kind': item.kind || '',
        });
        const body = el('div', { class: 'gm-item-body' });
        const meta = el('div', { class: 'gm-item-meta' });
        meta.appendChild(
          el('span', { class: 'gm-tag' }, KIND_LABELS[item.kind] || 'Learning')
        );
        meta.appendChild(
          el(
            'span',
            { class: 'gm-confidence', 'data-learning-confidence': item.confidence || 'early' },
            CONFIDENCE_LABELS[item.confidence] || 'Early sign'
          )
        );
        const evCount = Array.isArray(item.evidence) ? item.evidence.length : 0;
        if (evCount > 0) {
          meta.appendChild(
            el(
              'span',
              { class: 'gm-evidence-count' },
              evCount === 1 ? '1 source' : `${evCount} sources`
            )
          );
        }
        body.appendChild(meta);
        body.appendChild(el('p', { class: 'gm-item-text', 'data-learning-text': '' }, String(item.text || '')));

        const acts = el('div', { class: 'gm-item-actions' });
        const dismissBtn = el(
          'button',
          {
            type: 'button',
            class: 'pf-btn pf-btn-outline pf-btn-sm gm-action-btn',
            'data-dismiss-learning': item.id || '',
            disabled: busy,
          },
          'Not true'
        );
        dismissBtn.addEventListener('click', () => learningAction(item.id, 'dismiss'));
        acts.appendChild(dismissBtn);

        li.append(body, acts);
        ul.appendChild(li);
      });
      root.appendChild(ul);
    } else {
      root.appendChild(
        el(
          'p',
          { class: 'gm-empty', id: 'gmEmptyLearnings' },
          'As you post, log results, and run research, we will list what works here so you can check or dismiss any item.'
        )
      );
    }

    // 3. Next experiments
    const experiments = Array.isArray(memoryState.next_experiments) ? memoryState.next_experiments : [];
    if (experiments.length) {
      const expBlock = el('div', { class: 'gm-experiments', id: 'gmExperiments' });
      expBlock.appendChild(el('h3', { class: 'gm-subhead' }, 'Next experiments to try'));
      const expList = el('ul', { class: 'gm-exp-list' });
      experiments.forEach((exp) => {
        const li = el('li', { class: 'gm-exp-item', 'data-experiment-angle': exp.angle || '' });
        const angleLabel = String(exp.angle || '').replace(/_/g, ' ');
        li.appendChild(el('strong', {}, `${angleLabel}: `));
        li.appendChild(document.createTextNode(String(exp.reason || '')));
        expList.appendChild(li);
      });
      expBlock.appendChild(expList);
      root.appendChild(expBlock);
    }

    // 4. Dismissed learnings (collapsible with Bring back)
    if (dismissed.length) {
      const details = el('details', { class: 'gm-dismissed-wrap', id: 'gmDismissedWrap' });
      details.appendChild(
        el('summary', {}, `Marked not true (${dismissed.length})`)
      );
      const ul = el('ul', { class: 'gm-list' });
      dismissed.forEach((item) => {
        const li = el('li', {
          class: 'gm-item is-dismissed',
          'data-dismissed-id': item.id || '',
        });
        const body = el('div', { class: 'gm-item-body' });
        body.appendChild(el('p', { class: 'gm-item-text' }, String(item.text || '')));
        const acts = el('div', { class: 'gm-item-actions' });
        const restoreBtn = el(
          'button',
          {
            type: 'button',
            class: 'pf-btn pf-btn-outline pf-btn-sm gm-action-btn',
            'data-restore-learning': item.id || '',
            disabled: busy,
          },
          'Bring back'
        );
        restoreBtn.addEventListener('click', () => learningAction(item.id, 'restore'));
        acts.appendChild(restoreBtn);
        li.append(body, acts);
        ul.appendChild(li);
      });
      details.appendChild(ul);
      root.appendChild(details);
    }

    mount.appendChild(root);
  }

  async function loadMemory(owner, seq) {
    if (!owner) return;
    try {
      const resp = await fetch('/api/v1/growth-memory', {
        credentials: 'same-origin',
        headers: { 'X-Muse-Owner': owner },
      });
      if (seq !== loadSeq || !isCurrentOwner(owner)) return;
      if (resp.status === 404 || resp.status === 401 || resp.status === 403) {
        memoryState = null;
        render();
        return;
      }
      if (!resp.ok) return;
      const data = await resp.json().catch(() => null);
      if (seq !== loadSeq || !isCurrentOwner(owner) || !data?.memory) return;
      memoryState = data.memory;
      if (typeof data.version === 'number') workspaceVersion = data.version;
      render();
    } catch (_) {
      // Quietly keep panel hidden on network failure.
    }
  }

  async function mutate(path, method, payload, successText) {
    const ownerAtStart = activeOwner;
    if (!ownerAtStart || busy) return;
    busy = true;
    statusMessage = '';
    statusIsError = false;
    render();
    const send = async (ver) => {
      const resp = await fetch(path, {
        method,
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json', 'X-Muse-Owner': ownerAtStart },
        body: JSON.stringify({
          ...payload,
          expected_owner: ownerAtStart,
          expected_version: ver,
        }),
      });
      const data = await resp.json().catch(() => ({}));
      return { ok: resp.ok, status: resp.status, data };
    };
    try {
      let res = await send(workspaceVersion);
      if (!isCurrentOwner(ownerAtStart)) return;
      if (res.status === 409 && typeof res.data?.server_version === 'number') {
        publishVersion(res.data.server_version);
        if (res.data.server_memory) memoryState = res.data.server_memory;
        res = await send(res.data.server_version);
        if (!isCurrentOwner(ownerAtStart)) return;
      }
      if (!res.ok) {
        statusMessage =
          typeof res.data?.detail === 'string' && res.data.detail.trim()
            ? res.data.detail.trim()
            : 'We could not save that change right now. Try again.';
        statusIsError = true;
        return;
      }
      if (res.data?.memory) memoryState = res.data.memory;
      if (typeof res.data?.version === 'number') publishVersion(res.data.version);
      statusMessage = successText;
      statusIsError = false;
    } catch (_) {
      if (!isCurrentOwner(ownerAtStart)) return;
      statusMessage = 'We could not reach the server right now. Try again.';
      statusIsError = true;
    } finally {
      busy = false;
      if (isCurrentOwner(ownerAtStart)) render();
    }
  }

  function saveObjective(rawValue) {
    const cleaned = String(rawValue || '').trim();
    if (!cleaned) {
      statusMessage = 'Write a short objective before saving.';
      statusIsError = true;
      render();
      return;
    }
    mutate(
      '/api/v1/growth-memory/objective',
      'PUT',
      { objective: cleaned },
      'Saved your objective.'
    );
  }

  function learningAction(learningId, action) {
    if (!learningId) return;
    const isDismiss = action === 'dismiss';
    mutate(
      `/api/v1/growth-memory/learnings/${encodeURIComponent(learningId)}/${isDismiss ? 'dismiss' : 'restore'}`,
      'POST',
      {},
      isDismiss
        ? 'Marked not true. We will not use this unless new evidence shows up.'
        : 'Brought that learning back.'
    );
  }

  function handleMode(modeState) {
    if (!modeState || modeState.isLoading) return;
    const isSample = Boolean(
      modeState.isSample || modeState.mode === 'sample' || window.museModes?.isSampleMode?.()
    );
    const nextOwner = !isSample && modeState.ownerId ? String(modeState.ownerId) : null;
    if (nextOwner === activeOwner && memoryState) return;
    activeOwner = nextOwner;
    loadSeq += 1;
    statusMessage = '';
    statusIsError = false;
    if (!activeOwner) {
      memoryState = null;
      render();
      return;
    }
    loadMemory(activeOwner, loadSeq);
  }

  window.addEventListener('muse:workspace-version', (ev) => {
    const detail = ev?.detail;
    if (detail && detail.owner === activeOwner && typeof detail.version === 'number') {
      if (detail.version > workspaceVersion) workspaceVersion = detail.version;
    }
  });

  if (window.museModes?.subscribe) {
    window.museModes.subscribe(handleMode);
  }
  if (window.museModes?.resolve) {
    window.museModes.resolve().then(handleMode).catch(() => {});
  }
})();
