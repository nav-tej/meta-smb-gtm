'use strict';
/**
 * Profile "What we've learned" panel (/profile#learned).
 *
 * Contract: docs/launch/GROWTH_MEMORY_PLAN_DEC28.md (P1).
 * - DOM-only text rendering; zero HTML injection.
 * - Outlined/quiet buttons only (preserves Profile's single-filled-button rule).
 * - Hidden outside verified own-workspace mode; clears form, memory, version and pending
 *   owner state immediately on mode/account/verification changes or logout.
 * - Rejects stale responses or mismatching owners; blocks writes until loaded for that owner.
 * - Owner-bound compare-and-set writes; on 409 reloads server state and shows conflict with
 *   zero blind retry.
 * - Publishes workspace versions after a validated response for the active owner.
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

  let sessionGen = 0;
  let activeOwner = null;
  let loadedOwner = null;
  let pendingLoadOwner = null;
  let attemptedOwner = null;
  let workspaceVersion = null;
  let memoryState = null;
  let statusMessage = '';
  let statusIsError = false;
  let hasConflict = false;
  let busy = false;
  let loadAbort = null;
  let writeAbort = null;
  let currentObjectiveInput = null;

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

  function sectionEl() {
    return document.getElementById('pfLearnedSection');
  }

  function mountEl() {
    return document.getElementById('pfLearnedMount');
  }

  function abortController(ctrl) {
    if (!ctrl) return;
    try {
      ctrl.abort();
    } catch (_) {}
  }

  function clearDom() {
    if (currentObjectiveInput) {
      try {
        currentObjectiveInput.value = '';
      } catch (_) {}
      currentObjectiveInput = null;
    }
    const section = sectionEl();
    const mount = mountEl();
    if (mount) {
      if (typeof mount.querySelectorAll === 'function') {
        const fields = mount.querySelectorAll('input, textarea, select');
        for (const field of fields) {
          try {
            field.value = '';
          } catch (_) {}
        }
      }
      mount.textContent = '';
    }
    if (section) section.hidden = true;
  }

  function clearState() {
    sessionGen += 1;
    abortController(loadAbort);
    abortController(writeAbort);
    loadAbort = null;
    writeAbort = null;
    activeOwner = null;
    loadedOwner = null;
    pendingLoadOwner = null;
    attemptedOwner = null;
    workspaceVersion = null;
    memoryState = null;
    statusMessage = '';
    statusIsError = false;
    hasConflict = false;
    busy = false;
    clearDom();
  }

  function isSampleUrlFallback() {
    try {
      return (
        typeof window !== 'undefined' &&
        typeof window.location?.search === 'string' &&
        new URLSearchParams(window.location.search).get('workspace') === 'sample'
      );
    } catch (_) {
      return false;
    }
  }

  function resolveVerifiedOwner(modeOverride) {
    const liveMode =
      typeof window.museModes?.current === 'function' ? window.museModes.current() : null;
    const mode = liveMode || modeOverride || null;
    const liveSnap =
      typeof window.museAccount?.getSnapshot === 'function'
        ? window.museAccount.getSnapshot()
        : null;
    const snap = liveSnap || mode?.snapshot || null;

    if (window.museModes?.isSampleMode?.()) return null;
    if (!window.museModes && isSampleUrlFallback()) return null;

    if (mode) {
      if (mode.isLoading || mode.isError || mode.isExpired) return null;
      if (mode.isSample || mode.mode === 'sample') return null;
      if (mode.state && mode.state !== 'account_own') return null;
      if (mode.isOwnWorkspace === false) return null;
      if (mode.authStatus && mode.authStatus !== 'authenticated') return null;
    }

    if (snap && snap.auth_status && snap.auth_status !== 'authenticated') return null;

    const modeOwner =
      typeof mode?.ownerId === 'string' && mode.ownerId.trim() ? mode.ownerId.trim() : null;
    const snapUser = snap?.user || null;
    const modeUser = mode?.user || null;
    const user = snapUser || modeUser || null;
    const userId = typeof user?.id === 'string' && user.id.trim() ? user.id.trim() : null;

    if (modeOwner && userId && modeOwner !== userId) return null;
    if (
      snapUser &&
      modeUser &&
      snapUser.id &&
      modeUser.id &&
      String(snapUser.id) !== String(modeUser.id)
    ) {
      return null;
    }

    const owner = userId || modeOwner;
    if (!owner) return null;

    // Require an explicitly verified account before loading or writing growth memory.
    if (!user || user.email_verified !== true) return null;
    if (snapUser && snapUser.email_verified !== true) return null;
    if (modeUser && modeUser.email_verified !== true) return null;

    return owner;
  }

  function isCurrentSession(gen, owner) {
    if (!owner || gen !== sessionGen || activeOwner !== owner) return false;
    return resolveVerifiedOwner() === owner;
  }

  function isLoadedForActiveOwner() {
    return Boolean(
      activeOwner &&
        loadedOwner === activeOwner &&
        !pendingLoadOwner &&
        memoryState &&
        typeof workspaceVersion === 'number' &&
        Number.isInteger(workspaceVersion) &&
        workspaceVersion >= 0 &&
        resolveVerifiedOwner() === activeOwner
    );
  }

  function isValidResponseForOwner(data, owner) {
    if (!data || typeof data !== 'object') return false;
    if (typeof data.owner_id !== 'string' || data.owner_id !== owner) return false;
    if (!data.memory || typeof data.memory !== 'object') return false;
    if (
      typeof data.version !== 'number' ||
      !Number.isInteger(data.version) ||
      data.version < 0
    ) {
      return false;
    }
    return true;
  }

  function publishVersion(version, owner = activeOwner) {
    const num = Number(version);
    if (!Number.isInteger(num) || num < 0) return;
    if (!owner || owner !== activeOwner || loadedOwner !== owner) return;
    workspaceVersion = num;
    window.dispatchEvent(
      new CustomEvent('muse:workspace-version', {
        detail: { owner, version: num },
      })
    );
  }

  function render() {
    const section = sectionEl();
    const mount = mountEl();
    if (!section || !mount) return;
    clearDom();

    const renderOwner = activeOwner;
    const renderGen = sessionGen;
    if (!renderOwner || !memoryState || resolveVerifiedOwner() !== renderOwner) {
      return;
    }

    const canWrite = isLoadedForActiveOwner() && !busy;
    section.hidden = false;
    const root = el('div', {
      class: 'gm-root',
      id: 'gmRoot',
      'data-gm-owner': renderOwner,
    });

    if (statusMessage) {
      root.appendChild(
        el(
          'p',
          {
            class: `gm-status${statusIsError ? ' is-error' : ''}`,
            id: 'gmStatus',
            role: statusIsError ? 'alert' : 'status',
            'aria-live': 'polite',
            'data-gm-conflict': hasConflict ? 'true' : null,
          },
          statusMessage
        )
      );
    }

    // 1. Editable objective
    const objForm = el('form', {
      class: 'gm-objective-form',
      id: 'gmObjectiveForm',
      novalidate: true,
    });
    objForm.appendChild(
      el('label', { class: 'gm-label', for: 'gmObjectiveInput' }, 'Your goal in your own words')
    );
    const objRow = el('div', { class: 'gm-objective-row' });
    const objInput = el('input', {
      type: 'text',
      id: 'gmObjectiveInput',
      class: 'pf-input gm-objective-input',
      maxlength: '240',
      placeholder: 'Book two discovery calls a month from LinkedIn',
    });
    objInput.value = String(memoryState.objective || '');
    currentObjectiveInput = objInput;
    const objBtn = el(
      'button',
      {
        type: 'submit',
        class: 'pf-btn pf-btn-outline gm-action-btn',
        id: 'gmSaveObjectiveBtn',
        disabled: !canWrite,
      },
      'Save objective'
    );
    objRow.append(objInput, objBtn);
    objForm.appendChild(objRow);
    objForm.addEventListener('submit', (ev) => {
      ev.preventDefault();
      if (objInput !== currentObjectiveInput) return;
      saveObjective(objInput.value, renderOwner, renderGen);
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
        meta.appendChild(el('span', { class: 'gm-tag' }, KIND_LABELS[item.kind] || 'Learning'));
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
        body.appendChild(
          el('p', { class: 'gm-item-text', 'data-learning-text': '' }, String(item.text || ''))
        );

        const acts = el('div', { class: 'gm-item-actions' });
        const dismissBtn = el(
          'button',
          {
            type: 'button',
            class: 'pf-btn pf-btn-outline pf-btn-sm gm-action-btn',
            'data-dismiss-learning': item.id || '',
            disabled: !canWrite,
          },
          'Not true'
        );
        dismissBtn.addEventListener('click', () => {
          if (objInput !== currentObjectiveInput) return;
          learningAction(item.id, 'dismiss', renderOwner, renderGen);
        });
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
    const experiments = Array.isArray(memoryState.next_experiments)
      ? memoryState.next_experiments
      : [];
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
      details.appendChild(el('summary', {}, `Marked not true (${dismissed.length})`));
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
            disabled: !canWrite,
          },
          'Bring back'
        );
        restoreBtn.addEventListener('click', () => {
          if (objInput !== currentObjectiveInput) return;
          learningAction(item.id, 'restore', renderOwner, renderGen);
        });
        acts.appendChild(restoreBtn);
        li.append(body, acts);
        ul.appendChild(li);
      });
      details.appendChild(ul);
      root.appendChild(details);
    }

    mount.appendChild(root);
  }

  async function loadMemory(owner, gen) {
    if (!owner || !isCurrentSession(gen, owner)) return;
    const controller = typeof AbortController === 'function' ? new AbortController() : null;
    loadAbort = controller;
    pendingLoadOwner = owner;
    attemptedOwner = owner;
    try {
      const resp = await fetch('/api/v1/growth-memory', {
        credentials: 'same-origin',
        cache: 'no-store',
        headers: { 'X-Muse-Owner': owner },
        ...(controller ? { signal: controller.signal } : {}),
      });
      if (!isCurrentSession(gen, owner)) return;
      if (!resp.ok) {
        if (gen === sessionGen) {
          loadedOwner = null;
          workspaceVersion = null;
          memoryState = null;
          pendingLoadOwner = null;
          render();
        }
        return;
      }
      const data = await resp.json().catch(() => null);
      if (!isCurrentSession(gen, owner)) return;
      if (!isValidResponseForOwner(data, owner)) {
        if (gen === sessionGen) {
          loadedOwner = null;
          workspaceVersion = null;
          memoryState = null;
          pendingLoadOwner = null;
          render();
        }
        return;
      }
      if (loadAbort === controller) loadAbort = null;
      pendingLoadOwner = null;
      memoryState = data.memory;
      workspaceVersion = data.version;
      loadedOwner = owner;
      hasConflict = false;
      render();
    } catch (_) {
      if (gen === sessionGen && activeOwner === owner) {
        loadedOwner = null;
        workspaceVersion = null;
        memoryState = null;
        pendingLoadOwner = null;
        render();
      }
    } finally {
      if (loadAbort === controller) loadAbort = null;
      if (gen === sessionGen && pendingLoadOwner === owner) {
        pendingLoadOwner = null;
      }
    }
  }

  async function reloadAfterConflict(ownerAtStart, startGen, conflictDetail, controller) {
    try {
      const resp = await fetch('/api/v1/growth-memory', {
        credentials: 'same-origin',
        cache: 'no-store',
        headers: { 'X-Muse-Owner': ownerAtStart },
        ...(controller ? { signal: controller.signal } : {}),
      });
      if (!isCurrentSession(startGen, ownerAtStart)) return;
      if (resp.status === 401 || resp.status === 403 || resp.status === 404 || resp.status === 409) {
        clearState();
        return;
      }
      if (!resp.ok) {
        loadedOwner = null;
        workspaceVersion = null;
        hasConflict = true;
        statusMessage =
          'Your workspace changed in another tab, and we could not reload it right now. Reload the page before saving again.';
        statusIsError = true;
        return;
      }
      const data = await resp.json().catch(() => null);
      if (!isCurrentSession(startGen, ownerAtStart)) return;
      if (!isValidResponseForOwner(data, ownerAtStart)) {
        clearState();
        return;
      }
      memoryState = data.memory;
      loadedOwner = ownerAtStart;
      workspaceVersion = data.version;
      publishVersion(data.version, ownerAtStart);
      hasConflict = true;
      statusMessage = conflictDetail
        ? `${conflictDetail} Review the latest version before saving again.`
        : 'Your workspace changed in another tab. Review the latest version before saving again.';
      statusIsError = true;
    } catch (_) {
      if (!isCurrentSession(startGen, ownerAtStart)) return;
      loadedOwner = null;
      workspaceVersion = null;
      hasConflict = true;
      statusMessage =
        'Your workspace changed in another tab, and we could not reload it right now. Reload the page before saving again.';
      statusIsError = true;
    }
  }

  async function mutate(path, method, payload, successText, expectedOwner, expectedGen) {
    if (busy || !isLoadedForActiveOwner()) return;
    const ownerAtStart = activeOwner;
    const startGen = sessionGen;
    if (expectedOwner && expectedOwner !== ownerAtStart) return;
    if (expectedGen !== undefined && expectedGen !== startGen) return;
    const expectedVersion = workspaceVersion;
    if (
      typeof expectedVersion !== 'number' ||
      !Number.isInteger(expectedVersion) ||
      expectedVersion < 0
    ) {
      return;
    }

    const controller = typeof AbortController === 'function' ? new AbortController() : null;
    writeAbort = controller;
    busy = true;
    statusMessage = '';
    statusIsError = false;
    hasConflict = false;
    render();

    try {
      const resp = await fetch(path, {
        method,
        credentials: 'same-origin',
        cache: 'no-store',
        headers: { 'Content-Type': 'application/json', 'X-Muse-Owner': ownerAtStart },
        body: JSON.stringify({
          ...payload,
          expected_owner: ownerAtStart,
          expected_version: expectedVersion,
        }),
        ...(controller ? { signal: controller.signal } : {}),
      });
      if (!isCurrentSession(startGen, ownerAtStart)) return;
      const data = await resp.json().catch(() => ({}));
      if (!isCurrentSession(startGen, ownerAtStart)) return;

      if (resp.status === 401 || resp.status === 403) {
        clearState();
        return;
      }
      if (resp.status === 409) {
        const detail = typeof data?.detail === 'string' ? data.detail.trim() : '';
        if (
          (typeof data?.owner_id === 'string' && data.owner_id !== ownerAtStart) ||
          /account changed/i.test(detail)
        ) {
          clearState();
          return;
        }
        // Never blind-retry on 409; reload fresh state and surface the conflict.
        await reloadAfterConflict(ownerAtStart, startGen, detail, controller);
        return;
      }
      if (!resp.ok) {
        statusMessage =
          typeof data?.detail === 'string' && data.detail.trim()
            ? data.detail.trim()
            : 'We could not save that change right now. Try again.';
        statusIsError = true;
        return;
      }
      if (!isValidResponseForOwner(data, ownerAtStart)) {
        if (typeof data?.owner_id === 'string' && data.owner_id !== ownerAtStart) {
          clearState();
          return;
        }
        loadedOwner = null;
        workspaceVersion = null;
        statusMessage = 'We received an unexpected response. Reload before trying again.';
        statusIsError = true;
        return;
      }
      memoryState = data.memory;
      loadedOwner = ownerAtStart;
      workspaceVersion = data.version;
      publishVersion(data.version, ownerAtStart);
      statusMessage = successText;
      statusIsError = false;
      hasConflict = false;
    } catch (_) {
      if (!isCurrentSession(startGen, ownerAtStart)) return;
      statusMessage = 'We could not reach the server right now. Try again.';
      statusIsError = true;
    } finally {
      if (writeAbort === controller) writeAbort = null;
      if (startGen === sessionGen) {
        busy = false;
        if (isCurrentSession(startGen, ownerAtStart)) render();
      }
    }
  }

  function saveObjective(rawValue, expectedOwner, expectedGen) {
    if (busy || !isLoadedForActiveOwner()) return;
    if (expectedOwner && expectedOwner !== activeOwner) return;
    if (expectedGen !== undefined && expectedGen !== sessionGen) return;
    const cleaned = String(rawValue || '').trim();
    if (!cleaned) {
      statusMessage = 'Write a short objective before saving.';
      statusIsError = true;
      hasConflict = false;
      render();
      return;
    }
    mutate(
      '/api/v1/growth-memory/objective',
      'PUT',
      { objective: cleaned },
      'Saved your objective.',
      expectedOwner,
      expectedGen
    );
  }

  function learningAction(learningId, action, expectedOwner, expectedGen) {
    if (!learningId || busy || !isLoadedForActiveOwner()) return;
    if (expectedOwner && expectedOwner !== activeOwner) return;
    if (expectedGen !== undefined && expectedGen !== sessionGen) return;
    const isDismiss = action === 'dismiss';
    mutate(
      `/api/v1/growth-memory/learnings/${encodeURIComponent(learningId)}/${isDismiss ? 'dismiss' : 'restore'}`,
      'POST',
      {},
      isDismiss
        ? 'Marked not true. We will not use this unless new evidence shows up.'
        : 'Brought that learning back.',
      expectedOwner,
      expectedGen
    );
  }

  function syncMode(modeState) {
    const nextOwner = resolveVerifiedOwner(modeState);
    if (!nextOwner) {
      if (
        activeOwner !== null ||
        loadedOwner !== null ||
        pendingLoadOwner !== null ||
        attemptedOwner !== null ||
        memoryState !== null ||
        workspaceVersion !== null ||
        busy ||
        statusMessage
      ) {
        clearState();
      } else {
        clearDom();
      }
      return;
    }
    if (nextOwner === activeOwner) {
      if (
        loadedOwner === activeOwner ||
        pendingLoadOwner === activeOwner ||
        attemptedOwner === activeOwner
      ) {
        return;
      }
      loadMemory(activeOwner, sessionGen);
      return;
    }
    // Owner changed (null -> A or A -> B): wipe all prior form, memory, version & pending state.
    clearState();
    activeOwner = nextOwner;
    loadMemory(activeOwner, sessionGen);
  }

  function handleAccountEvent(ev) {
    const detail = ev?.detail;
    if (detail && typeof detail === 'object') {
      const detailUser = detail.user;
      const detailStatus = detail.auth_status;
      const loggedOutOrInvalid =
        detailUser === null ||
        (detailUser && detailUser.email_verified !== true) ||
        (detailStatus && detailStatus !== 'authenticated') ||
        (detailUser && typeof detailUser.id === 'string' && activeOwner && detailUser.id !== activeOwner);
      if (loggedOutOrInvalid) {
        clearState();
      }
    }
    syncMode();
  }

  // A version broadcast by another panel does not include the memory we
  // rendered. Keep our own read version until we fetch or save this memory.
  window.addEventListener('muse:account-change', handleAccountEvent);
  window.addEventListener('account-change', handleAccountEvent);
  window.addEventListener('muse:mode-change', (ev) => {
    syncMode(ev?.detail);
  });
  window.addEventListener('popstate', () => {
    syncMode();
  });

  if (window.museModes?.subscribe) {
    window.museModes.subscribe((modeState) => {
      syncMode(modeState);
    });
  }
  if (window.museModes?.resolve) {
    window.museModes
      .resolve()
      .then(() => {
        syncMode();
      })
      .catch(() => {
        clearState();
      });
  } else {
    syncMode();
  }
})();
