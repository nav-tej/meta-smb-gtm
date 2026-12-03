'use strict';
/**
 * Setup Research Run & Explee Parity Phase 1 UI Controller (Dec 3).
 *
 * Powers:
 * 1. /welcome (#rrMain): Explee-modeled 4-step rail + main research run, idempotent Run API,
 *    one-sentence description parser, 0-5 fit-scored similar businesses, audiences as campaigns,
 *    first post + 3 playbook variants with lineage tags, week approval, and per-audience
 *    "what's next" state.
 * 2. / (#homeResearchHero): Guest home website box running free Step 1 inline before sign-up,
 *    plus real clickable reference-seller examples (zero extra API calls on page load).
 */
(function () {
  const STORAGE_RUN_KEY = 'gs.setup_run_id.v1';

  // --- Safe DOM helpers (never interpolate untrusted text into innerHTML) ---
  function el(tag, attrs, children) {
    const node = document.createElement(tag);
    if (attrs) {
      Object.entries(attrs).forEach(([k, v]) => {
        if (v === null || v === undefined || v === false) return;
        if (k === 'className') node.className = String(v);
        else if (k === 'text') node.textContent = String(v);
        else if (k === 'hidden') node.hidden = Boolean(v);
        else if (k.startsWith('on') && typeof v === 'function') {
          node.addEventListener(k.slice(2).toLowerCase(), v);
        } else {
          node.setAttribute(k, v === true ? '' : String(v));
        }
      });
    }
    if (Array.isArray(children)) {
      children.forEach((child) => {
        if (child === null || child === undefined || child === false) return;
        node.appendChild(typeof child === 'string' ? document.createTextNode(child) : child);
      });
    }
    return node;
  }

  function clear(node) {
    if (node) while (node.firstChild) node.removeChild(node.firstChild);
  }

  function safeHttpUrl(raw) {
    const val = String(raw || '').trim();
    if (!val) return '';
    if (val.startsWith('/') && !val.startsWith('//')) return val;
    if (val.startsWith('data:image/')) return val;
    try {
      const u = new URL(val);
      return u.protocol === 'http:' || u.protocol === 'https:' ? u.href : '';
    } catch (_) {
      return '';
    }
  }

  function newIdempotencyKey(prefix) {
    const rand =
      (window.crypto && typeof window.crypto.randomUUID === 'function'
        ? window.crypto.randomUUID()
        : `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`);
    return `${prefix}-${rand}`;
  }

  function getAccountUser() {
    const snap = window.museAccount?.getSnapshot?.();
    return snap && snap.user ? snap.user : null;
  }

  function isVerifiedSignedIn() {
    const u = getAccountUser();
    return Boolean(u && u.id && u.email_verified !== false);
  }

  function authHeaders() {
    const h = { 'Content-Type': 'application/json' };
    const u = getAccountUser();
    if (u && u.id) h['X-Muse-Owner'] = u.id;
    return h;
  }

  async function apiJson(path, opts) {
    const resp = await fetch(path, {
      credentials: 'same-origin',
      ...opts,
      headers: { ...authHeaders(), ...(opts && opts.headers ? opts.headers : {}) },
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      const err = new Error(data.detail || `Request failed (${resp.status}).`);
      err.status = resp.status;
      err.data = data;
      throw err;
    }
    return data;
  }

  function whatsNextTone(stateCode) {
    if (stateCode === 'needs_photo' || stateCode === 'out_of_runs' || stateCode === 'needs_account') {
      return 'rr-pill-warn';
    }
    if (stateCode === 'post_due' || stateCode === 'waiting_for_result') {
      return 'rr-pill-mint';
    }
    return 'rr-pill-stone';
  }

  function monogramFor(name, domain) {
    const src = String(name || domain || '?').trim();
    const parts = src.split(/\s+/).filter(Boolean);
    if (parts.length >= 2) return (parts[0][0] + parts[1][0]).toUpperCase();
    return src.slice(0, 2).toUpperCase() || '?';
  }

  // =========================================================================
  // 1. /welcome RESEARCH RUN CONTROLLER (#rrMain)
  // =========================================================================
  function initResearchRunPage() {
    const mainEl = document.getElementById('rrMain');
    if (!mainEl) return;

    const startPanel = document.getElementById('rrStartPanel');
    const workspacePanel = document.getElementById('rrWorkspace');
    const startForm = document.getElementById('rrStartForm');
    const websiteInput = document.getElementById('rrWebsiteInput');
    const startBtn = document.getElementById('rrStartBtn');
    const startError = document.getElementById('rrStartError');
    const kindChipsWrap = document.getElementById('rrKindChips');

    const sentenceToggle = document.getElementById('rrSentenceToggle');
    const sentencePanel = document.getElementById('rrSentencePanel');
    const sentenceInput = document.getElementById('rrSentenceInput');
    const describeBtn = document.getElementById('rrDescribeBtn');
    const descPreview = document.getElementById('rrDescPreview');

    const noWebToggle = document.getElementById('rrNoWebsiteToggle');
    const noWebPanel = document.getElementById('rrNoWebsitePanel');
    const noSiteName = document.getElementById('rrNoSiteName');
    const noSiteMake = document.getElementById('rrNoSiteMake');
    const noSiteWho = document.getElementById('rrNoSiteWho');
    const noSitePhoto = document.getElementById('rrNoSitePhoto');
    const noSiteSubmitBtn = document.getElementById('rrNoSiteSubmitBtn');

    const railBizName = document.getElementById('rrRailBizName');
    const railBadge = document.getElementById('rrRailBadge');
    const railDomain = document.getElementById('rrRailDomain');
    const progressLabel = document.getElementById('rrProgressLabel');
    const etaLabel = document.getElementById('rrEtaLabel');
    const progressBar = document.getElementById('rrProgressBar');
    const progressFill = document.getElementById('rrProgressFill');
    const mobileStepText = document.getElementById('rrMobileStepText');
    const mobilePct = document.getElementById('rrMobilePct');
    const mobileProgressFill = document.getElementById('rrMobileProgressFill');
    const mobileRailToggle = document.getElementById('rrMobileRailToggle');
    const railEl = document.getElementById('rrRail');
    const stepList = document.getElementById('rrStepList');
    if (mobileRailToggle && railEl) {
      mobileRailToggle.addEventListener('click', () => {
        const open = !railEl.classList.contains('is-mobile-open');
        railEl.classList.toggle('is-mobile-open', open);
        mobileRailToggle.setAttribute('aria-expanded', open ? 'true' : 'false');
        mobileRailToggle.textContent = open ? 'Hide' : 'Steps';
      });
    }
    const railFixBtn = document.getElementById('rrRailFixBtn');
    const startOverBtn = document.getElementById('rrStartOverBtn');

    const resumeNotice = document.getElementById('rrResumeNotice');
    const globalError = document.getElementById('rrGlobalError');
    const runningCard = document.getElementById('rrRunningCard');
    const runningTitle = document.getElementById('rrRunningTitle');
    const runningSub = document.getElementById('rrRunningSub');
    const runningLogs = document.getElementById('rrRunningLogs');

    const viewSite = document.getElementById('rrViewSite');
    const viewMarket = document.getElementById('rrViewMarket');
    const viewAudiences = document.getElementById('rrViewAudiences');
    const viewPosts = document.getElementById('rrViewPosts');

    let selectedKind = '';
    let parsedDescription = null;
    let currentRun = null;
    let activeStepNumber = 1;
    let activeVariantIdx = 0;
    let siteFixOpen = false;
    let busy = false;
    let pendingAutoMarketAfterAuth = false;
    let startIdemKey = null;
    let lastStartFingerprint = '';

    function showError(target, msg) {
      if (!target) return;
      target.textContent = msg || '';
      target.hidden = !msg;
    }

    function showNotice(msg) {
      if (!resumeNotice) return;
      resumeNotice.textContent = msg || '';
      resumeNotice.hidden = !msg;
    }

    function saveRunId(runId) {
      try {
        if (runId) window.sessionStorage.setItem(STORAGE_RUN_KEY, runId);
        else window.sessionStorage.removeItem(STORAGE_RUN_KEY);
      } catch (_) {}
      try {
        const url = new URL(window.location.href);
        if (runId) url.searchParams.set('run_id', runId);
        else url.searchParams.delete('run_id');
        window.history.replaceState({}, '', url.pathname + url.search);
      } catch (_) {}
    }

    function setBusyState(isBusy, title, sub, lines) {
      busy = isBusy;
      if (startBtn) startBtn.disabled = isBusy;
      if (noSiteSubmitBtn) noSiteSubmitBtn.disabled = isBusy;
      if (runningCard) {
        runningCard.hidden = !isBusy;
        if (isBusy) {
          if (runningTitle) runningTitle.textContent = title || 'Working on your research…';
          if (runningSub) runningSub.textContent = sub || 'Real progress updates appear below.';
          if (runningLogs) {
            clear(runningLogs);
            (lines || []).forEach((line) => runningLogs.appendChild(el('li', { text: line })));
          }
        }
      }
    }

    function setSelectedKind(kind) {
      selectedKind = kind || '';
      if (!kindChipsWrap) return;
      kindChipsWrap.querySelectorAll('.rr-chip').forEach((btn) => {
        const match = btn.getAttribute('data-kind') === selectedKind;
        btn.setAttribute('aria-pressed', match ? 'true' : 'false');
        btn.classList.toggle('is-selected', match);
      });
    }

    if (kindChipsWrap) {
      kindChipsWrap.addEventListener('click', (ev) => {
        const btn = ev.target.closest('.rr-chip[data-kind]');
        if (!btn) return;
        const k = btn.getAttribute('data-kind') || '';
        setSelectedKind(selectedKind === k ? '' : k);
      });
    }

    if (sentenceToggle && sentencePanel) {
      sentenceToggle.addEventListener('click', () => {
        const open = sentencePanel.hidden;
        sentencePanel.hidden = !open;
        sentenceToggle.setAttribute('aria-expanded', open ? 'true' : 'false');
        if (open && noWebPanel) {
          noWebPanel.hidden = true;
          noWebToggle?.setAttribute('aria-expanded', 'false');
        }
        if (open && sentenceInput) sentenceInput.focus();
      });
    }

    if (noWebToggle && noWebPanel) {
      noWebToggle.addEventListener('click', () => {
        const open = noWebPanel.hidden;
        noWebPanel.hidden = !open;
        noWebToggle.setAttribute('aria-expanded', open ? 'true' : 'false');
        if (open && sentencePanel) {
          sentencePanel.hidden = true;
          sentenceToggle?.setAttribute('aria-expanded', 'false');
        }
        if (open && noSiteMake) noSiteMake.focus();
      });
    }

    // --- Parity Item 2: Free one-sentence description -> editable structured profile ---
    function renderDescriptionPreview(profile) {
      if (!descPreview || !profile) return;
      parsedDescription = profile;
      if (profile.creator_kind) setSelectedKind(profile.creator_kind);
      clear(descPreview);
      descPreview.hidden = false;

      const offerEdit = el('input', {
        className: 'rr-input',
        id: 'rrDescOfferEdit',
        type: 'text',
        value: profile.offer || '',
        'aria-label': 'Edit offer',
      });
      const audEdit = el('input', {
        className: 'rr-input',
        id: 'rrDescAudEdit',
        type: 'text',
        value: (profile.audiences || []).map((a) => a.name).join(', '),
        placeholder: 'e.g. Families gifting for holidays',
        'aria-label': 'Edit audiences',
      });

      const pills = el('div', { className: 'rr-campaign-strip' }, [
        el('span', { className: 'rr-pill rr-pill-mint', text: `Kind: ${profile.creator_kind}` }),
        el('span', { className: 'rr-pill rr-pill-stone', text: `Goal: ${profile.goal}` }),
        profile.price_range
          ? el('span', { className: 'rr-pill rr-pill-stone', text: `Price: ${profile.price_range}` })
          : null,
        profile.location
          ? el('span', { className: 'rr-pill rr-pill-stone', text: `Place: ${profile.location}` })
          : null,
        profile.needs_muse_refinement
          ? el('span', {
              className: 'rr-pill rr-pill-warn',
              text: 'Will refine details in step 2',
            })
          : el('span', { className: 'rr-pill rr-pill-mint', text: 'Ready (free)' }),
      ]);

      const startFromSentenceBtn = el('button', {
        type: 'button',
        className: 'rr-btn rr-btn-primary',
        id: 'rrStartFromSentenceBtn',
        text: 'Start with this profile (free)',
        onClick: () => {
          startResearchRun({
            website_url: websiteInput ? websiteInput.value.trim() : '',
            description: sentenceInput ? sentenceInput.value.trim() : profile.sentence,
            creator_kind: selectedKind || profile.creator_kind || null,
            no_website_answers: {
              what_you_make: offerEdit.value.trim() || profile.offer || '',
              who_its_for: audEdit.value.trim(),
              creator_kind: selectedKind || profile.creator_kind || null,
            },
          });
        },
      });

      descPreview.appendChild(el('strong', { text: 'Editable profile from your sentence' }));
      descPreview.appendChild(pills);
      descPreview.appendChild(
        el('div', { className: 'rr-grid-2' }, [
          el('div', { className: 'rr-field' }, [
            el('label', { className: 'rr-label', for: 'rrDescOfferEdit', text: 'Main offer' }),
            offerEdit,
          ]),
          el('div', { className: 'rr-field' }, [
            el('label', { className: 'rr-label', for: 'rrDescAudEdit', text: 'Who buys' }),
            audEdit,
          ]),
        ])
      );
      if (profile.evidence && profile.evidence.length) {
        descPreview.appendChild(
          el('p', {
            className: 'rr-muted',
            text: `From your words: ${profile.evidence.slice(0, 3).join(' · ')}`,
          })
        );
      }
      descPreview.appendChild(el('div', { className: 'rr-row-actions' }, [startFromSentenceBtn]));
    }

    if (describeBtn && sentenceInput) {
      describeBtn.addEventListener('click', async () => {
        showError(startError, '');
        const text = sentenceInput.value.trim();
        if (text.length < 3) {
          showError(startError, 'Write a short sentence about what you sell and who buys it.');
          return;
        }
        describeBtn.disabled = true;
        try {
          const res = await apiJson('/api/v1/setup/describe', {
            method: 'POST',
            body: JSON.stringify({ sentence: text }),
          });
          renderDescriptionPreview(res.profile);
        } catch (err) {
          showError(startError, err.message);
        } finally {
          describeBtn.disabled = false;
        }
      });
    }

    // --- Run API actions ---
    async function startResearchRun(payload) {
      if (busy) return;
      showError(startError, '');
      showError(globalError, '');
      showNotice('');

      const fingerprint = JSON.stringify(payload);
      if (!startIdemKey || fingerprint !== lastStartFingerprint) {
        startIdemKey = newIdempotencyKey('setup');
        lastStartFingerprint = fingerprint;
      }

      if (startPanel) startPanel.hidden = true;
      if (workspacePanel) workspacePanel.hidden = false;
      setBusyState(
        true,
        payload.website_url ? `Reading ${payload.website_url}…` : 'Building your starting profile…',
        'Step 1 is free and takes about 10 to 20 seconds.',
        [
          payload.website_url
            ? `Connecting to ${payload.website_url}`
            : 'Structuring your answers into profile cards',
        ]
      );

      try {
        const data = await apiJson('/api/v1/setup/runs', {
          method: 'POST',
          headers: { 'Idempotency-Key': startIdemKey },
          body: JSON.stringify({ ...payload, idempotency_key: startIdemKey }),
        });
        currentRun = data;
        saveRunId(data.run_id);
        activeStepNumber = 1;
        setBusyState(false);
        renderRun();
      } catch (err) {
        setBusyState(false);
        if (!currentRun) {
          if (startPanel) startPanel.hidden = false;
          if (workspacePanel) workspacePanel.hidden = true;
          showError(startError, err.message);
        } else {
          showError(globalError, err.message);
        }
      }
    }

    async function runMarketStep(force) {
      if (!currentRun || busy) return;
      if (!isVerifiedSignedIn()) {
        pendingAutoMarketAfterAuth = true;
        saveRunId(currentRun.run_id);
        if (window.museAccount?.open) {
          window.museAccount.open(
            'signup',
            'Create your free account to see who buys from you and your first posts.'
          );
        } else {
          showError(globalError, 'Create a free verified account to continue to step 2.');
        }
        return;
      }
      showError(globalError, '');
      setBusyState(
        true,
        'Finding who buys from you and checking similar businesses…',
        'Step 2 & 3 verify candidate sites with a free check and score each on 3 fit criteria.',
        [
          'Summarizing your offer and how buyers search',
          'Checking similar businesses and scoring 3 fit criteria (0 to 5)',
          'Mapping buyer audiences into weekly campaigns',
        ]
      );
      try {
        const data = await apiJson(`/api/v1/setup/runs/${encodeURIComponent(currentRun.run_id)}/steps/market`, {
          method: 'POST',
          body: JSON.stringify({ force: Boolean(force) }),
        });
        currentRun = data;
        activeStepNumber = 2;
        setBusyState(false);
        renderRun();
      } catch (err) {
        setBusyState(false);
        showError(globalError, err.message);
        renderRun();
      }
    }

    async function runPostsStep(audienceId, force) {
      if (!currentRun || busy) return;
      if (!isVerifiedSignedIn()) {
        saveRunId(currentRun.run_id);
        if (window.museAccount?.open) {
          window.museAccount.open('signup', 'Create your free account to draft your first posts.');
        }
        return;
      }
      showError(globalError, '');
      setBusyState(
        true,
        'Drafting your first post and 3 playbook variants…',
        'Using your real offer, chosen audience, and your own Step 1 photos.',
        ['Selecting your audience playbook cell', 'Drafting 3 ready-to-post variants']
      );
      try {
        const data = await apiJson(`/api/v1/setup/runs/${encodeURIComponent(currentRun.run_id)}/steps/posts`, {
          method: 'POST',
          body: JSON.stringify({ audience_id: audienceId || null, force: Boolean(force) }),
        });
        currentRun = data;
        activeStepNumber = 4;
        activeVariantIdx = 0;
        setBusyState(false);
        renderRun();
      } catch (err) {
        setBusyState(false);
        showError(globalError, err.message);
        renderRun();
      }
    }

    async function sendFix(targetId, targetKind, action, fields) {
      if (!currentRun) return;
      showError(globalError, '');
      try {
        const data = await apiJson(`/api/v1/setup/runs/${encodeURIComponent(currentRun.run_id)}/fix`, {
          method: 'POST',
          body: JSON.stringify({
            target_id: targetId,
            target_kind: targetKind,
            action,
            fields: fields || {},
          }),
        });
        currentRun = data;
        renderRun();
      } catch (err) {
        showError(globalError, err.message);
      }
    }

    async function addManualSimilar(urlText) {
      if (!currentRun) return;
      const cleaned = String(urlText || '').trim();
      if (!cleaned) return;
      showError(globalError, '');
      setBusyState(true, `Checking ${cleaned}…`, 'Verifying site and scoring 3 fit criteria (free).', [
        `Reading ${cleaned}`,
      ]);
      try {
        const data = await apiJson(
          `/api/v1/setup/runs/${encodeURIComponent(currentRun.run_id)}/similar`,
          {
            method: 'POST',
            body: JSON.stringify({ url: cleaned }),
          }
        );
        currentRun = data;
        setBusyState(false);
        renderRun();
      } catch (err) {
        setBusyState(false);
        showError(globalError, err.message);
        renderRun();
      }
    }

    async function approveWeek(audienceIds, selectedVariants) {
      if (!currentRun) return;
      showError(globalError, '');
      try {
        const data = await apiJson(
          `/api/v1/setup/runs/${encodeURIComponent(currentRun.run_id)}/approve-week`,
          {
            method: 'POST',
            body: JSON.stringify({
              audience_ids: audienceIds || [],
              selected_variants: selectedVariants || {},
              complete_onboarding: true,
            }),
          }
        );
        currentRun = data;
        showNotice('Week approved and saved to your workspace. Your drafts are ready to copy and post.');
        renderRun();
      } catch (err) {
        showError(globalError, err.message);
      }
    }

    async function markDraftPosted(postId) {
      if (!currentRun) return;
      showError(globalError, '');
      try {
        const data = await apiJson(
          `/api/v1/setup/runs/${encodeURIComponent(currentRun.run_id)}/posts/${encodeURIComponent(postId)}/posted`,
          { method: 'POST', body: '{}' }
        );
        currentRun = data;
        showNotice('Marked as posted. Next up: log how it did once you see responses.');
        renderRun();
      } catch (err) {
        showError(globalError, err.message);
      }
    }

    // --- Form submissions ---
    if (startForm) {
      startForm.addEventListener('submit', (ev) => {
        ev.preventDefault();
        const urlVal = websiteInput ? websiteInput.value.trim() : '';
        const sentVal = sentenceInput ? sentenceInput.value.trim() : '';
        if (!urlVal && !sentVal) {
          showError(
            startError,
            'Paste your website link, describe your business in one sentence, or choose "I don\'t have a website".'
          );
          return;
        }
        startResearchRun({
          website_url: urlVal,
          description: sentVal,
          creator_kind: selectedKind || null,
        });
      });
    }

    if (noSiteSubmitBtn) {
      noSiteSubmitBtn.addEventListener('click', () => {
        const makeVal = noSiteMake ? noSiteMake.value.trim() : '';
        const whoVal = noSiteWho ? noSiteWho.value.trim() : '';
        const nameVal = noSiteName ? noSiteName.value.trim() : '';
        const photoVal = noSitePhoto ? noSitePhoto.value.trim() : '';
        if (!makeVal && !nameVal) {
          showError(startError, 'Tell us what you make or offer so we can build your profile.');
          return;
        }
        startResearchRun({
          business_name: nameVal,
          creator_kind: selectedKind || null,
          no_website_answers: {
            business_name: nameVal,
            what_you_make: makeVal,
            who_its_for: whoVal,
            photo_notes: photoVal ? [photoVal] : [],
            creator_kind: selectedKind || null,
          },
        });
      });
    }

    if (railFixBtn) {
      railFixBtn.addEventListener('click', () => {
        activeStepNumber = 1;
        siteFixOpen = true;
        renderRun();
      });
    }

    if (startOverBtn) {
      startOverBtn.addEventListener('click', () => {
        currentRun = null;
        startIdemKey = null;
        lastStartFingerprint = '';
        siteFixOpen = false;
        saveRunId('');
        showError(globalError, '');
        showNotice('');
        if (workspacePanel) workspacePanel.hidden = true;
        if (startPanel) startPanel.hidden = false;
      });
    }

    // --- Render Rail + Steps ---
    function renderRail(run) {
      const site = run.cards && run.cards.site ? run.cards.site : {};
      const pct = Number(run.progress_pct || 0);
      const eta = Number(run.eta_seconds || 0);
      if (railBizName) railBizName.textContent = site.business_name || 'Your business';
      if (railBadge) railBadge.textContent = isVerifiedSignedIn() ? 'Your studio' : 'Free check';
      if (railDomain) railDomain.textContent = site.domain || 'Built from your answers';
      if (progressLabel) progressLabel.textContent = `${pct}% complete`;
      if (etaLabel) etaLabel.textContent = eta > 0 ? `About ${eta}s left` : 'Ready';
      if (progressBar) progressBar.setAttribute('aria-valuenow', String(pct));
      if (progressFill) progressFill.style.width = `${pct}%`;

      const steps = Array.isArray(run.steps) ? run.steps : [];
      const curStepObj = steps.find((s) => s.number === activeStepNumber) || steps[0];
      if (mobileStepText && curStepObj) {
        mobileStepText.textContent = `Step ${curStepObj.number} of 4 · ${curStepObj.label}`;
      }
      if (mobilePct) mobilePct.textContent = `${pct}%`;
      if (mobileProgressFill) mobileProgressFill.style.width = `${pct}%`;

      if (!stepList) return;
      clear(stepList);
      steps.forEach((step) => {
        const isDone = step.status === 'completed';
        const isBlocked = step.status === 'blocked';
        const isActive = step.number === activeStepNumber;
        const canJump =
          step.number === 1 ||
          isDone ||
          (step.number === 2 && Boolean(run.cards?.offer)) ||
          (step.number === 3 && Boolean(run.audiences?.length)) ||
          (step.number === 4 && Boolean(run.first_posts?.length));

        const li = el('li', {
          className: `rr-step-item${isActive ? ' is-active' : ''}${isDone ? ' is-done' : ''}`,
          'data-step-number': String(step.number),
        });

        const badgeText = isDone ? '✓' : isBlocked ? '!' : String(step.number);
        const btn = el(
          'button',
          {
            type: 'button',
            className: 'rr-step-btn',
            disabled: !canJump,
            'aria-current': isActive ? 'step' : null,
            onClick: () => {
              if (!canJump) return;
              activeStepNumber = step.number;
              renderRun();
            },
          },
          [
            el('span', { className: 'rr-step-badge', text: badgeText, 'aria-hidden': 'true' }),
            el('span', { text: step.label }),
          ]
        );
        li.appendChild(btn);

        const logs = Array.isArray(step.logs) ? step.logs.slice(-4) : [];
        if (logs.length) {
          li.appendChild(
            el(
              'ul',
              { className: 'rr-step-logs' },
              logs.map((line) => el('li', { text: line }))
            )
          );
        }
        stepList.appendChild(li);
      });
    }

    // --- Render Step 1: Read your site ---
    function renderStep1(run) {
      clear(viewSite);
      const site = (run.cards && run.cards.site) || {};
      const offers = Array.isArray(site.offers)
        ? site.offers.filter((o) => o && o.status !== 'dismissed')
        : [];
      const channels = Array.isArray(site.channels) ? site.channels : [];
      const verified = isVerifiedSignedIn();

      const headerCard = el('article', { className: 'rr-card', id: 'rrSiteCard' });
      headerCard.appendChild(
        el('div', { className: 'rr-card-meta' }, [
          el('span', { className: 'rr-pill rr-pill-mint', text: 'Step 1 of 4 · Free' }),
          site.pages_read
            ? el('span', { className: 'rr-pill rr-pill-stone', text: `${site.pages_read} pages read` })
            : null,
          site.is_guess
            ? el('span', { className: 'rr-pill rr-pill-warn', text: 'Our guess' })
            : el('span', { className: 'rr-pill rr-pill-stone', text: 'From your site' }),
        ])
      );
      headerCard.appendChild(
        el('h1', { className: 'rr-h1', id: 'rrSiteHeading', text: site.business_name || 'Your business' })
      );
      if (site.one_line_description) {
        headerCard.appendChild(el('p', { className: 'rr-lead', text: site.one_line_description }));
      }

      const metaRow = el('div', { className: 'rr-card-meta', style: 'margin-top:12px;' });
      const srcUrl = safeHttpUrl(site.one_line_source_url || site.website_url);
      if (srcUrl) {
        metaRow.appendChild(
          el('a', {
            className: 'rr-source-link',
            href: srcUrl,
            target: '_blank',
            rel: 'noopener noreferrer',
            text: `Source: ${site.domain || srcUrl}`,
          })
        );
      }
      if (site.location) {
        metaRow.appendChild(el('span', { className: 'rr-pill rr-pill-stone', text: site.location }));
      }
      if (site.creator_kind) {
        metaRow.appendChild(
          el('span', { className: 'rr-pill rr-pill-stone', text: `Type: ${site.creator_kind}` })
        );
      }
      if (channels.length) {
        channels.slice(0, 5).forEach((ch) => {
          metaRow.appendChild(
            el('span', { className: 'rr-pill rr-pill-stone', text: ch.label || ch.value })
          );
        });
      }
      headerCard.appendChild(metaRow);

      // Right / Fix buttons on Site Card
      const siteActions = el('div', { className: 'rr-card-actions', style: 'margin-top:16px;' }, [
        el('button', {
          type: 'button',
          className: `rr-action-chip${site.status === 'accepted' ? ' is-accepted' : ''}`,
          text: site.status === 'accepted' ? '✓ Confirmed' : 'Right',
          onClick: () => sendFix('site', 'site', 'accept', {}),
        }),
        el('button', {
          type: 'button',
          className: 'rr-action-chip',
          id: 'rrSiteFixToggleBtn',
          text: 'Fix',
          onClick: () => {
            siteFixOpen = !siteFixOpen;
            renderRun();
          },
        }),
      ]);
      headerCard.appendChild(siteActions);

      if (siteFixOpen) {
        const nameInput = el('input', {
          className: 'rr-input',
          id: 'rrFixBizNameInput',
          type: 'text',
          value: site.business_name || '',
        });
        const descInput = el('textarea', {
          className: 'rr-textarea',
          id: 'rrFixDescInput',
          rows: '2',
        });
        descInput.value = site.one_line_description || '';
        const kindSelect = el('select', { className: 'rr-select', id: 'rrFixKindSelect' }, [
          el('option', { value: 'art', text: 'Art & handmade' }),
          el('option', { value: 'books', text: 'Books & writing' }),
          el('option', { value: 'services', text: 'Services & consulting' }),
          el('option', { value: 'creator', text: 'Creator' }),
          el('option', { value: 'mix', text: 'A mix' }),
        ]);
        if (site.creator_kind) kindSelect.value = site.creator_kind;

        const drawer = el('div', { className: 'rr-fix-drawer', id: 'rrSiteFixDrawer' }, [
          el('strong', { text: 'Fix your business details (fixes stick across re-runs)' }),
          el('div', { className: 'rr-grid-2' }, [
            el('div', { className: 'rr-field' }, [
              el('label', { className: 'rr-label', for: 'rrFixBizNameInput', text: 'Business name' }),
              nameInput,
            ]),
            el('div', { className: 'rr-field' }, [
              el('label', { className: 'rr-label', for: 'rrFixKindSelect', text: 'What you make' }),
              kindSelect,
            ]),
          ]),
          el('div', { className: 'rr-field' }, [
            el('label', { className: 'rr-label', for: 'rrFixDescInput', text: 'One-line description' }),
            descInput,
          ]),
          el('div', { className: 'rr-row-actions' }, [
            el('button', {
              type: 'button',
              className: 'rr-btn rr-btn-outline rr-btn-sm',
              id: 'rrSaveSiteFixBtn',
              text: 'Save fix',
              onClick: async () => {
                siteFixOpen = false;
                await sendFix('site', 'site', 'fix', {
                  business_name: nameInput.value.trim(),
                  creator_kind: kindSelect.value,
                  one_line_description: descInput.value.trim(),
                });
              },
            }),
            el('button', {
              type: 'button',
              className: 'rr-btn-text rr-btn-sm',
              text: 'Cancel',
              onClick: () => {
                siteFixOpen = false;
                renderRun();
              },
            }),
          ]),
        ]);
        headerCard.appendChild(drawer);
      }

      if (site.blocked) {
        headerCard.appendChild(
          el('p', {
            className: 'rr-notice',
            style: 'margin-top:16px;',
            text:
              site.blocked_reason ||
              'This site does not allow automatic reading. Fix your details above or describe what you offer in one sentence.',
          })
        );
      }
      viewSite.appendChild(headerCard);

      // Offers / Services / Books cards (on white & stone only, never mint!)
      if (offers.length) {
        const heading =
          site.creator_kind === 'services' || site.business_type === 'services'
            ? 'What you offer'
            : site.creator_kind === 'books'
              ? 'Your books'
              : 'What you sell';
        const section = el('section', { className: 'rr-card' }, [
          el('h2', { className: 'rr-h2', text: heading }),
        ]);

        // Services extras (main offer CTA + free resources + result headlines)
        if (site.main_offer && site.main_offer.text) {
          const mainHref = safeHttpUrl(site.main_offer.url);
          section.appendChild(
            el('div', { className: 'rr-card-meta', style: 'margin-bottom:12px;' }, [
              el('span', { className: 'rr-pill rr-pill-mint', text: `Main offer: ${site.main_offer.text}` }),
              mainHref
                ? el('a', {
                    className: 'rr-source-link',
                    href: mainHref,
                    target: '_blank',
                    rel: 'noopener noreferrer',
                    text: 'Source page',
                  })
                : null,
            ])
          );
        }
        if (Array.isArray(site.free_resources) && site.free_resources.length) {
          section.appendChild(
            el(
              'div',
              { className: 'rr-card-meta', style: 'margin-bottom:14px;' },
              [el('span', { text: 'Free resources:' })].concat(
                site.free_resources.map((r) =>
                  el('span', { className: 'rr-pill rr-pill-stone', text: r.text })
                )
              )
            )
          );
        }

        const grid = el('div', { className: 'rr-offers-grid' });
        offers.slice(0, 6).forEach((item) => {
          const card = el('article', { className: 'rr-offer-card', 'data-offer-id': item.id });
          const imgUrl = safeHttpUrl(item.image);
          if (imgUrl) {
            card.appendChild(
              el('div', { className: 'rr-offer-media' }, [
                el('img', { src: imgUrl, alt: item.title || 'Offer photo', loading: 'lazy' }),
              ])
            );
          }
          const body = el('div', { className: 'rr-offer-body' }, [
            el('h3', { className: 'rr-offer-title', text: item.title || 'Offer' }),
            item.price ? el('span', { className: 'rr-offer-price', text: item.price }) : null,
          ]);
          const itemHref = safeHttpUrl(item.source_url || item.url);
          body.appendChild(
            el('div', { className: 'rr-card-meta' }, [
              itemHref
                ? el('a', {
                    className: 'rr-source-link',
                    href: itemHref,
                    target: '_blank',
                    rel: 'noopener noreferrer',
                    text: 'Source page',
                  })
                : el('span', { className: 'rr-pill rr-pill-warn', text: 'Our guess' }),
            ])
          );
          const editBox = el('div', { className: 'rr-fix-drawer', hidden: true });
          const titleIn = el('input', {
            className: 'rr-input',
            type: 'text',
            value: item.title || '',
            'aria-label': 'Edit offer title',
          });
          editBox.appendChild(titleIn);
          editBox.appendChild(
            el('button', {
              type: 'button',
              className: 'rr-btn rr-btn-outline rr-btn-sm',
              text: 'Save fix',
              onClick: () => sendFix(item.id, 'item', 'fix', { title: titleIn.value.trim() }),
            })
          );
          body.appendChild(
            el('div', { className: 'rr-card-actions' }, [
              el('button', {
                type: 'button',
                className: `rr-action-chip${item.status === 'accepted' ? ' is-accepted' : ''}`,
                text: item.status === 'accepted' ? '✓ Right' : 'Right',
                onClick: () => sendFix(item.id, 'item', 'accept', {}),
              }),
              el('button', {
                type: 'button',
                className: 'rr-action-chip',
                text: 'Fix',
                onClick: () => {
                  editBox.hidden = !editBox.hidden;
                },
              }),
              el('button', {
                type: 'button',
                className: 'rr-action-chip',
                text: 'Not me',
                onClick: () => sendFix(item.id, 'item', 'dismiss', {}),
              }),
            ])
          );
          body.appendChild(editBox);
          card.appendChild(body);
          grid.appendChild(card);
        });
        section.appendChild(grid);
        viewSite.appendChild(section);
      }

      // Sign-in gate between Step 1 and Step 2 (for guests) OR direct Step 2 CTA (verified account)
      if (!verified) {
        viewSite.appendChild(
          el('section', { className: 'rr-gate-card', id: 'rrSignInGate' }, [
            el('span', { className: 'rr-pill rr-pill-mint', text: 'Step 1 saved on server' }),
            el('h2', {
              className: 'rr-h2',
              text: 'Create your free account to see who buys from you and your first posts.',
            }),
            el('p', {
              className: 'rr-sub',
              text: 'Your site findings stay saved under this check. Sign in with Google or email and we pick up right at step 2. No card required.',
            }),
            el('div', { className: 'rr-row-actions' }, [
              el('button', {
                type: 'button',
                className: 'rr-btn rr-btn-primary',
                id: 'rrSignInContinueBtn',
                text: 'Create free account & continue →',
                onClick: () => {
                  pendingAutoMarketAfterAuth = true;
                  saveRunId(run.run_id);
                  if (window.museAccount?.open) {
                    window.museAccount.open(
                      'signup',
                      'Create your free account to see who buys from you and your first posts.'
                    );
                  } else {
                    showError(globalError, 'Sign-in is not configured on this server.');
                  }
                },
              }),
            ]),
          ])
        );
      } else {
        viewSite.appendChild(
          el('div', { className: 'rr-row-actions' }, [
            el('button', {
              type: 'button',
              className: 'rr-btn rr-btn-primary',
              id: 'rrRunMarketBtn',
              text: run.cards?.offer
                ? 'Continue to offer & similar businesses →'
                : 'Find who buys & similar businesses →',
              onClick: () => {
                if (run.cards?.offer && run.audiences?.length) {
                  activeStepNumber = 2;
                  renderRun();
                } else {
                  runMarketStep(false);
                }
              },
            }),
          ])
        );
      }
    }

    // --- Render Step 2: Offer summary, buyer searches, & Fit-scored Similar Businesses ---
    function renderStep2(run) {
      clear(viewMarket);
      const offer = run.cards && run.cards.offer;
      const similar = Array.isArray(run.similar_businesses) ? run.similar_businesses : [];

      const offerCardEl = el('section', { className: 'rr-card', id: 'rrOfferSummaryCard' });
      offerCardEl.appendChild(
        el('div', { className: 'rr-card-meta' }, [
          el('span', { className: 'rr-pill rr-pill-mint', text: 'Step 2 of 4' }),
        ])
      );
      offerCardEl.appendChild(
        el('h1', {
          className: 'rr-h1',
          id: 'rrMarketHeading',
          text: (offer && offer.title) || 'Your offer & businesses like yours',
        })
      );

      if (offer && Array.isArray(offer.bullets) && offer.bullets.length) {
        const list = el('ul', { className: 'rr-fit-list', style: 'margin:12px 0 16px;' });
        offer.bullets.forEach((b) => {
          const href = safeHttpUrl(b.source_url);
          list.appendChild(
            el('li', { className: 'rr-card-meta' }, [
              el('span', { text: `• ${b.text}` }),
              href
                ? el('a', {
                    className: 'rr-source-link',
                    href,
                    target: '_blank',
                    rel: 'noopener noreferrer',
                    text: 'Source',
                  })
                : el('span', { className: 'rr-pill rr-pill-warn', text: 'Our guess' }),
            ])
          );
        });
        offerCardEl.appendChild(list);
      }

      if (offer && Array.isArray(offer.search_phrases) && offer.search_phrases.length) {
        offerCardEl.appendChild(el('h2', { className: 'rr-h3', text: 'How buyers search' }));
        offerCardEl.appendChild(
          el(
            'div',
            { className: 'rr-campaign-strip', style: 'margin-bottom:14px;' },
            offer.search_phrases.map((p) =>
              el('span', { className: 'rr-pill rr-pill-stone', text: p })
            )
          )
        );
      }

      const offerFixBox = el('div', { className: 'rr-fix-drawer', hidden: true });
      const offerTitleInput = el('input', {
        className: 'rr-input',
        type: 'text',
        value: (offer && offer.title) || '',
        'aria-label': 'Edit offer headline',
      });
      offerFixBox.appendChild(offerTitleInput);
      offerFixBox.appendChild(
        el('button', {
          type: 'button',
          className: 'rr-btn rr-btn-outline rr-btn-sm',
          text: 'Save fix',
          onClick: () => sendFix('offer', 'offer', 'fix', { title: offerTitleInput.value.trim() }),
        })
      );
      offerCardEl.appendChild(
        el('div', { className: 'rr-card-actions' }, [
          el('button', {
            type: 'button',
            className: `rr-action-chip${offer && offer.status === 'accepted' ? ' is-accepted' : ''}`,
            text: offer && offer.status === 'accepted' ? '✓ Right' : 'Right',
            onClick: () => sendFix('offer', 'offer', 'accept', {}),
          }),
          el('button', {
            type: 'button',
            className: 'rr-action-chip',
            text: 'Fix',
            onClick: () => {
              offerFixBox.hidden = !offerFixBox.hidden;
            },
          }),
        ])
      );
      offerCardEl.appendChild(offerFixBox);
      viewMarket.appendChild(offerCardEl);

      // Similar Businesses (Parity Item 3: verified live crawl + 3 fit scores 0 to 5 + reasons)
      const simSection = el('section', { className: 'rr-card', id: 'rrSimilarSection' }, [
        el('h2', { className: 'rr-h2', text: 'Businesses like yours (verified & scored)' }),
        el('p', {
          className: 'rr-sub',
          text: 'Every site below was checked directly and scored 0 to 5 on three fit criteria with the reason shown.',
        }),
      ]);

      if (similar.length) {
        const simGrid = el('div', { className: 'rr-similar-grid' });
        similar.forEach((biz) => {
          const card = el('article', {
            className: 'rr-similar-card',
            'data-similar-id': biz.id,
          });
          const siteHref = safeHttpUrl(biz.url);
          card.appendChild(
            el('div', { className: 'rr-similar-head' }, [
              el('span', {
                className: 'rr-monogram',
                text: monogramFor(biz.name, biz.domain),
                'aria-hidden': 'true',
              }),
              el('div', { style: 'min-width:0;flex:1;' }, [
                el('strong', { text: biz.name }),
                el('div', { className: 'rr-card-meta' }, [
                  siteHref
                    ? el('a', {
                        className: 'rr-source-link',
                        href: siteHref,
                        target: '_blank',
                        rel: 'noopener noreferrer',
                        text: biz.domain,
                      })
                    : el('span', { text: biz.domain }),
                  el('span', {
                    className: 'rr-pill rr-pill-mint',
                    text: `Fit ${Number(biz.overall_fit_score || 0).toFixed(1)} / 5`,
                  }),
                ]),
              ]),
            ])
          );

          const fitList = el('ul', { className: 'rr-fit-list' });
          (biz.fit_scores || []).forEach((fs) => {
            const pctWidth = Math.max(0, Math.min(100, (Number(fs.score || 0) / 5) * 100));
            fitList.appendChild(
              el('li', { className: 'rr-fit-row' }, [
                el('div', { className: 'rr-fit-top' }, [
                  el('span', { text: fs.label }),
                  el('span', { text: `${fs.score} / 5` }),
                ]),
                el('div', { className: 'rr-fit-bar', 'aria-hidden': 'true' }, [
                  el('div', { className: 'rr-fit-fill', style: `width:${pctWidth}%` }),
                ]),
                el('p', { className: 'rr-fit-reason', text: fs.reason }),
              ])
            );
          });
          card.appendChild(fitList);

          card.appendChild(
            el('div', { className: 'rr-card-actions' }, [
              el('button', {
                type: 'button',
                className: `rr-action-chip${biz.status === 'accepted' ? ' is-accepted' : ''}`,
                text: biz.status === 'accepted' ? '✓ Right' : 'Right',
                onClick: () => sendFix(biz.id, 'similar', 'accept', { selected: true }),
              }),
              el('button', {
                type: 'button',
                className: 'rr-action-chip',
                text: 'Not me',
                onClick: () => sendFix(biz.id, 'similar', 'dismiss', { selected: false }),
              }),
            ])
          );
          simGrid.appendChild(card);
        });
        simSection.appendChild(simGrid);
      } else {
        simSection.appendChild(
          el('p', {
            className: 'rr-sub',
            text: 'No live similar websites were verified yet. Add a similar business you know below to check and score it for free.',
          })
        );
      }

      // Free manual similar-business verifier
      const addInput = el('input', {
        className: 'rr-input',
        id: 'rrAddSimilarInput',
        type: 'text',
        inputmode: 'url',
        placeholder: 'Add a similar business website (e.g. rivalstudio.com)',
        'aria-label': 'Add a similar business website',
      });
      const addForm = el(
        'form',
        {
          className: 'rr-url-row',
          style: 'margin-top:16px;',
          onSubmit: (ev) => {
            ev.preventDefault();
            addManualSimilar(addInput.value);
          },
        },
        [
          addInput,
          el('button', {
            type: 'submit',
            className: 'rr-btn rr-btn-outline',
            id: 'rrAddSimilarBtn',
            text: 'Check & score (free)',
          }),
        ]
      );
      simSection.appendChild(addForm);
      viewMarket.appendChild(simSection);

      viewMarket.appendChild(
        el('div', { className: 'rr-row-actions' }, [
          el('button', {
            type: 'button',
            className: 'rr-btn rr-btn-outline',
            text: '← Back to site',
            onClick: () => {
              activeStepNumber = 1;
              renderRun();
            },
          }),
          el('button', {
            type: 'button',
            className: 'rr-btn rr-btn-primary',
            id: 'rrGoAudiencesBtn',
            text: 'See who buys from you →',
            onClick: () => {
              activeStepNumber = 3;
              renderRun();
            },
          }),
        ])
      );
    }

    // --- Render Step 3: Audiences as campaigns + "what's next" state (Items 4 & 5) ---
    function renderStep3(run) {
      clear(viewAudiences);
      const audiences = Array.isArray(run.audiences) ? run.audiences : [];

      viewAudiences.appendChild(
        el('div', { className: 'rr-card' }, [
          el('span', { className: 'rr-pill rr-pill-mint', text: 'Step 3 of 4 · Audiences as campaigns' }),
          el('h1', { className: 'rr-h1', id: 'rrAudiencesHeading', text: 'Who buys from you' }),
          el('p', {
            className: 'rr-lead',
            text: 'Pick one or two audiences to start this week. Each comes with a brief, main channel, posting cadence, playbook cell, and what to do next.',
          }),
        ])
      );

      const grid = el('div', { className: 'rr-audiences-grid', id: 'rrAudiencesGrid' });
      audiences.forEach((aud) => {
        const wn = aud.whats_next || {};
        const cell = aud.playbook_cell || {};
        const card = el('article', {
          className: `rr-audience-card${aud.selected ? ' is-picked' : ''}`,
          'data-audience-id': aud.id,
        });

        card.appendChild(
          el('div', { className: 'rr-rail-biz-row' }, [
            el('h2', { className: 'rr-h3', text: aud.name }),
            el('span', {
              className: `rr-pill ${aud.is_guess ? 'rr-pill-warn' : 'rr-pill-mint'}`,
              text: aud.is_guess ? 'Our guess' : 'Confirmed',
            }),
          ])
        );

        // Parity Item 5: One "what's next" state per audience
        card.appendChild(
          el('div', { className: 'rr-whats-next', 'data-whats-next-state': wn.state || '' }, [
            el('div', { className: 'rr-card-meta' }, [
              el('span', {
                className: `rr-pill ${whatsNextTone(wn.state)}`,
                text: `What's next: ${wn.label || 'Review'}`,
              }),
            ]),
            wn.blocking_reason ? el('span', { className: 'rr-muted', text: wn.blocking_reason }) : null,
            wn.next_action ? el('strong', { text: wn.next_action }) : null,
          ])
        );

        // Parity Item 4: Channel, cadence, and playbook cell
        card.appendChild(
          el('div', { className: 'rr-campaign-strip' }, [
            el('span', {
              className: 'rr-pill rr-pill-stone',
              text: `Channel: ${String(aud.channel || '').replace(/_/g, ' ')}`,
            }),
            el('span', { className: 'rr-pill rr-pill-stone', text: aud.cadence || '' }),
            cell.id
              ? el('span', { className: 'rr-pill rr-pill-stone', text: `Playbook: ${cell.id}` })
              : null,
          ])
        );

        card.appendChild(el('p', { className: 'rr-sub', style: 'margin:0;', text: aud.brief || aud.what_to_make }));
        if (aud.why_they_buy) {
          card.appendChild(
            el('p', { className: 'rr-muted', style: 'margin:0;', text: `Why they buy: ${aud.why_they_buy}` })
          );
        }

        if (Array.isArray(aud.fit_signs) && aud.fit_signs.length) {
          card.appendChild(
            el(
              'ul',
              { className: 'rr-fit-signs' },
              aud.fit_signs.map((s) => el('li', { text: s }))
            )
          );
        }

        if (Array.isArray(aud.example_types) && aud.example_types.length) {
          card.appendChild(
            el('p', {
              className: 'rr-muted',
              style: 'margin:0;font-size:0.875rem;',
              text: `Examples: ${aud.example_types.join(' · ')}`,
            })
          );
        }

        const audSrc = safeHttpUrl(aud.source_url);
        if (audSrc) {
          card.appendChild(
            el('a', {
              className: 'rr-source-link',
              href: audSrc,
              target: '_blank',
              rel: 'noopener noreferrer',
              text: 'Source page',
            })
          );
        }

        // Inline Fix drawer for audience brief, channel, cadence
        const fixBox = el('div', { className: 'rr-fix-drawer', hidden: true });
        const nameIn = el('input', { className: 'rr-input', type: 'text', value: aud.name });
        const briefIn = el('textarea', { className: 'rr-textarea', rows: '2' });
        briefIn.value = aud.brief || '';
        const chSel = el('select', { className: 'rr-select' }, [
          el('option', { value: 'instagram', text: 'Instagram' }),
          el('option', { value: 'linkedin', text: 'LinkedIn' }),
          el('option', { value: 'pinterest', text: 'Pinterest' }),
          el('option', { value: 'email', text: 'Email newsletter' }),
          el('option', { value: 'google_business', text: 'Google Business' }),
        ]);
        chSel.value = aud.channel || 'instagram';
        const cadIn = el('input', { className: 'rr-input', type: 'text', value: aud.cadence || '' });
        fixBox.appendChild(el('label', { className: 'rr-label', text: 'Audience name' }));
        fixBox.appendChild(nameIn);
        fixBox.appendChild(el('label', { className: 'rr-label', text: 'Campaign brief' }));
        fixBox.appendChild(briefIn);
        fixBox.appendChild(el('label', { className: 'rr-label', text: 'Main channel' }));
        fixBox.appendChild(chSel);
        fixBox.appendChild(el('label', { className: 'rr-label', text: 'Posting cadence' }));
        fixBox.appendChild(cadIn);
        fixBox.appendChild(
          el('button', {
            type: 'button',
            className: 'rr-btn rr-btn-outline rr-btn-sm',
            text: 'Save fix',
            onClick: () =>
              sendFix(aud.id, 'audience', 'fix', {
                name: nameIn.value.trim(),
                brief: briefIn.value.trim(),
                channel: chSel.value,
                cadence: cadIn.value.trim(),
              }),
          })
        );

        card.appendChild(
          el('div', { className: 'rr-card-actions' }, [
            el('button', {
              type: 'button',
              className: `rr-action-chip${aud.selected ? ' is-accepted' : ''}`,
              text: aud.selected ? '✓ Picked' : 'Pick this audience',
              onClick: () => sendFix(aud.id, 'audience', 'accept', { selected: !aud.selected }),
            }),
            el('button', {
              type: 'button',
              className: 'rr-action-chip',
              text: 'Fix',
              onClick: () => {
                fixBox.hidden = !fixBox.hidden;
              },
            }),
            el('button', {
              type: 'button',
              className: 'rr-action-chip',
              text: 'Not me',
              onClick: () => sendFix(aud.id, 'audience', 'dismiss', { selected: false }),
            }),
          ])
        );
        card.appendChild(fixBox);
        grid.appendChild(card);
      });
      viewAudiences.appendChild(grid);

      const primaryAud = audiences.find((a) => a.selected) || audiences[0];
      viewAudiences.appendChild(
        el('div', { className: 'rr-row-actions' }, [
          el('button', {
            type: 'button',
            className: 'rr-btn rr-btn-outline',
            text: '← Back to similar businesses',
            onClick: () => {
              activeStepNumber = 2;
              renderRun();
            },
          }),
          el('button', {
            type: 'button',
            className: 'rr-btn rr-btn-primary',
            id: 'rrRunPostsBtn',
            text: 'Draft my first posts →',
            onClick: () => runPostsStep(primaryAud ? primaryAud.id : null, false),
          }),
        ])
      );
    }

    // --- Render Step 4: First post + 3 playbook variants + Approve week ---
    function renderStep4(run) {
      clear(viewPosts);
      const audiences = Array.isArray(run.audiences) ? run.audiences : [];
      const aud =
        audiences.find((a) => a.selected && Array.isArray(a.variants) && a.variants.length) ||
        audiences.find((a) => Array.isArray(a.variants) && a.variants.length) ||
        audiences[0];
      const variants =
        (aud && Array.isArray(aud.variants) && aud.variants.length ? aud.variants : run.first_posts) || [];
      if (activeVariantIdx >= variants.length) activeVariantIdx = 0;
      const activeDraft = variants[activeVariantIdx] || null;
      const wn = (aud && aud.whats_next) || {};

      // Audience campaign header
      const header = el('section', { className: 'rr-card' }, [
        el('div', { className: 'rr-card-meta' }, [
          el('span', { className: 'rr-pill rr-pill-mint', text: 'Step 4 of 4 · Ready to share' }),
          wn.label
            ? el('span', {
                className: `rr-pill ${whatsNextTone(wn.state)}`,
                id: 'rrPostsWhatsNextPill',
                text: `What's next: ${wn.label}`,
              })
            : null,
        ]),
        el('h1', {
          className: 'rr-h1',
          id: 'rrPostsHeading',
          text: aud ? `Your first posts for ${aud.name}` : 'Your first posts',
        }),
        el('p', {
          className: 'rr-sub',
          text: aud
            ? `${String(aud.channel || '').replace(/_/g, ' ')} · ${aud.cadence} · Playbook ${aud.playbook_cell?.id || ''}`
            : 'Pick one of three playbook structures, then approve this week.',
        }),
      ]);

      // Variant picker tabs (3 playbook structures)
      const tabs = el('div', { className: 'rr-variant-tabs', role: 'tablist', 'aria-label': 'Post variants' });
      variants.forEach((v, idx) => {
        tabs.appendChild(
          el('button', {
            type: 'button',
            role: 'tab',
            className: `rr-chip${idx === activeVariantIdx ? ' is-selected' : ''}`,
            'aria-selected': idx === activeVariantIdx ? 'true' : 'false',
            'data-variant-idx': String(idx),
            text: `Option ${idx + 1}: ${v.structure_name}`,
            onClick: () => {
              activeVariantIdx = idx;
              renderRun();
            },
          })
        );
      });
      header.appendChild(tabs);
      viewPosts.appendChild(header);

      // Active Post Draft Card (pure white & stone only around photo and text!)
      if (activeDraft) {
        const mediaCol = el('div', { className: 'rr-post-media' });
        const photoHref = safeHttpUrl(activeDraft.photo_url);
        if (photoHref) {
          mediaCol.appendChild(
            el('img', { src: photoHref, alt: activeDraft.photo_alt || activeDraft.offer_ref || 'Your photo' })
          );
          mediaCol.appendChild(el('span', { className: 'rr-muted', text: 'Your own photo from step 1' }));
        } else {
          mediaCol.appendChild(
            el('p', {
              className: 'rr-muted',
              text: 'No photo found on your site. Add one of your own photos in Create before sharing.',
            })
          );
        }

        const copyBtn = el('button', {
          type: 'button',
          className: 'rr-btn rr-btn-outline rr-btn-sm',
          id: 'rrCopyPostBtn',
          text: 'Copy',
          onClick: async () => {
            try {
              await navigator.clipboard.writeText(activeDraft.caption || '');
              copyBtn.textContent = '✓ Copied';
              setTimeout(() => {
                copyBtn.textContent = 'Copy';
              }, 2000);
            } catch (_) {
              showNotice('Select and copy the caption text directly.');
            }
          },
        });

        const downloadBtn = el('button', {
          type: 'button',
          className: 'rr-btn rr-btn-outline rr-btn-sm',
          id: 'rrDownloadPostBtn',
          text: 'Download',
          onClick: () => {
            const blob = new Blob([`${activeDraft.hook}\n\n${activeDraft.caption}\n`], {
              type: 'text/plain;charset=utf-8',
            });
            const url = URL.createObjectURL(blob);
            const a = el('a', { href: url, download: `${activeDraft.id}.txt` });
            document.body.appendChild(a);
            a.click();
            a.remove();
            URL.revokeObjectURL(url);
          },
        });

        const postedBtn = el('button', {
          type: 'button',
          className: `rr-btn rr-btn-outline rr-btn-sm${activeDraft.marked_posted ? ' is-selected' : ''}`,
          id: 'rrMarkedPostedBtn',
          text: activeDraft.marked_posted ? '✓ Posted' : 'I posted this',
          disabled: Boolean(activeDraft.marked_posted),
          onClick: () => markDraftPosted(activeDraft.id),
        });

        const createHref = `/today?from=research_run${aud ? `&audience=${encodeURIComponent(aud.id)}` : ''}`;
        const offerHref = safeHttpUrl(activeDraft.offer_source_url);
        const tag = activeDraft.lineage_tag || {};
        const tagLine = [
          tag.playbook_version ? `Playbook ${tag.playbook_version}` : '',
          tag.cell_id || '',
          tag.variant_id || '',
        ]
          .filter(Boolean)
          .join(' · ');

        const bodyCol = el('div', { className: 'rr-post-body' }, [
          el('div', { className: 'rr-card-meta' }, [
            el('span', { className: 'rr-pill rr-pill-stone', text: activeDraft.structure_name }),
            activeDraft.offer_ref
              ? el('span', { className: 'rr-pill rr-pill-stone', text: `Offer: ${activeDraft.offer_ref}` })
              : null,
            offerHref
              ? el('a', {
                  className: 'rr-source-link',
                  href: offerHref,
                  target: '_blank',
                  rel: 'noopener noreferrer',
                  text: 'Source page',
                })
              : null,
          ]),
          el('h2', { className: 'rr-post-hook', text: activeDraft.hook }),
          el('p', { className: 'rr-post-caption', text: activeDraft.caption }),
          el('div', { className: 'rr-why-box', id: 'rrWhyThisPost' }, [
            el('strong', { text: 'Why this post: ' }),
            activeDraft.why_this_post,
          ]),
          tagLine ? el('div', { className: 'rr-lineage', text: tagLine }) : null,
          el('div', { className: 'rr-row-actions' }, [
            copyBtn,
            downloadBtn,
            postedBtn,
            el('a', { className: 'rr-btn-text', href: createHref, text: 'Open in Create →' }),
          ]),
        ]);

        viewPosts.appendChild(
          el('article', { className: 'rr-post-card', id: 'rrActivePostCard' }, [mediaCol, bodyCol])
        );
      }

      // Primary action: Approve this week's plan (or Open workspace once approved)
      const isApproved = Boolean(aud && aud.week_approved) || run.status === 'approved';
      const actionBar = el('div', { className: 'rr-row-actions' }, [
        el('button', {
          type: 'button',
          className: 'rr-btn rr-btn-outline',
          text: '← Back to audiences',
          onClick: () => {
            activeStepNumber = 3;
            renderRun();
          },
        }),
        !isApproved
          ? el('button', {
              type: 'button',
              className: 'rr-btn rr-btn-primary',
              id: 'rrApproveWeekBtn',
              text: 'Approve this week’s plan',
              onClick: () => {
                const pickedIds = audiences.filter((a) => a.selected).map((a) => a.id);
                const selectedVarMap = {};
                if (aud && activeDraft) selectedVarMap[aud.id] = activeDraft.id;
                approveWeek(pickedIds, selectedVarMap);
              },
            })
          : el('a', {
              className: 'rr-btn rr-btn-primary',
              id: 'rrOpenWorkspaceBtn',
              href: '/',
              text: 'Open my workspace →',
            }),
        isApproved
          ? el('a', { className: 'rr-btn rr-btn-outline', href: '/today', text: 'Go to Create' })
          : null,
      ]);
      viewPosts.appendChild(actionBar);

      viewPosts.appendChild(
        el('div', { className: 'rr-next-strip' }, [
          el('strong', { text: 'What happens next: ' }),
          'Post it yourself, log how it did, and we suggest the next one from what worked.',
        ])
      );
    }

    function renderRun() {
      if (!currentRun) return;
      if (startPanel) startPanel.hidden = true;
      if (workspacePanel) workspacePanel.hidden = false;

      renderRail(currentRun);
      viewSite.hidden = activeStepNumber !== 1;
      viewMarket.hidden = activeStepNumber !== 2;
      viewAudiences.hidden = activeStepNumber !== 3;
      viewPosts.hidden = activeStepNumber !== 4;

      if (activeStepNumber === 1) renderStep1(currentRun);
      else if (activeStepNumber === 2) renderStep2(currentRun);
      else if (activeStepNumber === 3) renderStep3(currentRun);
      else if (activeStepNumber === 4) renderStep4(currentRun);
    }

    // --- Resume existing run from ?run_id= or sessionStorage (ZERO calls when fresh!) ---
    async function resumeIfNeeded() {
      const qs = new URLSearchParams(window.location.search || '');
      if (qs.get('no_website') === '1' && noWebPanel) {
        noWebPanel.hidden = false;
        noWebToggle?.setAttribute('aria-expanded', 'true');
      }
      if (qs.get('describe') === '1' && sentencePanel) {
        sentencePanel.hidden = false;
        sentenceToggle?.setAttribute('aria-expanded', 'true');
      }
      const queryUrl = (qs.get('url') || '').trim();
      if (queryUrl && websiteInput && !websiteInput.value) {
        websiteInput.value = queryUrl;
      }

      // Edit existing setup (?edit=1): reuse the already-loaded workspace to prefill website & kind.
      if (qs.get('edit') === '1' && window.museAccount?.ready) {
        try {
          const snap = await window.museAccount.ready();
          const uid = snap?.user?.id;
          if (uid && window.museAccount.loadWorkspace) {
            const ws = await window.museAccount.loadWorkspace(uid);
            const onb = ws?.document?.onboarding || {};
            const prefs = ws?.document?.preferences || {};
            const savedUrl =
              onb.website_url || (Array.isArray(onb.shop_urls) && onb.shop_urls[0]) || '';
            if (savedUrl && websiteInput && !websiteInput.value) {
              websiteInput.value = String(savedUrl).replace(/\/+$/, '');
            }
            const savedKind =
              onb.creator_kind ||
              (onb.business_type === 'services' ? 'services' : onb.business_type === 'both' ? 'mix' : '');
            if (savedKind) setSelectedKind(savedKind);
            if (onb.business_name) {
              const editNote = el('p', {
                className: 'rr-notice',
                id: 'wkEditBanner',
                text: `Editing setup for ${onb.business_name}. Start a fresh check or resume your saved run below.`,
              });
              startPanel?.prepend(editNote);
            }
            if (prefs.setup_run_id && !qs.get('run_id')) {
              try {
                window.sessionStorage.setItem(STORAGE_RUN_KEY, prefs.setup_run_id);
              } catch (_) {}
            }
          }
        } catch (_) {}
      }

      let storedId = (qs.get('run_id') || '').trim();
      if (!storedId) {
        try {
          storedId = (window.sessionStorage.getItem(STORAGE_RUN_KEY) || '').trim();
        } catch (_) {}
      }
      if (!storedId) return;

      const requestedStep = Number(qs.get('step') || '0');
      try {
        const data = await apiJson(`/api/v1/setup/runs/${encodeURIComponent(storedId)}`, {
          method: 'GET',
        });
        currentRun = data;
        saveRunId(data.run_id);

        // If user just signed in and run is unclaimed, claim it and auto-advance if requested.
        if (isVerifiedSignedIn() && !data.owner_id) {
          try {
            const claimed = await apiJson(
              `/api/v1/setup/runs/${encodeURIComponent(storedId)}/claim`,
              { method: 'POST', body: '{}' }
            );
            currentRun = claimed;
          } catch (_) {}
        }

        if (requestedStep >= 1 && requestedStep <= 4) {
          if (requestedStep === 2 && !currentRun.cards?.offer) {
            if (isVerifiedSignedIn()) {
              await runMarketStep(false);
              return;
            }
            pendingAutoMarketAfterAuth = true;
            activeStepNumber = 1;
          } else if (requestedStep === 3 && !currentRun.audiences?.length) {
            activeStepNumber = currentRun.cards?.offer ? 2 : 1;
          } else if (requestedStep === 4 && !currentRun.first_posts?.length) {
            activeStepNumber = currentRun.audiences?.length ? 3 : 1;
          } else {
            activeStepNumber = requestedStep;
          }
        } else if (currentRun.first_posts && currentRun.first_posts.length) {
          activeStepNumber = 4;
        } else if (currentRun.audiences && currentRun.audiences.length) {
          activeStepNumber = 3;
        } else if (currentRun.cards && currentRun.cards.offer) {
          activeStepNumber = 2;
        } else {
          activeStepNumber = 1;
        }
        renderRun();
      } catch (err) {
        saveRunId('');
        showNotice('Your earlier check expired or could not be resumed. Start a fresh free check below.');
      }
    }

    // Claim & resume automatically right after sign-in finishes in the same tab.
    let claimingRun = false;
    async function handleAuthReady(ev) {
      const user = (ev && ev.detail && ev.detail.user) || getAccountUser();
      if (!user || !user.id || user.email_verified === false) return;
      if (!currentRun || claimingRun) return;
      claimingRun = true;
      try {
        if (!currentRun.owner_id) {
          currentRun = await apiJson(
            `/api/v1/setup/runs/${encodeURIComponent(currentRun.run_id)}/claim`,
            { method: 'POST', body: '{}' }
          );
        }
        if (pendingAutoMarketAfterAuth && !currentRun.cards?.offer && !busy) {
          pendingAutoMarketAfterAuth = false;
          await runMarketStep(false);
          return;
        }
        renderRun();
      } catch (err) {
        showError(globalError, err.message);
      } finally {
        claimingRun = false;
      }
    }
    window.addEventListener('muse:account-change', handleAuthReady);
    window.addEventListener('account-change', handleAuthReady);

    resumeIfNeeded();
  }

  // =========================================================================
  // 2. HOME PAGE (/) GUEST HERO INLINE STEP 1 & REAL EXAMPLES (#homeResearchHero)
  // =========================================================================
  const REAL_EXAMPLES = {
    artist: {
      badge: 'Saved real example · Art shop',
      name: 'Art of Sarabjit Singh',
      domain: 'artofsarabjitsingh.com',
      description: 'Fine art paintings and museum-grade Sikh spiritual prints, SF Bay Area.',
      offers: ['Ek Onkar 12×12 Archival Print ($48)', 'Golden Temple Study ($65)', 'Original Acrylic Commissions'],
      audience: 'Families gifting for Gurpurab & housewarmings · Instagram · 2 posts/week',
      whats_next: 'Post due Thursday · Ready to copy',
      sample_post:
        'Ek Onkar 12×12 Archival Print ($48), styled in warm natural light for a calm home entry. Printed on heavy archival paper from the studio original. Shop it: link in bio.',
      playbook: 'instagram.feed.sales · Scene, detail, call to action',
    },
    services: {
      badge: 'Saved real example · Consulting',
      name: 'n+α Ventures',
      domain: 'nplusalpha.com',
      description: 'Fractional VP Marketing + RevOps and GTM systems for B2B SaaS scaling to $100M+ ARR.',
      offers: ['Fractional VP Marketing + RevOps', 'System build', 'Book a GTM audit'],
      audience: 'B2B SaaS founders scaling past $10M ARR · LinkedIn · 2 posts/week',
      whats_next: 'Post due Thursday · Ready to copy',
      sample_post:
        'Most B2B SaaS founders hit the same RevOps bottleneck before calling for a GTM audit. Fix routing and funnel ownership before adding spend. If this sounds like your team, message me or book a call.',
      playbook: 'linkedin.post.leads · Problem, change, lesson',
    },
    author: {
      badge: 'Saved real example · Independent author',
      name: 'Harbor Press Fiction',
      domain: 'harborpress.example',
      description: 'Independent historical mystery novels and reader newsletter.',
      offers: ['The Saltwater Cipher (Paperback $16)', 'Harbor Notes Reader Club', 'Complete Series Bundle'],
      audience: 'Historical mystery readers & book clubs · Email + Instagram · 1 newsletter/week',
      whats_next: 'Post due Monday · Ready to copy',
      sample_post:
        'A note from the desk on The Saltwater Cipher: one harbor map from 1924 sparked the opening chapter. Read the first chapter excerpt and reply with your favorite mystery setting.',
      playbook: 'email.newsletter.readers · Note, excerpt, link',
    },
  };

  function initHomeHeroResearch() {
    const heroBox = document.getElementById('homeResearchHero');
    if (!heroBox) return;

    const form = document.getElementById('homeHeroForm');
    const urlInput = document.getElementById('homeHeroSiteUrl');
    const submitBtn = document.getElementById('homeHeroStartBtn');
    const errEl = document.getElementById('homeHeroError');
    const previewEl = document.getElementById('homeHeroPreview');
    const exampleTabs = document.getElementById('homeExampleTabs');
    const exampleCard = document.getElementById('homeExampleCard');

    let heroIdemKey = null;
    let lastHeroUrl = '';

    function renderExample(key) {
      if (!exampleCard) return;
      const ex = REAL_EXAMPLES[key] || REAL_EXAMPLES.artist;
      if (exampleTabs) {
        exampleTabs.querySelectorAll('button[data-example]').forEach((btn) => {
          const active = btn.getAttribute('data-example') === key;
          btn.setAttribute('aria-pressed', active ? 'true' : 'false');
          btn.classList.toggle('is-active', active);
        });
      }
      clear(exampleCard);
      exampleCard.appendChild(
        el('div', { className: 'hh-ex-meta' }, [
          el('span', { className: 'hh-ex-badge', text: ex.badge }),
          el('span', { className: 'hh-ex-status', text: `What's next: ${ex.whats_next}` }),
        ])
      );
      exampleCard.appendChild(el('h3', { className: 'hh-ex-title', text: `${ex.name} · ${ex.domain}` }));
      exampleCard.appendChild(el('p', { className: 'hh-ex-desc', text: ex.description }));
      exampleCard.appendChild(
        el(
          'div',
          { className: 'hh-ex-chips' },
          ex.offers.map((o) => el('span', { className: 'hh-ex-chip', text: o }))
        )
      );
      exampleCard.appendChild(el('p', { className: 'hh-ex-aud', text: `Top audience: ${ex.audience}` }));
      exampleCard.appendChild(
        el('blockquote', { className: 'hh-ex-post', text: ex.sample_post })
      );
      exampleCard.appendChild(el('p', { className: 'hh-ex-why', text: `Playbook: ${ex.playbook}` }));
    }

    if (exampleTabs) {
      exampleTabs.addEventListener('click', (ev) => {
        const btn = ev.target.closest('button[data-example]');
        if (!btn) return;
        renderExample(btn.getAttribute('data-example') || 'artist');
      });
      renderExample('artist');
    }

    if (form && urlInput && previewEl) {
      form.addEventListener('submit', async (ev) => {
        ev.preventDefault();
        const urlVal = urlInput.value.trim();
        if (errEl) {
          errEl.textContent = '';
          errEl.hidden = true;
        }
        if (!urlVal) {
          if (errEl) {
            errEl.textContent = 'Paste your website link first, or choose "I don\'t have a website".';
            errEl.hidden = false;
          }
          urlInput.focus();
          return;
        }

        if (!heroIdemKey || urlVal !== lastHeroUrl) {
          heroIdemKey = newIdempotencyKey('home');
          lastHeroUrl = urlVal;
        }
        if (submitBtn) {
          submitBtn.disabled = true;
          submitBtn.textContent = 'Reading your site…';
        }
        previewEl.hidden = false;
        clear(previewEl);
        previewEl.appendChild(
          el('p', { className: 'hh-preview-loading', text: `Reading ${urlVal} (free, no account needed)…` })
        );

        try {
          const data = await apiJson('/api/v1/setup/runs', {
            method: 'POST',
            headers: { 'Idempotency-Key': heroIdemKey },
            body: JSON.stringify({ website_url: urlVal, idempotency_key: heroIdemKey }),
          });
          try {
            window.sessionStorage.setItem(STORAGE_RUN_KEY, data.run_id);
          } catch (_) {}
          const site = (data.cards && data.cards.site) || {};
          const offers = Array.isArray(site.offers) ? site.offers.slice(0, 4) : [];
          const logs = Array.isArray(data.log) ? data.log.slice(0, 4) : [];

          clear(previewEl);
          previewEl.appendChild(
            el('div', { className: 'hh-preview-head' }, [
              el('strong', { text: site.business_name || urlVal }),
              el('span', {
                className: 'hh-ex-badge',
                text: site.blocked ? 'Site blocks reading' : `${site.pages_read || 0} pages read`,
              }),
            ])
          );
          if (site.one_line_description) {
            previewEl.appendChild(el('p', { className: 'hh-preview-desc', text: site.one_line_description }));
          }
          if (site.blocked && site.blocked_reason) {
            previewEl.appendChild(el('p', { className: 'hh-preview-warn', text: site.blocked_reason }));
          }
          if (offers.length) {
            previewEl.appendChild(
              el(
                'div',
                { className: 'hh-ex-chips' },
                offers.map((o) =>
                  el('span', {
                    className: 'hh-ex-chip',
                    text: o.price ? `${o.title} (${o.price})` : o.title,
                  })
                )
              )
            );
          }
          if (logs.length) {
            previewEl.appendChild(
              el(
                'ul',
                { className: 'hh-preview-logs' },
                logs.map((line) => el('li', { text: line }))
              )
            );
          }
          previewEl.appendChild(
            el('div', { className: 'hh-preview-actions' }, [
              el('a', {
                className: 'hh-btn-primary',
                id: 'homeHeroContinueRunBtn',
                href: `/welcome?run_id=${encodeURIComponent(data.run_id)}&step=2`,
                text: 'Continue to who buys & your first posts →',
              }),
            ])
          );
        } catch (err) {
          clear(previewEl);
          previewEl.hidden = true;
          if (errEl) {
            errEl.textContent = err.message || 'Could not check that link right now.';
            errEl.hidden = false;
          }
        } finally {
          if (submitBtn) {
            submitBtn.disabled = false;
            submitBtn.textContent = 'Check my site (free)';
          }
        }
      });
    }
  }

  function boot() {
    initResearchRunPage();
    initHomeHeroResearch();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', boot);
  } else {
    boot();
  }
})();
