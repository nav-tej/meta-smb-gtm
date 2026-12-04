'use strict';

/**
 * Logged-out 60-second participant demo client (src/api/static/demo-run.js).
 *
 * Wired directly to the Phase 1 Run API:
 *   - POST /api/v1/setup/runs (with Idempotency-Key)
 *   - GET  /api/v1/setup/runs/{run_id}
 *   - POST /api/v1/setup/runs/{run_id}/selection
 *
 * Persists visitor input + chosen audience into `muse.signup_handoff.v1`
 * so /welcome and account signup carry over shop URL, one-sentence description,
 * and audience pick without retyping.
 */
(() => {
  if (window.museDemoRun) return;

  const SIGNUP_HANDOFF_KEY = 'muse.signup_handoff.v1';
  const DEMO_DRAFTS_KEY = 'muse.demo_saved_drafts.v1';
  const POLL_MS = 750;

  const CHIP_PREFILL = {
    fine_artist: {
      value: 'artofsarabjitsingh.com',
      isUrl: true,
      label: 'Fine artist',
    },
    handmade_maker: {
      value: 'Small-batch handmade ceramics and stoneware mugs crafted in my home studio.',
      isUrl: false,
      label: 'Handmade maker',
    },
    etsy_seller: {
      value: 'Handmade botanical greeting cards and gift prints listed on Etsy.',
      isUrl: false,
      label: 'Etsy seller',
    },
  };

  let activeRun = null;
  let activePollTimer = null;
  let activeRunStartedAt = 0;
  let completedEventSentFor = null;
  let selectedShopType = null;
  let selectedAudienceId = 'gift_buyers';
  let selectedFormatId = 'feed_4x5';
  let selectedVariantIdx = 0;

  function track(eventName, props = {}) {
    try {
      if (typeof window.museTrack === 'function') window.museTrack(eventName, props);
      else if (window.museAnalytics?.track) window.museAnalytics.track(eventName, props);
    } catch (_) {}
  }

  function looksLikeUrl(raw) {
    const t = String(raw || '').trim();
    if (!t || /\s/.test(t)) return false;
    return /^https?:\/\//i.test(t) || /^[a-z0-9-]+(\.[a-z0-9-]+)+(\/.*)?$/i.test(t);
  }

  function truthSpan(label) {
    const span = document.createElement('span');
    const clean = String(label || '[sample]').trim();
    const cls =
      clean === '[live]' ? 'is-live' : clean === '[estimate]' ? 'is-estimate' : 'is-sample';
    span.className = `demo-truth ${cls}`;
    span.textContent = clean;
    return span;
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

  function currentAudienceObj() {
    const list = activeRun?.dossier?.audiences || [];
    return list.find((a) => a.id === selectedAudienceId) || list[0] || null;
  }

  function currentFormatObj() {
    const list = activeRun?.dossier?.first_post?.formats || [];
    return list.find((f) => f.id === selectedFormatId) || list[0] || null;
  }

  function currentVariantObj() {
    const aud = currentAudienceObj();
    const vars = aud?.caption_variants || [];
    if (!vars.length) return null;
    return vars[selectedVariantIdx % vars.length];
  }

  function persistCarryOver(extra = {}) {
    if (!activeRun) return;
    const aud = currentAudienceObj();
    const variant = currentVariantObj();
    try {
      const prev = JSON.parse(localStorage.getItem(SIGNUP_HANDOFF_KEY) || 'null') || {};
      const payload = {
        ...prev,
        from: 'demo',
        run_id: activeRun.run_id,
        website_url: activeRun.input?.website_url || '',
        description: activeRun.input?.description || '',
        shop_type: activeRun.input?.shop_type || selectedShopType || '',
        creator_kind: 'art',
        audience: aud ? aud.name : '',
        audience_id: aud ? aud.id : '',
        format_id: selectedFormatId,
        draft_hook: variant?.hook || '',
        draft_caption: variant?.caption || '',
        competitors: Array.isArray(prev.competitors) ? prev.competitors : [],
        at: Date.now(),
        ...extra,
      };
      localStorage.setItem(SIGNUP_HANDOFF_KEY, JSON.stringify(payload));
    } catch (_) {}
  }

  function syncSelectionToServer() {
    if (!activeRun?.run_id) return;
    persistCarryOver();
    fetch(`/api/v1/setup/runs/${encodeURIComponent(activeRun.run_id)}/selection`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        audience_id: selectedAudienceId,
        format_id: selectedFormatId,
        variant_index: selectedVariantIdx,
      }),
    }).catch(() => {});
  }

  function showEntryError(msg) {
    const errEl = document.getElementById('demoEntryError');
    if (!errEl) return;
    errEl.textContent = msg || '';
    errEl.hidden = !msg;
  }

  function buildIdempotencyKey(payload) {
    const raw = JSON.stringify([
      payload.website_url || '',
      payload.description || '',
      payload.shop_type || '',
      Boolean(payload.use_sample),
    ]);
    let hash = 5381;
    for (let i = 0; i < raw.length; i += 1) {
      hash = ((hash << 5) + hash + raw.charCodeAt(i)) >>> 0;
    }
    return `demo-${hash.toString(16)}`;
  }

  async function startDemoRun(payload) {
    showEntryError('');
    if (activePollTimer) {
      clearTimeout(activePollTimer);
      activePollTimer = null;
    }

    const runBtn = document.getElementById('demoRunBtn');
    const stage = document.getElementById('loggedOutDemoStage');
    if (runBtn) runBtn.disabled = true;

    activeRunStartedAt = Date.now();
    completedEventSentFor = null;
    track('demo_started', {
      shop_type: payload.shop_type || (payload.use_sample ? 'sample' : 'custom'),
      has_url: Boolean(payload.website_url),
      has_description: Boolean(payload.description),
    });

    try {
      const idemKey = buildIdempotencyKey(payload);
      const resp = await fetch('/api/v1/setup/runs', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Idempotency-Key': idemKey,
        },
        body: JSON.stringify({ ...payload, idempotency_key: idemKey }),
      });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok) {
        showEntryError(data.detail || 'Could not start the demo run. Please try again.');
        return;
      }

      activeRun = data;
      selectedAudienceId =
        data.selection?.audience_id || data.dossier?.first_post?.default_audience_id || 'gift_buyers';
      selectedFormatId =
        data.selection?.format_id || data.dossier?.first_post?.default_format_id || 'feed_4x5';
      selectedVariantIdx = Number(data.selection?.variant_index || 0);
      persistCarryOver();

      if (stage) {
        stage.hidden = false;
        renderStage();
        stage.scrollIntoView?.({ behavior: 'smooth', block: 'start' });
      }
      if (activeRun.status !== 'completed') {
        schedulePoll(activeRun.run_id);
      } else {
        noteRunCompleted();
      }
    } catch (_) {
      showEntryError('Network error starting the demo. Check your connection and try again.');
    } finally {
      if (runBtn) runBtn.disabled = false;
    }
  }

  function noteRunCompleted() {
    if (!activeRun || completedEventSentFor === activeRun.run_id) return;
    completedEventSentFor = activeRun.run_id;
    track('demo_completed', {
      run_id: activeRun.run_id,
      mode: activeRun.mode,
      elapsed_ms: Math.max(0, Date.now() - activeRunStartedAt),
    });
  }

  function schedulePoll(runId) {
    if (activePollTimer) clearTimeout(activePollTimer);
    activePollTimer = setTimeout(async () => {
      try {
        const resp = await fetch(`/api/v1/setup/runs/${encodeURIComponent(runId)}`, {
          cache: 'no-store',
        });
        if (!resp.ok) return;
        const next = await resp.json();
        if (!activeRun || activeRun.run_id !== runId) return;
        activeRun = next;
        renderStage();
        if (next.status !== 'completed') {
          schedulePoll(runId);
        } else {
          noteRunCompleted();
        }
      } catch (_) {
        /* keep current rendered state */
      }
    }, POLL_MS);
  }

  function renderStage() {
    const stage = document.getElementById('loggedOutDemoStage');
    if (!stage || !activeRun) return;
    stage.textContent = '';

    // 1. Sticky progress header (one screen at a time on mobile)
    const progWrap = el('div', {
      class: 'demo-progress-bar-wrap',
      role: 'region',
      'aria-label': 'Demo run progress',
    });
    const head = el('div', { class: 'demo-progress-head' });
    const activeStep =
      activeRun.steps.find((s) => s.status === 'running') ||
      activeRun.steps[Math.max(0, activeRun.completed_steps - 1)] ||
      activeRun.steps[0];
    const titleText =
      activeRun.status === 'completed'
        ? 'All 6 steps complete — your dossier is ready'
        : `Step ${activeRun.current_step} of ${activeRun.total_steps} · ${activeStep?.title || ''}`;
    head.appendChild(el('span', { class: 'demo-progress-title', id: 'demoProgressTitle' }, titleText));
    const etaText =
      activeRun.status === 'completed'
        ? '100% · Ready to review'
        : `${activeRun.progress_pct}% · ~${activeRun.eta_seconds}s left`;
    head.appendChild(el('span', { class: 'demo-progress-eta', id: 'demoProgressEta' }, etaText));
    progWrap.appendChild(head);

    const trackEl = el('div', {
      class: 'demo-progress-track',
      role: 'progressbar',
      'aria-valuemin': '0',
      'aria-valuemax': '100',
      'aria-valuenow': String(activeRun.progress_pct),
    });
    const fill = el('div', { class: 'demo-progress-fill' });
    fill.style.width = `${activeRun.progress_pct}%`;
    trackEl.appendChild(fill);
    progWrap.appendChild(trackEl);
    stage.appendChild(progWrap);

    // 2. 6-step run cards (appearing as each completes, with real result + truth label)
    const stepsUl = el('ol', { class: 'demo-steps-list', id: 'demoStepsList' });
    activeRun.steps.forEach((step) => {
      const li = el('li', {
        class: `demo-step-item is-${step.status}`,
        'data-demo-step': String(step.step_number),
        'data-step-status': step.status,
      });
      const top = el('div', { class: 'demo-step-top' });
      const badgeText = step.status === 'completed' ? '✓' : String(step.step_number);
      top.appendChild(el('span', { class: 'demo-step-badge', 'aria-hidden': 'true' }, badgeText));
      top.appendChild(el('span', { class: 'demo-step-name' }, `${step.step_number}. ${step.title}`));
      if (step.status !== 'pending') {
        top.appendChild(truthSpan(step.source_label));
      }
      if (step.snapshot_date && step.status !== 'pending') {
        top.appendChild(
          el('span', { class: 'demo-truth is-sample' }, `Snapshot: ${step.snapshot_date}`)
        );
      }
      li.appendChild(top);

      if (step.status === 'completed') {
        li.appendChild(el('p', { class: 'demo-step-summary' }, step.summary));
        if (Array.isArray(step.logs) && step.logs.length) {
          const logUl = el('ul', { class: 'demo-step-logs' });
          step.logs.forEach((line) => logUl.appendChild(el('li', {}, line)));
          li.appendChild(logUl);
        }
      } else if (step.status === 'running') {
        li.appendChild(el('p', { class: 'demo-step-summary' }, `Working on: ${step.title}…`));
      }
      stepsUl.appendChild(li);
    });
    stage.appendChild(stepsUl);

    // 3. Dossier sections in exact run order (progressive reveal as steps complete)
    const dossierWrap = el('div', { class: 'demo-dossier', id: 'demoDossier' });
    const d = activeRun.dossier;
    const doneSteps = activeRun.completed_steps || 0;

    if (doneSteps >= 1) dossierWrap.appendChild(buildShopCard(d.shop_card));
    if (doneSteps >= 4) dossierWrap.appendChild(buildAudiencesCard(d.audiences));
    if (doneSteps >= 3) dossierWrap.appendChild(buildPriceGapCard(d.price_gap));
    if (doneSteps >= 5) dossierWrap.appendChild(buildFirstPostCard(d.first_post));
    if (doneSteps >= 6) {
      dossierWrap.appendChild(buildRankedMovesCard(d.ranked_moves));
      dossierWrap.appendChild(buildLiveNextCard(d.live_next));
      dossierWrap.appendChild(buildConversionCard(d.conversion));
    }

    stage.appendChild(dossierWrap);
  }

  function buildShopCard(shop) {
    const sec = el('section', { class: 'demo-card', id: 'demoDossierShop' });
    const kicker = el('p', { class: 'demo-card-kicker' }, '1 · Your shop, as Muse read it ');
    kicker.appendChild(truthSpan(shop.label));
    if (shop.snapshot_date) {
      kicker.append(' ', el('span', { class: 'demo-truth is-sample' }, shop.snapshot_date));
    }
    sec.appendChild(kicker);
    sec.appendChild(el('h2', {}, shop.name));

    const dl = el('dl', { class: 'demo-shop-meta' });
    [
      ['What you sell', shop.what_you_sell],
      ['Where you sell', shop.where_you_sell],
      ['Where you post', shop.where_you_post],
    ].forEach(([dt, dd]) => {
      const box = el('div');
      box.append(el('dt', {}, dt), el('dd', {}, dd));
      dl.appendChild(box);
    });
    sec.appendChild(dl);

    const grid = el('div', { class: 'demo-stats-grid' });
    (shop.stats || []).forEach((st) => {
      const tile = el('div', { class: 'demo-stat-tile' });
      const val = el('div', { class: 'demo-stat-val' });
      val.append(document.createTextNode(`${st.value} `), truthSpan(st.label));
      tile.append(val, el('p', { class: 'demo-stat-detail' }, st.detail));
      grid.appendChild(tile);
    });
    sec.appendChild(grid);

    if (shop.time_saved) {
      const ts = el('div', { class: 'demo-time-saved', id: 'demoTimeSaved' });
      const strong = el('strong', {}, `${shop.time_saved.value} `);
      ts.append(strong, truthSpan(shop.time_saved.label), document.createTextNode(` — ${shop.time_saved.working}`));
      sec.appendChild(ts);
    }
    return sec;
  }

  function buildAudiencesCard(audiences) {
    const sec = el('section', { class: 'demo-card', id: 'demoDossierAudiences' });
    const kicker = el('p', { class: 'demo-card-kicker' }, '2 · Audiences, editable ');
    if (audiences[0]?.label) kicker.appendChild(truthSpan(audiences[0].label));
    sec.appendChild(kicker);
    sec.appendChild(el('h2', {}, 'Pick who you want this post to reach'));
    sec.appendChild(
      el(
        'p',
        { class: 'demo-card-sub' },
        'Scored 0–5 with pain and reason. Click any audience to update your first post caption below and carry your pick into setup.'
      )
    );

    const grid = el('div', {
      class: 'demo-audiences-grid',
      role: 'group',
      'aria-label': 'Choose your target audience',
    });
    audiences.forEach((aud) => {
      const active = aud.id === selectedAudienceId;
      const btn = el('button', {
        type: 'button',
        class: 'demo-audience-btn',
        'data-audience-id': aud.id,
        'aria-pressed': active ? 'true' : 'false',
      });
      const head = el('div', { class: 'demo-aud-head' });
      head.appendChild(el('span', { class: 'demo-aud-name' }, aud.name));
      const scoreWrap = el('span', { class: 'demo-aud-score' });
      scoreWrap.append(
        document.createTextNode(`${aud.fit_score}/${aud.max_score} `),
        truthSpan(aud.label)
      );
      head.appendChild(scoreWrap);
      btn.appendChild(head);
      if (aud.badge) {
        btn.appendChild(el('span', { class: 'demo-truth is-live' }, aud.badge));
      }
      btn.appendChild(el('p', { class: 'demo-aud-pain' }, `Pain: ${aud.pain}`));
      btn.appendChild(el('p', { class: 'demo-aud-reason' }, `Why: ${aud.reason}`));
      btn.addEventListener('click', () => {
        selectedAudienceId = aud.id;
        selectedVariantIdx = 0;
        syncSelectionToServer();
        renderStage();
      });
      grid.appendChild(btn);
    });
    sec.appendChild(grid);
    return sec;
  }

  function buildPriceGapCard(pg) {
    const sec = el('section', { class: 'demo-card', id: 'demoDossierPriceGap' });
    const kicker = el('p', { class: 'demo-card-kicker' }, '3 · Price gap, in one picture ');
    kicker.append(truthSpan(pg.label), ' ', el('span', { class: 'demo-truth is-sample' }, pg.snapshot_date));
    sec.appendChild(kicker);
    sec.appendChild(el('h2', {}, pg.headline));
    sec.appendChild(el('p', { class: 'demo-card-sub' }, pg.undercut_summary));

    const ul = el('ul', { class: 'demo-price-bars', 'aria-label': 'Print price ranges' });
    (pg.bars || []).forEach((bar) => {
      const li = el('li', { class: `demo-price-row${bar.is_you ? ' is-you' : ''}` });
      li.appendChild(el('span', { class: 'demo-price-name' }, bar.name));
      const track = el('span', { class: 'demo-price-track', 'aria-hidden': 'true' });
      const fill = el('span', { class: 'demo-price-fill' });
      fill.style.left = `${bar.left_pct}%`;
      fill.style.width = `${bar.width_pct}%`;
      track.appendChild(fill);
      li.appendChild(track);
      const val = el('span', { class: 'demo-price-val' });
      val.append(document.createTextNode(`${bar.range_text} `), truthSpan(bar.label));
      li.appendChild(val);
      ul.appendChild(li);
    });
    sec.appendChild(ul);
    sec.appendChild(el('p', { class: 'demo-price-source' }, pg.source_line));
    return sec;
  }

  function buildFirstPostCard(fp) {
    const sec = el('section', { class: 'demo-card', id: 'demoDossierFirstPost' });
    const kicker = el('p', { class: 'demo-card-kicker' }, '4 · First post, ready to review ');
    kicker.appendChild(truthSpan(fp.label));
    if (fp.snapshot_date) {
      kicker.append(' ', el('span', { class: 'demo-truth is-sample' }, fp.snapshot_date));
    }
    sec.appendChild(kicker);
    sec.appendChild(el('h2', {}, `First post draft: ${fp.item_title}`));

    const fmtPicker = el('div', {
      class: 'demo-format-picker',
      role: 'group',
      'aria-label': 'Choose post format',
    });
    const curFmt = currentFormatObj();
    (fp.formats || []).forEach((fmt) => {
      const btn = el(
        'button',
        {
          type: 'button',
          class: 'demo-format-btn',
          'data-format-id': fmt.id,
          'aria-pressed': fmt.id === curFmt?.id ? 'true' : 'false',
        },
        fmt.label
      );
      btn.addEventListener('click', () => {
        selectedFormatId = fmt.id;
        syncSelectionToServer();
        renderStage();
      });
      fmtPicker.appendChild(btn);
    });
    sec.appendChild(fmtPicker);

    const layout = el('div', { class: 'demo-post-layout' });

    // Left: Visual preview
    const previewShell = el('div', { class: 'demo-preview-shell' });
    const frame = el('div', {
      class: `demo-preview-frame ${curFmt?.aspect_class || 'is-feed-4x5'}`,
      id: 'demoPostPreviewFrame',
      'data-format-id': curFmt?.id || 'feed_4x5',
    });
    const img = el('img', {
      src: curFmt?.sample_image || fp.image_url,
      alt: curFmt?.sample_alt || `${fp.item_title} post preview`,
    });
    frame.appendChild(img);
    previewShell.appendChild(frame);
    previewShell.appendChild(
      el(
        'p',
        { class: 'demo-preview-meta', id: 'demoPostFormatMeta' },
        `${curFmt?.label || 'Feed 4:5'} · ${curFmt?.dimensions || '1080×1350'} — ${fp.image_caption}`
      )
    );
    layout.appendChild(previewShell);

    // Right: Caption, variants, working buttons
    const copyBox = el('div', { class: 'demo-post-copy-box' });
    const aud = currentAudienceObj();
    const variant = currentVariantObj();
    const totalVars = aud?.caption_variants?.length || 1;
    const pillRow = el('div', { class: 'demo-post-pill-row' });
    if (aud) {
      pillRow.appendChild(
        el('span', { class: 'demo-truth is-live', id: 'demoPostAudienceBadge' }, `Audience: ${aud.name}`)
      );
    }
    pillRow.appendChild(
      el(
        'span',
        { class: 'demo-truth is-sample', id: 'demoVariantCounter' },
        `Variant ${(selectedVariantIdx % totalVars) + 1} of ${totalVars}${variant?.label ? ` · ${variant.label}` : ''}`
      )
    );
    copyBox.appendChild(pillRow);

    copyBox.appendChild(el('p', { class: 'demo-post-hook', id: 'demoPostHook' }, variant?.hook || ''));
    copyBox.appendChild(el('p', { class: 'demo-post-caption', id: 'demoPostCaption' }, variant?.caption || ''));
    if (variant?.hashtags) {
      copyBox.appendChild(el('p', { class: 'demo-post-hashtags' }, variant.hashtags));
    }

    const actions = el('div', { class: 'demo-post-actions' });
    const statusP = el('p', {
      class: 'demo-draft-status',
      id: 'demoPostActionStatus',
      role: 'status',
      'aria-live': 'polite',
      hidden: true,
    });

    const copyBtn = el('button', { type: 'button', class: 'demo-btn-outline', id: 'demoCopyCaptionBtn' }, 'Copy caption');
    copyBtn.addEventListener('click', async () => {
      const fullText = [variant?.hook, variant?.caption, variant?.hashtags].filter(Boolean).join('\n\n');
      try {
        if (navigator.clipboard?.writeText) {
          await navigator.clipboard.writeText(fullText);
        }
      } catch (_) {}
      statusP.textContent = 'Caption copied. Paste it into your own social app when ready — nothing is posted by Muse.';
      statusP.hidden = false;
      track('first_post_copied', {
        audience_id: selectedAudienceId,
        format_id: selectedFormatId,
        variant_index: selectedVariantIdx,
      });
    });

    const nextVarBtn = el(
      'button',
      { type: 'button', class: 'demo-btn-quiet', id: 'demoNextVariantBtn' },
      'Try another variant'
    );
    nextVarBtn.addEventListener('click', () => {
      selectedVariantIdx = (selectedVariantIdx + 1) % totalVars;
      syncSelectionToServer();
      renderStage();
    });

    const saveBtn = el(
      'button',
      { type: 'button', class: 'demo-btn-quiet', id: 'demoSaveDraftBtn' },
      'Save this draft'
    );
    saveBtn.addEventListener('click', () => {
      try {
        const list = JSON.parse(localStorage.getItem(DEMO_DRAFTS_KEY) || '[]');
        list.unshift({
          saved_at: new Date().toISOString(),
          run_id: activeRun.run_id,
          audience: aud?.name || '',
          format: curFmt?.label || '',
          hook: variant?.hook || '',
          caption: variant?.caption || '',
        });
        localStorage.setItem(DEMO_DRAFTS_KEY, JSON.stringify(list.slice(0, 10)));
      } catch (_) {}
      persistCarryOver();
      statusP.textContent =
        'Saved in this demo only — create a free account below to keep it across devices.';
      statusP.hidden = false;
    });

    const dlBtn = el(
      'a',
      {
        class: 'demo-btn-quiet',
        id: 'demoDownloadImgBtn',
        href: curFmt?.sample_image || fp.image_url,
        download: `muse-demo-${curFmt?.id || 'feed_4x5'}.webp`,
      },
      'Download image'
    );

    actions.append(copyBtn, nextVarBtn, saveBtn, dlBtn);
    copyBox.append(actions, statusP, el('p', { class: 'demo-approval-note' }, fp.approval_note));

    layout.appendChild(copyBox);
    sec.appendChild(layout);
    return sec;
  }

  function buildRankedMovesCard(moves) {
    const sec = el('section', { class: 'demo-card', id: 'demoDossierMoves' });
    sec.appendChild(el('p', { class: 'demo-card-kicker' }, '5 · Ranked next moves, with reasons'));
    sec.appendChild(el('h2', {}, 'What to post next, and why'));
    const ul = el('ol', { class: 'demo-moves-list' });
    (moves || []).forEach((mv) => {
      const li = el('li', { class: 'demo-move-item' });
      const copy = el('div', { class: 'demo-move-copy' });
      const badges = el('div', { class: 'demo-post-pill-row' });
      badges.append(
        el('span', { class: 'demo-truth is-live' }, mv.impact),
        truthSpan(mv.label)
      );
      if (mv.snapshot_date) {
        badges.appendChild(el('span', { class: 'demo-truth is-sample' }, mv.snapshot_date));
      }
      copy.append(
        badges,
        el('h3', { class: 'demo-move-title' }, mv.title),
        el('p', { class: 'demo-move-reason' }, mv.reason)
      );
      const link = el('a', { class: 'demo-btn-outline', href: mv.href }, `${mv.action_label} →`);
      link.addEventListener('click', () => persistCarryOver());
      li.append(copy, link);
      ul.appendChild(li);
    });
    sec.appendChild(ul);
    return sec;
  }

  function buildLiveNextCard(ln) {
    const sec = el('section', { class: 'demo-card', id: 'demoDossierLiveNext' });
    const kicker = el('p', { class: 'demo-card-kicker' }, '6 · What a live run would do next ');
    kicker.appendChild(el('span', { class: 'demo-truth is-sample' }, `Saved data: ${ln.snapshot_date}`));
    sec.appendChild(kicker);
    sec.appendChild(el('h2', {}, 'What stays sample, what goes live'));
    sec.appendChild(el('p', { class: 'demo-card-sub' }, ln.paragraph));

    const grid = el('div', { class: 'demo-disclosure-grid' });
    const sampleBox = el('div', { class: 'demo-disclosure-box' });
    sampleBox.appendChild(el('h3', {}, 'What stays sample in this demo'));
    const sUl = el('ul');
    (ln.stays_sample || []).forEach((line) => sUl.appendChild(el('li', {}, line)));
    sampleBox.appendChild(sUl);

    const liveBox = el('div', { class: 'demo-disclosure-box is-live-box' });
    liveBox.appendChild(el('h3', {}, 'What goes live with a free account'));
    const lUl = el('ul');
    (ln.goes_live || []).forEach((line) => lUl.appendChild(el('li', {}, line)));
    liveBox.appendChild(lUl);

    grid.append(sampleBox, liveBox);
    sec.appendChild(grid);
    return sec;
  }

  function buildConversionCard(conv) {
    const sec = el('section', { class: 'demo-conversion', id: 'demoConversionCard' });
    sec.appendChild(el('h2', {}, conv.headline));
    sec.appendChild(el('p', {}, conv.copy));

    const actions = el('div', { class: 'demo-conversion-actions' });
    const createBtn = el(
      'button',
      { type: 'button', class: 'demo-entry-submit', id: 'demoCreateAccountBtn' },
      conv.primary_label
    );
    createBtn.addEventListener('click', () => {
      persistCarryOver();
      track('demo_account_created', {
        run_id: activeRun?.run_id || '',
        audience_id: selectedAudienceId,
      });
      const snap = window.museAccount?.getSnapshot?.();
      if (snap?.configured && !snap?.user && window.museAccount?.open) {
        window.museAccount.open(
          'signup',
          'Create a free account (3 live Muse runs, no card). Your shop link and audience pick stay pre-filled in setup.'
        );
      } else {
        window.location.href = '/welcome?from=demo';
      }
    });

    const welcomeBtn = el(
      'a',
      { class: 'demo-btn-outline', id: 'demoContinueWelcomeBtn', href: '/welcome?from=demo' },
      'Continue to setup with these details →'
    );
    welcomeBtn.addEventListener('click', () => persistCarryOver());

    const keepBtn = el(
      'a',
      { class: 'demo-btn-quiet', id: 'demoKeepSampleBtn', href: '#journey' },
      conv.secondary_label
    );

    actions.append(createBtn, welcomeBtn, keepBtn);
    sec.appendChild(actions);

    const aud = currentAudienceObj();
    const carriedParts = [];
    if (activeRun.input?.website_url) carriedParts.push(`Shop: ${activeRun.input.website_url}`);
    if (activeRun.input?.description) carriedParts.push(`Description: "${activeRun.input.description}"`);
    if (aud) carriedParts.push(`Audience: ${aud.name}`);
    if (carriedParts.length) {
      sec.appendChild(
        el(
          'p',
          { class: 'demo-conversion-carry', id: 'demoCarrySummary' },
          `Carries over to /welcome: ${carriedParts.join(' · ')}`
        )
      );
    }
    return sec;
  }

  function initDemoHero() {
    const form = document.getElementById('demoEntryForm');
    const urlInput = document.getElementById('demoShopUrlInput');
    const sentenceToggle = document.getElementById('demoOneSentenceToggle');
    const sentenceWrap = document.getElementById('demoOneSentenceWrap');
    const sentenceInput = document.getElementById('demoOneSentenceInput');
    const sentenceRunBtn = document.getElementById('demoSentenceRunBtn');
    const exploreSampleBtn = document.getElementById('demoExploreSampleBtn');
    const chips = Array.from(document.querySelectorAll('.demo-type-chip'));
    const stage = document.getElementById('loggedOutDemoStage');

    if (!form || !urlInput) return;

    function syncVisibilityWithMode() {
      const mode = document.documentElement.dataset.museMode || '';
      const setupHero = document.getElementById('setupHero');
      const hideDemo = mode === 'account_own' || Boolean(setupHero && !setupHero.hidden);
      if (hideDemo && stage) stage.hidden = true;
    }
    window.addEventListener('muse:account-change', syncVisibilityWithMode);
    if (window.museModes?.subscribe) window.museModes.subscribe(syncVisibilityWithMode);

    chips.forEach((chip) => {
      chip.addEventListener('click', () => {
        const type = chip.dataset.shopType || '';
        const preset = CHIP_PREFILL[type];
        selectedShopType = type;
        chips.forEach((c) => c.setAttribute('aria-pressed', c === chip ? 'true' : 'false'));
        if (preset) {
          urlInput.value = preset.value;
          if (!preset.isUrl && sentenceInput) sentenceInput.value = preset.value;
        }
        showEntryError('');
        urlInput.focus();
      });
    });

    form.addEventListener('submit', (event) => {
      event.preventDefault();
      const raw = String(urlInput.value || '').trim();
      const sentenceVal = String(sentenceInput?.value || '').trim();
      if (!raw && sentenceVal) {
        startDemoRun({
          description: sentenceVal,
          shop_type: selectedShopType,
          use_sample: false,
        });
        return;
      }
      if (!raw) {
        showEntryError(
          'Paste a shop link, pick a shop type above, describe your shop in one sentence, or explore the sample shop.'
        );
        urlInput.focus();
        return;
      }
      if (looksLikeUrl(raw)) {
        startDemoRun({
          website_url: raw,
          description: sentenceVal,
          shop_type: selectedShopType,
          use_sample: false,
        });
      } else {
        startDemoRun({
          description: raw,
          shop_type: selectedShopType,
          use_sample: false,
        });
      }
    });

    sentenceToggle?.addEventListener('click', () => {
      if (!sentenceWrap) return;
      const opening = sentenceWrap.hidden;
      sentenceWrap.hidden = !opening;
      sentenceToggle.setAttribute('aria-expanded', opening ? 'true' : 'false');
      if (opening) sentenceInput?.focus();
    });

    sentenceRunBtn?.addEventListener('click', () => {
      const desc = String(sentenceInput?.value || '').trim();
      if (!desc) {
        showEntryError('Write one short sentence about what you make or sell.');
        sentenceInput?.focus();
        return;
      }
      startDemoRun({
        description: desc,
        shop_type: selectedShopType || 'handmade_maker',
        use_sample: false,
      });
    });

    sentenceInput?.addEventListener('keydown', (event) => {
      if (event.key === 'Enter') {
        event.preventDefault();
        sentenceRunBtn?.click();
      }
    });

    exploreSampleBtn?.addEventListener('click', () => {
      selectedShopType = 'sample';
      chips.forEach((c) => c.setAttribute('aria-pressed', 'false'));
      startDemoRun({
        website_url: 'https://www.artofsarabjitsingh.com/',
        shop_type: 'sample',
        use_sample: true,
      });
    });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initDemoHero);
  } else {
    initDemoHero();
  }

  window.museDemoRun = Object.freeze({
    startDemoRun,
    getActiveRun: () => activeRun,
    getSelection: () => ({
      audience_id: selectedAudienceId,
      format_id: selectedFormatId,
      variant_index: selectedVariantIdx,
    }),
  });
})();
