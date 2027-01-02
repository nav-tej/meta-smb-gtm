'use strict';
/**
 * Profile page (/profile), Nav D3 (Dec 4):
 * - Setup's profile cards from GET /api/v1/profile with Looks right / Edit / Remove.
 * - Sites you watch with saved briefs, Meta & Google Ad Library links, and "Analyze competitor"
 *   (carrying sellerContextForAnalysis).
 * - "Edit setup" links to /welcome?edit=1.
 *
 * Rules: seller copy says "we", never "Muse"; no em dashes; no empty cards or filler;
 * zero extra polling; owner-bound headers on every private request.
 */
(() => {
  const $ = (id) => document.getElementById(id);
  const AD_PAGE_ID_RE = /^[0-9]{5,20}$/;
  const OLD_EXAMPLE_HOSTS = ['clutch.co', 'upwork.com', 'toptal.com'];
  const SHARED_AD_HOSTS =
    /(^|\.)(etsy|amazon|ebay|fineartamerica|pixels|saatchiart|redbubble|society6|goodreads|bookshop|barnesandnoble|substack|medium|gumroad|patreon|ko-fi|facebook|instagram|youtube|tiktok|linkedin|pinterest|x|twitter|threads|myshopify|wixsite|squarespace|wordpress|blogspot|upwork|fiverr|clutch|toptal)\.[a-z.]+$/i;

  let syncSeq = 0;
  let lastModeKey = '';
  let currentUser = null;
  let loadedOwner = '';
  let workspaceDoc = null;
  let workspaceVersion = 0;
  let profileData = null;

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

  // Match watched_site_key on the server. Two shops can differ only in path case
  // or a query value. Only group aliases for the same page when removing a site.
  function compKey(url) {
    const raw = String(url || '').trim();
    if (!raw) return '';
    try {
      const parsed = new URL(raw.includes('://') ? raw : `https://${raw}`);
      if (!['http:', 'https:'].includes(parsed.protocol) || parsed.username || parsed.password) return '';
      return parsed.host.replace(/^www\./, '') + parsed.pathname.replace(/\/+$/, '') + parsed.search;
    } catch (_) {
      return '';
    }
  }

  function normalizeHttpUrl(raw) {
    const t = String(raw || '').trim();
    if (!t) return '';
    const candidate = /^https?:\/\//i.test(t) ? t : `https://${t.replace(/^\/+/, '')}`;
    try {
      const parsed = new URL(candidate);
      if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') return '';
      if (!parsed.hostname.includes('.')) return '';
      return parsed.href;
    } catch (_) {
      return '';
    }
  }

  function safeSourceUrl(entry) {
    const raw = String(entry?.source_url || '').trim();
    if (!raw) return '';
    try {
      const parsed = new URL(raw);
      if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') return '';
      return parsed.href;
    } catch (_) {
      return '';
    }
  }

  function shortHost(url) {
    try {
      return new URL(url).hostname.replace(/^www\./i, '');
    } catch (_) {
      return String(url || '');
    }
  }

  function shortDate(value) {
    const d = new Date(value || '');
    return Number.isNaN(d.getTime())
      ? ''
      : d.toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
  }

  function adLibraryQuery(name, url) {
    const n = String(name || '').trim();
    if (n && !/^https?:\/\//i.test(n) && n.split(/\s+/).length <= 2 && !n.includes('.')) return n;
    const raw = String(url || (n.includes('.') ? n : '') || '').trim();
    try {
      const host = new URL(/^https?:\/\//i.test(raw) ? raw : `https://${raw}`).hostname.replace(/^www\./i, '');
      const label = host.split('.')[0];
      if (label) return label.charAt(0).toUpperCase() + label.slice(1);
    } catch (_) {}
    return n || raw;
  }

  function adLibrarySearchUrl(query) {
    return `https://www.facebook.com/ads/library/?active_status=active&ad_type=all&country=ALL&q=${encodeURIComponent(query)}&search_type=keyword_unordered&media_type=all`;
  }

  function adLibraryPageUrl(pageId) {
    return `https://www.facebook.com/ads/library/?active_status=active&ad_type=all&country=ALL&view_all_page_id=${encodeURIComponent(pageId)}&search_type=page&media_type=all`;
  }

  function googleAdsHost(url) {
    try {
      const u = new URL(String(url || '').trim());
      if (u.protocol !== 'https:' && u.protocol !== 'http:') return '';
      const host = u.hostname.toLowerCase().replace(/^www\./, '');
      return host.includes('.') && !SHARED_AD_HOSTS.test(host) ? host : '';
    } catch (_) {
      return '';
    }
  }

  function googleAdsLink(url) {
    const host = googleAdsHost(url);
    if (!host) return null;
    return {
      host,
      href: `https://adstransparency.google.com/?region=anywhere&domain=${encodeURIComponent(host)}`,
    };
  }

  window.museGoogleAds = Object.freeze({ link: googleAdsLink });

  function joinNames(names) {
    if (!names.length) return '';
    if (names.length === 1) return names[0];
    if (names.length === 2) return `${names[0]} and ${names[1]}`;
    return `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}`;
  }

  function isOldExampleCompetitor(comp) {
    try {
      const host = new URL(normalizeHttpUrl(comp?.url)).hostname.replace(/^www\./i, '');
      return OLD_EXAMPLE_HOSTS.includes(host) && /Directory|Talent/i.test(String(comp?.name || ''));
    } catch (_) {
      return false;
    }
  }

  function sellerContextForAnalysis(onboarding, doc) {
    const o = onboarding && typeof onboarding === 'object' ? onboarding : {};
    const crawl = o.crawl_summary && typeof o.crawl_summary === 'object' ? o.crawl_summary : {};
    const prefs = doc?.preferences && typeof doc.preferences === 'object' ? doc.preferences : {};
    const parts = [];
    const name = String(o.business_name || crawl.business_name || '').trim();
    const site = (Array.isArray(o.shop_urls) ? o.shop_urls : []).find(Boolean) || o.website_url || '';
    const offer =
      {
        products: 'sells products',
        services: 'sells services (not a product shop)',
        both: 'sells products and services',
      }[o.business_type] || '';
    if (name || site) {
      parts.push(
        `Independent business: ${[name, site].filter(Boolean).join(', ')}${offer ? `; ${offer}` : ''}.`
      );
    } else if (offer) {
      parts.push(`Independent business that ${offer}.`);
    }
    const titles = (Array.isArray(crawl.sample_titles) ? crawl.sample_titles : [])
      .map((t) => String(t).trim())
      .filter(Boolean)
      .slice(0, 6);
    if (titles.length) {
      const prefix =
        o.business_type === 'services'
          ? 'Pages include'
          : o.business_type === 'both'
          ? 'Products and pages include'
          : 'Products include';
      parts.push(`${prefix}: ${titles.join('; ')}.`);
    }
    if (crawl.price_range) parts.push(`Prices: ${String(crawl.price_range)}.`);
    const focus = String(prefs.research_focus || o.preferences?.research_focus || '').trim();
    if (focus) parts.push(`Seller's focus: ${focus}.`);
    return (parts.join(' ') || 'Independent online business owner.').slice(0, 900);
  }

  function setStatus(id, msg, isError = false) {
    const node = $(id);
    if (!node) return;
    node.textContent = msg || '';
    node.classList.toggle('is-error', Boolean(isError));
    node.hidden = !msg;
  }

  function authHeaders(ownerId = loadedOwner || currentUser?.id) {
    const h = { 'Content-Type': 'application/json' };
    if (ownerId) h['X-Muse-Owner'] = ownerId;
    return h;
  }

  function liveRunsReady() {
    const snap = window.museAccount?.getSnapshot?.();
    return Boolean(
      snap?.configured &&
        snap.user?.email_verified &&
        snap.live_available &&
        (snap.usage?.remaining == null || snap.usage.remaining > 0)
    );
  }

  function publishWorkspaceVersion(version, extra = {}, ownerOverride = null) {
    const owner = ownerOverride || currentUser?.id;
    const v = Number(version);
    if (!owner || currentUser?.id !== owner || !Number.isFinite(v) || v <= 0) return;
    if (v > workspaceVersion) workspaceVersion = v;
    window.dispatchEvent(
      new CustomEvent('muse:workspace-version', {
        detail: { owner, version: workspaceVersion, ...extra },
      })
    );
  }

  function entryKeyMatchesCard(entryKey, card) {
    if (!entryKey || !card || !Array.isArray(card.keys)) return false;
    return card.keys.some((pat) => {
      if (typeof pat !== 'string' || !pat) return false;
      if (pat.endsWith('.*')) return entryKey.startsWith(pat.slice(0, -1));
      return entryKey === pat;
    });
  }

  function syncCardsFromMemoryEntries(entries) {
    if (!profileData || !Array.isArray(profileData.cards) || !Array.isArray(entries)) return;
    const byId = new Map();
    entries.forEach((e) => {
      if (e && typeof e === 'object' && e.id && e.status !== 'dismissed') {
        byId.set(e.id, e);
      }
    });
    const placedIds = new Set();
    const applyOne = (existing) => {
      if (!existing || typeof existing !== 'object' || !existing.id) return existing;
      const fresh = byId.get(existing.id);
      if (!fresh) return null;
      placedIds.add(existing.id);
      return { ...existing, ...fresh };
    };
    profileData.cards.forEach((card) => {
      if (!card || typeof card !== 'object') return;
      if (card.main_offer) card.main_offer = applyOne(card.main_offer);
      if (Array.isArray(card.entries)) {
        card.entries = card.entries.map(applyOne).filter(Boolean);
      }
      if (Array.isArray(card.free_resources)) {
        card.free_resources = card.free_resources.map(applyOne).filter(Boolean);
      }
    });

    // Place newly added accepted entries onto their matching card (by card.keys), or into a
    // trailing "Also on your profile" card. Never place dismissed or proposed entries.
    entries.forEach((entry) => {
      if (!entry || typeof entry !== 'object' || !entry.id || placedIds.has(entry.id)) return;
      if (entry.status !== 'accepted') return;
      const key = String(entry.key || '').trim();
      let target = profileData.cards.find((c) => c && entryKeyMatchesCard(key, c));
      if (!target) {
        target = profileData.cards.find((c) => c && c.id === 'also_on_profile');
        if (!target) {
          target = {
            id: 'also_on_profile',
            title: 'Also on your profile',
            hidden: false,
            is_guess: false,
            keys: [],
            entries: [],
          };
          profileData.cards.push(target);
        }
      }
      target.hidden = false;
      if (key === 'offer.entry' && target.id === 'what_you_sell') {
        target.main_offer = { ...entry };
      } else if (key.startsWith('offer.free.') && target.id === 'what_you_sell') {
        target.free_resources = [...(Array.isArray(target.free_resources) ? target.free_resources : []), { ...entry }];
      } else {
        target.entries = [...(Array.isArray(target.entries) ? target.entries : []), { ...entry }];
      }
      placedIds.add(entry.id);
    });

    renderProfileCards();
  }

  window.addEventListener('muse:workspace-version', (ev) => {
    const owner = ev?.detail?.owner;
    const v = Number(ev?.detail?.version);
    if (currentUser?.id && owner === currentUser.id && Number.isFinite(v) && v > workspaceVersion) {
      workspaceVersion = v;
      if (Array.isArray(ev?.detail?.memoryEntries)) {
        syncCardsFromMemoryEntries(ev.detail.memoryEntries);
      }
    }
  });

  // ---------- Profile Cards ("What we know") ----------
  async function handleEntryAction(entry, action, extraFields = {}) {
    if (!currentUser?.id) return;
    setStatus('pfProfileStatus', '');
    try {
      const resp = await fetch(`/api/v1/profile/entries/${encodeURIComponent(entry.id)}`, {
        method: 'POST',
        credentials: 'same-origin',
        headers: authHeaders(),
        body: JSON.stringify({
          action,
          expected_owner: currentUser.id,
          expected_version: Number.isInteger(workspaceVersion) ? workspaceVersion : 0,
          ...extraFields,
        }),
      });
      if (!resp.ok) {
        const err = await resp.json().catch(() => ({}));
        setStatus('pfProfileStatus', err.detail || 'We could not save that change. Try again.', true);
        return;
      }
      const updated = await resp.json();
      profileData = updated;
      publishWorkspaceVersion(updated.version, updated.entry ? { entry: updated.entry } : {});
      renderProfileCards();
      setStatus(
        'pfProfileStatus',
        action === 'dismiss'
          ? 'Removed from your profile.'
          : action === 'edit'
          ? 'Saved your edit.'
          : 'Confirmed.'
      );
    } catch (_) {
      setStatus('pfProfileStatus', 'We could not reach the server to save that change.', true);
    }
  }

  function renderProfileCards() {
    const sec = $('pfCardsSection');
    const grid = $('pfCardsGrid');
    const emptyBox = $('pfCardsEmpty');
    if (!sec || !grid || !emptyBox) return;

    const rawCards = Array.isArray(profileData?.cards) ? profileData.cards : [];
    const cardEntriesFor = (c) =>
      [
        ...(c?.main_offer ? [c.main_offer] : []),
        ...(Array.isArray(c?.entries) ? c.entries : []),
        ...(Array.isArray(c?.free_resources) ? c.free_resources : []),
      ].filter((e) => e && typeof e === 'object');
    const cards = rawCards.filter((c) => c && !c.hidden && cardEntriesFor(c).length > 0);

    grid.textContent = '';
    if (!cards.length) {
      grid.hidden = true;
      emptyBox.hidden = false;
      return;
    }
    grid.hidden = false;
    emptyBox.hidden = true;

    cards.forEach((card) => {
      const article = el('article', { class: 'pf-card', 'data-card-id': card.id || '' });
      const head = el('div', { class: 'pf-card-head' });
      head.appendChild(el('h3', {}, card.title || 'Details'));
      if (card.is_guess) {
        head.appendChild(el('span', { class: 'pf-pill is-guess' }, 'Our guess'));
      }
      article.appendChild(head);

      const ul = el('ul', { class: 'pf-entry-list' });
      cardEntriesFor(card).forEach((entry) => {
        const li = el('li', { class: 'pf-entry', 'data-entry-id': entry.id || '' });
        li.appendChild(el('p', { class: 'pf-entry-value' }, entry.value || entry.title || ''));

        const meta = el('div', { class: 'pf-entry-meta' });
        const statusText =
          entry.status === 'accepted'
            ? entry.seller_edited
              ? 'Edited and confirmed'
              : 'Confirmed'
            : 'From your website';
        meta.appendChild(el('span', {}, statusText));
        const srcUrl = safeSourceUrl(entry);
        if (srcUrl) {
          meta.appendChild(
            el(
              'a',
              { href: srcUrl, target: '_blank', rel: 'noopener noreferrer' },
              `Source: ${shortHost(srcUrl)}`
            )
          );
        }
        li.appendChild(meta);

        const actions = el('div', { class: 'pf-entry-actions' });
        const okBtn = el(
          'button',
          { type: 'button', class: 'pf-btn pf-btn-outline pf-btn-sm', 'data-entry-action': 'accept' },
          entry.status === 'accepted' ? 'Confirmed' : 'Looks right'
        );
        okBtn.addEventListener('click', () => handleEntryAction(entry, 'accept'));

        const editBtn = el(
          'button',
          { type: 'button', class: 'pf-btn pf-btn-quiet pf-btn-sm', 'data-entry-action': 'edit' },
          'Edit'
        );

        const rmBtn = el(
          'button',
          { type: 'button', class: 'pf-btn pf-btn-quiet pf-btn-sm', 'data-entry-action': 'dismiss' },
          'Remove'
        );
        rmBtn.addEventListener('click', () => handleEntryAction(entry, 'dismiss'));

        actions.append(okBtn, editBtn, rmBtn);
        li.appendChild(actions);

        const editor = el('div', { class: 'pf-entry-editor', hidden: true });
        const editInput = el('input', {
          type: 'text',
          class: 'pf-input',
          value: entry.value || entry.title || '',
          'aria-label': `Edit ${entry.label || 'entry'}`,
        });
        const editBtns = el('div', { class: 'pf-entry-actions' });
        const saveBtn = el('button', { type: 'button', class: 'pf-btn pf-btn-primary pf-btn-sm' }, 'Save');
        saveBtn.addEventListener('click', () => {
          const nextVal = editInput.value.trim();
          if (!nextVal) return;
          const fields = { value: nextVal };
          if (entry.title) fields.title = nextVal.replace(/\s*\([^)]*\)\s*$/, '').trim() || nextVal;
          handleEntryAction(entry, 'edit', fields);
        });
        const cancelBtn = el('button', { type: 'button', class: 'pf-btn pf-btn-quiet pf-btn-sm' }, 'Cancel');
        cancelBtn.addEventListener('click', () => {
          editor.hidden = true;
        });
        editBtns.append(saveBtn, cancelBtn);
        editor.append(editInput, editBtns);
        li.appendChild(editor);

        editBtn.addEventListener('click', () => {
          editor.hidden = !editor.hidden;
          if (!editor.hidden) editInput.focus();
        });

        ul.appendChild(li);
      });
      article.appendChild(ul);
      grid.appendChild(article);
    });
  }

  // ---------- Sites You Watch & Saved Briefs ----------
  function mergedCompetitors(doc) {
    const onb = doc?.onboarding && typeof doc.onboarding === 'object' ? doc.onboarding : {};
    const prefs = doc?.preferences && typeof doc.preferences === 'object' ? doc.preferences : {};
    const list = [];
    const byKey = new Map();

    const add = (raw) => {
      if (!raw || typeof raw !== 'object' || !raw.url) return;
      if (raw.selected === false) return;
      const url = normalizeHttpUrl(raw.url);
      if (!url) return;
      const key = compKey(url);
      if (!key) return;
      const existing = byKey.get(key);
      if (!existing) {
        const item = {
          name: String(raw.name || shortHost(url)).trim(),
          url,
          reason: String(raw.reason || '').trim(),
          role: String(raw.role || '').trim(),
          rationale: String(raw.rationale || '').trim(),
          ad_library_page_id: String(raw.ad_library_page_id || '').trim(),
        };
        list.push(item);
        byKey.set(key, item);
      } else {
        if (raw.role) existing.role = String(raw.role).trim();
        if (raw.rationale) existing.rationale = String(raw.rationale).trim();
        if (raw.ad_library_page_id && AD_PAGE_ID_RE.test(String(raw.ad_library_page_id))) {
          existing.ad_library_page_id = String(raw.ad_library_page_id);
        }
      }
    };

    (Array.isArray(onb.competitors) ? onb.competitors : []).forEach(add);
    (Array.isArray(prefs.competitor_entries) ? prefs.competitor_entries : []).forEach(add);
    return list;
  }

  function findBrief(doc, url) {
    const briefs = doc?.briefs && typeof doc.briefs === 'object' ? doc.briefs : {};
    const target = compKey(url);
    for (const [k, v] of Object.entries(briefs)) {
      if (v && typeof v === 'object' && compKey(k) === target) return v;
    }
    return null;
  }

  function findCheck(doc, url) {
    const checks = doc?.preferences?.competitor_checks;
    if (!checks || typeof checks !== 'object') return null;
    const target = compKey(url);
    for (const [k, v] of Object.entries(checks)) {
      if (v && typeof v === 'object' && (compKey(k) === target || compKey(v.url) === target)) {
        return v;
      }
    }
    return null;
  }

  function renderBriefPanel(panel, brief) {
    panel.textContent = '';
    panel.appendChild(el('h4', {}, 'Saved competitor brief'));
    const summary = String(brief.summary || brief.positioning_summary || '').trim();
    if (summary) panel.appendChild(el('p', {}, summary));

    const findings = Array.isArray(brief.key_findings)
      ? brief.key_findings
      : Array.isArray(brief.findings)
      ? brief.findings
      : [];
    if (findings.length) {
      const ul = el('ul', { class: 'pf-brief-list' });
      findings.slice(0, 5).forEach((f) => {
        const text =
          typeof f === 'string'
            ? f
            : [f.title || f.finding || f.topic, f.detail || f.evidence || f.why].filter(Boolean).join(': ');
        if (text) ul.appendChild(el('li', {}, text));
      });
      if (ul.children.length) panel.appendChild(ul);
    }

    const moves = Array.isArray(brief.recommended_moves)
      ? brief.recommended_moves
      : Array.isArray(brief.recommendations)
      ? brief.recommendations
      : [];
    if (moves.length) {
      panel.appendChild(el('h4', {}, 'Suggested moves'));
      const ul = el('ul', { class: 'pf-brief-list' });
      moves.slice(0, 4).forEach((m) => {
        const text =
          typeof m === 'string'
            ? m
            : [m.title || m.move || m.action, m.reason || m.why].filter(Boolean).join(': ');
        if (text) ul.appendChild(el('li', {}, text));
      });
      if (ul.children.length) panel.appendChild(ul);
    }
  }

  function mergeSavedCompetitorIntoDoc(savedComp) {
    if (!savedComp || !savedComp.url) return;
    workspaceDoc = workspaceDoc || {};
    workspaceDoc.onboarding = workspaceDoc.onboarding || {};
    workspaceDoc.preferences = workspaceDoc.preferences || {};
    const targetKey = compKey(savedComp.url);

    const onbList = Array.isArray(workspaceDoc.onboarding.competitors)
      ? workspaceDoc.onboarding.competitors
      : [];
    const onbIdx = onbList.findIndex((c) => c && typeof c === 'object' && compKey(c.url) === targetKey);
    if (onbIdx >= 0) {
      onbList[onbIdx] = { ...onbList[onbIdx], ...savedComp };
    } else {
      onbList.push({ ...savedComp, selected: true });
    }
    workspaceDoc.onboarding.competitors = onbList;

    const prefList = Array.isArray(workspaceDoc.preferences.competitor_entries)
      ? workspaceDoc.preferences.competitor_entries
      : [];
    const prefIdx = prefList.findIndex((c) => c && typeof c === 'object' && compKey(c.url) === targetKey);
    if (prefIdx >= 0) {
      prefList[prefIdx] = { ...prefList[prefIdx], ...savedComp };
    } else {
      prefList.push({
        role: 'similar_audience',
        selected: true,
        ...savedComp,
      });
    }
    workspaceDoc.preferences.competitor_entries = prefList;
  }

  async function saveCompetitor(url, name, brief = null) {
    if (!currentUser?.id) return { ok: false, detail: 'Sign in first.' };
    const owner = currentUser.id;
    const guard = window.museModes?.bindAsyncGuard?.();
    try {
      const body = { competitor_url: url, name: name || '' };
      if (brief) body.brief = brief;
      const resp = await fetch('/api/v1/competitors/saved', {
        method: 'PUT',
        credentials: 'same-origin',
        headers: authHeaders(),
        body: JSON.stringify(body),
      });
      const data = await resp.json().catch(() => ({}));
      if (currentUser?.id !== owner || (guard && !guard.isCurrent())) return { ok: false };
      if (!resp.ok) {
        return { ok: false, detail: typeof data?.detail === 'string' ? data.detail : 'We could not save that site right now. Try again.' };
      }
      if (data.competitor) mergeSavedCompetitorIntoDoc(data.competitor);
      if (data.version) {
        publishWorkspaceVersion(data.version, {
          competitorEntries: workspaceDoc?.preferences?.competitor_entries || null,
        });
      }
      return { ok: true, competitor: data.competitor || null };
    } catch (_) {
      return { ok: false, detail: 'We could not reach the server right now.' };
    }
  }

  async function linkAdLibraryPage(rowUrl, name, pageLink) {
    if (!currentUser?.id) return { ok: false, detail: 'Sign in first.' };
    try {
      const resp = await fetch('/api/v1/competitors/saved', {
        method: 'PUT',
        credentials: 'same-origin',
        headers: authHeaders(),
        body: JSON.stringify({ competitor_url: rowUrl, name: name || '', ad_library_url: pageLink }),
      });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok) {
        return { ok: false, detail: typeof data?.detail === 'string' ? data.detail : 'We could not save that Ad Library link.' };
      }
      if (data.competitor) mergeSavedCompetitorIntoDoc(data.competitor);
      if (data.version) {
        publishWorkspaceVersion(data.version, {
          competitorEntries: workspaceDoc?.preferences?.competitor_entries || null,
        });
      }
      return { ok: true, competitor: data.competitor || data };
    } catch (_) {
      return { ok: false, detail: 'We could not reach the server right now.' };
    }
  }

  const VALID_COMP_ROLES = new Set(['similar_audience', 'price_reference', 'inspiration']);

  function competitorEntriesForVersion(doc) {
    const rawEntries = Array.isArray(doc?.preferences?.competitor_entries)
      ? doc.preferences.competitor_entries.filter((c) => c && typeof c === 'object' && c.url)
      : [];
    if (rawEntries.length) {
      return rawEntries.map((c) => ({
        ...c,
        role: VALID_COMP_ROLES.has(c.role) ? c.role : 'similar_audience',
      }));
    }
    return mergedCompetitors(doc).map((c) => ({
      name: c.name || shortHost(c.url),
      url: c.url,
      role: VALID_COMP_ROLES.has(c.role) ? c.role : 'similar_audience',
      rationale: c.rationale || '',
      reason: c.reason || '',
      selected: true,
      ...(c.ad_library_page_id ? { ad_library_page_id: c.ad_library_page_id } : {}),
    }));
  }

  async function removeCompetitors(displayUrls, ownerOverride = null) {
    const removedKeys = new Set(displayUrls.map(compKey).filter(Boolean));
    if (!removedKeys.size) return { ok: false };
    const ownerAtStart = ownerOverride || loadedOwner || currentUser?.id || '';
    if (!ownerAtStart) return { ok: false, detail: 'Sign in first.' };
    const guard = window.museModes?.bindAsyncGuard?.();
    const isCurrent = () => {
      if (!ownerAtStart) return false;
      if (currentUser?.id !== ownerAtStart) return false;
      if (loadedOwner && loadedOwner !== ownerAtStart) return false;
      if (guard && (guard.isSample || !guard.isCurrent())) return false;
      const liveSnap = window.museAccount?.getSnapshot?.();
      if (liveSnap && (liveSnap.user?.id || '') !== ownerAtStart) return false;
      if (window.museModes?.isSampleMode?.()) return false;
      return true;
    };
    if (!isCurrent()) return { ok: false, stale: true };

    for (let attempt = 0; attempt < 2; attempt++) {
      try {
        // One row may combine different stored URLs (e.g. www and bare). Resolve them
        // again after a conflict, since the other tab may have changed the saved address.
        const urls = new Set();
        for (const rows of [workspaceDoc?.onboarding?.competitors, workspaceDoc?.preferences?.competitor_entries]) {
          if (!Array.isArray(rows)) continue;
          for (const row of rows) {
            const url = row?.selected !== false && typeof row?.url === 'string' ? row.url.trim() : '';
            if (url && removedKeys.has(compKey(url))) urls.add(url);
          }
        }
        if (!urls.size) return { ok: false };
        const resp = await fetch('/api/v1/competitors/saved/remove', {
          method: 'POST',
          credentials: 'same-origin',
          headers: authHeaders(ownerAtStart),
          body: JSON.stringify({ urls: [...urls] }),
        });
        const data = await resp.json().catch(() => ({}));
        if (!isCurrent()) return { ok: false, stale: true };
        if (resp.status === 409 && attempt === 0) {
          let fresh = null;
          if (typeof window.museAccount?.loadWorkspace === 'function') {
            fresh = await window.museAccount.loadWorkspace(ownerAtStart).catch(() => null);
          } else {
            const wsResp = await fetch('/api/v1/account/workspace', {
              credentials: 'same-origin',
              cache: 'no-store',
              headers: { 'X-Muse-Owner': ownerAtStart },
            }).catch(() => null);
            if (wsResp && wsResp.ok) {
              fresh = await wsResp.json().catch(() => null);
            }
          }
          if (!isCurrent()) return { ok: false, stale: true };
          if (fresh && typeof fresh === 'object' && fresh.document) {
            workspaceDoc = fresh.document;
            const freshVer = Number(fresh.version);
            if (Number.isFinite(freshVer) && freshVer > workspaceVersion) {
              workspaceVersion = freshVer;
            }
            continue;
          }
        }
        if (!resp.ok) {
          return {
            ok: false,
            status: resp.status,
            detail:
              typeof data?.detail === 'string'
                ? data.detail
                : 'We could not remove those sites right now.',
          };
        }
        if (!Array.isArray(data?.removed) || data.removed.length < removedKeys.size ||
            !data.removed.every((name) => typeof name === 'string' && name.trim())) {
          return { ok: false };
        }
        // A skipped version means another tab saved too. Publishing our old entries at
        // this new version would let the next context edit overwrite that tab's choices.
        if (Number(data.version) > workspaceVersion + 1) {
          const fresh = await window.museAccount.loadWorkspace(ownerAtStart);
          if (!isCurrent()) return { ok: false, stale: true };
          if (!fresh?.document || Number(fresh.version) < Number(data.version)) return { ok: false };
          workspaceDoc = fresh.document;
          publishWorkspaceVersion(
            fresh.version,
            { competitorEntries: competitorEntriesForVersion(workspaceDoc) },
            ownerAtStart
          );
          const stillSaved = mergedCompetitors(workspaceDoc).some((c) => removedKeys.has(compKey(c.url)));
          return { ok: !stillSaved, removed: data.removed };
        }
        workspaceDoc = workspaceDoc || {};
        if (data.onboarding) {
          workspaceDoc.onboarding = data.onboarding;
        }
        if (Array.isArray(workspaceDoc.onboarding?.competitors)) {
          workspaceDoc.onboarding.competitors = workspaceDoc.onboarding.competitors.filter(
            (c) => c && typeof c === 'object' && !removedKeys.has(compKey(c.url))
          );
        }
        if (Array.isArray(workspaceDoc.preferences?.competitor_entries)) {
          workspaceDoc.preferences.competitor_entries =
            workspaceDoc.preferences.competitor_entries.filter(
              (c) => c && typeof c === 'object' && !removedKeys.has(compKey(c.url))
            );
        }
        if (Array.isArray(workspaceDoc.preferences?.watch?.competitor_urls)) {
          workspaceDoc.preferences.watch.competitor_urls =
            workspaceDoc.preferences.watch.competitor_urls.filter(
              (u) => !removedKeys.has(compKey(u))
            );
        }
        if (data.version) {
          publishWorkspaceVersion(
            data.version,
            { competitorEntries: competitorEntriesForVersion(workspaceDoc) },
            ownerAtStart
          );
        }
        return { ok: true, removed: data.removed };
      } catch (_) {
        if (!isCurrent()) return { ok: false, stale: true };
        return { ok: false, detail: 'We could not reach the server right now.' };
      }
    }
    return { ok: false, detail: 'We could not remove those sites right now.' };
  }

  async function saveCompetitorNoteAndRole(comp, nextRationale, nextRole) {
    if (!currentUser?.id) return { ok: false, detail: 'Sign in first.' };
    const targetKey = compKey(comp.url);
    const buildEntries = (doc) => {
      const merged = mergedCompetitors(doc);
      return merged.map((item) => {
        const isTarget = compKey(item.url) === targetKey;
        return {
          name: item.name || shortHost(item.url),
          url: item.url,
          role: isTarget ? (nextRole || item.role || 'similar_audience') : (item.role || 'similar_audience'),
          rationale: isTarget ? nextRationale : (item.rationale || ''),
          selected: true,
        };
      });
    };
    for (let attempt = 0; attempt < 2; attempt++) {
      try {
        const resp = await fetch('/api/v1/seller-memory', {
          method: 'PUT',
          credentials: 'same-origin',
          headers: authHeaders(),
          body: JSON.stringify({
            expected_owner: currentUser.id,
            expected_version: workspaceVersion || undefined,
            competitor_entries: buildEntries(workspaceDoc),
          }),
        });
        const data = await resp.json().catch(() => ({}));
        if (resp.status === 409 && attempt === 0) {
          const fresh = await window.museAccount?.loadWorkspace?.(currentUser.id).catch(() => null);
          if (fresh?.document) {
            workspaceDoc = fresh.document;
            workspaceVersion = Number(fresh.version || workspaceVersion);
            continue;
          }
        }
        if (!resp.ok) {
          return { ok: false, detail: typeof data?.detail === 'string' ? data.detail : 'We could not save that note. Try again.' };
        }
        workspaceDoc = workspaceDoc || {};
        workspaceDoc.preferences = workspaceDoc.preferences || {};
        if (Array.isArray(data.competitor_entries)) {
          workspaceDoc.preferences.competitor_entries = data.competitor_entries;
        } else {
          workspaceDoc.preferences.competitor_entries = buildEntries(workspaceDoc);
        }
        if (data.version) {
          publishWorkspaceVersion(data.version, {
            competitorEntries: workspaceDoc.preferences.competitor_entries || null,
          });
        }
        return { ok: true };
      } catch (_) {
        return { ok: false, detail: 'We could not reach the server right now.' };
      }
    }
    return { ok: false, detail: 'Your workspace changed. Reload and try again.' };
  }

  let openBriefKey = '';

  async function analyzeCompetitor(comp, btn, briefPanel) {
    const snap = window.museAccount?.getSnapshot?.();
    if (!snap?.user) {
      window.museAccount?.open?.('signup', 'Create a free account or sign in to analyze competitors.');
      return;
    }
    if (!snap.user.email_verified) {
      setStatus('pfCompStatus', 'Confirm your email first. The link is in your inbox.', true);
      return;
    }
    if (snap.usage && snap.usage.remaining === 0) {
      setStatus('pfCompStatus', 'Your runs are used. Pick a plan for more.', true);
      window.museShell?.openPricing?.();
      return;
    }
    if (!liveRunsReady()) {
      setStatus('pfCompStatus', 'Live analysis is unavailable right now. Saved briefs still work.', true);
      return;
    }
    const owner = snap.user.id;
    const guard = window.museModes?.bindAsyncGuard?.();
    const current = () => currentUser?.id === owner && !guard?.isSample && (!guard || guard.isCurrent());
    if (!current()) return;
    const origLabel = btn.textContent;
    btn.disabled = true;
    btn.textContent = 'Analyzing...';
    setStatus('pfCompStatus', `Analyzing ${comp.name || shortHost(comp.url)}...`);
    try {
      const onb = workspaceDoc?.onboarding || {};
      const reqBody = {
        competitor_url: comp.url,
        max_urls: 40,
        seller_context: sellerContextForAnalysis(onb, workspaceDoc),
      };
      if (onb.business_type) reqBody.business_type = onb.business_type;
      const resp = await fetch('/api/v1/analyze-competitors?live=true', {
        method: 'POST',
        credentials: 'same-origin',
        headers: authHeaders(),
        body: JSON.stringify(reqBody),
      });
      if (!current()) return;
      if (resp.status === 401 || resp.status === 403) {
        window.museAccount?.open?.('account');
        throw new Error('Sign in to analyze competitors.');
      }
      if (resp.status === 429) throw new Error('No runs left. Pick a plan for more.');
      if (!resp.ok) {
        const errData = await resp.json().catch(() => ({}));
        throw new Error(errData.detail || `Could not complete analysis (HTTP ${resp.status}).`);
      }
      const brief = await resp.json();
      if (!current()) return;
      workspaceDoc = workspaceDoc || {};
      workspaceDoc.briefs = workspaceDoc.briefs || {};
      workspaceDoc.briefs[comp.url] = brief;
      const saved = await saveCompetitor(comp.url, comp.name, brief);
      if (!current()) return;
      if (!saved.ok) {
        throw new Error(saved.detail || 'We could not save that analysis right now.');
      }
      try {
        await window.museAccount?.refresh?.();
      } catch (_) {}
      if (!current()) return;
      openBriefKey = compKey(comp.url);
      renderBriefPanel(briefPanel, brief);
      briefPanel.hidden = false;
      setStatus('pfCompStatus', `Analysis saved to your workspace for ${comp.name || shortHost(comp.url)}. Viewing it again is free.`);
      renderCompetitors();
    } catch (err) {
      if (!current()) return;
      setStatus('pfCompStatus', err?.message || 'We could not finish that analysis right now.', true);
    } finally {
      btn.disabled = false;
      btn.textContent = origLabel;
    }
  }

  function renderCompetitors() {
    const listEl = $('pfCompList');
    const emptyEl = $('pfCompEmpty');
    const oldNote = $('oldExampleCompetitorsNote');
    if (!listEl || !emptyEl) return;

    const renderedOwner = loadedOwner || currentUser?.id || '';
    const competitors = mergedCompetitors(workspaceDoc);
    const oldExamples = competitors.filter(isOldExampleCompetitor);
    if (oldNote) {
      if (oldExamples.length) {
        oldNote.hidden = false;
        oldNote.textContent = '';
        const names = joinNames(oldExamples.map((c) => c.name.split(' ')[0]));
        const rmLabel =
          oldExamples.length === 1
            ? 'Remove this example'
            : `Remove these ${oldExamples.length} examples`;
        const rmBtn = el('button', { type: 'button', class: 'pf-btn pf-btn-outline pf-btn-sm' }, rmLabel);
        rmBtn.addEventListener('click', async () => {
          if (!renderedOwner || currentUser?.id !== renderedOwner || (loadedOwner && loadedOwner !== renderedOwner)) {
            return;
          }
          rmBtn.disabled = true;
          rmBtn.textContent = 'Removing...';
          const res = await removeCompetitors(oldExamples.map((c) => c.url), renderedOwner);
          if (res.stale) return;
          if (res.ok) {
            const removedNames = joinNames(oldExamples.map((c) => c.name || shortHost(c.url)));
            setStatus('pfCompStatus', `Removed ${removedNames} from your watchlist.`);
            renderCompetitors();
          } else {
            rmBtn.disabled = false;
            rmBtn.textContent = rmLabel;
            setStatus('pfCompStatus', res.detail || 'We could not remove those examples.', true);
          }
        });
        const actionsWrap = el('div', { class: 'pf-old-actions' });
        actionsWrap.append(
          rmBtn,
          el('a', { class: 'pf-link', href: '/welcome?step=3' }, 'Update competitors in setup')
        );
        oldNote.append(
          el('span', {}, `${names} came from an example during an earlier setup.`),
          actionsWrap
        );
      } else {
        oldNote.hidden = true;
        oldNote.textContent = '';
      }
    }

    listEl.textContent = '';
    if (!competitors.length) {
      listEl.hidden = true;
      emptyEl.hidden = false;
      return;
    }
    listEl.hidden = false;
    emptyEl.hidden = true;

    competitors.forEach((comp) => {
      const li = el('li', { class: 'pf-comp-card', 'data-url': comp.url });
      const top = el('div', { class: 'pf-comp-top' });
      const info = el('div', { class: 'pf-comp-info' });
      info.appendChild(
        el(
          'a',
          {
            class: 'pf-comp-name',
            // Only http(s): a saved address is never trusted as a link as is.
            href: normalizeHttpUrl(comp.url) || undefined,
            target: '_blank',
            rel: 'noopener noreferrer',
          },
          comp.name || shortHost(comp.url)
        )
      );

      const metaBits = [shortHost(comp.url)];
      if (comp.reason && comp.reason !== comp.rationale) metaBits.push(comp.reason);
      info.appendChild(el('span', { class: 'pf-comp-meta' }, metaBits.join(' · ')));

      if (comp.rationale) {
        info.appendChild(el('p', { class: 'pf-comp-note' }, `Your note: ${comp.rationale}`));
      }

      const chk = findCheck(workspaceDoc, comp.url);
      if (chk && chk.checked_at) {
        const chkText =
          chk.status === 'changed'
            ? `Checked ${shortDate(chk.checked_at)}: new or updated pages spotted.`
            : chk.status === 'unchanged'
            ? `Checked ${shortDate(chk.checked_at)}: no changes.`
            : `First check ${shortDate(chk.checked_at)}: baseline saved.`;
        info.appendChild(el('span', { class: 'pf-comp-meta' }, chkText));
      }

      const brief = findBrief(workspaceDoc, comp.url);
      const isBriefOpen = Boolean(brief && openBriefKey && compKey(comp.url) === openBriefKey);
      const briefPanel = el('div', { class: 'pf-brief-panel', hidden: !isBriefOpen });
      if (brief) renderBriefPanel(briefPanel, brief);

      const actions = el('div', { class: 'pf-comp-actions' });
      if (brief) {
        const viewBtn = el(
          'button',
          { type: 'button', class: 'pf-btn pf-btn-outline pf-btn-sm' },
          isBriefOpen ? 'Hide analysis' : 'View analysis'
        );
        viewBtn.setAttribute('aria-expanded', isBriefOpen ? 'true' : 'false');
        viewBtn.addEventListener('click', () => {
          const open = briefPanel.hidden;
          briefPanel.hidden = !open;
          openBriefKey = open ? compKey(comp.url) : '';
          viewBtn.setAttribute('aria-expanded', open ? 'true' : 'false');
          viewBtn.textContent = open ? 'Hide analysis' : 'View analysis';
        });
        actions.appendChild(viewBtn);
      }

      const analyzeBtn = el(
        'button',
        { type: 'button', class: 'pf-btn pf-btn-outline pf-btn-sm pf-analyze-btn' },
        brief ? 'Re-analyze · 1 run' : 'Analyze competitor · 1 run'
      );
      analyzeBtn.addEventListener('click', () => {
        if (renderedOwner === currentUser?.id) analyzeCompetitor(comp, analyzeBtn, briefPanel);
      });
      actions.appendChild(analyzeBtn);

      const editNoteBtn = el(
        'button',
        { type: 'button', class: 'pf-btn pf-btn-quiet pf-btn-sm pf-comp-edit-btn' },
        comp.rationale ? 'Edit note' : 'Add note'
      );
      actions.appendChild(editNoteBtn);

      const siteName = comp.name || shortHost(comp.url);
      const removeBtn = el(
        'button',
        {
          type: 'button',
          class: 'pf-btn pf-btn-quiet pf-btn-sm pf-comp-remove-btn',
          'aria-label': `Remove ${siteName}`,
          'data-comp-remove': comp.url,
        },
        'Remove'
      );
      removeBtn.addEventListener('click', async () => {
        if (!renderedOwner || currentUser?.id !== renderedOwner || (loadedOwner && loadedOwner !== renderedOwner)) {
          return;
        }
        if (removeBtn.disabled) return;
        removeBtn.disabled = true;
        removeBtn.textContent = 'Removing...';
        const res = await removeCompetitors([comp.url], renderedOwner);
        if (res.stale) return;
        if (res.ok) {
          if (openBriefKey === compKey(comp.url)) openBriefKey = '';
          setStatus('pfCompStatus', `${siteName} removed from your watchlist.`);
          renderCompetitors();
        } else {
          removeBtn.disabled = false;
          removeBtn.textContent = 'Remove';
          setStatus('pfCompStatus', `We couldn't remove ${siteName}. Try again.`, true);
        }
      });
      actions.appendChild(removeBtn);

      top.append(info, actions);
      li.appendChild(top);

      // Inline note & role editor
      const noteEditor = el('form', { class: 'pf-comp-note-editor', novalidate: true, hidden: true });
      const noteInput = el('input', {
        type: 'text',
        class: 'pf-input pf-comp-note-input',
        maxlength: '280',
        value: comp.rationale || '',
        placeholder: 'What stands out about this site?',
        'aria-label': `Your note for ${comp.name || shortHost(comp.url)}`,
      });
      const roleSelect = el('select', {
        class: 'pf-input pf-comp-role-select',
        'aria-label': `Why you watch ${comp.name || shortHost(comp.url)}`,
      });
      [
        ['similar_audience', 'Similar audience'],
        ['price_reference', 'Price reference'],
        ['inspiration', 'Inspiration'],
      ].forEach(([val, lbl]) => {
        const opt = el('option', { value: val }, lbl);
        if ((comp.role || 'similar_audience') === val) opt.selected = true;
        roleSelect.appendChild(opt);
      });
      const noteBtns = el('div', { class: 'pf-entry-actions' });
      const noteSave = el('button', { type: 'submit', class: 'pf-btn pf-btn-primary pf-btn-sm' }, 'Save note');
      const noteCancel = el('button', { type: 'button', class: 'pf-btn pf-btn-quiet pf-btn-sm' }, 'Cancel');
      const noteMsg = el('span', { class: 'pf-comp-meta', role: 'status' });
      noteCancel.addEventListener('click', () => {
        noteEditor.hidden = true;
      });
      noteBtns.append(noteSave, noteCancel, noteMsg);
      noteEditor.append(noteInput, roleSelect, noteBtns);
      editNoteBtn.addEventListener('click', () => {
        noteEditor.hidden = !noteEditor.hidden;
        if (!noteEditor.hidden) noteInput.focus();
      });
      noteEditor.addEventListener('submit', async (ev) => {
        ev.preventDefault();
        noteSave.disabled = true;
        noteMsg.textContent = 'Saving...';
        const res = await saveCompetitorNoteAndRole(comp, noteInput.value.trim(), roleSelect.value);
        noteSave.disabled = false;
        if (res.ok) {
          setStatus('pfCompStatus', `Saved your note for ${comp.name || shortHost(comp.url)}.`);
          renderCompetitors();
        } else {
          noteMsg.textContent = res.detail || 'We could not save that note.';
        }
      });

      // Ad Library links (Meta exact page or labeled search + Google Ads Transparency)
      const adBox = el('div', { class: 'pf-ad-links' });
      const query = adLibraryQuery(comp.name, comp.url);
      const metaLink = el('a', {
        class: 'pf-link jr-meta-ad-link',
        target: '_blank',
        rel: 'noopener noreferrer',
      });
      const linkToggle = el('button', { type: 'button', class: 'pf-btn pf-btn-quiet pf-btn-sm' });
      const setLinked = (pageId) => {
        metaLink.href = adLibraryPageUrl(pageId);
        metaLink.textContent = 'See their ads on Meta';
        linkToggle.textContent = 'Change their Ad Library page';
      };
      const setSearch = () => {
        metaLink.href = adLibrarySearchUrl(query);
        metaLink.textContent = `Search Meta ads for "${query}" (all advertisers)`;
        linkToggle.textContent = 'Link their exact page';
      };
      if (AD_PAGE_ID_RE.test(comp.ad_library_page_id)) setLinked(comp.ad_library_page_id);
      else setSearch();

      adBox.appendChild(metaLink);
      const gLink = googleAdsLink(comp.url);
      if (gLink) {
        adBox.appendChild(
          el(
            'a',
            {
              class: 'pf-link jr-google-ad-link',
              href: gLink.href,
              target: '_blank',
              rel: 'noopener noreferrer',
            },
            'See their Google ads ↗'
          )
        );
      }
      adBox.appendChild(linkToggle);

      const adForm = el('form', { class: 'pf-ad-link-form', novalidate: true, hidden: true });
      adForm.appendChild(
        el(
          'span',
          { class: 'pf-comp-meta' },
          'In Meta Ad Library, pick their page, copy the browser link and paste it here.'
        )
      );
      const adInput = el('input', {
        type: 'url',
        class: 'pf-input',
        maxlength: '1000',
        placeholder: 'https://www.facebook.com/ads/library/?...view_all_page_id=...',
        'aria-label': `Meta Ad Library page link for ${comp.name || comp.url}`,
      });
      const adSave = el('button', { type: 'submit', class: 'pf-btn pf-btn-primary pf-btn-sm' }, 'Save link');
      const adMsg = el('span', { class: 'pf-comp-meta jr-ad-link-status', role: 'status' });
      adForm.append(adInput, adSave, adMsg);
      linkToggle.addEventListener('click', () => {
        adForm.hidden = !adForm.hidden;
        if (!adForm.hidden) adInput.focus();
      });
      adForm.addEventListener('submit', async (ev) => {
        ev.preventDefault();
        const val = adInput.value.trim();
        if (!val) {
          adMsg.textContent = 'Paste the link first.';
          return;
        }
        adSave.disabled = true;
        adMsg.textContent = 'Saving...';
        const res = await linkAdLibraryPage(comp.url, comp.name, val);
        adSave.disabled = false;
        if (res.ok && AD_PAGE_ID_RE.test(String(res.competitor?.ad_library_page_id || ''))) {
          comp.ad_library_page_id = String(res.competitor.ad_library_page_id);
          setLinked(comp.ad_library_page_id);
          adInput.value = '';
          adMsg.textContent = '';
          adForm.hidden = true;
        } else {
          adMsg.textContent = res.detail || 'We could not save this link.';
        }
      });

      li.append(noteEditor, adBox, adForm, briefPanel);
      listEl.appendChild(li);
    });
  }

  // Home's "Manage sites you watch", the digest and the weekly email link to #competitors, but
  // that section stays hidden until the workspace loads, after the browser's own jump to the
  // fragment. Jump once it shows, unless the seller has already scrolled.
  let linkedSectionShown = false;
  function jumpToLinkedSection() {
    if (linkedSectionShown) return;
    linkedSectionShown = true;
    let id = '';
    try { id = decodeURIComponent(location.hash.slice(1)); } catch (_) { return; }
    if (id === 'market') id = 'competitors';
    const target = id ? document.getElementById(id) : null;
    if (!target || target.hidden || window.scrollY > 40) return;
    target.scrollIntoView({ block: 'start' });
  }

  function renderGuestOrSample(isSample) {
    window.museCampaignWorkspace?.clear?.();
    window.museVoiceEditor?.clear?.();
    const notice = $('pfGuestNotice');
    const cardsSec = $('pfCardsSection');
    const voiceSec = $('voice');
    const ctxSec = $('pfContextSection');
    const compSec = $('competitors');
    const cmpSec = $('campaigns');
    if (cardsSec) cardsSec.hidden = true;
    if (voiceSec) voiceSec.hidden = true;
    if (ctxSec) ctxSec.hidden = true;
    if (compSec) compSec.hidden = true;
    if (cmpSec) cmpSec.hidden = true;
    if (!notice) return;
    notice.hidden = false;
    notice.textContent = '';
    if (isSample) {
      $('pfEyebrow').textContent = 'Sample shop';
      $('pfTitle').textContent = 'Art of Sarabjit Singh';
      $('pfSubtitle').textContent = 'This is the sample shop profile. Sign in to manage your own profile and watched sites.';
      notice.appendChild(
        el(
          'p',
          { style: 'margin:0;' },
          'Sample shop details: Sikh heritage art, 72 works across 9 series, watching SikhiArt.com, Fine Art America, Pixels and Saatchi Art.'
        )
      );
      const acts = el('div', { class: 'pf-notice-actions' });
      acts.append(
        el('a', { class: 'pf-btn pf-btn-primary', href: '/welcome' }, 'Set up your own business'),
        el('a', { class: 'pf-btn pf-btn-outline', href: '/?workspace=sample' }, 'Back to sample home')
      );
      notice.appendChild(acts);
    } else {
      $('pfEyebrow').textContent = 'Your profile';
      $('pfTitle').textContent = 'Profile';
      $('pfSubtitle').textContent = 'Sign in to review what we know about your business and the sites you watch.';
      notice.appendChild(
        el('p', { style: 'margin:0;' }, 'Create a free account or sign in to view and edit your saved profile.')
      );
      const acts = el('div', { class: 'pf-notice-actions' });
      const signBtn = el('button', { type: 'button', class: 'pf-btn pf-btn-primary' }, 'Sign in or create account');
      signBtn.addEventListener('click', () => window.museAccount?.open?.('signin'));
      acts.append(
        signBtn,
        el('a', { class: 'pf-btn pf-btn-outline', href: '/welcome' }, 'Start setup')
      );
      notice.appendChild(acts);
    }
  }

  async function syncProfilePage({ force = false } = {}) {
    const seq = ++syncSeq;
    const guard = window.museModes?.bindAsyncGuard?.() || { isCurrent: () => true };
    try {
      const modeState = window.museModes?.resolve ? await window.museModes.resolve() : null;
      if (seq !== syncSeq) return;
      if (modeState && (modeState.isLoading || modeState.isError || modeState.isExpired)) return;
      const modeKey = `${modeState?.state || 'anon'}:${modeState?.ownerId || ''}:${modeState?.isSample ? 's' : 'o'}`;
      if (!force && modeKey === lastModeKey && (profileData || workspaceDoc || !modeState?.ownerId)) {
        return;
      }
      lastModeKey = modeKey;
      if (modeState && modeState.isSample) {
        loadedOwner = '';
        currentUser = null;
        workspaceDoc = null;
        workspaceVersion = 0;
        profileData = null;
        renderGuestOrSample(true);
        return;
      }
      if (window.museAccount?.ready) await window.museAccount.ready();
      const snap = window.museAccount?.getSnapshot?.() || null;
      if (seq !== syncSeq || !guard.isCurrent()) return;
      const prevOwnerId = currentUser?.id || '';
      currentUser = snap?.user || null;
      if (!currentUser?.id) {
        loadedOwner = '';
        workspaceDoc = null;
        workspaceVersion = 0;
        profileData = null;
        renderGuestOrSample(false);
        return;
      }
      if (prevOwnerId !== currentUser.id) {
        loadedOwner = '';
        workspaceVersion = 0;
      }

      const ownerAtStart = currentUser.id;
      const wsPromise =
        typeof window.museAccount?.loadWorkspace === 'function'
          ? window.museAccount.loadWorkspace(ownerAtStart).catch(() => null)
          : Promise.resolve(null);
      const profPromise = fetch('/api/v1/profile', {
        credentials: 'same-origin',
        cache: 'no-store',
        headers: { 'X-Muse-Owner': ownerAtStart },
      })
        .then((r) => (r.ok ? r.json() : null))
        .catch(() => null);

      const [ws, prof] = await Promise.all([wsPromise, profPromise]);
      if (seq !== syncSeq || !guard.isCurrent()) return;
      if (!currentUser || currentUser.id !== ownerAtStart) return;

      // Profile owns its initial workspace read. Reuse it for the setup notice
      // even if the workspace would have loaded before this script ran.
      if (ws) window.museModes?.noteSetup?.(ownerAtStart, ws);
      loadedOwner = ownerAtStart;
      workspaceDoc = ws?.document || {};
      const loadedVer = Number(prof?.version || ws?.version || 0);
      if (loadedVer > workspaceVersion) workspaceVersion = loadedVer;
      profileData = prof;

      const bizName = String(
        prof?.business_name || workspaceDoc?.onboarding?.business_name || ''
      ).trim();
      $('pfEyebrow').textContent = bizName || 'Your profile';
      $('pfTitle').textContent = 'Profile';
      $('pfSubtitle').textContent =
        'What we know about your business, your market, and your campaigns.';

      $('pfGuestNotice').hidden = true;
      $('pfCardsSection').hidden = false;
      const voiceSec = $('voice');
      if (voiceSec) voiceSec.hidden = false;
      const ctxSec = $('pfContextSection');
      if (ctxSec) ctxSec.hidden = false;
      $('competitors').hidden = false;
      const cmpSec = $('campaigns');
      if (cmpSec) cmpSec.hidden = false;

      renderProfileCards();
      window.museVoiceEditor?.sync?.({
        ownerId: ownerAtStart,
        doc: workspaceDoc,
        version: workspaceVersion,
      });
      renderCompetitors();
      if (typeof window.museCampaignWorkspace?.sync === 'function') {
        await window.museCampaignWorkspace.sync({
          ownerId: ownerAtStart,
          doc: workspaceDoc,
          version: workspaceVersion,
          bizName,
          researchLive: Boolean(prof?.research_run),
        });
        if (seq !== syncSeq || !guard.isCurrent() || !currentUser || currentUser.id !== ownerAtStart) {
          return;
        }
      }
      jumpToLinkedSection();
    } catch (_) {
      setStatus('pfProfileStatus', 'We could not load your profile right now.', true);
    }
  }

  $('pfAddCompForm')?.addEventListener('submit', async (ev) => {
    ev.preventDefault();
    const input = $('pfAddCompInput');
    const url = normalizeHttpUrl(input?.value || '');
    if (!url) {
      setStatus('pfCompStatus', 'Paste a valid website address, like example.com.', true);
      input?.focus();
      return;
    }
    const name = shortHost(url);
    const btn = $('pfAddCompBtn');
    if (btn) btn.disabled = true;
    setStatus('pfCompStatus', `Saving ${name}...`);
    try {
      const saved = await saveCompetitor(url, name);
      if (!saved.ok) {
        setStatus('pfCompStatus', saved.detail || 'We could not save that site right now. Try again.', true);
        return;
      }
      if (input) input.value = '';
      setStatus('pfCompStatus', `Added ${name} to your watchlist.`);
      renderCompetitors();
    } finally {
      if (btn) btn.disabled = false;
    }
  });

  window.addEventListener('muse:account-change', (ev) => {
    const nextUser = ev?.detail?.user || null;
    const nextId = nextUser?.id || '';
    const snapId = window.museAccount?.getSnapshot?.()?.user?.id || '';
    if (nextId && snapId === nextId) {
      if (loadedOwner && loadedOwner !== nextId) {
        loadedOwner = '';
        currentUser = nextUser;
        workspaceDoc = null;
        workspaceVersion = 0;
        profileData = null;
      }
      syncProfilePage({ force: true });
    } else if (!nextId) {
      loadedOwner = '';
      currentUser = null;
      lastModeKey = '';
      workspaceDoc = null;
      workspaceVersion = 0;
      profileData = null;
      window.museCampaignWorkspace?.clear?.();
      window.museVoiceEditor?.clear?.();
      syncProfilePage({ force: true });
    }
  });

  if (window.museModes?.subscribe) {
    window.museModes.subscribe((modeState) => {
      if (!modeState || modeState.isLoading) return;
      if (modeState.isSample || (loadedOwner && modeState.ownerId !== loadedOwner)) {
        loadedOwner = '';
      }
      const key = `${modeState.state || 'anon'}:${modeState.ownerId || ''}:${modeState.isSample ? 's' : 'o'}`;
      if (key !== lastModeKey) syncProfilePage();
    });
  }
  syncProfilePage();
})();
