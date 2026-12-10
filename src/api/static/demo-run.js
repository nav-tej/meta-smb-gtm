'use strict';
/**
 * Logged-out inline Step 1 demo + labelled Sample Shop dossier (Dec 6 v2).
 *
 * Rebuilt cleanly on what is merged:
 * - Step 1 calls the existing guarded POST /api/v1/profile/scan (reserve_scan_crawls + SSRF
 *   checks); zero new endpoints, zero in-memory run store, 429 detail shown verbatim.
 * - Sign-in card sits between Step 1 and Steps 2-4 (research run requires a verified account
 *   and RESEARCH_RUN_LIVE).
 * - Guest sample dossier is strictly labelled "Sample shop · Nov 3" on every section, uses
 *   only real Art of Sarabjit Singh numbers, and NEVER places a visitor's business name on
 *   sample results or invents canned audiences/scores/captions for a custom link.
 * - Every number carries a Sample, Estimate, or Live pill directly on the number.
 * - Carry-over through sign-up uses muse.signup_handoff.v1 (link + creator_kind + want_research).
 * - Activation events send ONLY safe fields ({ page, step, kind }); never URLs or typed text.
 * - Copy uses "we" (never "Muse") and zero em dashes.
 */
(() => {
  const SIGNUP_HANDOFF_KEY = 'muse.signup_handoff.v1';

  const SHOP_TYPE_MAP = {
    fine_artist: { creator_kind: 'art', business_type: 'products', label: 'Fine artist' },
    handmade_maker: { creator_kind: 'handmade', business_type: 'products', label: 'Handmade maker' },
    etsy_seller: { creator_kind: 'handmade', business_type: 'products', label: 'Etsy seller' },
    services: { creator_kind: 'services', business_type: 'services', label: 'Services' },
  };

  const KIND_LABELS = {
    art: 'art or visual work',
    handmade: 'handmade goods or products',
    author: 'books or writing',
    services: 'services or consulting',
    mix: 'products and services',
    creator: 'creator content or products',
  };

  const SAMPLE_FORMATS = [
    {
      id: 'feed_4x5',
      label: 'Feed 4:5',
      dimensions: '1080x1350',
      aspectClass: 'is-feed-4x5',
      image: '/samples/ek_onkar_collector_room_live.webp',
      alt: 'Ek Onkar 4:5 Instagram Feed sample creative in a collector room',
      title: 'Ek Onkar (Collector room scene)',
    },
    {
      id: 'story_9x16',
      label: 'Story 9:16',
      dimensions: '1080x1920',
      aspectClass: 'is-story-9x16',
      image: '/samples/naam_japo_restored_gallery_live.webp',
      alt: 'Naam Japo 9:16 vertical Story sample creative',
      title: 'Naam Japo (Gallery story format)',
    },
    {
      id: 'square_1x1',
      label: 'Square 1:1',
      dimensions: '1080x1080',
      aspectClass: 'is-square-1x1',
      image: '/samples/kirat_karo_collector_room_live.webp',
      alt: 'Kirat Karo 1:1 Square feed sample creative',
      title: 'Kirat Karo (Square catalog post)',
    },
  ];

  const SAMPLE_CAPTIONS = {
    feed_4x5: {
      hook: 'Ek Onkar painted in quiet layers, framed for a warm living room.',
      caption:
        'From the Art of Sarabjit Singh catalog (Sample shop, Nov 3). Prints start at $14 to $22 on Pixels, making it an easy way to bring Sikh heritage art into a home or gift.',
    },
    story_9x16: {
      hook: 'Behind the studio wall: Naam Japo framed for a vertical Story.',
      caption:
        'Sample Story layout from Art of Sarabjit Singh (Sample shop, Nov 3). Pairs the original painting with a vertical room preview so viewers can picture the scale.',
    },
    square_1x1: {
      hook: 'Kirat Karo in a clean square frame for catalog and gift browsing.',
      caption:
        'Sample Square layout from Art of Sarabjit Singh (Sample shop, Nov 3). Built to sit beside the Empowering Women series and link straight to Pixels prints.',
    },
  };

  let selectedShopType = '';
  let selectedFormatId = 'feed_4x5';
  let scanBusy = false;
  let lastScan = null;
  let showSampleDossier = false;

  function el(tag, attrs = {}, ...children) {
    const node = document.createElement(tag);
    Object.entries(attrs || {}).forEach(([k, v]) => {
      if (v === null || v === undefined || v === false) return;
      if (k === 'class') node.className = String(v);
      else if (k === 'hidden') node.hidden = Boolean(v);
      else if (k === 'disabled') node.disabled = Boolean(v);
      else node.setAttribute(k, String(v));
    });
    children.flat().forEach((child) => {
      if (child === null || child === undefined || child === false) return;
      if (typeof child === 'string' || typeof child === 'number') {
        node.appendChild(document.createTextNode(String(child)));
      } else {
        node.appendChild(child);
      }
    });
    return node;
  }

  // Activation events carry ONLY safe fields (page, step, kind). Never send URLs or text.
  function trackSafe(eventName, step, kind) {
    const props = {
      page: 'home',
      step: String(step || 'unknown').slice(0, 40),
      kind: String(kind || 'auto').slice(0, 40),
    };
    try {
      if (typeof window.museTrack === 'function') window.museTrack(eventName, props);
    } catch (_) {}
  }

  function normalizeWebsiteInput(raw) {
    const trimmed = String(raw || '').trim();
    if (!trimmed) return '';
    const candidate = /^https?:\/\//i.test(trimmed) ? trimmed : `https://${trimmed.replace(/^\/+/, '')}`;
    try {
      const parsed = new URL(candidate);
      if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') return '';
      if (!parsed.hostname || !parsed.hostname.includes('.')) return '';
      return parsed.href;
    } catch (_) {
      return '';
    }
  }

  function safeHttpHref(raw) {
    if (typeof raw !== 'string' || !raw.trim()) return '';
    try {
      const parsed = new URL(raw.trim());
      if (parsed.protocol === 'http:' || parsed.protocol === 'https:') return parsed.href;
    } catch (_) {}
    return '';
  }

  function currentUser() {
    return window.museAccount?.getSnapshot?.()?.user || null;
  }

  function isVerified(user) {
    return Boolean(user && user.id && user.email_verified !== false);
  }

  function saveHandoff({ websiteUrl, creatorKind, wantResearch }) {
    const cleanUrl = normalizeWebsiteInput(websiteUrl);
    if (!cleanUrl && !creatorKind) return;
    try {
      localStorage.setItem(
        SIGNUP_HANDOFF_KEY,
        JSON.stringify({
          at: Date.now(),
          from: 'home_demo',
          website_url: cleanUrl || '',
          creator_kind: creatorKind || null,
          want_research: Boolean(wantResearch),
        })
      );
    } catch (_) {}
  }

  function truthPill(label, kind) {
    return el('span', { class: `demo-truth is-${kind}` }, label);
  }

  function statPill(valueText, labelText, truthLabel, truthKind) {
    return el(
      'div',
      { class: 'demo-stat-pill' },
      el('strong', {}, valueText),
      el('span', {}, labelText),
      truthPill(truthLabel, truthKind)
    );
  }

  function openSignupForStep2(sourceStep) {
    const chipMeta = SHOP_TYPE_MAP[selectedShopType] || null;
    const websiteUrl =
      lastScan?.website_url ||
      normalizeWebsiteInput(document.getElementById('demoShopUrlInput')?.value || '');
    const creatorKind = chipMeta?.creator_kind || lastScan?.creator_kind || null;

    saveHandoff({
      websiteUrl,
      creatorKind,
      wantResearch: true,
    });
    // A click on the gate, not an account: sign-up is `signup_submitted`, and this demo's link
    // reaching a signed-in seller's setup is `signup_handoff_adopted` {from: 'home_demo'}. Until
    // Dec 9 this click was named `demo_account_created`.
    trackSafe('demo_signup_clicked', sourceStep || 'step2_gate', creatorKind || 'auto');

    if (isVerified(currentUser())) {
      window.location.assign('/welcome');
      return;
    }
    if (typeof window.museAccount?.open === 'function') {
      window.museAccount.open(
        'signup',
        'Create your free account to find similar businesses, who buys from you, and your first 3 posts. Your link carries over.'
      );
    } else {
      window.location.assign('/welcome');
    }
  }

  function buildStep1Card(data) {
    const card = el('article', { class: 'demo-card', id: 'demoStep1Result' });
    const pagesRead = Number(data.pages_read || data.scan_summary?.pages_read || 0);
    const visibleCards = (Array.isArray(data.cards) ? data.cards : []).filter(
      (c) => c && !c.hidden && Array.isArray(c.entries) && c.entries.length > 0
    );
    const totalEntries = visibleCards.reduce((sum, c) => sum + c.entries.length, 0);

    const head = el(
      'div',
      { class: 'demo-card-head' },
      el('h2', { class: 'demo-card-title' }, `Step 1: What we read on ${data.business_name || 'your website'}`),
      el('div', { class: 'demo-badge-row' }, truthPill('Live', 'live'))
    );
    card.appendChild(head);

    const siteHref = safeHttpHref(data.website_url);
    if (siteHref) {
      card.appendChild(
        el(
          'p',
          { class: 'demo-card-sub' },
          'Website read: ',
          el(
            'a',
            { class: 'demo-source-link', href: siteHref, target: '_blank', rel: 'noopener noreferrer' },
            siteHref
          )
        )
      );
    }

    if (data.blocked) {
      card.appendChild(
        el(
          'p',
          { class: 'demo-card-sub' },
          data.blocked_reason ||
            'We could not read that website automatically. You can still finish setup in 2 minutes.'
        )
      );
      return card;
    }

    const stats = el('div', { class: 'demo-stats-row' });
    if (pagesRead > 0) {
      stats.appendChild(
        statPill(String(pagesRead), pagesRead === 1 ? 'page read' : 'pages read', 'Live', 'live')
      );
    }
    stats.appendChild(
      statPill(
        String(totalEntries),
        totalEntries === 1 ? 'detail found' : 'details found',
        'Live',
        'live'
      )
    );
    card.appendChild(stats);

    const chosenChip = SHOP_TYPE_MAP[selectedShopType] || null;
    const activeKind = chosenChip?.creator_kind || data.creator_kind || null;
    if (activeKind && KIND_LABELS[activeKind]) {
      const reasonText = chosenChip
        ? ' Updated to your pick.'
        : data.kind_reason && typeof data.kind_reason.text === 'string' && data.kind_reason.text.trim()
        ? ` ${data.kind_reason.text.trim()}`
        : '';
      card.appendChild(
        el(
          'p',
          { class: 'demo-kind-note', id: 'demoKindGuess' },
          chosenChip
            ? `Got it, we will treat this as ${KIND_LABELS[activeKind]}.${reasonText}`
            : `We think you offer ${KIND_LABELS[activeKind]}.${reasonText}`
        )
      );
    }

    const chipsRow = el(
      'div',
      { class: 'demo-chips-row', role: 'group', 'aria-label': 'Pick business type if our guess is off' },
      el('span', { class: 'demo-chips-label' }, 'Not right? Pick one:')
    );
    Object.entries(SHOP_TYPE_MAP).forEach(([shopKey, meta]) => {
      const btn = el(
        'button',
        {
          type: 'button',
          class: 'demo-type-chip',
          'data-shop-type': shopKey,
          'aria-pressed': selectedShopType === shopKey ? 'true' : 'false',
        },
        meta.label
      );
      btn.addEventListener('click', () => {
        selectedShopType = selectedShopType === shopKey ? '' : shopKey;
        const picked = SHOP_TYPE_MAP[selectedShopType] || null;
        saveHandoff({
          websiteUrl: data.website_url || '',
          creatorKind: picked?.creator_kind || data.creator_kind || null,
          wantResearch: false,
        });
        renderStage();
      });
      chipsRow.appendChild(btn);
    });
    card.appendChild(chipsRow);

    if (visibleCards.length) {
      const factsGrid = el('div', { class: 'demo-facts-grid', id: 'demoStep1Cards' });
      visibleCards.slice(0, 4).forEach((sec) => {
        const box = el('section', { class: 'demo-fact-card' });
        box.appendChild(el('h4', {}, sec.title || 'Found on your site'));
        const ul = el('ul');
        sec.entries.slice(0, 4).forEach((entry) => {
          const text = String(entry.value || entry.title || '').trim();
          if (text) ul.appendChild(el('li', {}, text));
        });
        if (ul.children.length) {
          box.appendChild(ul);
          factsGrid.appendChild(box);
        }
      });
      if (factsGrid.children.length) card.appendChild(factsGrid);
    } else {
      card.appendChild(
        el(
          'p',
          { class: 'demo-card-sub' },
          'We reached your site, though it had few public details to read. You can add a few quick details in setup.'
        )
      );
    }

    return card;
  }

  function buildStep2GateCard(data) {
    const card = el('article', { class: 'demo-card is-gate', id: 'demoStep2Gate' });
    const verified = isVerified(currentUser());
    const researchLive = Boolean(data?.research_run);

    card.appendChild(
      el(
        'div',
        { class: 'demo-card-head' },
        el(
          'h2',
          { class: 'demo-card-title' },
          'Steps 2 to 4: Similar businesses, who buys from you, and your first 3 posts'
        ),
        el('div', { class: 'demo-badge-row' }, truthPill('Live account step', 'live'))
      )
    );

    card.appendChild(
      el(
        'p',
        { class: 'demo-card-sub' },
        verified
          ? researchLive
            ? 'Your account is verified. Continue in setup to check real similar websites, see who buys from you, and draft your first 3 posts.'
            : 'Your account is ready. Continue in setup to review your profile and start drafting posts.'
          : 'We never guess your competitors or write generic captions from a sample shop. Create a free account so we can check real similar websites for your business and write 3 first posts from your own pages. Your link and business type carry over. No card. Nothing is posted for you.'
      )
    );

    const actions = el('div', { class: 'demo-actions-row' });
    const primaryBtn = el(
      'button',
      { type: 'button', class: 'demo-btn-primary', id: 'demoContinueSignupBtn' },
      verified ? 'Continue to setup' : 'Create free account to continue'
    );
    primaryBtn.addEventListener('click', () => openSignupForStep2('step2_gate'));
    actions.appendChild(primaryBtn);

    if (!verified && !showSampleDossier) {
      const sampleBtn = el(
        'button',
        { type: 'button', class: 'demo-btn-outline', id: 'demoViewSampleDossierBtn' },
        'See the sample shop dossier instead'
      );
      sampleBtn.addEventListener('click', () => {
        showSampleDossier = true;
        trackSafe('demo_started', 'sample_dossier', 'sample');
        renderStage();
        document.getElementById('demoSampleDossier')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
      });
      actions.appendChild(sampleBtn);
    }

    card.appendChild(actions);
    return card;
  }

  function buildSampleDossier() {
    const wrap = el('section', {
      class: 'demo-sample-dossier',
      id: 'demoSampleDossier',
      'aria-label': 'Sample shop dossier: Art of Sarabjit Singh',
    });

    wrap.appendChild(
      el(
        'div',
        { class: 'demo-sample-banner' },
        el(
          'span',
          {},
          el('strong', {}, 'Sample shop: Art of Sarabjit Singh'),
          ' (Saved Nov 3 snapshot, separate from your business)'
        ),
        el('div', { class: 'demo-badge-row' }, truthPill('Sample shop · Nov 3', 'sample'))
      )
    );

    // Section 1: Sample shop overview
    const overview = el('article', {
      class: 'demo-card is-sample',
      id: 'demoSampleOverview',
      'data-sample-section': 'overview',
    });
    overview.appendChild(
      el(
        'div',
        { class: 'demo-card-head' },
        el('h3', { class: 'demo-card-title' }, 'Art of Sarabjit Singh: catalog snapshot'),
        el('div', { class: 'demo-badge-row' }, truthPill('Sample shop · Nov 3', 'sample'))
      )
    );
    overview.appendChild(
      el(
        'p',
        { class: 'demo-card-sub' },
        'Real public catalog data from our sample fine-art studio in the SF Bay Area, including the Empowering Women series.'
      )
    );
    overview.appendChild(
      el(
        'div',
        { class: 'demo-stats-row' },
        statPill('72', 'works', 'Sample', 'sample'),
        statPill('9', 'series', 'Sample', 'sample'),
        statPill('300', 'competitor pages read', 'Sample', 'sample'),
        statPill('~12 hours', 'manual research saved', 'Estimate', 'estimate')
      )
    );
    wrap.appendChild(overview);

    // Section 2: Sample price gap & watched competitors
    const prices = el('article', {
      class: 'demo-card is-sample',
      id: 'demoSamplePrices',
      'data-sample-section': 'prices',
    });
    prices.appendChild(
      el(
        'div',
        { class: 'demo-card-head' },
        el('h3', { class: 'demo-card-title' }, 'Sample price gap across 4 watched competitors'),
        el('div', { class: 'demo-badge-row' }, truthPill('Sample shop · Nov 3', 'sample'))
      )
    );
    prices.appendChild(
      el(
        'div',
        { class: 'demo-stats-row' },
        statPill('4', 'watched competitors', 'Sample', 'sample'),
        statPill('$14 to $22', 'Art of Sarabjit Singh prints on Pixels', 'Sample', 'sample'),
        statPill('$60 to $2,500', 'SikhiArt.com prints and originals', 'Sample', 'sample')
      )
    );
    const priceList = el('ul', { class: 'demo-price-list' });
    const rows = [
      { name: 'Art of Sarabjit Singh (Pixels prints)', range: '$14 to $22', width: '16%', peer: false },
      { name: 'SikhiArt.com (39 listings checked Nov 3)', range: '$60 to $2,500', width: '92%', peer: true },
      { name: 'Gurinderpreet Kaur on Fine Art America (70 listings)', range: 'Mid-tier prints & canvases', width: '48%', peer: true },
    ];
    rows.forEach((r) => {
      priceList.appendChild(
        el(
          'li',
          { class: 'demo-price-item' },
          el(
            'div',
            { class: 'demo-price-top' },
            el('strong', {}, r.name),
            el('span', {}, r.range, ' ', truthPill('Sample', 'sample'))
          ),
          el(
            'span',
            { class: 'demo-price-track', 'aria-hidden': 'true' },
            el('span', { class: `demo-price-fill${r.peer ? ' is-peer' : ''}`, style: `width:${r.width}` })
          )
        )
      );
    });
    prices.appendChild(priceList);
    wrap.appendChild(prices);

    // Section 3: Sample first post with interactive format picker (kept from logged-out-demo-dec03)
    const postCard = el('article', {
      class: 'demo-card is-sample',
      id: 'demoSamplePost',
      'data-sample-section': 'first_post',
    });
    const curFmt = SAMPLE_FORMATS.find((f) => f.id === selectedFormatId) || SAMPLE_FORMATS[0];
    const curCopy = SAMPLE_CAPTIONS[curFmt.id] || SAMPLE_CAPTIONS.feed_4x5;

    postCard.appendChild(
      el(
        'div',
        { class: 'demo-card-head' },
        el('h3', { class: 'demo-card-title' }, `Sample first post: ${curFmt.title} (Art of Sarabjit Singh)`),
        el('div', { class: 'demo-badge-row' }, truthPill('Sample shop · Nov 3', 'sample'))
      )
    );

    const picker = el('div', {
      class: 'demo-format-picker',
      role: 'group',
      'aria-label': 'Choose sample post format',
    });
    SAMPLE_FORMATS.forEach((fmt) => {
      const btn = el(
        'button',
        {
          type: 'button',
          class: 'demo-format-btn',
          'data-format-id': fmt.id,
          'aria-pressed': fmt.id === curFmt.id ? 'true' : 'false',
        },
        fmt.label
      );
      btn.addEventListener('click', () => {
        selectedFormatId = fmt.id;
        renderStage();
      });
      picker.appendChild(btn);
    });
    postCard.appendChild(picker);

    const layout = el('div', { class: 'demo-post-layout' });
    const previewShell = el('div', { class: 'demo-preview-shell' });
    const frame = el(
      'div',
      {
        class: `demo-preview-frame ${curFmt.aspectClass}`,
        id: 'demoPostPreviewFrame',
        'data-format-id': curFmt.id,
      },
      el('img', { src: curFmt.image, alt: curFmt.alt })
    );
    previewShell.append(
      frame,
      el('p', { class: 'demo-preview-meta', id: 'demoPostFormatMeta' }, `${curFmt.label} · ${curFmt.dimensions} · Illustrative sample creative`)
    );

    const copyBox = el('div', { class: 'demo-post-copy-box' });
    copyBox.append(
      el('p', { class: 'demo-post-hook', id: 'demoSamplePostHook' }, curCopy.hook),
      el('p', { class: 'demo-post-caption', id: 'demoSamplePostCaption' }, curCopy.caption)
    );

    const statusP = el('p', {
      class: 'demo-action-status',
      id: 'demoSampleCopyStatus',
      role: 'status',
      'aria-live': 'polite',
      hidden: true,
    });
    const copyBtn = el(
      'button',
      { type: 'button', class: 'demo-btn-outline', id: 'demoCopySampleCaptionBtn' },
      'Copy sample caption'
    );
    copyBtn.addEventListener('click', async () => {
      const fullText = `${curCopy.hook}\n\n${curCopy.caption}`;
      // Counted, and called copied, only when the clipboard took it (Dec 9 audit).
      let copied = false;
      try {
        if (navigator.clipboard?.writeText) {
          await navigator.clipboard.writeText(fullText);
          copied = true;
        }
      } catch (_) {}
      statusP.textContent = copied
        ? 'Sample caption copied. Nothing is posted for you.'
        : 'We could not copy to your clipboard here. Select the sample caption above to copy it.';
      statusP.hidden = false;
      if (copied) trackSafe('first_post_copied', 'sample_post', curFmt.id);
    });

    const postActions = el(
      'div',
      { class: 'demo-actions-row' },
      copyBtn,
      el('a', { class: 'demo-btn-quiet', href: '#journey' }, 'Scroll to full sample workspace')
    );
    copyBox.append(postActions, statusP);
    layout.append(previewShell, copyBox);
    postCard.appendChild(layout);
    wrap.appendChild(postCard);

    // Section 4: Convert to own account
    const ctaCard = el('article', {
      class: 'demo-card is-gate',
      id: 'demoSampleSignupCard',
      'data-sample-section': 'signup',
    });
    ctaCard.appendChild(
      el(
        'div',
        { class: 'demo-card-head' },
        el('h3', { class: 'demo-card-title' }, 'Run this on your own business'),
        el('div', { class: 'demo-badge-row' }, truthPill('3 free live runs', 'live'))
      )
    );
    ctaCard.appendChild(
      el(
        'p',
        { class: 'demo-card-sub' },
        'Free account. 3 live runs on your own pages and products. No card. Nothing is posted for you.'
      )
    );
    const ctaActions = el('div', { class: 'demo-actions-row' });
    const ctaBtn = el(
      'button',
      { type: 'button', class: 'demo-btn-primary', id: 'demoSampleSignupBtn' },
      'Create free account'
    );
    ctaBtn.addEventListener('click', () => openSignupForStep2('sample_signup'));
    ctaActions.appendChild(ctaBtn);
    ctaCard.appendChild(ctaActions);
    wrap.appendChild(ctaCard);

    return wrap;
  }

  function renderStage() {
    const stage = document.getElementById('demoStage');
    const inner = document.getElementById('demoStageInner');
    if (!stage || !inner) return;
    if (document.documentElement.dataset.museMode === 'account_own') {
      stage.hidden = true;
      return;
    }

    inner.textContent = '';

    if (scanBusy) {
      stage.hidden = false;
      const card = el('article', { class: 'demo-card', id: 'demoBusyCard' });
      card.append(
        el(
          'div',
          { class: 'demo-card-head' },
          el('h2', { class: 'demo-card-title' }, 'Reading your public pages...'),
          truthPill('Live', 'live')
        ),
        el(
          'ul',
          { class: 'demo-busy-list' },
          el('li', {}, 'Checking your website address and public pages.'),
          el('li', {}, 'Reading what you offer and any listed prices or photos.')
        )
      );
      inner.appendChild(card);
      return;
    }

    if (!lastScan && !showSampleDossier) {
      stage.hidden = true;
      return;
    }

    stage.hidden = false;
    if (lastScan) {
      inner.appendChild(buildStep1Card(lastScan));
      inner.appendChild(buildStep2GateCard(lastScan));
    }
    if (showSampleDossier) {
      inner.appendChild(buildSampleDossier());
    }
  }

  async function runStep1Scan(rawUrl) {
    const errEl = document.getElementById('demoEntryError');
    const submitBtn = document.getElementById('demoRunBtn');
    if (errEl) {
      errEl.textContent = '';
      errEl.hidden = true;
    }

    const url = normalizeWebsiteInput(rawUrl);
    if (!url) {
      if (errEl) {
        errEl.textContent = 'Paste a website or shop link (for example yourshop.com) to read your public pages.';
        errEl.hidden = false;
      }
      return;
    }

    if (scanBusy) return;
    selectedShopType = '';
    scanBusy = true;
    if (submitBtn) submitBtn.disabled = true;
    trackSafe('demo_started', 'scan', 'auto');
    renderStage();

    try {
      const headers = { 'Content-Type': 'application/json' };
      const u = currentUser();
      if (u?.id) headers['X-Muse-Owner'] = u.id;

      const resp = await fetch('/api/v1/profile/scan', {
        method: 'POST',
        credentials: 'same-origin',
        headers,
        body: JSON.stringify({
          website_url: url,
          persist: false,
        }),
      });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok) {
        lastScan = null;
        if (errEl) {
          errEl.textContent =
            typeof data.detail === 'string' && data.detail.trim()
              ? data.detail.trim()
              : 'We could not read that website right now. Please try again shortly.';
          errEl.hidden = false;
        }
        return;
      }

      lastScan = data;
      saveHandoff({
        websiteUrl: data.website_url || url,
        creatorKind: data.creator_kind || null,
        wantResearch: false,
      });
      trackSafe('demo_completed', 'scan', data.creator_kind || 'auto');
    } catch (_) {
      lastScan = null;
      if (errEl) {
        errEl.textContent = 'We could not reach the server to read your pages right now. Please try again.';
        errEl.hidden = false;
      }
    } finally {
      scanBusy = false;
      if (submitBtn) submitBtn.disabled = false;
      renderStage();
      if (lastScan) {
        document.getElementById('demoStage')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
      }
    }
  }

  function init() {
    const form = document.getElementById('demoEntryForm');
    if (!form) return;

    const urlInput = document.getElementById('demoShopUrlInput');
    const sampleBtn = document.getElementById('demoExploreSampleBtn');

    form.addEventListener('submit', (ev) => {
      ev.preventDefault();
      runStep1Scan(urlInput?.value || '');
    });

    sampleBtn?.addEventListener('click', () => {
      showSampleDossier = true;
      trackSafe('demo_started', 'sample', 'sample');
      trackSafe('demo_completed', 'sample', 'sample');
      renderStage();
      document.getElementById('demoSampleDossier')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    });

    window.addEventListener('muse:mode-change', () => {
      renderStage();
    });
    window.addEventListener('muse:account-change', () => {
      renderStage();
    });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
