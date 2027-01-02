'use strict';
/**
 * Track H — Signed-In 4-Step Shop Onboarding (/welcome) & Honest Signed-In Workspace on (/).
 * Zero model calls on Steps 1, 2, 4. Step 3 discloses 1-run cost upfront and supports a 0-run manual path.
 * Never sends URLs or social handles to PostHog.
 */
(function () {
  // Same rule as index.html's adLibraryQuery: a short name, else the brand in the web address.
  function adLibraryQuery(name, url) {
    if (window.museAdLibrary?.query) return window.museAdLibrary.query(name, url);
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
  function adLibraryUrl(query) {
    if (window.museAdLibrary?.url) return window.museAdLibrary.url(query);
    return `https://www.facebook.com/ads/library/?active_status=active&ad_type=all&country=ALL&q=${encodeURIComponent(query)}&search_type=keyword_unordered&media_type=all`;
  }
  // Google's Ads Transparency Center lists every advertiser whose ads link to a website: a link
  // only, never fetched. A marketplace or social site is shared by many sellers, so a domain
  // search there would show the platform's own ads, not this competitor's: no link for those.
  const SHARED_AD_HOSTS = /(^|\.)(etsy|amazon|ebay|fineartamerica|pixels|saatchiart|redbubble|society6|goodreads|bookshop|barnesandnoble|substack|medium|gumroad|patreon|ko-fi|facebook|instagram|youtube|tiktok|linkedin|pinterest|x|twitter|threads|myshopify|wixsite|squarespace|wordpress|blogspot|upwork|fiverr|clutch|toptal)\.[a-z.]+$/i;
  function googleAdsHost(url) {
    try {
      const u = new URL(String(url || '').trim());
      if (u.protocol !== 'https:' && u.protocol !== 'http:') return '';
      const host = u.hostname.toLowerCase().replace(/^www\./, '');
      return host.includes('.') && !SHARED_AD_HOSTS.test(host) ? host : '';
    } catch {
      return '';
    }
  }
  function googleAdsLink(url) {
    const host = googleAdsHost(url);
    if (!host) return null;
    const a = document.createElement('a');
    a.className = 'jr-google-ad-link';
    a.href = `https://adstransparency.google.com/?region=anywhere&domain=${encodeURIComponent(host)}`;
    a.target = '_blank';
    a.rel = 'noopener noreferrer';
    a.title = `Google Ads Transparency Center: ads that link to ${host}`;
    a.textContent = 'See their Google ads ↗';
    return a;
  }
  window.museGoogleAds = { link: googleAdsLink };
  // Older accounts saved the n+α example competitors (directories, not rivals) during setup.
  const OLD_EXAMPLE_HOSTS = ['clutch.co', 'upwork.com', 'toptal.com'];
  const AD_PAGE_ID_RE = /^[0-9]{5,20}$/;
  function adLibraryPageUrl(pageId) {
    return `https://www.facebook.com/ads/library/?active_status=active&ad_type=all&country=ALL&view_all_page_id=${encodeURIComponent(pageId)}&search_type=page&media_type=all`;
  }
  // One competitor's Meta ads: their own Ad Library page once the seller links it
  // (view_all_page_id, saved with the competitor), else a keyword search labeled as one, since it
  // shows every advertiser that mentions the name.
  function competitorAdLinks(comp, rowUrl) {
    const box = document.createElement('div');
    box.className = 'jr-ad-links';
    const link = document.createElement('a');
    link.className = 'jr-meta-ad-link';
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
    const toggle = document.createElement('button');
    toggle.type = 'button';
    toggle.className = 'jr-link-btn';
    const query = adLibraryQuery(comp.name, comp.url);
    const setLinked = (pageId) => {
      link.href = adLibraryPageUrl(pageId);
      link.textContent = 'See their ads on Meta ↗';
      toggle.textContent = 'Change their Ad Library page';
    };
    const setSearch = () => {
      link.href = adLibraryUrl(query);
      link.textContent = `Search Meta ads for “${query}” (all advertisers) ↗`;
      toggle.textContent = 'Link their exact page';
    };
    const form = document.createElement('form');
    form.className = 'jr-ad-link-form';
    form.noValidate = true;
    form.hidden = true;
    const help = document.createElement('p');
    help.className = 'jr-note';
    help.textContent = 'In Meta’s Ad Library, type their name, pick their page from the suggestions, then copy the link from your browser and paste it here.';
    const input = document.createElement('input');
    input.type = 'url';
    input.maxLength = 1000;
    input.placeholder = 'https://www.facebook.com/ads/library/?…view_all_page_id=…';
    input.setAttribute('aria-label', `Meta Ad Library page link for ${comp.name || comp.url}`);
    const save = document.createElement('button');
    save.type = 'submit';
    save.className = 'jr-mini primary';
    save.textContent = 'Save link';
    const status = document.createElement('p');
    status.className = 'jr-note jr-ad-link-status';
    status.setAttribute('role', 'status');
    form.append(help, input, save, status);
    toggle.addEventListener('click', () => {
      form.hidden = !form.hidden;
      if (!form.hidden) input.focus();
    });
    form.addEventListener('submit', async (event) => {
      event.preventDefault();
      const value = input.value.trim();
      if (!value) { status.textContent = 'Paste the link first.'; return; }
      if (!window.museCompetitors?.linkAdLibrary) { status.textContent = 'Saving is not available on this page.'; return; }
      save.disabled = true;
      status.textContent = 'Saving…';
      const result = await window.museCompetitors.linkAdLibrary(rowUrl, comp.name || '', value);
      save.disabled = false;
      if (result?.ok && AD_PAGE_ID_RE.test(String(result.competitor?.ad_library_page_id || ''))) {
        setLinked(String(result.competitor.ad_library_page_id));
        input.value = '';
        status.textContent = '';
        form.hidden = true;
      } else {
        status.textContent = result?.detail || "We couldn't save this link.";
      }
    });
    if (AD_PAGE_ID_RE.test(String(comp.ad_library_page_id || ''))) setLinked(String(comp.ad_library_page_id));
    else setSearch();
    const google = googleAdsLink(comp.url || rowUrl);
    box.append(link, ...(google ? [google] : []), toggle, form);
    return box;
  }
  // Setup keeps its own copy of the answers from the last time it was saved. The home and seller
  // memory save newer notes, roles and Ad Library pages on each competitor, and newer step 4
  // answers, in the workspace preferences. An edit starts from those, so saving setup never puts
  // older answers back.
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
  function withSavedContext(onboarding, doc) {
    const prefs = doc && doc.preferences && typeof doc.preferences === 'object' ? doc.preferences : {};
    const entries = Array.isArray(prefs.competitor_entries)
      ? prefs.competitor_entries.filter((e) => e && typeof e === 'object' && e.url)
      : [];
    const roles = ['similar_audience', 'price_reference', 'inspiration'];
    const competitors = (Array.isArray(onboarding.competitors) ? onboarding.competitors : [])
      .filter((c) => c && typeof c === 'object')
      .map((c) => ({ ...c }));
    const byKey = new Map(competitors.map((c) => [compKey(c.url), c]));
    entries.forEach((e) => {
      let c = byKey.get(compKey(e.url));
      if (!c) {
        c = { name: e.name || '', url: e.url, reason: e.reason || '', selected: e.selected !== false };
        competitors.push(c);
        byKey.set(compKey(e.url), c);
      }
      if (roles.includes(e.role)) c.role = e.role;
      if (typeof e.rationale === 'string' && e.rationale.trim()) c.rationale = e.rationale.trim();
      if (!c.ad_library_page_id && AD_PAGE_ID_RE.test(String(e.ad_library_page_id || ''))) {
        c.ad_library_page_id = String(e.ad_library_page_id);
      }
    });
    const setupPrefs = onboarding.preferences && typeof onboarding.preferences === 'object' ? onboarding.preferences : null;
    let preferences = setupPrefs;
    if (setupPrefs || prefs.access || prefs.taste) {
      preferences = { ...(setupPrefs || {}) };
      if (prefs.experience) preferences.experience = prefs.experience;
      if (typeof prefs.research_focus === 'string') preferences.research_focus = prefs.research_focus;
      ['access', 'taste'].forEach((k) => {
        if (prefs[k] && typeof prefs[k] === 'object') {
          preferences[k] = { ...((setupPrefs && setupPrefs[k]) || {}), ...prefs[k] };
        }
      });
    }
    return { ...onboarding, competitors, preferences };
  }
  function isOldExampleCompetitor(comp) {
    try {
      const host = new URL(String(comp?.url || '')).hostname.replace(/^www\./i, '');
      return OLD_EXAMPLE_HOSTS.includes(host) && /Directory|Talent/i.test(String(comp?.name || ''));
    } catch (_) {
      return false;
    }
  }
  const LOCAL_ONBOARDING_KEY = 'muse.onboarding.v1';
  // A guest asked to create an account (for competitor suggestions here, or to analyze a shop
  // they added on home) leaves a short-lived note. After sign-in the setup wizard adopts it, so
  // their setup so far and the shops they added come with them.
  const SIGNUP_HANDOFF_KEY = 'muse.signup_handoff.v1';
  const SIGNUP_HANDOFF_MAX_AGE_MS = 2 * 60 * 60 * 1000;
  function saveSignupHandoff(extra) {
    try {
      const prev = JSON.parse(localStorage.getItem(SIGNUP_HANDOFF_KEY) || 'null') || {};
      const competitors = Array.isArray(prev.competitors) ? prev.competitors : [];
      localStorage.setItem(SIGNUP_HANDOFF_KEY, JSON.stringify({ ...prev, ...extra, competitors, at: Date.now() }));
    } catch (_) {}
  }
  function takeSignupHandoff() {
    try {
      const raw = localStorage.getItem(SIGNUP_HANDOFF_KEY);
      localStorage.removeItem(SIGNUP_HANDOFF_KEY);
      const handoff = raw ? JSON.parse(raw) : null;
      if (!handoff || !(Date.now() - Number(handoff.at) < SIGNUP_HANDOFF_MAX_AGE_MS)) return null;
      return handoff;
    } catch (_) {
      return null;
    }
  }

  // A starter post saved on the signed-out home (demo-run.js, Dec 22). It is read without being
  // taken, so a wrong account never consumes it; once adopted it lives under the owner's own key.
  const STARTER_KEY_PREFIX = 'muse.starter.v1:';
  const STARTER_CHANNELS = { instagram: 'Instagram', facebook: 'Facebook', linkedin: 'LinkedIn', pinterest: 'Pinterest', email: 'Newsletter' };
  const STARTER_GOALS = ['sales', 'leads', 'subscribers', 'readers', 'audience', 'sponsors', 'local'];
  function peekSignupHandoff() {
    try {
      const handoff = JSON.parse(localStorage.getItem(SIGNUP_HANDOFF_KEY) || 'null');
      return handoff && typeof handoff === 'object' ? handoff : null;
    } catch (_) {
      return null;
    }
  }
  function dropSignupHandoff() {
    try {
      localStorage.removeItem(SIGNUP_HANDOFF_KEY);
    } catch (_) {}
  }
  function starterText(value, max) {
    return String(value ?? '').replace(/[\u0000-\u001f\u007f]+/g, ' ').replace(/\s+/g, ' ').trim().slice(0, max);
  }
  function starterLink(value) {
    try {
      const url = new URL(String(value || ''));
      return (url.protocol === 'https:' || url.protocol === 'http:') && !url.username && !url.password ? url.href : '';
    } catch (_) {
      return '';
    }
  }
  // The smallest validated note: known fields, bounded text, http(s) links, at most 2 hours old.
  function validStarter(raw, { ignoreAge = false } = {}) {
    if (!raw || typeof raw !== 'object' || raw.v !== 1) return null;
    const savedAt = Number(raw.saved_at);
    if (!(savedAt > 0)) return null;
    if (!ignoreAge && !(Date.now() - savedAt < SIGNUP_HANDOFF_MAX_AGE_MS)) return null;
    const title = starterText(raw.offer?.title, 120);
    const opening = String(raw.opening ?? '').replace(/[\u0000-\u0008\u000b-\u001f\u007f]+/g, '').trim().slice(0, 600);
    if (!title || !opening) return null;
    let action = null;
    if (raw.action?.kind === 'link' && starterLink(raw.action.url)) {
      action = { kind: 'link', label: starterText(raw.action.label, 120), url: starterLink(raw.action.url), from: raw.action.from === 'you' ? 'you' : 'site' };
    } else if (raw.action?.kind === 'reply') {
      action = { kind: 'reply', label: starterText(raw.action.label, 200) };
    }
    if (!action || !action.label) return null;
    return {
      v: 1,
      saved_at: savedAt,
      flow_id: starterText(raw.flow_id, 40),
      kind: KIND_TO_TYPE[raw.kind] ? raw.kind : null,
      research: raw.research === 'on' || raw.research === 'off' ? raw.research : 'unknown',
      offer: {
        title,
        source_url: starterLink(raw.offer?.source_url),
        edited: raw.offer?.edited === true,
        from: raw.offer?.from === 'you' ? 'you' : 'site',
      },
      goal: starterText(raw.goal, 20),
      goal_label: starterText(raw.goal_label, 60),
      channel: STARTER_CHANNELS[raw.channel] ? raw.channel : '',
      buyer: { text: starterText(raw.buyer?.text, 120), from: ['site', 'guess', 'you'].includes(raw.buyer?.from) ? raw.buyer.from : '' },
      action,
      opening,
      photo_url: starterLink(raw.photo_url),
      reason: starterText(raw.reason, 300),
      restored_at: Number(raw.restored_at) > 0 ? Number(raw.restored_at) : null,
    };
  }
  function readOwnStarter(ownerId) {
    if (!ownerId) return null;
    try {
      return validStarter(JSON.parse(localStorage.getItem(STARTER_KEY_PREFIX + ownerId) || 'null'), { ignoreAge: true });
    } catch (_) {
      return null;
    }
  }
  function writeOwnStarter(ownerId, starter) {
    try {
      localStorage.setItem(STARTER_KEY_PREFIX + ownerId, JSON.stringify(starter));
      return true;
    } catch (_) {
      return false;
    }
  }
  function removeOwnStarter(ownerId) {
    try {
      localStorage.removeItem(STARTER_KEY_PREFIX + ownerId);
    } catch (_) {}
  }
  const LOCAL_WORKSPACE_MODE_KEY = 'muse.workspace_mode.v1'; // 'own' | 'sample'
  let homeSyncEpoch = 0;
  // True once this page has shown a signed-out visitor: a sign-in after that is a fresh one.
  let homeSawSignedOut = false;
  let lastRenderedUserId = null;
  let cleanHomeState = null;

  function trackEvent(eventName, props = {}) {
    try {
      if (typeof window.museTrack === 'function') {
        window.museTrack(eventName, props);
      } else if (window.museAnalytics && typeof window.museAnalytics.track === 'function') {
        window.museAnalytics.track(eventName, props);
      } else if (window.posthog && typeof window.posthog.capture === 'function') {
        window.posthog.capture(eventName, props);
      }
    } catch (_) {
      /* analytics must never block onboarding */
    }
  }

  function normalizeShopUrl(raw) {
    const trimmed = String(raw || '').trim();
    if (!trimmed) return '';
    const withProto = /^https?:\/\//i.test(trimmed) ? trimmed : `https://${trimmed.replace(/^\/+/, '')}`;
    try {
      const parsed = new URL(withProto);
      if (!['http:', 'https:'].includes(parsed.protocol) || !parsed.hostname.includes('.')) {
        return '';
      }
      return parsed.toString();
    } catch (_) {
      return '';
    }
  }

  function deriveBusinessName(urlStr, explicitName) {
    const cleanExplicit = String(explicitName || '').trim();
    if (cleanExplicit) return cleanExplicit.slice(0, 140);
    try {
      const host = new URL(urlStr).hostname.replace(/^www\./i, '');
      const base = host.split('.')[0] || 'My Shop';
      return base
        .split(/[-_]+/)
        .filter(Boolean)
        .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
        .join(' ');
    } catch (_) {
      return 'My Shop';
    }
  }

  function extractSocialHandlesFromCrawl(crawlData) {
    const found = [];
    const seen = new Set();
    const addHandle = (platform, rawUrlOrHandle) => {
      const clean = String(rawUrlOrHandle || '').trim();
      if (!clean) return;
      let handle = clean;
      let url = clean;
      try {
        if (/^https?:\/\//i.test(clean)) {
          const u = new URL(clean);
          const parts = u.pathname.split('/').filter(Boolean);
          if (parts.length > 0) {
            handle = '@' + parts[0].replace(/^@/, '');
          }
        } else if (!clean.startsWith('@')) {
          handle = '@' + clean;
        }
      } catch (_) {}
      const key = `${platform.toLowerCase()}:${handle.toLowerCase()}`;
      if (seen.has(key)) return;
      seen.add(key);
      found.push({
        platform: platform.toLowerCase(),
        handle,
        url: /^https?:\/\//i.test(url) ? url : `https://${platform.toLowerCase()}.com/${handle.replace(/^@/, '')}`,
        confirmed: true,
        source: 'crawl',
      });
    };

    if (!crawlData || typeof crawlData !== 'object') return found;

    // 1. Explicit suggested_socials or socials returned by backend (Session 2 pure extractor)
    const backendSocials = crawlData.suggested_socials || crawlData.socials || [];
    if (Array.isArray(backendSocials)) {
      backendSocials.forEach((item) => {
        if (item && typeof item === 'object' && item.platform && (item.handle || item.url)) {
          addHandle(item.platform, item.handle || item.url);
        } else if (typeof item === 'string') {
          detectPlatformFromUrl(item, addHandle);
        }
      });
    }

    // 2. Inspect crawled channels and discovered items ONLY (never invent handles)
    const urlsToInspect = [];
    (crawlData.channels || []).forEach((ch) => {
      if (ch && ch.url) urlsToInspect.push(ch.url);
    });
    (crawlData.discovered_catalog_items || []).forEach((it) => {
      if (it && it.url) urlsToInspect.push(it.url);
    });
    urlsToInspect.forEach((u) => detectPlatformFromUrl(u, addHandle));
    return found;
  }

  function detectPlatformFromUrl(rawUrl, addFn) {
    try {
      const u = new URL(String(rawUrl));
      const host = u.hostname.toLowerCase();
      if (host.includes('instagram.com')) addFn('instagram', rawUrl);
      else if (host.includes('facebook.com')) addFn('facebook', rawUrl);
      else if (host.includes('pinterest.com')) addFn('pinterest', rawUrl);
      else if (host.includes('tiktok.com')) addFn('tiktok', rawUrl);
    } catch (_) {}
  }

  function computePriceRangeLabel(priceHints) {
    if (!Array.isArray(priceHints) || !priceHints.length) return '';
    const nums = [];
    priceHints.forEach((hint) => {
      const matches = String(hint).match(/\d+(?:,\d{3})*(?:\.\d+)?/g);
      if (matches) {
        matches.forEach((m) => {
          const val = parseFloat(m.replace(/,/g, ''));
          if (Number.isFinite(val) && val > 0) nums.push(val);
        });
      }
    });
    if (!nums.length) return priceHints.slice(0, 3).join(', ');
    const min = Math.min(...nums);
    const max = Math.max(...nums);
    const fmt = (n) => (Number.isInteger(n) ? `$${n}` : `$${n.toFixed(2)}`);
    return min === max ? fmt(min) : `${fmt(min)} to ${fmt(max)}`;
  }

  // What the business offers, guessed from the scanned pages. The seller confirms or changes it
  // in step 1, and their own choice always wins over a later scan.
  // Step 1 asks what the seller makes. Each kind also sets business_type, which every other page
  // already reads; creator_kind keeps the finer answer (an author is not an art shop).
  const KIND_LABELS = {
    art: 'Art and handmade',
    books: 'Books and writing',
    services: 'Services and expertise',
    creator: 'Creator',
    mix: 'A mix',
  };
  const KIND_TO_TYPE = { art: 'products', books: 'products', services: 'services', creator: 'both', mix: 'both' };
  const TYPE_TO_KIND = { products: 'art', services: 'services', both: 'mix' };
  function kindFor(saved) {
    if (KIND_LABELS[saved?.creator_kind]) return saved.creator_kind;
    return TYPE_TO_KIND[saved?.business_type] || null;
  }
  function guessCreatorKind(items, priceRange) {
    const list = Array.isArray(items) ? items : [];
    const bookWords = /\b(books?|novels?|authors?|paperbacks?|hardcovers?|e-?books?|kindle|isbn|memoirs?|poetry|audiobooks?|book[-\s]signings?)\b/;
    const bookPages = list.filter((i) => bookWords.test(`${i?.url || ''} ${i?.title || ''}`.toLowerCase())).length;
    const type = guessBusinessType(items, priceRange);
    if (bookPages >= 2) return type === 'services' || type === 'both' ? 'mix' : 'books';
    return TYPE_TO_KIND[type] || null;
  }
  function guessBusinessType(items, priceRange) {
    const list = Array.isArray(items) ? items : [];
    const productPages = list.filter((i) => ['products', 'listings'].includes(i?.bucket)).length;
    const text = list.map((i) => `${i?.url || ''} ${i?.title || ''}`).join(' ').toLowerCase();
    const serviceHits = (text.match(/\b(services?|consult\w*|case[-\s]stud\w*|advisory|agency|engagements?|work[-\s]with[-\s]us|book[-\s]a[-\s]call|our[-\s]clients|solutions?|retainers?)\b/g) || []).length;
    if (productPages >= 3 && serviceHits >= 3) return 'both';
    if (productPages >= 3 || (productPages >= 1 && priceRange)) return 'products';
    if (serviceHits >= 1) return 'services';
    return null;
  }

  function defaultOnboardingState() {
    return {
      step: 1,
      business_name: '',
      business_type: null,
      creator_kind: null,
      shop_urls: [],
      crawl_summary: null,
      socials: [],
      competitors: [],
      preferences: null,
      preferences_version: 1,
      completed_at: null,
      skipped: [],
      used_run: false,
    };
  }

  function localKeyForUser(user) {
    return user && user.id ? `muse_onboarding_${user.id}` : 'muse_onboarding_anon';
  }

  function readLocalOnboarding(user) {
    try {
      const key = localKeyForUser(user);
      const raw = localStorage.getItem(key);
      if (!raw) return null;
      return { ...defaultOnboardingState(), ...JSON.parse(raw) };
    } catch (_) {
      return null;
    }
  }

  function writeLocalOnboarding(state, user) {
    try {
      const key = localKeyForUser(user);
      localStorage.setItem(key, JSON.stringify(state));
    } catch (_) {}
  }

  async function loadServerWorkspaceDoc() {
    try {
      if (window.museModes && typeof window.museModes.resolve === 'function') {
        await window.museModes.resolve();
      } else if (window.museAccount && typeof window.museAccount.ready === 'function') {
        await window.museAccount.ready();
      }
      if (window.museAccount && typeof window.museAccount.getSnapshot === 'function') {
        const snap = window.museAccount.getSnapshot();
        const authStatus = snap?.auth_status || (snap?.user ? 'authenticated' : 'signed_out');
        if (authStatus === 'error' || authStatus === 'expired' || authStatus === 'loading') {
          return {
            doc: null,
            version: 0,
            user: null,
            usage: null,
            authStatus,
            authError: snap?.auth_error || null,
          };
        }
        if (snap && !snap.user) {
          return { doc: null, version: 0, user: null, usage: snap.usage || null, authStatus: 'signed_out', authError: null };
        }
        if (snap && snap.user && typeof window.museAccount.loadWorkspace === 'function') {
          const ws = await window.museAccount.loadWorkspace(snap.user.id);
          return {
            doc: ws.document || {},
            starterNext: ws.starter_next || null,
            version: ws.version || 0,
            user: snap.user,
            usage: snap.usage,
            authStatus: 'authenticated',
            authError: null,
          };
        }
      }
      const meResp = await fetch('/api/v1/account/me', {
        credentials: 'same-origin',
        cache: 'no-store',
      });
      if (!meResp.ok) {
        return {
          doc: null,
          version: 0,
          user: null,
          usage: null,
          authStatus: meResp.status === 401 ? 'expired' : 'error',
          authError: meResp.status === 401 ? 'Your session expired. Sign in again.' : 'Could not verify your account right now.',
        };
      }
      const me = await meResp.json();
      if (me && me.user && me.user.id) {
        const wsResp = await fetch('/api/v1/account/workspace', {
          credentials: 'same-origin',
          cache: 'no-store',
          headers: { 'X-Muse-Owner': me.user.id },
        });
        if (wsResp.ok) {
          const wsData = await wsResp.json();
          return {
            doc: wsData.document || {},
            starterNext: wsData.starter_next || null,
            version: wsData.version || 0,
            user: me.user,
            usage: me.usage,
            authStatus: 'authenticated',
            authError: null,
          };
        }
        return { doc: {}, version: 0, user: me.user, usage: me.usage, authStatus: 'authenticated', authError: null };
      }
      return { doc: null, version: 0, user: null, usage: me?.usage || null, authStatus: 'signed_out', authError: null };
    } catch (err) {
      return {
        doc: null,
        version: 0,
        user: null,
        usage: null,
        authStatus: 'error',
        authError: err?.message || 'Could not verify your account right now.',
      };
    }
  }

  async function saveServerOnboarding(onboardingState, preferencesObj, userObj) {
    const user = userObj || (window.museAccount?.getSnapshot?.()?.user || null);
    writeLocalOnboarding(onboardingState, user);
    try {
      if (window.museAccount && typeof window.museAccount.getSnapshot === 'function') {
        const snap = window.museAccount.getSnapshot();
        if (snap && snap.user && typeof window.museAccount.loadWorkspace === 'function') {
          let currentDoc = {};
          try {
            const loaded = await window.museAccount.loadWorkspace(snap.user.id);
            currentDoc = loaded.document || {};
          } catch (_) {}
          const nextDoc = {
            ...currentDoc,
            onboarding: onboardingState,
            ...(preferencesObj ? { preferences: preferencesObj } : {}),
          };
          await window.museAccount.saveWorkspace(nextDoc, snap.user.id);
          return true;
        }
      }
      const meResp = await fetch('/api/v1/account/me', { credentials: 'same-origin' });
      if (!meResp.ok) return false;
      const me = await meResp.json();
      if (!me?.user?.id) return false;
      const getResp = await fetch('/api/v1/account/workspace', {
        credentials: 'same-origin',
        headers: { 'X-Muse-Owner': me.user.id },
      });
      const current = getResp.ok ? await getResp.json() : { document: {}, version: 0 };
      const nextDoc = {
        ...(current.document || {}),
        onboarding: onboardingState,
        ...(preferencesObj ? { preferences: preferencesObj } : {}),
      };
      const putResp = await fetch('/api/v1/account/workspace', {
        method: 'PUT',
        credentials: 'same-origin',
        headers: {
          'Content-Type': 'application/json',
          'X-Muse-Owner': me.user.id,
        },
        body: JSON.stringify({
          document: nextDoc,
          expected_version: current.version || 0,
          expected_owner: me.user.id,
        }),
      });
      if (!putResp.ok) {
        const errJson = await putResp.json().catch(() => ({}));
        throw new Error(errJson.detail || errJson.message || 'Your setup could not be saved to your account. Try again.');
      }
      return true;
    } catch (err) {
      throw err;
    }
  }

  // =========================================================================
  // 1. /welcome PAGE CONTROLLER
  // =========================================================================
  async function initWelcomePage() {
    const mainEl = document.getElementById('wkMain');
    if (!mainEl) return;

    const GOAL_LABELS = {
      sales: 'more sales',
      leads: 'more client inquiries',
      audience: 'a bigger audience',
      readers: 'more readers',
      subscribers: 'more email subscribers',
      sponsors: 'sponsors and brand partners',
      local: 'more local visitors',
    };
    const GOAL_SHORT = {
      sales: 'Sales',
      leads: 'Client inquiries',
      audience: 'Audience',
      readers: 'Readers',
      subscribers: 'Subscribers',
      sponsors: 'Sponsors',
      local: 'Local visitors',
    };
    const REC_LABELS = {
      first_post: 'Your first post',
      fix: 'One fix that helps',
      source: 'One source to add',
    };

    let currentUser = null;
    let workspaceVersion = 0;
    let profileData = null;
    let selectedGoal = null;
    let kindChosenByUser = false;
    // Where the "What you offer" answer came from: 'saved' or 'user' (the seller's own),
    // 'link' (a guess from the link's address), 'scan' (evidence on the site), or null.
    let kindSource = null;
    let kindReason = null;
    let lastScanLines = [];

    const server = await loadServerWorkspaceDoc();
    if (server.authStatus === 'error' || server.authStatus === 'expired') {
      let errNote = document.getElementById('wkAuthStatusError');
      if (!errNote) {
        errNote = document.createElement('div');
        errNote.id = 'wkAuthStatusError';
        errNote.setAttribute('role', 'alert');
        errNote.className = 'wk-error';
        mainEl.prepend(errNote);
      }
      errNote.textContent =
        server.authError ||
        'Could not verify your account status right now. Retry or sign in above; your saved work on this device stays safe.';
      window.museModes?.subscribe?.((modeState) => {
        if (modeState && !modeState.isLoading && !modeState.isError && !modeState.isExpired) {
          window.location.reload();
        }
      });
      return;
    }

    if (server.user) currentUser = server.user;
    workspaceVersion = Number(server.version || 0);
    let state = readLocalOnboarding(currentUser) || defaultOnboardingState();

    window.museModes?.subscribe?.((modeState) => {
      if (!modeState || modeState.isLoading) return;
      const nextUid = modeState.ownerId || null;
      const curUid = currentUser?.id || null;
      if (nextUid !== curUid) window.location.reload();
    });

    if (server.doc && server.doc.onboarding && typeof server.doc.onboarding === 'object') {
      state = { ...defaultOnboardingState(), ...server.doc.onboarding };
      if (currentUser && state.completed_at) state = withSavedContext(state, server.doc);
      writeLocalOnboarding(state, currentUser);
    }
    if (state.goal) selectedGoal = state.goal;

    // A starter post from the signed-out home. The owner it names adopts it at once; a note with
    // no owner waits for this account's yes (a shared browser never attaches it on its own); a
    // note naming another account stays private and untouched.
    let pendingStarter = null;
    let starterNotice = '';
    function adoptStarter(handoff, starter, bound) {
      dropSignupHandoff();
      const existing = readOwnStarter(currentUser.id);
      if (existing && (existing.flow_id === starter.flow_id || existing.saved_at >= starter.saved_at)) {
        return false; // restored before, or a newer starter is kept
      }
      const url = handoff.website_url ? normalizeShopUrl(handoff.website_url) : '';
      if (url && (!state.shop_urls || !state.shop_urls.length)) state.shop_urls = [url];
      if (starter.kind && !state.creator_kind && KIND_TO_TYPE[starter.kind]) {
        state.creator_kind = starter.kind;
        state.business_type = KIND_TO_TYPE[starter.kind];
      }
      if (state.creator_kind && KIND_LABELS[state.creator_kind]) {
        setSelectedKind(state.creator_kind);
        kindChosenByUser = true;
        kindSource = 'saved';
      }
      if (STARTER_GOALS.includes(handoff.goal) && !state.goal) state.goal = handoff.goal;
      if (state.goal && !selectedGoal) selectedGoal = state.goal;
      writeOwnStarter(currentUser.id, { ...starter, restored_at: Date.now() });
      writeLocalOnboarding(state, currentUser);
      trackEvent('signup_handoff_adopted', { from: 'home_starter' });
      trackEvent('guest_preview_restored', { page: 'welcome', kind: starter.kind || 'auto', bound });
      return true;
    }

    // Adopt guest sign-up note on this device after creating a free account.
    let adoptedDemoHandoff = null;
    const peekedHandoff = currentUser && !state.completed_at ? peekSignupHandoff() : null;
    if (peekedHandoff && peekedHandoff.from === 'home_starter') {
      const starter = validStarter(peekedHandoff.starter);
      const owner = typeof peekedHandoff.owner_id === 'string' ? peekedHandoff.owner_id : '';
      if (owner && owner !== currentUser.id) {
        // Another account made it in this browser: leave it alone.
      } else if (!starter) {
        dropSignupHandoff();
        starterNotice =
          'The starter post made in this browser was more than 2 hours old, so we did not keep it. Add your link below to start again.';
      } else if (owner === currentUser.id) {
        adoptStarter(peekedHandoff, starter, 'owner');
      } else {
        pendingStarter = { handoff: peekedHandoff, starter };
      }
    } else if (currentUser && !state.completed_at) {
      const handoff = takeSignupHandoff();
      if (handoff) {
        if (handoff.from === 'wizard' && !(server.doc && server.doc.onboarding)) {
          const guestState = readLocalOnboarding(null);
          if (guestState) state = { ...guestState };
          try {
            localStorage.removeItem(localKeyForUser(null));
          } catch (_) {}
        }
        if (handoff.website_url && (!state.shop_urls || !state.shop_urls.length)) {
          state.shop_urls = [handoff.website_url];
        }
        if (handoff.creator_kind && !state.creator_kind) {
          state.creator_kind = handoff.creator_kind;
          state.business_type = KIND_TO_TYPE[handoff.creator_kind] || 'products';
        }
        if (handoff.goal && !state.goal) state.goal = handoff.goal;
        if (state.goal && !selectedGoal) selectedGoal = state.goal;
        if (
          handoff.from === 'home_demo' &&
          handoff.want_research === true &&
          handoff.website_url
        ) {
          adoptedDemoHandoff = handoff;
        }
        state.competitors = Array.isArray(state.competitors) ? state.competitors : [];
        (handoff.competitors || []).forEach((raw) => {
          const url = normalizeShopUrl(raw);
          if (url && !state.competitors.some((c) => c.url === url)) {
            state.competitors.push({
              name: deriveBusinessName(url),
              url,
              role: 'similar_audience',
              rationale: '',
              reason: 'Added before you signed in',
              selected: true,
            });
          }
        });
        writeLocalOnboarding(state, currentUser);
        trackEvent('signup_handoff_adopted', { from: handoff.from || 'unknown' });
      }
    }

    function starterNode(tag, className, text) {
      const node = document.createElement(tag);
      if (className) node.className = className;
      if (text !== undefined) node.textContent = text;
      return node;
    }
    function starterPostText(starter) {
      let action = starter.action.label;
      if (starter.action.kind === 'link') {
        action = starter.channel === 'instagram'
          ? `${starter.action.label} (link in bio).`
          : `${starter.action.label}: ${starter.action.url}`;
      }
      return `${starter.opening}\n\n${action}`;
    }
    // One panel above setup: the yes-or-no question, or the starter to review.
    function renderStarterPanel() {
      let panel = document.getElementById('wkStarterPanel');
      const own = currentUser && !state.completed_at ? readOwnStarter(currentUser.id) : null;
      if (!pendingStarter && !own && !starterNotice) {
        panel?.remove();
        return;
      }
      if (!panel) {
        panel = starterNode('section', 'wk-starter');
        panel.id = 'wkStarterPanel';
        panel.setAttribute('aria-live', 'polite');
        mainEl.prepend(panel);
      }
      panel.textContent = '';
      if (pendingStarter) {
        panel.dataset.state = 'confirm';
        const { handoff, starter } = pendingStarter;
        let host = '';
        try {
          host = handoff.website_url ? new URL(handoff.website_url).hostname.replace(/^www\./, '') : '';
        } catch (_) {}
        const minutes = Math.max(1, Math.round((Date.now() - starter.saved_at) / 60000));
        panel.append(
          starterNode('h2', 'wk-starter-title', 'Did you make a starter post in this browser?'),
          starterNode(
            'p',
            'wk-starter-sub',
            `Someone made one ${minutes === 1 ? '1 minute' : `${minutes} minutes`} ago${host ? ` for ${host}` : ''}. We show it only after you say it is yours.`
          )
        );
        const row = starterNode('div', 'wk-starter-actions');
        const yes = starterNode('button', 'wk-starter-btn', "Yes, it's mine");
        yes.type = 'button';
        yes.id = 'wkStarterYes';
        yes.addEventListener('click', () => {
          pendingStarter = null;
          adoptStarter(handoff, starter, 'confirmed');
          const linkInput = document.getElementById('wkWorkLink');
          if (linkInput && !linkInput.value && state.shop_urls?.[0]) linkInput.value = state.shop_urls[0];
          renderStarterPanel();
        });
        const no = starterNode('button', 'wk-starter-text-btn', 'No, discard it');
        no.type = 'button';
        no.id = 'wkStarterNo';
        no.addEventListener('click', () => {
          pendingStarter = null;
          dropSignupHandoff();
          renderStarterPanel();
        });
        row.append(yes, no);
        panel.appendChild(row);
        return;
      }
      if (!own) {
        panel.dataset.state = 'notice';
        panel.appendChild(starterNode('p', 'wk-starter-sub', starterNotice));
        return;
      }
      panel.dataset.state = 'review';
      panel.append(
        starterNode('h2', 'wk-starter-title', 'Your starter post'),
        starterNode('p', 'wk-starter-sub', 'You made this on our home page. Finish setup below, or open it in Create to post it now. Its words stay in this browser.')
      );
      const post = starterNode('div', 'wk-starter-post', starterPostText(own));
      post.id = 'wkStarterPost';
      panel.appendChild(post);
      const facts = starterNode('dl', 'wk-starter-facts');
      const addFact = (label, value) => {
        if (!value) return;
        facts.append(starterNode('dt', '', label), value instanceof Node ? value : starterNode('dd', '', value));
      };
      addFact('Offer', own.offer.title);
      if (own.offer.source_url) {
        const dd = starterNode('dd');
        const a = starterNode('a', '', own.offer.source_url.replace(/^https?:\/\/(www\.)?/, '').replace(/\/$/, ''));
        a.href = own.offer.source_url;
        a.target = '_blank';
        a.rel = 'noopener noreferrer';
        dd.appendChild(a);
        addFact('Read from', dd);
      }
      addFact('Goal', own.goal_label);
      addFact('Channel', STARTER_CHANNELS[own.channel] || 'Not picked yet');
      if (own.channel === 'instagram' && own.action?.kind === 'link' && own.action.url) {
        const bioDd = starterNode('dd');
        const bioA = starterNode('a', '', own.action.url.replace(/^https?:\/\/(www\.)?/, '').replace(/\/$/, ''));
        bioA.href = own.action.url;
        bioA.target = '_blank';
        bioA.rel = 'noopener noreferrer';
        bioDd.appendChild(bioA);
        addFact('Link for your bio', bioDd);
      }
      addFact("Who it's for", own.buyer.text || 'Not set yet');
      addFact('Why this post', own.reason);
      panel.appendChild(facts);
      const row = starterNode('div', 'wk-starter-actions');
      const copy = starterNode('button', 'wk-starter-btn', 'Copy post');
      copy.type = 'button';
      copy.id = 'wkStarterCopy';
      const status = starterNode('p', 'wk-starter-status');
      status.id = 'wkStarterCopyStatus';
      status.hidden = true;
      copy.addEventListener('click', async () => {
        let copied = false;
        try {
          await navigator.clipboard.writeText(starterPostText(own));
          copied = true;
        } catch (_) {}
        status.hidden = false;
        status.textContent = copied ? 'Copied. Paste it where you post.' : 'We could not copy it. Select the text above and copy it.';
      });
      // Create reads the same per-owner starter (today.js, `from=starter`); no copy in the link.
      const openInCreate = starterNode('a', 'wk-starter-btn', 'Open in Create');
      openInCreate.id = 'wkStarterOpenCreate';
      openInCreate.href = '/today?from=starter';
      const remove = starterNode('button', 'wk-starter-text-btn', 'Remove');
      remove.type = 'button';
      remove.id = 'wkStarterRemove';
      remove.addEventListener('click', () => {
        removeOwnStarter(currentUser.id);
        renderStarterPanel();
      });
      row.append(openInCreate, copy, remove);
      panel.append(row, status);
    }
    renderStarterPanel();

    const query = new URLSearchParams(window.location.search || '');
    const editParam =
      query.get('edit') === '1' || query.get('edit') === 'true' || query.has('step');
    const editing = Boolean(currentUser && (state.completed_at || editParam));

    const screens = {
      link: document.getElementById('wkScreenLink'),
      reading: document.getElementById('wkScreenReading'),
      gaps: document.getElementById('wkScreenGaps'),
      profile: document.getElementById('wkScreenProfile'),
      market: document.getElementById('wkScreenMarket'),
      audiences: document.getElementById('wkScreenAudiences'),
      posts: document.getElementById('wkScreenPosts'),
      recs: document.getElementById('wkScreenRecs'),
    };

    const RAIL_STEPS = [
      { key: 'profile', num: 1, label: 'Your business' },
      { key: 'market', num: 2, label: 'Similar businesses' },
      { key: 'audiences', num: 3, label: 'Who buys' },
      { key: 'posts', num: 4, label: 'Posts' },
    ];
    let currentScreenName = 'link';
    let researchData = null;
    let postsData = null;
    let selectedAudienceId = null;
    let chosenMainChannel = null;
    let researchBusy = false;
    let railLogs = [];
    const SETUP_STARTED_KEY = 'muse.setup_started_at.v1';
    let setupStartedAt = (() => {
      const fromDoc = server.doc?.preferences?.profile_meta?.research?.started_at;
      if (typeof fromDoc === 'string' && fromDoc.trim()) return fromDoc.trim();
      try {
        const stored = localStorage.getItem(SETUP_STARTED_KEY);
        if (stored && stored.trim()) return stored.trim();
      } catch (_) {}
      return null;
    })();
    function noteSetupStarted() {
      if (setupStartedAt) return setupStartedAt;
      setupStartedAt = new Date().toISOString();
      try { localStorage.setItem(SETUP_STARTED_KEY, setupStartedAt); } catch (_) {}
      return setupStartedAt;
    }
    // No start time (setup began on another device, or storage was blocked) or a clock that ran
    // backwards is 'unknown', never 'under_5': the test's bar is setup within ten minutes
    // (Dec 9 audit).
    function setupMinutesBucket(startedIso, completedIso) {
      const startMs = Date.parse(startedIso || '');
      const endMs = Date.parse(completedIso || '') || Date.now();
      if (!Number.isFinite(startMs) || endMs < startMs) return 'unknown';
      const mins = (endMs - startMs) / 60000;
      if (mins < 5) return 'under_5';
      if (mins < 10) return 'under_10';
      if (mins < 20) return 'under_20';
      return 'over_20';
    }

    function isVerifiedUser(user) {
      return Boolean(user && user.id && user.email_verified !== false);
    }

    // Steps 2 to 4 exist only while the server says RESEARCH_RUN_LIVE is on (every profile
    // response carries `research_run`). Off, setup stays the step-1 flow it was before.
    let researchRunLive = false;
    function researchOn() {
      if (typeof profileData?.research_run === 'boolean') researchRunLive = profileData.research_run;
      return researchRunLive;
    }

    const WHAT_HAPPENS_NEXT_POST =
      'Post it yourself, log how it did, and we will suggest the next one from what worked.';
    const WHAT_HAPPENS_NEXT_LOG =
      'Marked as posted. Log how it did once you see responses so we can suggest your next post.';

    // A Market card may match several saved URLs. The remove endpoint distinguishes
    // www, scheme and query, so keep the original addresses behind the display key.
    const savedWatchUrls = new Map();
    function rememberWatchUrl(href) {
      const key = compKey(href);
      if (!key) return;
      if (!savedWatchUrls.has(key)) savedWatchUrls.set(key, new Set());
      savedWatchUrls.get(key).add(href);
    }
    function recordSavedCompetitorsFromDoc(doc) {
      if (!doc || typeof doc !== 'object') return;
      [doc.onboarding?.competitors, doc.preferences?.competitor_entries].forEach((arr) => {
        if (!Array.isArray(arr)) return;
        arr.forEach((item) => {
          if (!item || typeof item !== 'object' || item.selected === false) return;
          const href = safeHttpHref(item.url);
          if (href) rememberWatchUrl(href);
        });
      });
    }
    recordSavedCompetitorsFromDoc(server.doc);

    function syncSimilarWatchFlags(similarList, { isRevisit = false } = {}) {
      if (!Array.isArray(similarList)) return;
      similarList.forEach((site) => {
        if (!site || typeof site !== 'object') return;
        const href = safeHttpHref(site.url);
        const alreadySaved = Boolean(href && savedWatchUrls.has(compKey(href)));
        site._watchSaved = alreadySaved;
        if (alreadySaved) {
          site._watch = true;
        } else if (isRevisit) {
          site._watch = false;
        }
      });
    }

    function hydrateSavedResearch(data) {
      if (!data || typeof data !== 'object') return;
      if (typeof data.research_run === 'boolean') researchRunLive = data.research_run;
      if (!researchRunLive) return;
      const saved = data.research;
      if (!saved || typeof saved !== 'object') return;
      if (
        saved.market_completed_at ||
        saved.offer ||
        (Array.isArray(saved.audiences) && saved.audiences.length)
      ) {
        const similarList = Array.isArray(saved.similar_businesses)
          ? saved.similar_businesses.map((s) => (s && typeof s === 'object' ? { ...s } : s))
          : [];
        const hasPriorWatchDecision =
          savedWatchUrls.size > 0 ||
          Boolean(state.completed_at) ||
          Boolean(saved.posts_completed_at);
        syncSimilarWatchFlags(similarList, { isRevisit: hasPriorWatchDecision });
        researchData = {
          offer: saved.offer || null,
          buyer_searches: Array.isArray(saved.buyer_searches) ? saved.buyer_searches : [],
          similar_businesses: similarList,
          audiences: Array.isArray(saved.audiences) ? saved.audiences : [],
          presets: saved.presets && typeof saved.presets === 'object' ? saved.presets : {},
          market_completed_at: saved.market_completed_at || null,
        };
      }
      if (saved.selected_audience_id) {
        selectedAudienceId = saved.selected_audience_id;
      }
      if (typeof saved.started_at === 'string' && saved.started_at.trim() && !setupStartedAt) {
        setupStartedAt = saved.started_at.trim();
      }
      if (
        saved.posts_completed_at ||
        (Array.isArray(saved.first_posts) && saved.first_posts.length)
      ) {
        const drafts = Array.isArray(saved.first_posts) ? saved.first_posts : [];
        const anyPosted = drafts.some((d) => d && d.posted);
        postsData = {
          drafts,
          audience_id: saved.selected_audience_id || selectedAudienceId || null,
          posts_completed_at: saved.posts_completed_at || null,
          feedback: saved.feedback && typeof saved.feedback === 'object' ? saved.feedback : null,
          what_happens_next: anyPosted ? WHAT_HAPPENS_NEXT_LOG : WHAT_HAPPENS_NEXT_POST,
        };
      }
    }

    function updateRail(activeName) {
      const rail = document.getElementById('wkResearchRail');
      const mainEl = document.getElementById('wkMain');
      const showRail =
        researchOn() && ['profile', 'market', 'audiences', 'posts'].includes(activeName);
      if (rail) rail.hidden = !showRail;
      if (mainEl) mainEl.classList.toggle('has-rail', showRail);
      if (!showRail) return;

      const bizName = profileData?.business_name || state.business_name || 'Your business';
      const bizEl = document.getElementById('wkRailBizName');
      if (bizEl) bizEl.textContent = bizName;

      const activeMeta = RAIL_STEPS.find((s) => s.key === activeName) || RAIL_STEPS[0];
      const mobLbl = document.getElementById('wkRailMobileLabel');
      if (mobLbl) mobLbl.textContent = `${activeMeta.num} of 4 · ${activeMeta.label}`;

      const hasMarket = Boolean(researchData);
      const hasAudiences = Boolean(researchData?.audiences?.length);
      const hasPosts = Boolean(postsData?.drafts?.length);

      document.querySelectorAll('#wkRailSteps .wk-rail-step').forEach((li) => {
        const key = li.dataset.railStep;
        const btn = li.querySelector('.wk-rail-step-btn');
        const numEl = li.querySelector('.wk-rail-num');
        const stepMeta = RAIL_STEPS.find((s) => s.key === key);
        const isActive = key === activeName;
        const isDone =
          (key === 'profile' && activeName !== 'profile') ||
          (key === 'market' && hasMarket && activeName !== 'market') ||
          (key === 'audiences' && hasAudiences && activeName === 'posts') ||
          (key === 'posts' && hasPosts);
        const canJump =
          key === 'profile' ||
          (key === 'market' && hasMarket) ||
          (key === 'audiences' && hasAudiences) ||
          (key === 'posts' && hasPosts);

        li.classList.toggle('is-active', isActive);
        li.classList.toggle('is-done', isDone);
        if (btn) {
          btn.disabled = !canJump || researchBusy;
          if (isActive) btn.setAttribute('aria-current', 'step');
          else btn.removeAttribute('aria-current');
        }
        if (numEl && stepMeta) {
          numEl.textContent = isDone ? '✓' : String(stepMeta.num);
        }
      });

      const logsEl = document.getElementById('wkRailLogs');
      if (logsEl) {
        logsEl.textContent = '';
        if (railLogs.length) {
          logsEl.hidden = false;
          railLogs.slice(-4).forEach((line) => {
            const li = document.createElement('li');
            li.textContent = line;
            logsEl.appendChild(li);
          });
        } else {
          logsEl.hidden = true;
        }
      }
    }

    function showScreen(name, { focus = true } = {}) {
      currentScreenName = name;
      Object.entries(screens).forEach(([k, el]) => {
        if (el) el.hidden = k !== name;
      });
      const starterPanel = document.getElementById('wkStarterPanel');
      if (starterPanel) {
        starterPanel.hidden = ['market', 'audiences', 'posts', 'recs'].includes(name);
      }
      updateRail(name);
      const target = screens[name];
      if (focus && target) {
        const h1 = target.querySelector('h1');
        if (h1) {
          h1.setAttribute('tabindex', '-1');
          try {
            h1.focus({ preventScroll: true });
          } catch (_) {}
        }
      }
      window.scrollTo?.({ top: 0, behavior: 'auto' });
    }

    function normalizeWorkLink(raw) {
      const trimmed = String(raw || '').trim();
      if (!trimmed) return '';
      if (/^@[a-zA-Z0-9._]{1,60}$/.test(trimmed)) {
        return `https://instagram.com/${trimmed.slice(1)}`;
      }
      return normalizeShopUrl(trimmed);
    }

    function guessKindFromLink(raw) {
      const lower = String(raw || '').trim().toLowerCase();
      if (!lower) return null;
      if (
        lower.includes('goodreads.com') ||
        lower.includes('bookshop.org') ||
        /amazon\.[^/]+\/(author|stores)/.test(lower) ||
        /\/(books?|novels?)\b/.test(lower)
      ) {
        return 'books';
      }
      if (
        lower.startsWith('@') ||
        lower.includes('youtube.com') ||
        lower.includes('youtu.be') ||
        lower.includes('substack.com') ||
        lower.includes('tiktok.com') ||
        lower.includes('instagram.com') ||
        lower.includes('podcast')
      ) {
        return 'creator';
      }
      if (
        lower.includes('linkedin.com') ||
        lower.includes('calendly.com') ||
        lower.includes('cal.com') ||
        /\/(services?|consulting|advisory|coaching)\b/.test(lower)
      ) {
        return 'services';
      }
      if (
        lower.includes('etsy.com') ||
        lower.includes('shopify') ||
        lower.includes('fineartamerica') ||
        lower.includes('saatchiart') ||
        /\/(prints?|art|products?|shop)\b/.test(lower)
      ) {
        return 'art';
      }
      return null;
    }

    function selectedKind() {
      // Nothing is preselected: without the seller's answer the scan decides from evidence.
      const checked = document.querySelector('input[name="wkKind"]:checked');
      return checked && KIND_LABELS[checked.value] ? checked.value : null;
    }

    function setSelectedKind(kind) {
      if (!KIND_LABELS[kind]) return;
      const radio = document.querySelector(`input[name="wkKind"][value="${kind}"]`);
      if (radio) radio.checked = true;
    }

    function authHeaders() {
      const h = { 'Content-Type': 'application/json' };
      if (currentUser?.id) h['X-Muse-Owner'] = currentUser.id;
      return h;
    }

    function defaultSparseProfile(websiteUrl, kind, blocked, blockedReason) {
      const bizType = KIND_TO_TYPE[kind] || 'products';
      const focusChips = {
        art: ['Prints', 'Originals', 'Commissions', 'Classes or workshops'],
        books: ['Novels', 'A book series', 'Nonfiction', 'Short stories or poetry'],
        services: ['1:1 consulting', 'Fixed-scope package', 'Workshops', 'Ongoing retainer'],
        creator: ['Videos', 'Newsletter', 'Digital guides or courses', 'Sponsorships'],
        mix: ['Physical products', 'Digital items', 'Services or workshops', 'Custom orders'],
      }[kind] || ['Products', 'Services', 'Digital items', 'Custom orders'];
      const priceChips =
        kind === 'books'
          ? ['Under $10 (ebook)', '$10 to $25 (paperback)', '$25+ (hardcover or bundle)', "I'd rather not say"]
          : kind === 'services'
          ? ['Under $500', '$500 to $2,500', '$2,500+', "I'd rather not say"]
          : ['Under $35', '$35 to $150', '$150 to $500', '$500+', "I'd rather not say"];
      const audienceChips = {
        art: ['Gift buyers', 'Collectors', 'Home decorators', 'Local community'],
        books: ['Fiction readers', 'Nonfiction readers', 'Book clubs', 'Newsletter readers'],
        services: ['Small business owners', 'Founders', 'Marketing or product teams', 'Local clients'],
        creator: ['Subscribers', 'Peers in my niche', 'Beginners learning the topic', 'Sponsors'],
        mix: ['Gift buyers', 'Repeat customers', 'Local clients', 'Small businesses'],
      }[kind] || ['Local customers', 'Repeat customers', 'Small businesses', 'Gift buyers'];
      const sellTitle = kind === 'books' ? 'Your books' : kind === 'services' ? 'Your services' : 'What you sell';
      const noun = kind === 'books' ? 'a book' : kind === 'services' ? 'a service' : 'an item';
      return {
        owner_id: currentUser?.id || null,
        version: workspaceVersion,
        business_name: state.business_name || (websiteUrl ? deriveBusinessName(websiteUrl) : 'Your business'),
        business_type: bizType,
        creator_kind: kind,
        website_url: websiteUrl || '',
        goal: selectedGoal || state.goal || null,
        blocked: Boolean(blocked),
        blocked_reason: blockedReason || '',
        cards: [
          { id: 'what_you_sell', title: sellTitle, hidden: false, is_guess: false, entries: [] },
          { id: 'who_its_for', title: "Who it's for", hidden: true, is_guess: true, entries: [] },
          { id: 'how_you_talk', title: 'How you talk', hidden: true, is_guess: false, entries: [] },
          { id: 'what_makes_you_different', title: 'What makes you different', hidden: false, is_guess: false, entries: [] },
          { id: 'what_people_say', title: 'What people say', hidden: true, is_guess: false, entries: [] },
          { id: 'where_you_sell', title: 'Where you sell and post', hidden: false, is_guess: false, entries: [] },
        ],
        recommendations: [
          {
            kind: 'first_post',
            title: `Write your first post about ${noun}`,
            detail: 'Pick one thing you offer and share who it is for.',
            action: { label: 'Make this post', href: '/today' },
          },
          {
            kind: 'fix',
            title: 'No About story yet',
            detail: 'Add three sentences about who you are and why you make your work.',
            action: { label: 'Add your story', href: '/welcome?edit=1#what_makes_you_different' },
          },
          {
            kind: 'source',
            title: 'Add your Instagram',
            detail: 'Share your handle so posts match where your audience already sees you.',
            action: { label: 'Add Instagram', href: '/welcome?edit=1#where_you_sell' },
          },
        ],
        summary: null,
        completeness: {
          sparse: true,
          reasons: [blocked ? 'site_blocked' : 'no_website_link'],
          gaps: [
            { key: 'offer.focus', question: 'What do you make or offer most?', suggestions: focusChips, multi: true, allow_other: true },
            { key: 'offer.price_range', question: 'What is your usual price range?', suggestions: priceChips, multi: false, allow_other: true },
            {
              key: 'audience.who',
              question: kind === 'books' ? 'Who usually reads your books?' : kind === 'services' ? 'Who do you usually work with?' : 'Who usually buys from you?',
              suggestions: audienceChips,
              multi: true,
              allow_other: true,
            },
            {
              key: 'voice.tone',
              question: 'How do you want your posts to sound?',
              suggestions: ['Warm & story-led', 'Expert & clear', 'Polished & premium', 'Direct & offer-led'],
              // A style default (brand_tone.py), not a fact about the business.
              preselect: ['Warm & story-led'],
              multi: false,
              allow_other: false,
            },
            {
              key: 'story.about',
              question: 'Write one sentence about what makes your work different',
              suggestions: [],
              multi: false,
              allow_other: true,
            },
            {
              key: 'source.extra_link',
              question: 'Add one more link (Instagram, Etsy, Amazon author, or YouTube)',
              suggestions: [],
              multi: false,
              allow_other: true,
            },
          ],
        },
        goal_inference: { goals: [] },
      };
    }

    function renderGoalBanner(container) {
      if (!container || !profileData) return;
      const inferred = Array.isArray(profileData.goal_inference?.goals) ? profileData.goal_inference.goals : [];
      const top = inferred[0] || null;
      const activeGoal = selectedGoal || profileData.goal || (top ? top.goal : null);
      if (!activeGoal && !top) {
        container.hidden = true;
        return;
      }
      selectedGoal = activeGoal;
      container.hidden = false;
      container.textContent = '';

      const line = document.createElement('div');
      line.className = 'wk-goal-line';
      const text = document.createElement('span');
      const goalText = GOAL_LABELS[activeGoal] || activeGoal;
      const evLabel =
        top && top.goal === activeGoal && top.evidence?.[0]?.label ? String(top.evidence[0].label).trim() : '';
      text.textContent = evLabel
        ? `Looks like you want ${goalText} (${evLabel})`
        : `Your focus: ${goalText}`;

      const changeBtn = document.createElement('button');
      changeBtn.type = 'button';
      changeBtn.className = 'wk-btn wk-btn-quiet wk-btn-sm';
      changeBtn.textContent = 'Change';
      changeBtn.setAttribute('aria-expanded', 'false');

      const choices = document.createElement('div');
      choices.className = 'wk-goal-choices';
      choices.hidden = true;

      Object.entries(GOAL_SHORT).forEach(([gKey, gLabel]) => {
        const chip = document.createElement('button');
        chip.type = 'button';
        chip.className = 'wk-chip';
        chip.dataset.goal = gKey;
        chip.textContent = gLabel;
        chip.setAttribute('aria-pressed', gKey === activeGoal ? 'true' : 'false');
        chip.addEventListener('click', async () => {
          selectedGoal = gKey;
          state.goal = gKey;
          writeLocalOnboarding(state, currentUser);
          if (currentUser && profileData) {
            try {
              const r = await fetch('/api/v1/profile/answers', {
                method: 'POST',
                credentials: 'same-origin',
                headers: authHeaders(),
                body: JSON.stringify({
                  answers: [],
                  goal: gKey,
                  expected_owner: currentUser.id,
                  expected_version: workspaceVersion || undefined,
                }),
              });
              if (r.ok) {
                const updated = await r.json();
                profileData = updated;
                workspaceVersion = Number(updated.version || workspaceVersion);
              }
            } catch (_) {}
          } else if (profileData) {
            profileData.goal = gKey;
          }
          renderGoalBanner(document.getElementById('wkGapsGoalBanner'));
          renderGoalBanner(document.getElementById('wkProfileGoalBanner'));
        });
        choices.appendChild(chip);
      });

      changeBtn.addEventListener('click', () => {
        const nextOpen = choices.hidden;
        choices.hidden = !nextOpen;
        changeBtn.setAttribute('aria-expanded', nextOpen ? 'true' : 'false');
      });

      line.append(text, changeBtn);
      container.append(line, choices);
    }

    function renderScanStrip(stripEl) {
      if (!stripEl) return;
      if (!lastScanLines.length) {
        stripEl.hidden = true;
        return;
      }
      stripEl.hidden = false;
      stripEl.textContent = lastScanLines.join(' · ');
    }

    function renderGapsScreen() {
      const list = document.getElementById('wkGapsList');
      const errEl = document.getElementById('wkGapsError');
      if (errEl) errEl.hidden = true;
      renderGoalBanner(document.getElementById('wkGapsGoalBanner'));
      renderScanStrip(document.getElementById('wkGapsScanSummary'));
      renderKindLine('wkGapsKindGuess');
      if (!list) return;
      list.textContent = '';

      const gaps = Array.isArray(profileData?.completeness?.gaps) ? profileData.completeness.gaps : [];
      gaps.forEach((gap, idx) => {
        const block = document.createElement('div');
        block.className = 'wk-gap-block';
        block.dataset.gapKey = gap.key;
        block.dataset.gapMulti = gap.multi ? 'true' : 'false';

        const q = document.createElement('p');
        q.className = 'wk-gap-question';
        q.textContent = gap.question;
        block.appendChild(q);

        const suggestions = Array.isArray(gap.suggestions) ? gap.suggestions : [];
        if (suggestions.length) {
          const row = document.createElement('div');
          row.className = 'wk-chip-row';
          row.setAttribute('role', 'group');
          row.setAttribute('aria-label', gap.question);
          suggestions.forEach((label, sIdx) => {
            const btn = document.createElement('button');
            btn.type = 'button';
            btn.className = 'wk-chip';
            btn.dataset.chipValue = label;
            btn.textContent = label;
            // Pre-select only what we have evidence for (gap.preselect): a channel we found, a
            // style default, or what the seller wrote. Never the first chip by position: for a
            // seller with no website that invented "Products" and "Under $35" (Dec 7).
            const preselected = Array.isArray(gap.preselect) && gap.preselect.includes(label);
            btn.setAttribute('aria-pressed', preselected ? 'true' : 'false');
            btn.addEventListener('click', () => {
              if (!gap.multi) {
                row.querySelectorAll('.wk-chip').forEach((other) => {
                  other.setAttribute('aria-pressed', other === btn ? 'true' : 'false');
                });
              } else {
                const cur = btn.getAttribute('aria-pressed') === 'true';
                btn.setAttribute('aria-pressed', cur ? 'false' : 'true');
              }
            });
            row.appendChild(btn);
          });
          block.appendChild(row);
        }

        if (gap.allow_other) {
          const inputId = `wkGapInput_${idx}`;
          const lbl = document.createElement('label');
          lbl.className = 'wk-hint';
          lbl.htmlFor = inputId;
          lbl.textContent = suggestions.length ? 'Or type your own (optional)' : 'Your answer (optional)';
          const field =
            gap.key === 'story.about'
              ? document.createElement('textarea')
              : document.createElement('input');
          field.id = inputId;
          field.className = gap.key === 'story.about' ? 'wk-textarea' : 'wk-input';
          field.dataset.gapOther = gap.key;
          if (gap.key === 'source.extra_link') {
            field.type = 'text';
            field.inputMode = 'url';
            field.placeholder = 'e.g. instagram.com/yourhandle or youtube.com/@channel';
          } else if (gap.key === 'story.about') {
            field.placeholder = 'e.g. Small-batch prints painted on the Maine coast and signed by hand.';
          } else {
            field.type = 'text';
            field.placeholder = 'Add your own…';
          }
          field.maxLength = gap.key === 'story.about' ? 600 : 240;
          if (typeof gap.prefill === 'string' && gap.prefill.trim()) {
            field.value = gap.prefill.trim().slice(0, field.maxLength);
          }
          block.append(lbl, field);
        }

        list.appendChild(block);
      });
    }

    function collectGapAnswers() {
      const answers = [];
      let extraLink = '';
      document.querySelectorAll('#wkGapsList .wk-gap-block').forEach((block) => {
        const key = block.dataset.gapKey;
        if (!key) return;
        const chosen = [...block.querySelectorAll('.wk-chip[aria-pressed="true"]')]
          .map((el) => el.dataset.chipValue || el.textContent.trim())
          .filter(Boolean);
        const otherInput = block.querySelector('[data-gap-other]');
        const otherVal = otherInput ? String(otherInput.value || '').trim() : '';
        if (key === 'source.extra_link' && otherVal) {
          extraLink = normalizeWorkLink(otherVal) || otherVal;
        }
        if (chosen.length || otherVal) {
          answers.push({ key, values: chosen, value: otherVal });
        }
      });
      return { answers, extraLink };
    }

    function applyAnswersLocally(answers) {
      if (!profileData) return;
      const cardForKey = (k) => {
        if (k.startsWith('offer.') || k.startsWith('books.') || k.startsWith('services.')) return 'what_you_sell';
        if (k.startsWith('audience.')) return 'who_its_for';
        if (k.startsWith('voice.')) return 'how_you_talk';
        if (k.startsWith('story.')) return 'what_makes_you_different';
        if (k.startsWith('proof.')) return 'what_people_say';
        return 'where_you_sell';
      };
      answers.forEach((a) => {
        const combined = [...(a.values || []), a.value || ''].filter(Boolean).join(', ');
        if (!combined) return;
        const cid = cardForKey(a.key);
        const card = (profileData.cards || []).find((c) => c.id === cid);
        if (!card) return;
        card.hidden = false;
        const id = `user-${a.key.replace(/[^a-z0-9]+/gi, '-').toLowerCase()}`;
        const entry = {
          id,
          key: a.key,
          label: a.key.replace(/[._]/g, ' '),
          value: combined,
          source: 'user_input',
          source_url: profileData.website_url || window.location.origin + '/welcome',
          status: 'accepted',
          confidence: 'confirmed',
          seller_edited: true,
        };
        const idx = card.entries.findIndex((e) => e.id === id);
        if (idx >= 0) card.entries[idx] = entry;
        else card.entries.push(entry);
      });
    }

    function safeSourceUrl(entry) {
      const candidate = entry.source_url || entry.url || profileData?.website_url || '';
      if (/^https?:\/\//i.test(candidate)) return candidate;
      return `${window.location.origin}/welcome?edit=1`;
    }

    function shortSourceLabel(urlStr, entry) {
      if (entry.data?.from_pasted_link) return 'From your link';
      if (entry.source === 'user_input') return 'Added by you';
      try {
        const u = new URL(urlStr);
        const p = u.pathname && u.pathname !== '/' ? u.pathname : '';
        return `${u.hostname.replace(/^www\./, '')}${p}`.slice(0, 48);
      } catch (_) {
        return 'Source page';
      }
    }

    async function handleEntryAction(entry, action, editedFields = null) {
      const errEl = document.getElementById('wkProfileError');
      if (errEl) errEl.hidden = true;
      if (currentUser) {
        const ownerAtStart = currentUser.id;
        const body = {
          action,
          expected_owner: ownerAtStart,
          expected_version: workspaceVersion,
        };
        if (editedFields) {
          if (typeof editedFields.value === 'string') body.value = editedFields.value;
          if (typeof editedFields.title === 'string') body.title = editedFields.title;
          if (typeof editedFields.price === 'string') body.price = editedFields.price;
        }
        const resp = await fetch(`/api/v1/profile/entries/${encodeURIComponent(entry.id)}`, {
          method: 'POST',
          credentials: 'same-origin',
          headers: authHeaders(),
          body: JSON.stringify(body),
        });
        if (currentUser?.id !== ownerAtStart) return;
        if (resp.status === 409) {
          const fresh = await fetch('/api/v1/profile', {
            credentials: 'same-origin',
            headers: authHeaders(),
          });
          if (currentUser?.id !== ownerAtStart) return;
          if (fresh.ok) {
            profileData = await fresh.json();
            const freshVer = Number(profileData.version || 0);
            if (Number.isFinite(freshVer) && freshVer > 0) {
              workspaceVersion = freshVer;
            }
            renderProfileScreen();
            if (errEl) {
              errEl.textContent =
                'Your profile changed in another tab. We reloaded it; please apply your change again.';
              errEl.hidden = false;
            }
            return;
          }
        }
        if (!resp.ok) {
          const data = await resp.json().catch(() => ({}));
          if (errEl) {
            errEl.textContent = data.detail || 'Could not save that change. Please try again.';
            errEl.hidden = false;
          }
          return;
        }
        const updated = await resp.json();
        if (currentUser?.id !== ownerAtStart) return;
        profileData = updated;
        workspaceVersion = Number(updated.version || workspaceVersion);
        if (workspaceVersion > 0) {
          window.dispatchEvent(
            new CustomEvent('muse:workspace-version', {
              detail: { owner: ownerAtStart, version: workspaceVersion },
            })
          );
        }
        renderProfileScreen();
      } else {
        // Guest local update (carried across sign-up via muse.signup_handoff.v1)
        (profileData?.cards || []).forEach((card) => {
          const idx = (card.entries || []).findIndex((e) => e.id === entry.id);
          if (idx < 0) return;
          if (action === 'dismiss') {
            card.entries.splice(idx, 1);
            if (
              (card.id === 'what_people_say' || card.id === 'articles_you_wrote' || card.id === 'policies') &&
              !card.entries.length
            ) {
              card.hidden = true;
            }
          } else if (action === 'accept') {
            card.entries[idx].status = 'accepted';
          } else if (action === 'edit' && editedFields) {
            card.entries[idx].status = 'accepted';
            card.entries[idx].seller_edited = true;
            if (typeof editedFields.value === 'string') card.entries[idx].value = editedFields.value;
            if (typeof editedFields.title === 'string') card.entries[idx].title = editedFields.title;
            if (typeof editedFields.price === 'string') card.entries[idx].price = editedFields.price;
          }
        });
        renderProfileScreen();
      }
    }

    // "We think you offer services: <reason>. Change". Opinionated like Explee: the answer arrives
    // chosen, with its evidence; the seller's own choice always wins.
    const KIND_GUESS_WORDS = {
      art: 'art or handmade work',
      books: 'books',
      services: 'services',
      creator: 'content as a creator',
      mix: 'products and services',
    };

    function applyKind(kind) {
      if (!KIND_LABELS[kind]) return;
      state.creator_kind = kind;
      state.business_type = KIND_TO_TYPE[kind];
      if (profileData) {
        profileData.creator_kind = kind;
        profileData.business_type = KIND_TO_TYPE[kind];
      }
      setSelectedKind(kind);
      kindChosenByUser = true;
      kindSource = 'user';
      kindReason = null;
      writeLocalOnboarding(state, currentUser);
      renderKindLine('wkKindGuess');
      renderKindLine('wkGapsKindGuess');
    }

    function renderKindLine(boxId) {
      const box = document.getElementById(boxId);
      if (!box) return;
      box.textContent = '';
      const kind = profileData?.creator_kind || state.creator_kind || null;
      const known = Boolean(kind && KIND_LABELS[kind]);
      box.hidden = false;

      const line = document.createElement('p');
      line.className = 'wk-kind-guess-text';
      const strong = document.createElement('strong');
      if (known) {
        const own = kindSource === 'user' || kindSource === 'saved';
        strong.textContent = `${own ? 'You offer' : 'We think you offer'} ${KIND_GUESS_WORDS[kind]}.`;
        line.appendChild(strong);
        if (kindSource === 'scan' && kindReason?.text) {
          line.append(` ${kindReason.text} `);
          if (/^https?:\/\//i.test(kindReason.source_url || '')) {
            const src = document.createElement('a');
            src.className = 'wk-source-link';
            src.href = kindReason.source_url;
            src.target = '_blank';
            src.rel = 'noopener noreferrer';
            src.textContent = 'See the page';
            line.appendChild(src);
          }
        } else if (kindSource === 'link') {
          line.append(' From your link.');
        } else if (kindSource === 'text') {
          line.append(' From what you wrote.');
        }
      } else {
        strong.textContent = 'What do you offer?';
        line.appendChild(strong);
        line.append(
          profileData?.website_url
            ? " We couldn't tell from your pages. Pick one so your posts fit."
            : ' Pick one so your posts fit.'
        );
      }
      box.appendChild(line);

      const options = document.createElement('div');
      options.className = 'wk-kind-chips wk-kind-guess-options';
      options.setAttribute('role', 'radiogroup');
      options.setAttribute('aria-label', 'What do you offer?');
      options.hidden = known;
      Object.keys(KIND_LABELS).forEach((value) => {
        const label = document.createElement('label');
        label.className = 'wk-kind-chip';
        const input = document.createElement('input');
        input.type = 'radio';
        input.name = `${boxId}Choice`;
        input.value = value;
        input.checked = value === kind;
        input.addEventListener('change', () => applyKind(value));
        const span = document.createElement('span');
        const title = document.createElement('strong');
        title.textContent = KIND_LABELS[value];
        span.appendChild(title);
        label.append(input, span);
        options.appendChild(label);
      });

      if (known) {
        const change = document.createElement('button');
        change.type = 'button';
        change.className = 'wk-btn wk-btn-quiet wk-kind-guess-change';
        change.textContent = 'Change';
        change.setAttribute('aria-expanded', 'false');
        change.addEventListener('click', () => {
          options.hidden = !options.hidden;
          change.setAttribute('aria-expanded', options.hidden ? 'false' : 'true');
        });
        line.append(' ');
        line.appendChild(change);
      }
      box.appendChild(options);
    }

    function renderProfileScreen() {
      const grid = document.getElementById('wkProfileCards');
      const editBanner = document.getElementById('wkEditBanner');
      const guestGate = document.getElementById('wkGuestResearchGate');
      const startMarketBtn = document.getElementById('wkStartMarketBtn');
      const rerunMarketBtn = document.getElementById('wkRerunMarketBtn');
      const toRecsBtn = document.getElementById('wkToRecsBtn');
      const verified = isVerifiedUser(currentUser);
      const research = researchOn();
      const hasSavedMarket = Boolean(researchData?.market_completed_at);
      if (guestGate) guestGate.hidden = !research || verified;
      if (startMarketBtn) {
        startMarketBtn.hidden = !research || !verified;
        startMarketBtn.textContent = hasSavedMarket
          ? 'Continue'
          : 'Find who buys & similar businesses';
      }
      if (rerunMarketBtn) {
        rerunMarketBtn.textContent = hasSavedMarket ? 'Run again (uses 1 run)' : '';
        rerunMarketBtn.hidden = !research || !verified || !hasSavedMarket;
        rerunMarketBtn.disabled = researchBusy;
      }
      if (toRecsBtn) {
        toRecsBtn.classList.toggle('wk-btn-primary', !research);
        toRecsBtn.classList.toggle('wk-btn-outline', research);
      }
      renderGoalBanner(document.getElementById('wkProfileGoalBanner'));
      renderScanStrip(document.getElementById('wkProfileScanSummary'));
      renderKindLine('wkKindGuess');
      renderProfileSummary();
      updateRail(currentScreenName);

      if (editBanner) {
        if (editing) {
          editBanner.hidden = false;
          editBanner.textContent = '';
          const msg = document.createElement('span');
          msg.textContent = `Editing profile for ${profileData?.business_name || state.business_name || 'your business'}. Saving is free.`;
          const back = document.createElement('a');
          back.href = '/';
          back.textContent = 'Back to Home';
          editBanner.append(msg, back);
        } else {
          editBanner.hidden = true;
        }
      }

      if (!grid || !profileData) return;
      grid.textContent = '';

      // Show up to 6 non-hidden cards; What people say is always hidden when empty.
      const visibleCards = (profileData.cards || [])
        .filter((c) => {
          if (c.id === 'what_people_say' && (!c.entries || !c.entries.length)) return false;
          return !c.hidden;
        })
        .slice(0, 6);

      visibleCards.forEach((card) => {
        const sec = document.createElement('section');
        sec.className = 'wk-profile-card';
        sec.id = card.id;
        sec.dataset.cardId = card.id;

        const head = document.createElement('div');
        head.className = 'wk-card-head';
        const title = document.createElement('h2');
        title.className = 'wk-card-title';
        title.textContent = card.title;
        head.appendChild(title);

        if (card.id === 'who_its_for' && card.is_guess) {
          const badge = document.createElement('span');
          badge.className = 'wk-guess-badge';
          badge.textContent = 'A guess from your pages';
          head.appendChild(badge);
        }
        sec.appendChild(head);

        const entries = Array.isArray(card.entries) ? card.entries : [];
        if (!entries.length) {
          const empty = document.createElement('p');
          empty.className = 'wk-empty-card';
          empty.textContent = 'Nothing saved here yet.';
          const fallbackHref = /^https?:\/\//i.test(profileData.website_url || '')
            ? profileData.website_url
            : `${window.location.origin}/welcome?edit=1`;
          const srcA = document.createElement('a');
          srcA.className = 'wk-source-link';
          srcA.href = fallbackHref;
          srcA.target = '_blank';
          srcA.rel = 'noopener noreferrer';
          srcA.textContent = 'Source';
          empty.append(' ', srcA);
          sec.appendChild(empty);
          grid.appendChild(sec);
          return;
        }

        const ul = document.createElement('ul');
        ul.className = 'wk-entry-list';
        entries.forEach((entry) => {
          const li = document.createElement('li');
          li.className = `wk-entry-row${entry.status === 'accepted' ? ' is-accepted' : ''}`;
          li.dataset.entryId = entry.id;
          li.dataset.entryStatus = entry.status || 'proposed';

          const top = document.createElement('div');
          top.className = 'wk-entry-top';
          if (entry.image && /^https?:\/\//i.test(entry.image)) {
            const img = document.createElement('img');
            img.className = 'wk-entry-thumb';
            img.src = entry.image;
            img.alt = entry.title || entry.label || 'Item photo';
            img.loading = 'lazy';
            top.appendChild(img);
          }

          const body = document.createElement('div');
          body.className = 'wk-entry-body';
          const valP = document.createElement('p');
          valP.className = 'wk-entry-value';
          valP.textContent = entry.value || entry.title || '';
          body.appendChild(valP);

          const meta = document.createElement('div');
          meta.className = 'wk-entry-meta';
          const statusSpan = document.createElement('span');
          statusSpan.textContent =
            entry.data?.from_pasted_link
              ? 'From your link (not read)'
              : entry.status === 'accepted'
                ? entry.seller_edited
                  ? 'Edited and confirmed'
                  : 'Confirmed'
                : 'From your pages';
          const srcUrl = safeSourceUrl(entry);
          const srcLink = document.createElement('a');
          srcLink.className = 'wk-source-link';
          srcLink.href = srcUrl;
          srcLink.target = '_blank';
          srcLink.rel = 'noopener noreferrer';
          srcLink.textContent = `Source: ${shortSourceLabel(srcUrl, entry)}`;
          meta.append(statusSpan, srcLink);
          body.appendChild(meta);

          top.appendChild(body);
          li.appendChild(top);

          const actions = document.createElement('div');
          actions.className = 'wk-entry-actions';

          const okBtn = document.createElement('button');
          okBtn.type = 'button';
          okBtn.className = 'wk-btn wk-btn-outline wk-btn-sm';
          okBtn.dataset.entryAction = 'accept';
          okBtn.textContent = entry.status === 'accepted' ? 'Confirmed ✓' : 'Looks right';
          okBtn.addEventListener('click', () => handleEntryAction(entry, 'accept'));

          const editBtn = document.createElement('button');
          editBtn.type = 'button';
          editBtn.className = 'wk-btn wk-btn-quiet wk-btn-sm';
          editBtn.dataset.entryAction = 'edit';
          editBtn.textContent = 'Edit';

          const rmBtn = document.createElement('button');
          rmBtn.type = 'button';
          rmBtn.className = 'wk-btn wk-btn-quiet wk-btn-sm';
          rmBtn.dataset.entryAction = 'dismiss';
          rmBtn.textContent = 'Remove';
          rmBtn.addEventListener('click', () => handleEntryAction(entry, 'dismiss'));

          actions.append(okBtn, editBtn, rmBtn);
          li.appendChild(actions);

          // Inline editor box (hidden until Edit is clicked)
          const editor = document.createElement('div');
          editor.className = 'wk-entry-editor';
          editor.hidden = true;
          const editInput = document.createElement('input');
          editInput.type = 'text';
          editInput.className = 'wk-input';
          editInput.value = entry.value || entry.title || '';
          editInput.setAttribute('aria-label', `Edit ${entry.label || 'entry'}`);
          const editBtns = document.createElement('div');
          editBtns.className = 'wk-entry-actions';
          const saveEditBtn = document.createElement('button');
          saveEditBtn.type = 'button';
          saveEditBtn.className = 'wk-btn wk-btn-primary wk-btn-sm';
          saveEditBtn.textContent = 'Save';
          saveEditBtn.addEventListener('click', () => {
            const nextVal = editInput.value.trim();
            if (!nextVal) return;
            const fields = { value: nextVal };
            if (entry.title) fields.title = nextVal.replace(/\s*\([^)]*\)\s*$/, '').trim() || nextVal;
            handleEntryAction(entry, 'edit', fields);
          });
          const cancelEditBtn = document.createElement('button');
          cancelEditBtn.type = 'button';
          cancelEditBtn.className = 'wk-btn wk-btn-quiet wk-btn-sm';
          cancelEditBtn.textContent = 'Cancel';
          cancelEditBtn.addEventListener('click', () => {
            editor.hidden = true;
          });
          editBtns.append(saveEditBtn, cancelEditBtn);
          editor.append(editInput, editBtns);
          li.appendChild(editor);

          editBtn.addEventListener('click', () => {
            editor.hidden = !editor.hidden;
            if (!editor.hidden) editInput.focus();
          });

          ul.appendChild(li);
        });

        sec.appendChild(ul);
        grid.appendChild(sec);
      });
    }

    // ---- Summary first (Dec 7, Nav: "not as smooth as the Explee experience") ----------------
    // One look at the business and one tap on. "Continue" confirms what we read from the
    // seller's own pages in one save; guesses (inferred, interpretation) stay theirs to check.
    function profileEntryPool(card) {
      if (!card) return [];
      return [
        ...(Array.isArray(card.entries) ? card.entries : []),
        ...(card.main_offer ? [card.main_offer] : []),
        ...(Array.isArray(card.free_resources) ? card.free_resources : []),
      ].filter((e) => e && typeof e === 'object' && e.id);
    }

    function readFactIds() {
      const ids = [];
      (profileData?.cards || []).forEach((card) => {
        profileEntryPool(card).forEach((e) => {
          if ((e.status || 'proposed') === 'proposed' && e.confidence === 'observed' && e.kind !== 'interpretation') {
            ids.push(e.id);
          }
        });
      });
      return [...new Set(ids)];
    }

    async function confirmReadFacts() {
      const ids = readFactIds();
      if (!ids.length || !profileData) return;
      if (!currentUser) {
        // Guest: on this device only, carried across sign-up like the per-card buttons.
        const wanted = new Set(ids);
        (profileData.cards || []).forEach((card) => {
          profileEntryPool(card).forEach((e) => {
            if (wanted.has(e.id)) e.status = 'accepted';
          });
        });
        return;
      }
      const send = (version) =>
        fetch('/api/v1/profile/confirm', {
          method: 'POST',
          credentials: 'same-origin',
          headers: authHeaders(),
          body: JSON.stringify({ entry_ids: ids, expected_owner: currentUser.id, expected_version: version }),
        });
      try {
        let resp = await send(workspaceVersion);
        if (resp.status === 409) {
          // Another tab saved first. The server only flips these read facts from proposed to
          // confirmed, so one retry at its version can't undo the other tab's change.
          const conflict = await resp.json().catch(() => ({}));
          const serverVersion = Number(conflict.server_version);
          if (!Number.isFinite(serverVersion)) return;
          workspaceVersion = serverVersion;
          resp = await send(serverVersion);
        }
        if (!resp.ok) return; // Continue anyway: confirming is a convenience, not a gate.
        const data = await resp.json();
        workspaceVersion = Number(data.version || workspaceVersion);
        profileData = { ...profileData, ...data };
      } catch (_) {
        /* offline or blocked: the seller can still confirm card by card */
      }
    }

    function firstSentence(text, max = 140) {
      const t = String(text || '').replace(/\s+/g, ' ').trim();
      if (!t) return '';
      const m = t.match(/^(.{20,}?[.!?])(\s|$)/);
      const s = m ? m[1] : t;
      return s.length > max ? `${s.slice(0, max - 1).trimEnd()}…` : s;
    }

    function summaryList(values, n = 3) {
      const uniq = [...new Set(values.map((v) => String(v || '').trim()).filter(Boolean))];
      if (!uniq.length) return '';
      const sep = uniq.some((v) => v.includes(' · ')) ? ', ' : ' · ';
      const shown = uniq.slice(0, n).join(sep);
      return uniq.length > n ? `${shown} and ${uniq.length - n} more` : shown;
    }

    function renderProfileSummary() {
      const box = document.getElementById('wkProfileSummary');
      if (!box) return;
      box.textContent = '';
      const cards = Array.isArray(profileData?.cards) ? profileData.cards : [];
      const byId = Object.fromEntries(cards.map((c) => [c.id, c]));
      const live = (card) =>
        card && !card.hidden ? (card.entries || []).filter((e) => e && e.status !== 'dismissed') : [];
      const rows = [];
      const sell = byId.what_you_sell;
      if (sell?.main_offer && sell.main_offer.status !== 'dismissed') {
        rows.push({ label: 'Main offer', text: sell.main_offer.title || sell.main_offer.value, card: 'what_you_sell' });
      }
      const sold = live(sell);
      if (sold.length) {
        rows.push({ label: sell.title || 'What you sell', text: summaryList(sold.map((e) => e.title || e.value)), card: 'what_you_sell' });
      }
      const who = live(byId.who_its_for);
      if (who.length) {
        rows.push({ label: "Who it's for", text: who[0].value || who[0].title, card: 'who_its_for', guess: Boolean(byId.who_its_for.is_guess) });
      }
      const different = live(byId.what_makes_you_different);
      if (different.length) {
        rows.push({ label: 'What makes you different', text: firstSentence(different[0].value), card: 'what_makes_you_different' });
      }
      const quotes = live(byId.what_people_say).filter((e) => String(e.key || '').startsWith('proof.quote'));
      if (quotes.length) {
        rows.push({
          label: 'What people say',
          text: quotes.length === 1 ? '1 quote from your pages' : `${quotes.length} quotes from your pages`,
          card: 'what_people_say',
        });
      }
      const where = live(byId.where_you_sell);
      const whereChannels = where.filter((e) => !String(e.key || '').startsWith('contact.'));
      const whereReach = where.filter((e) => String(e.key || '').startsWith('contact.'));
      if (whereChannels.length) {
        rows.push({
          label: 'Where you sell and post',
          text: summaryList(whereChannels.map((e) => e.value || e.title), 4),
          card: 'where_you_sell',
        });
      }
      if (whereReach.length) {
        rows.push({
          label: 'How people reach you',
          text: summaryList(whereReach.map((e) => e.title || e.value), 2),
          card: 'where_you_sell',
        });
      }
      const talk = live(byId.how_you_talk);
      if (talk.length) {
        rows.push({ label: 'How you sound', text: talk[0].value || talk[0].title, card: 'how_you_talk', guess: Boolean(byId.how_you_talk.is_guess) });
      }

      const shown = rows.filter((r) => String(r.text || '').trim());
      box.hidden = !shown.length;
      if (!shown.length) return;

      const title = document.createElement('h2');
      title.className = 'wk-summary-title';
      title.id = 'wkProfileSummaryTitle';
      const name = String(profileData?.business_name || '').trim();
      title.textContent = name && name !== 'Your business' ? `${name} in one look` : 'Your business in one look';

      const list = document.createElement('dl');
      list.className = 'wk-summary-list';
      const reduceMotion = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
      shown.forEach((row) => {
        const item = document.createElement('div');
        item.className = 'wk-summary-row';
        item.dataset.summaryCard = row.card;
        const dt = document.createElement('dt');
        dt.textContent = row.label;
        const dd = document.createElement('dd');
        const text = document.createElement('span');
        text.className = 'wk-summary-text';
        text.textContent = row.text;
        dd.appendChild(text);
        if (row.guess) {
          const badge = document.createElement('span');
          badge.className = 'wk-guess-badge';
          badge.textContent = 'A guess';
          dd.append(' ', badge);
        }
        const change = document.createElement('button');
        change.type = 'button';
        change.className = 'wk-btn wk-btn-quiet wk-btn-sm wk-summary-change';
        change.textContent = 'Change';
        change.setAttribute('aria-label', `Change ${row.label}`);
        change.addEventListener('click', () => {
          const target = document.getElementById(row.card);
          if (!target) return;
          target.scrollIntoView({ behavior: reduceMotion ? 'auto' : 'smooth', block: 'start' });
          target.querySelector('[data-entry-action="edit"]')?.focus({ preventScroll: true });
        });
        dd.appendChild(change);
        item.append(dt, dd);
        list.appendChild(item);
      });

      box.append(title, list);
    }

    // ---- From what the seller writes (no website) -------------------------------------------
    // Free and deterministic: kind, channels, who it's for and a price from a sentence or two.
    // Everything lands in the gap questions, pre-filled and editable; nothing is invented.
    const DESCRIBE_KIND_WORDS = {
      services: /\b(coach(es|ing)?|consult(ant|ing|ancy)?|fractional|freelanc\w*|agency|therap\w*|counsel\w*|tutor\w*|advis(or|er|ory)|bookkeep\w*|accountant|lawyer|attorney|trainer|photographer|designer|clients?)\b/i,
      books: /\b(author|novel(s|ist)?|books?|poet(ry|s)?|memoir|writer)\b/i,
      art: /\b(paint(s|ing|ings|er)?|prints?|pottery|ceramics?|artist|artwork|illustrat\w*|handmade|jewel(le)?ry|knit\w*|candles?|sculpt\w*|quilt\w*|maker)\b/i,
      creator: /\b(creator|youtuber|podcaster|my (youtube )?channel|my podcast|my newsletter)\b/i,
    };
    const DESCRIBE_CHANNELS = [
      ['Instagram', /\binstagram|\big\b/i],
      ['Facebook', /\bfacebook\b/i],
      ['LinkedIn', /\blinked\s?in\b/i],
      ['YouTube', /\byoutube\b/i],
      ['TikTok', /\btik\s?tok\b/i],
      ['Etsy', /\betsy\b/i],
      ['Pinterest', /\bpinterest\b/i],
      ['Substack', /\bsubstack\b/i],
      ['Newsletter', /\bnewsletter|email list\b/i],
      ['Amazon Author', /\bamazon\b/i],
      ['Goodreads', /\bgoodreads\b/i],
      ['My own website', /\b(my|our) (own )?(web)?site\b/i],
    ];

    function parseDescription(raw) {
      const text = String(raw || '').replace(/\s+/g, ' ').trim().slice(0, 600);
      const hits = Object.entries(DESCRIBE_KIND_WORDS)
        .filter(([, re]) => re.test(text))
        .map(([k]) => k);
      let kind = null;
      if (hits.includes('art') && hits.includes('services')) kind = 'mix';
      else if (hits.length === 1) kind = hits[0];
      else if (hits.length) kind = ['books', 'services', 'art', 'creator'].find((k) => hits.includes(k)) || null;
      const channels = DESCRIBE_CHANNELS.filter(([, re]) => re.test(text)).map(([name]) => name);
      // "for gift buyers", "helping B2B SaaS founders": the first one that names people, not a
      // price ("for $40"), a channel ("on Etsy") or a time ("for 10 years").
      let audience = '';
      for (const m of text.matchAll(/\b(?:for|helping|help|serve|serving|work with|working with)\s+([^.,;!?()]{3,80})/gi)) {
        const candidate = m[1]
          .split(/\s(?:to|who|that|so|with|by|in|on|at|from|through|grow|grows|scale|scales|get|gets|find|build|builds|turn|make|sell|across)\b/i)[0]
          .replace(/^(?:mostly|mainly|usually|people like|the)\s+/i, '')
          .trim()
          .split(' ')
          .slice(0, 6)
          .join(' ');
        if (candidate.length < 3 || /^[$€£\d]/.test(candidate)) continue;
        if (/\b(years?|months?|weeks?|days?|hours?|minutes?)\b/i.test(candidate)) continue;
        if (DESCRIBE_CHANNELS.some(([, re]) => re.test(candidate))) continue;
        audience = candidate;
        break;
      }
      const price = (text.match(/\$\s?\d[\d,.]*(?:\s?(?:-|–|to)\s?\$?\s?\d[\d,.]*)?/) || [''])[0].trim();
      return { text, kind, channels, audience, price };
    }

    // Chips the seller's own words name ("prints" picks "Prints"); evidence, not a guess.
    const CHIP_STOP_WORDS = new Set(['your', 'with', 'from', 'that', 'this', 'some', 'each', 'other', 'items']);
    function chipsNamedIn(text, chips) {
      return chips.filter((chip) => {
        const words = chip.toLowerCase().match(/[a-z]{4,}/g) || [];
        return words.some(
          (w) => !CHIP_STOP_WORDS.has(w) && new RegExp(`\\b${w.replace(/s$/, '')}s?\\b`, 'i').test(text)
        );
      });
    }

    // "$40" picks "$35 to $150"; buckets read from the chip labels themselves.
    function priceChipFor(priceText, chips) {
      const first = String(priceText || '').replace(/,/g, '').match(/\d+(?:\.\d+)?/);
      const amount = first ? Number(first[0]) : NaN;
      if (!Number.isFinite(amount) || amount <= 0) return null;
      const num = (v) => Number(String(v).replace(/,/g, ''));
      return (
        chips.find((chip) => {
          const under = chip.match(/^Under \$([\d,]+)/i);
          if (under) return amount < num(under[1]);
          const range = chip.match(/^\$([\d,]+)\s+to\s+\$([\d,]+)/i);
          if (range) return amount >= num(range[1]) && amount <= num(range[2]);
          const plus = chip.match(/^\$([\d,]+)\+/);
          if (plus) return amount >= num(plus[1]);
          return false;
        }) || null
      );
    }

    function renderRecsScreen() {
      const list = document.getElementById('wkRecsList');
      const guestBox = document.getElementById('wkGuestSaveNote');
      if (guestBox) guestBox.hidden = Boolean(currentUser);
      if (!list) return;
      list.textContent = '';

      const recs = Array.isArray(profileData?.recommendations) ? profileData.recommendations.slice(0, 3) : [];
      recs.forEach((rec, idx) => {
        const card = document.createElement('article');
        card.className = `wk-rec-card${idx === 0 || rec.kind === 'first_post' ? ' is-first-post' : ''}`;
        card.dataset.recKind = rec.kind || 'rec';

        const lbl = document.createElement('span');
        lbl.className = 'wk-rec-label';
        lbl.textContent = REC_LABELS[rec.kind] || 'Next step';

        const title = document.createElement('h2');
        title.className = 'wk-rec-title';
        title.textContent = rec.title || '';

        const detail = document.createElement('p');
        detail.className = 'wk-rec-detail';
        detail.textContent = rec.detail || '';

        const ctaWrap = document.createElement('div');
        ctaWrap.className = 'wk-rec-cta';
        const link = document.createElement('a');
        link.className = `wk-btn ${idx === 0 ? 'wk-btn-primary' : 'wk-btn-outline'}`;
        link.href = rec.action?.href || '/today';
        link.textContent = rec.action?.label || 'Open';
        ctaWrap.appendChild(link);

        card.append(lbl, title, detail, ctaWrap);
        list.appendChild(card);
      });
    }

    async function runProfileScan(rawInput, { extraUrls = [] } = {}) {
      const linkErr = document.getElementById('wkLinkError');
      if (linkErr) linkErr.hidden = true;
      const url = normalizeWorkLink(rawInput);
      const kind = selectedKind();
      const bizType = kind ? KIND_TO_TYPE[kind] : null;

      if (!url) {
        if (linkErr) {
          linkErr.textContent = 'Paste a website, shop link, or @handle to read your pages, or choose "Fill in a few quick details" below.';
          linkErr.hidden = false;
        }
        return;
      }
      noteSetupStarted();

      const linesEl = document.getElementById('wkReadingLines');
      const blockedBox = document.getElementById('wkBlockedBox');
      const blockedLine = document.getElementById('wkBlockedLine');
      const blockedSaved = document.getElementById('wkBlockedSaved');
      if (blockedBox) blockedBox.hidden = true;
      if (blockedSaved) {
        blockedSaved.hidden = true;
        blockedSaved.textContent = '';
      }
      if (linesEl) {
        linesEl.textContent = '';
        ['Checking your link…', 'Looking for public pages…'].forEach((msg) => {
          const li = document.createElement('li');
          li.className = 'is-pending';
          li.textContent = msg;
          linesEl.appendChild(li);
        });
      }
      showScreen('reading');

      try {
        const resp = await fetch('/api/v1/profile/scan', {
          method: 'POST',
          credentials: 'same-origin',
          headers: authHeaders(),
          body: JSON.stringify({
            website_url: url,
            extra_urls: extraUrls,
            business_name: state.business_name || '',
            creator_kind: kind,
            business_type: bizType,
            expected_owner: currentUser?.id || undefined,
            persist: Boolean(currentUser),
          }),
        });

        if (!resp.ok) {
          const errData = await resp.json().catch(() => ({}));
          const reason = errData.detail || "We couldn't read that website automatically.";
          profileData = defaultSparseProfile(url, kind, true, reason);
          if (linesEl) {
            linesEl.textContent = '';
            const li = document.createElement('li');
            li.textContent = reason;
            linesEl.appendChild(li);
          }
          if (blockedLine) blockedLine.textContent = reason;
          if (blockedBox) blockedBox.hidden = false;
          return;
        }

        const data = await resp.json();
        profileData = data;
        workspaceVersion = Number(data.version || workspaceVersion);
        hydrateSavedResearch(data);
        lastScanLines = Array.isArray(data.status_lines) ? data.status_lines : [];

        state.business_name = data.business_name || state.business_name || deriveBusinessName(url);
        state.creator_kind = data.creator_kind || kind;
        state.business_type = data.business_type || KIND_TO_TYPE[state.creator_kind] || bizType;
        if (!kind && data.creator_kind && KIND_LABELS[data.creator_kind]) {
          setSelectedKind(data.creator_kind);
          kindSource = 'scan';
        }
        kindReason = !kind && data.kind_reason && typeof data.kind_reason.text === 'string' ? data.kind_reason : null;
        state.shop_urls = [url];
        writeLocalOnboarding(state, currentUser);

        if (linesEl) {
          linesEl.textContent = '';
          (lastScanLines.length ? lastScanLines : ['Finished reading your pages.']).forEach((line) => {
            const li = document.createElement('li');
            li.textContent = line;
            linesEl.appendChild(li);
          });
        }

        if (data.blocked) {
          const reason =
            data.blocked_reason ||
            "We couldn't read that site automatically. Try another link like your website or your links page, or add your items yourself.";
          if (blockedLine) blockedLine.textContent = reason;
          if (blockedSaved) {
            const whereCard = (Array.isArray(data.cards) ? data.cards : []).find(
              (c) => c && c.id === 'where_you_sell'
            );
            const pastedEntries = (whereCard?.entries || []).filter(
              (e) => e && e.status !== 'dismissed' && e.data?.from_pasted_link
            );
            if (pastedEntries.length) {
              const labels = pastedEntries
                .map((e) => String(e.value || e.label || '').trim())
                .filter(Boolean)
                .join(', ');
              blockedSaved.textContent = `Saved under Where you sell and post: ${labels} (from your link, not read).`;
              blockedSaved.hidden = false;
            } else {
              blockedSaved.hidden = true;
              blockedSaved.textContent = '';
            }
          }
          if (blockedBox) blockedBox.hidden = false;
          return;
        }

        if (data.completeness?.sparse) {
          renderGapsScreen();
          showScreen('gaps');
        } else {
          renderProfileScreen();
          showScreen('profile');
        }
      } catch (_) {
        const reason = "We couldn't reach that site right now.";
        profileData = defaultSparseProfile(url, kind, true, reason);
        if (blockedLine) blockedLine.textContent = reason;
        if (blockedBox) blockedBox.hidden = false;
      }
    }

    async function finishOnboardingForRecs() {
      const errEl = document.getElementById('wkProfileError');
      if (errEl) errEl.hidden = true;
      await confirmReadFacts();
      const kind = profileData?.creator_kind || state.creator_kind || selectedKind();
      const bizType = profileData?.business_type || KIND_TO_TYPE[kind] || 'products';
      const websiteUrl = profileData?.website_url || (state.shop_urls && state.shop_urls[0]) || '';

      state.business_name = profileData?.business_name || state.business_name || 'Your business';
      state.creator_kind = kind;
      state.business_type = bizType;
      state.goal = selectedGoal || profileData?.goal || state.goal || null;
      if (websiteUrl) state.shop_urls = [websiteUrl];
      writeLocalOnboarding(state, currentUser);

      if (!currentUser) {
        saveSignupHandoff({
          from: 'wizard',
          website_url: websiteUrl,
          creator_kind: kind,
          goal: state.goal,
        });
        renderRecsScreen();
        showScreen('recs');
        return;
      }

      const normalizedPrefs = state.preferences && typeof state.preferences === 'object'
        ? JSON.parse(JSON.stringify(state.preferences))
        : undefined;
      if (normalizedPrefs?.taste?.tone === 'collector_gallery') {
        normalizedPrefs.taste.tone = 'polished_premium';
      }
      const btn = document.getElementById('wkToRecsBtn');
      if (btn) btn.disabled = true;
      try {
        const resp = await fetch('/api/v1/onboarding/build', {
          method: 'POST',
          credentials: 'same-origin',
          headers: authHeaders(),
          body: JSON.stringify({
            business_name: state.business_name,
            shop_urls: state.shop_urls || [],
            socials: state.socials || [],
            competitors: state.competitors || [],
            business_type: bizType,
            creator_kind: kind,
            goal: state.goal,
            preferences: normalizedPrefs,
            edit: editing,
            step: 5,
          }),
        });
        if (resp.ok) {
          const built = await resp.json();
          state.completed_at = built.completed_at || state.completed_at || new Date().toISOString();
          writeLocalOnboarding(state, currentUser);
          if (built.workspace && window.museModes?.noteSetup) {
            window.museModes.noteSetup(currentUser.id, built.workspace);
          }
        }
      } catch (_) {
        /* non-blocking: profile entries are already persisted */
      } finally {
        if (btn) btn.disabled = false;
      }
      renderRecsScreen();
      showScreen('recs');
    }

    // Wire Screen 1 controls
    const workLinkInput = document.getElementById('wkWorkLink');
    if (workLinkInput && state.shop_urls?.length) {
      workLinkInput.value = state.shop_urls[0];
    }
    const initialKind = kindFor(state);
    if (initialKind) {
      setSelectedKind(initialKind);
      kindChosenByUser = true;
      kindSource = 'saved';
    }

    document.querySelectorAll('input[name="wkKind"]').forEach((radio) => {
      radio.addEventListener('change', () => {
        kindChosenByUser = true;
        kindSource = 'user';
      });
    });

    workLinkInput?.addEventListener('input', () => {
      if (kindChosenByUser) return;
      const guessed = guessKindFromLink(workLinkInput.value);
      if (guessed) {
        setSelectedKind(guessed);
        kindSource = 'link';
      } else if (kindSource === 'link') {
        // The link changed to one that says nothing: let the scan decide again.
        document.querySelectorAll('input[name="wkKind"]').forEach((r) => { r.checked = false; });
        kindSource = null;
      }
    });

    workLinkInput?.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') {
        e.preventDefault();
        runProfileScan(workLinkInput.value);
      }
    });

    document.getElementById('wkReadPagesBtn')?.addEventListener('click', () => {
      runProfileScan(workLinkInput?.value || '');
    });

    // From what we already know: a signed-in seller's work email usually names their site.
    // Filled in, never read until they press "Read my pages"; free mail and schools are skipped.
    const FREE_MAIL_HOST =
      /^(gmail|googlemail|yahoo|ymail|rocketmail|hotmail|outlook|live|msn|icloud|me|mac|aol|proton|protonmail|pm|gmx|mail|email|yandex|zoho|fastmail|hey|qq|163|126|comcast|verizon|att|sbcglobal|bellsouth|btinternet|web|t-online|orange|free|laposte|libero|rediffmail|naver|daum)\./i;
    function domainFromEmail(email) {
      const parts = String(email || '').toLowerCase().trim().split('@');
      if (parts.length !== 2) return '';
      const host = parts[1].replace(/^mail\./, '');
      if (!/^[a-z0-9-]+(\.[a-z0-9-]+)*\.[a-z]{2,}$/.test(host)) return '';
      if (FREE_MAIL_HOST.test(host) || /\.(edu|gov|mil|ac\.[a-z]{2})$/.test(host)) return '';
      // Reserved names are never a seller's site (RFC 2606/6761).
      if (/\.(test|example|invalid|localhost|local)$/.test(host) || /^example\.(com|org|net)$/.test(host)) return '';
      return host;
    }
    if (workLinkInput && !workLinkInput.value.trim() && !editParam) {
      const knownDomain = domainFromEmail(currentUser?.email);
      if (knownDomain) {
        workLinkInput.value = knownDomain;
        workLinkInput.dataset.fromEmail = 'true';
        const hint = document.getElementById('wkLinkHint');
        if (hint) hint.textContent = 'From your email address. Change it if your work lives somewhere else.';
      }
    }

    // No website: describe the business instead (Dec 7). One filled button per view, so the
    // link field and "Read my pages" step aside while the description box is open.
    const describeBox = document.getElementById('wkDescribeBox');
    const describeText = document.getElementById('wkDescribeText');
    const describeBtn = document.getElementById('wkDescribeBtn');
    const readPagesBtn = document.getElementById('wkReadPagesBtn');
    const skipLinkBtn = document.getElementById('wkSkipLinkBtn');
    const linkField = workLinkInput?.closest('.wk-field');
    const kindHint = document.getElementById('wkKindHint');
    const kindHintForLink = kindHint?.textContent || '';
    const linkTitle = document.getElementById('wkLinkTitle');
    const linkTitleText = linkTitle?.textContent || '';
    const linkSubtitle = document.getElementById('wkLinkSubtitle');
    const linkSubtitleText = linkSubtitle?.textContent || '';

    function setDescribeMode(on) {
      if (describeBox) describeBox.hidden = !on;
      if (linkField) linkField.hidden = on;
      if (readPagesBtn) readPagesBtn.hidden = on;
      if (describeBtn) describeBtn.hidden = !on;
      if (skipLinkBtn) {
        skipLinkBtn.textContent = on ? 'I have a website or shop link' : 'No website? Describe your business instead';
        skipLinkBtn.setAttribute('aria-expanded', on ? 'true' : 'false');
      }
      if (kindHint) {
        kindHint.textContent = on
          ? "Leave it and we'll work it out from what you write, or tap one to choose."
          : kindHintForLink;
      }
      if (linkTitle) linkTitle.textContent = on ? 'Tell us about your business' : linkTitleText;
      if (linkSubtitle) {
        linkSubtitle.textContent = on
          ? 'No website needed. We turn a sentence or two into your profile, and you can change anything.'
          : linkSubtitleText;
      }
      const errEl = document.getElementById('wkLinkError');
      if (errEl) errEl.hidden = true;
      (on ? describeText : workLinkInput)?.focus();
    }

    function buildFromDescription() {
      const errEl = document.getElementById('wkLinkError');
      if (errEl) errEl.hidden = true;
      const parsed = parseDescription(describeText?.value || '');
      // A pasted link is better read than described.
      if (/^(https?:\/\/)?[a-z0-9-]+(\.[a-z0-9-]+)*\.[a-z]{2,}(\/\S*)?$/i.test(parsed.text)) {
        setDescribeMode(false);
        if (workLinkInput) workLinkInput.value = parsed.text;
        runProfileScan(parsed.text);
        return;
      }
      if (parsed.text.length < 12) {
        if (errEl) {
          errEl.textContent = 'Write a sentence or two about what you make or do, and who it is for.';
          errEl.hidden = false;
        }
        describeText?.focus();
        return;
      }
      // Setup starts here for a seller without a website, as it does at "Read my pages".
      noteSetupStarted();
      let kind = selectedKind();
      if (!kind && parsed.kind) {
        kind = parsed.kind;
        setSelectedKind(kind);
        kindSource = 'text';
        state.creator_kind = kind;
        state.business_type = KIND_TO_TYPE[kind];
      }
      profileData = defaultSparseProfile('', kind, false, '');
      const gaps = profileData.completeness.gaps;
      const gapFor = (key) => gaps.find((g) => g.key === key);
      const about = gapFor('story.about');
      if (about) about.prefill = parsed.text;
      const audience = gapFor('audience.who');
      if (audience && parsed.audience) {
        const match = audience.suggestions.find((s) => s.toLowerCase() === parsed.audience.toLowerCase());
        if (match) audience.preselect = [match];
        else audience.prefill = parsed.audience;
      }
      const price = gapFor('offer.price_range');
      if (price && parsed.price) {
        const chip = priceChipFor(parsed.price, price.suggestions);
        if (chip) price.preselect = [chip];
        else price.prefill = parsed.price;
      }
      const focus = gapFor('offer.focus');
      if (focus) {
        const named = chipsNamedIn(parsed.text, focus.suggestions);
        if (named.length) focus.preselect = named;
      }
      if (parsed.channels.length) {
        const toneAt = gaps.findIndex((g) => g.key === 'voice.tone');
        gaps.splice(toneAt < 0 ? gaps.length : toneAt, 0, {
          key: 'channels.active',
          question: 'Where do you sell and post?',
          suggestions: [...new Set([...parsed.channels, 'Instagram', 'My own website', 'Facebook'])],
          preselect: parsed.channels,
          multi: true,
          allow_other: true,
        });
      }
      renderGapsScreen();
      showScreen('gaps');
    }

    skipLinkBtn?.addEventListener('click', () => setDescribeMode(describeBox ? describeBox.hidden : true));
    describeBtn?.addEventListener('click', buildFromDescription);

    // Wire Screen 2 (blocked fallback)
    document.getElementById('wkAddMyselfBtn')?.addEventListener('click', () => {
      if (!profileData) {
        profileData = defaultSparseProfile(workLinkInput?.value || '', selectedKind(), true, '');
      }
      renderGapsScreen();
      showScreen('gaps');
    });

    document.getElementById('wkTryAnotherLinkBtn')?.addEventListener('click', () => {
      showScreen('link');
      workLinkInput?.focus();
    });

    // Wire Screen 3a (gaps + voice helper)
    document.getElementById('wkGapVoiceBtn')?.addEventListener('click', async () => {
      const statusEl = document.getElementById('wkGapVoiceStatus');
      const storyInput = document.querySelector('[data-gap-other="story.about"]');
      const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
      if (SpeechRec) {
        try {
          const rec = new SpeechRec();
          rec.lang = 'en-US';
          rec.interimResults = false;
          if (statusEl) statusEl.textContent = 'Listening… speak one sentence about your work.';
          rec.onresult = (ev) => {
            const transcript = ev.results?.[0]?.[0]?.transcript || '';
            if (storyInput && transcript) storyInput.value = transcript;
            if (statusEl) statusEl.textContent = transcript ? 'Added your sentence above. Edit if needed.' : 'Nothing heard. Try typing one sentence.';
          };
          rec.onerror = () => {
            if (statusEl) statusEl.textContent = 'Microphone unavailable. You can type one sentence above.';
          };
          rec.start();
          return;
        } catch (_) {}
      }
      if (storyInput) storyInput.focus();
      if (statusEl) statusEl.textContent = 'Voice capture is not available in this browser. Type one short sentence above.';
    });

    document.getElementById('wkGapsBackBtn')?.addEventListener('click', () => showScreen('link'));
    document.getElementById('wkGapsSkipBtn')?.addEventListener('click', () => {
      renderProfileScreen();
      showScreen('profile');
    });

    document.getElementById('wkSaveGapsBtn')?.addEventListener('click', async () => {
      const { answers, extraLink } = collectGapAnswers();
      const ownerAtStart = currentUser?.id || null;
      const btn = document.getElementById('wkSaveGapsBtn');
      const errEl = document.getElementById('wkGapsError');
      if (errEl) errEl.hidden = true;
      if (btn) btn.disabled = true;
      try {
        if (ownerAtStart) {
          const resp = await fetch('/api/v1/profile/answers', {
            method: 'POST',
            credentials: 'same-origin',
            headers: authHeaders(),
            body: JSON.stringify({
              answers,
              goal: selectedGoal || undefined,
              expected_owner: ownerAtStart,
              expected_version: workspaceVersion || undefined,
            }),
          });
          if ((currentUser?.id || null) !== ownerAtStart) return;
          if (resp.ok) {
            profileData = await resp.json();
            workspaceVersion = Number(profileData.version || workspaceVersion);
            if (workspaceVersion > 0) {
              window.dispatchEvent(
                new CustomEvent('muse:workspace-version', {
                  detail: { owner: ownerAtStart, version: workspaceVersion },
                })
              );
            }
            hydrateSavedResearch(profileData);
          } else {
            const data = await resp.json().catch(() => ({}));
            if (errEl) {
              errEl.textContent = data.detail || 'Could not save your answers. Please try again.';
              errEl.hidden = false;
            }
            return;
          }
        } else {
          applyAnswersLocally(answers);
        }

        if (extraLink && /^https?:\/\//i.test(extraLink)) {
          try {
            const extraResp = await fetch('/api/v1/profile/scan', {
              method: 'POST',
              credentials: 'same-origin',
              headers: authHeaders(),
              body: JSON.stringify({
                website_url: extraLink,
                business_name: profileData?.business_name || state.business_name || '',
                creator_kind: profileData?.creator_kind || selectedKind(),
                business_type: profileData?.business_type || KIND_TO_TYPE[selectedKind()] || 'products',
                expected_owner: ownerAtStart || undefined,
                expected_version: ownerAtStart && workspaceVersion ? workspaceVersion : undefined,
                persist: Boolean(ownerAtStart),
              }),
            });
            if ((currentUser?.id || null) !== ownerAtStart) return;
            if (extraResp.ok) {
              const extraData = await extraResp.json();
              if ((currentUser?.id || null) !== ownerAtStart) return;
              const nextVer = Number(extraData.version || 0);
              if (ownerAtStart && Number.isFinite(nextVer) && nextVer > workspaceVersion) {
                workspaceVersion = nextVer;
                window.dispatchEvent(
                  new CustomEvent('muse:workspace-version', {
                    detail: { owner: ownerAtStart, version: workspaceVersion },
                  })
                );
              }
              if (extraData.blocked) {
                if (ownerAtStart && profileData) {
                  profileData = {
                    ...profileData,
                    cards: Array.isArray(extraData.cards) ? extraData.cards : profileData.cards,
                    completeness: extraData.completeness || profileData.completeness,
                    recommendations: extraData.recommendations || profileData.recommendations,
                    version: workspaceVersion || profileData.version,
                  };
                }
              } else if (ownerAtStart) {
                const prevUrl = profileData?.website_url || '';
                const prevName = profileData?.business_name || '';
                profileData = {
                  ...extraData,
                  website_url: prevUrl || extraData.website_url,
                  business_name: prevName || extraData.business_name,
                  version: workspaceVersion || Number(extraData.version || 0),
                };
                hydrateSavedResearch(profileData);
              } else if (!profileData || profileData.blocked) {
                profileData = extraData;
                hydrateSavedResearch(profileData);
              } else if (Array.isArray(extraData.cards)) {
                extraData.cards.forEach((extraCard) => {
                  const target = (profileData.cards || []).find((c) => c.id === extraCard.id);
                  if (!target || !Array.isArray(extraCard.entries)) return;
                  const seenIds = new Set((target.entries || []).map((e) => e.id));
                  extraCard.entries.forEach((entry) => {
                    if (entry?.id && !seenIds.has(entry.id)) {
                      target.entries.push(entry);
                      target.hidden = false;
                    }
                  });
                });
              }
            } else if (extraResp.status === 409 && ownerAtStart) {
              const conflict = await extraResp.json().catch(() => ({}));
              const serverVer = Number(conflict.server_version || 0);
              if (Number.isFinite(serverVer) && serverVer > workspaceVersion) {
                workspaceVersion = serverVer;
              }
            }
          } catch (_) {}
        }

        renderProfileScreen();
        showScreen('profile');
      } finally {
        if (btn) btn.disabled = false;
      }
    });

    // Wire Screen 3 (profile cards)
    document.getElementById('wkReadAnotherBtn')?.addEventListener('click', () => {
      showScreen('link');
      workLinkInput?.focus();
    });
    document.getElementById('wkOpenGapsBtn')?.addEventListener('click', () => {
      if (!profileData) {
        profileData = defaultSparseProfile(state.shop_urls?.[0] || '', selectedKind(), false, '');
      }
      renderGapsScreen();
      showScreen('gaps');
    });
    document.getElementById('wkToRecsBtn')?.addEventListener('click', finishOnboardingForRecs);

    // =========================================================================
    // STEP C: RESEARCH RUN UI FOR STEPS 2, 3, AND 4 (CALL 1 & CALL 2)
    // =========================================================================
    const CHANNEL_LABELS = {
      instagram: 'Instagram',
      linkedin: 'LinkedIn',
      pinterest: 'Pinterest',
      email: 'Newsletter',
      google_business: 'Google Business',
      youtube: 'YouTube',
      website: 'Your website',
    };
    const BIZ_TYPE_LABELS = {
      products: 'products',
      services: 'services',
      both: 'products and services',
    };

    function safeHttpHref(raw) {
      return typeof raw === 'string' && /^https?:\/\//i.test(raw.trim()) ? raw.trim() : '';
    }

    let pendingEntrySaves = Promise.resolve();

    function persistProfileEntryAction(entryId, action, fields) {
      if (!isVerifiedUser(currentUser) || !entryId) return Promise.resolve();
      const run = async () => {
        try {
          const resp = await fetch(`/api/v1/profile/entries/${encodeURIComponent(entryId)}`, {
            method: 'POST',
            credentials: 'same-origin',
            headers: authHeaders(),
            body: JSON.stringify({
              action,
              value: fields?.value,
              title: fields?.title,
              expected_owner: currentUser.id,
              expected_version: workspaceVersion || undefined,
            }),
          });
          if (resp.ok) {
            const updated = await resp.json();
            workspaceVersion = Number(updated.version || workspaceVersion);
            profileData = updated;
          }
        } catch (_) {}
      };
      pendingEntrySaves = pendingEntrySaves.then(run, run);
      return pendingEntrySaves;
    }

    // Dec 8: "Right" shows only where the click does something the page needs (picking the
    // audience for the posts). Elsewhere Continue keeps what wasn't fixed or dropped, as on the
    // profile, so a card asks for at most two quiet actions.
    function makeCardActions({
      confirmed,
      onRight,
      onFixSave,
      fixLabel,
      initialValue,
      onNotMe,
      showRight = true,
      rightLabel = 'Right',
      rightDoneLabel = 'Right ✓',
      notMeLabel = 'Not me',
    }) {
      const wrap = document.createElement('div');
      const row = document.createElement('div');
      row.className = 'wk-card-actions';

      const rightBtn = document.createElement('button');
      rightBtn.type = 'button';
      rightBtn.className = `wk-btn wk-btn-outline wk-btn-sm${confirmed ? ' is-confirmed' : ''}`;
      rightBtn.dataset.cardAction = 'right';
      rightBtn.textContent = confirmed ? rightDoneLabel : rightLabel;
      rightBtn.addEventListener('click', () => onRight?.());

      const fixBtn = document.createElement('button');
      fixBtn.type = 'button';
      fixBtn.className = 'wk-btn wk-btn-quiet wk-btn-sm';
      fixBtn.dataset.cardAction = 'fix';
      fixBtn.textContent = 'Fix';

      const notMeBtn = document.createElement('button');
      notMeBtn.type = 'button';
      notMeBtn.className = 'wk-btn wk-btn-quiet wk-btn-sm';
      notMeBtn.dataset.cardAction = 'not_me';
      notMeBtn.textContent = notMeLabel;
      notMeBtn.addEventListener('click', () => onNotMe?.());

      if (showRight) row.append(rightBtn);
      row.append(fixBtn, notMeBtn);
      wrap.appendChild(row);

      const editor = document.createElement('div');
      editor.className = 'wk-entry-editor';
      editor.hidden = true;
      const input = document.createElement('input');
      input.type = 'text';
      input.className = 'wk-input';
      input.value = initialValue || '';
      input.setAttribute('aria-label', fixLabel || 'Edit card');
      const editBtns = document.createElement('div');
      editBtns.className = 'wk-card-actions';
      const saveBtn = document.createElement('button');
      saveBtn.type = 'button';
      saveBtn.className = 'wk-btn wk-btn-outline wk-btn-sm';
      saveBtn.textContent = 'Save fix';
      saveBtn.addEventListener('click', () => {
        const val = input.value.trim();
        if (!val) return;
        editor.hidden = true;
        onFixSave?.(val);
      });
      const cancelBtn = document.createElement('button');
      cancelBtn.type = 'button';
      cancelBtn.className = 'wk-btn wk-btn-quiet wk-btn-sm';
      cancelBtn.textContent = 'Cancel';
      cancelBtn.addEventListener('click', () => {
        editor.hidden = true;
      });
      editBtns.append(saveBtn, cancelBtn);
      editor.append(input, editBtns);
      wrap.appendChild(editor);

      fixBtn.addEventListener('click', () => {
        editor.hidden = !editor.hidden;
        if (!editor.hidden) input.focus();
      });

      return wrap;
    }

    function renderResearchPresets() {
      const wrap = document.getElementById('wkResearchPresets');
      if (!wrap) return;
      wrap.textContent = '';
      const presets = researchData?.presets || {};
      const rows = [];

      // 1. Business type preset (saved seller choice always wins)
      const btPreset = presets.business_type;
      if (btPreset && btPreset.value && safeHttpHref(btPreset.source_url)) {
        const savedWon = kindSource === 'user' || kindSource === 'saved';
        const shownType = savedWon
          ? state.business_type || btPreset.value
          : btPreset.value;
        const typeLabel =
          shownType === 'products' && state.creator_kind === 'art'
            ? 'art or handmade work'
            : BIZ_TYPE_LABELS[shownType] || shownType;
        rows.push({
          key: 'business_type',
          lead: savedWon
            ? `You offer ${typeLabel}.`
            : `We think you offer ${typeLabel}.`,
          reason: savedWon ? 'Keeping your saved choice.' : btPreset.reason,
          sourceUrl: savedWon ? '' : btPreset.source_url,
          options: Object.entries(BIZ_TYPE_LABELS),
          activeValue: shownType,
          onSelect: (val) => {
            state.business_type = val;
            if (val === 'services') applyKind('services');
            else if (val === 'both') applyKind('mix');
            else applyKind('art');
            renderResearchPresets();
          },
        });
      }

      // 2. Goal preset (saved seller goal always wins)
      const gPreset = presets.goal;
      if (gPreset && gPreset.value && safeHttpHref(gPreset.source_url)) {
        const savedGoal = selectedGoal || state.goal;
        const savedWon = Boolean(savedGoal);
        const activeGoalVal = savedGoal || gPreset.value;
        rows.push({
          key: 'goal',
          lead: savedWon
            ? `Your goal: ${GOAL_LABELS[activeGoalVal] || activeGoalVal}.`
            : `Suggested goal: ${GOAL_LABELS[activeGoalVal] || activeGoalVal}.`,
          reason: savedWon ? 'Keeping your saved goal.' : gPreset.reason,
          sourceUrl: savedWon ? '' : gPreset.source_url,
          options: Object.entries(GOAL_LABELS),
          activeValue: activeGoalVal,
          onSelect: (val) => {
            selectedGoal = val;
            state.goal = val;
            writeLocalOnboarding(state, currentUser);
            renderResearchPresets();
          },
        });
      }

      // 3. Main channel preset (only shown when backed by a cited scanned page)
      const chPreset = presets.main_channel;
      if (chPreset && chPreset.value && safeHttpHref(chPreset.source_url)) {
        const savedWon = Boolean(chosenMainChannel);
        const activeCh = chosenMainChannel || chPreset.value;
        rows.push({
          key: 'main_channel',
          lead: savedWon
            ? `Main channel: ${CHANNEL_LABELS[activeCh] || activeCh}.`
            : `Suggested main channel: ${CHANNEL_LABELS[activeCh] || activeCh}.`,
          reason: savedWon ? 'Keeping your chosen channel.' : chPreset.reason,
          sourceUrl: savedWon ? '' : chPreset.source_url,
          options: Object.entries(CHANNEL_LABELS),
          activeValue: activeCh,
          onSelect: (val) => {
            chosenMainChannel = val;
            renderResearchPresets();
          },
        });
      }

      if (!rows.length) {
        wrap.hidden = true;
        return;
      }
      wrap.hidden = false;

      rows.forEach((row) => {
        const card = document.createElement('div');
        card.className = 'wk-preset-row';
        card.dataset.presetKey = row.key;

        const p = document.createElement('p');
        p.className = 'wk-preset-line';
        const strong = document.createElement('strong');
        strong.textContent = row.lead;
        p.appendChild(strong);
        if (row.reason) p.append(` ${row.reason} `);
        const href = safeHttpHref(row.sourceUrl);
        if (href) {
          const a = document.createElement('a');
          a.className = 'wk-source-link';
          a.href = href;
          a.target = '_blank';
          a.rel = 'noopener noreferrer';
          a.textContent = 'See the page';
          p.appendChild(a);
        }

        const choices = document.createElement('div');
        choices.className = 'wk-preset-choices';
        choices.hidden = true;
        row.options.forEach(([val, lbl]) => {
          const chip = document.createElement('button');
          chip.type = 'button';
          chip.className = 'wk-chip';
          chip.dataset.presetValue = val;
          chip.setAttribute('aria-pressed', val === row.activeValue ? 'true' : 'false');
          chip.textContent = lbl;
          chip.addEventListener('click', () => {
            row.onSelect(val);
          });
          choices.appendChild(chip);
        });

        const changeBtn = document.createElement('button');
        changeBtn.type = 'button';
        changeBtn.className = 'wk-btn wk-btn-quiet wk-btn-sm';
        changeBtn.textContent = 'Change';
        changeBtn.setAttribute('aria-expanded', 'false');
        changeBtn.addEventListener('click', () => {
          choices.hidden = !choices.hidden;
          changeBtn.setAttribute('aria-expanded', choices.hidden ? 'false' : 'true');
        });
        p.append(' ', changeBtn);

        card.append(p, choices);
        wrap.appendChild(card);
      });
    }

    function renderMarketScreen() {
      renderResearchPresets();
      const offerWrap = document.getElementById('wkOfferCard');
      const searchWrap = document.getElementById('wkBuyerSearches');
      const simGrid = document.getElementById('wkSimilarGrid');

      if (offerWrap) {
        offerWrap.textContent = '';
        const offer = researchData?.offer;
        if (offer && !offer._dismissed) {
          const card = document.createElement('article');
          card.className = 'wk-offer-card';
          card.dataset.cardId = 'setup-run-offer-summary';
          const h2 = document.createElement('h2');
          h2.className = 'wk-section-title';
          h2.textContent = offer.title || 'Your offer';
          card.appendChild(h2);

          const ul = document.createElement('ul');
          ul.className = 'wk-offer-bullets';
          const titleKey = String(offer.title || '').trim().toLowerCase();
          (offer.bullets || []).forEach((b) => {
            // A bullet repeating the title word for word adds nothing; keep only its source.
            if (String(b?.text || '').trim().toLowerCase() === titleKey) {
              const href = safeHttpHref(b?.source_url);
              if (href && !card.querySelector('.wk-offer-source')) {
                const src = document.createElement('p');
                src.className = 'wk-offer-source';
                const a = document.createElement('a');
                a.className = 'wk-source-link';
                a.href = href;
                a.target = '_blank';
                a.rel = 'noopener noreferrer';
                a.textContent = 'Source';
                src.appendChild(a);
                card.appendChild(src);
              }
              return;
            }
            const li = document.createElement('li');
            li.textContent = `${b.text} `;
            const href = safeHttpHref(b.source_url);
            if (href) {
              const a = document.createElement('a');
              a.className = 'wk-source-link';
              a.href = href;
              a.target = '_blank';
              a.rel = 'noopener noreferrer';
              a.textContent = 'Source';
              li.appendChild(a);
            }
            ul.appendChild(li);
          });
          if (ul.children.length) card.appendChild(ul);

          card.appendChild(
            makeCardActions({
              confirmed: Boolean(offer._accepted),
              showRight: false,
              initialValue: offer.title || '',
              fixLabel: 'Fix offer summary title',
              onRight: () => {
                offer._accepted = true;
                persistProfileEntryAction('setup-run-offer-summary', 'accept');
                renderMarketScreen();
              },
              onFixSave: (nextTitle) => {
                offer.title = nextTitle;
                offer._accepted = true;
                persistProfileEntryAction('setup-run-offer-summary', 'edit', {
                  title: nextTitle,
                  value: nextTitle,
                });
                renderMarketScreen();
              },
              onNotMe: () => {
                offer._dismissed = true;
                persistProfileEntryAction('setup-run-offer-summary', 'dismiss');
                renderMarketScreen();
              },
            })
          );
          offerWrap.appendChild(card);
        }
      }

      if (searchWrap) {
        searchWrap.textContent = '';
        const searches = Array.isArray(researchData?.buyer_searches)
          ? researchData.buyer_searches
          : [];
        if (searches.length) {
          const h2 = document.createElement('h2');
          h2.className = 'wk-section-title';
          h2.textContent = 'How buyers search';
          const pills = document.createElement('div');
          pills.className = 'wk-search-chips';
          searches.forEach((s) => {
            const span = document.createElement('span');
            span.className = 'wk-search-pill';
            span.textContent = s.phrase || '';
            if (s.why) span.title = s.why;
            pills.appendChild(span);
          });
          searchWrap.append(h2, pills);
        }
      }

      if (simGrid) {
        simGrid.textContent = '';
        const similar = (researchData?.similar_businesses || []).filter((s) => !s._dismissed);
        if (!similar.length) {
          const empty = document.createElement('p');
          empty.className = 'wk-empty-card';
          empty.textContent = 'No live similar businesses kept from this check.';
          simGrid.appendChild(empty);
        } else {
          similar.forEach((site) => {
            const card = document.createElement('article');
            card.className = 'wk-similar-card';
            card.dataset.similarId = site.id;

            const head = document.createElement('div');
            head.className = 'wk-similar-head';
            const title = document.createElement('strong');
            title.textContent = site.name || site.domain;
            head.appendChild(title);
            const href = safeHttpHref(site.url);
            if (href) {
              const a = document.createElement('a');
              a.className = 'wk-source-link wk-similar-domain';
              a.href = href;
              a.target = '_blank';
              a.rel = 'noopener noreferrer';
              a.textContent = site.domain || href;
              head.appendChild(a);
            }
            card.appendChild(head);

            if (site.why_similar || site.page_description) {
              const p = document.createElement('p');
              p.className = 'wk-entry-value';
              p.textContent = site.why_similar || site.page_description;
              card.appendChild(p);
            }

            const isVerifiedSite = site.verified !== false;
            if (typeof site._watch !== 'boolean') site._watch = isVerifiedSite;
            const watchLabel = document.createElement('label');
            watchLabel.className = 'wk-watch-toggle';
            const watchInput = document.createElement('input');
            watchInput.type = 'checkbox';
            watchInput.checked = Boolean(site._watch);
            watchInput.dataset.watchSimilar = site.id || site.domain || '';
            watchInput.addEventListener('change', () => {
              site._watch = watchInput.checked;
            });
            const watchText = document.createElement('span');
            watchText.textContent = 'Watch for changes (free)';
            watchLabel.append(watchInput, watchText);
            card.appendChild(watchLabel);

            if (!isVerifiedSite) {
              const whyUnverified = document.createElement('p');
              whyUnverified.className = 'wk-watch-unverified';
              whyUnverified.textContent =
                site.unverified_reason ||
                'We could not check this website automatically, so it starts unchecked.';
              card.appendChild(whyUnverified);
            }

            card.appendChild(
              makeCardActions({
                confirmed: Boolean(site._accepted),
                showRight: false,
                notMeLabel: 'Not similar',
                initialValue: site.why_similar || site.name || '',
                fixLabel: `Fix note for ${site.name || site.domain}`,
                onRight: () => {
                  site._accepted = true;
                  renderMarketScreen();
                },
                onFixSave: (nextNote) => {
                  site.why_similar = nextNote;
                  site._accepted = true;
                  renderMarketScreen();
                },
                onNotMe: () => {
                  site._dismissed = true;
                  renderMarketScreen();
                },
              })
            );
            simGrid.appendChild(card);
          });
        }
      }
      updateRail(currentScreenName);
    }

    function renderAudiencesScreen() {
      const grid = document.getElementById('wkAudiencesGrid');
      const startPostsBtn = document.getElementById('wkStartPostsBtn');
      const rerunPostsBtn = document.getElementById('wkRerunPostsBtn');
      if (!grid) return;
      grid.textContent = '';

      const activeAuds = (researchData?.audiences || []).filter((a) => !a._dismissed);
      if (activeAuds.length && !activeAuds.some((a) => a.id === selectedAudienceId)) {
        selectedAudienceId = activeAuds[0].id;
      }
      const hasSavedPosts = Boolean(postsData?.posts_completed_at && postsData?.drafts?.length);
      if (startPostsBtn) {
        startPostsBtn.disabled = !activeAuds.length || researchBusy;
        startPostsBtn.textContent = hasSavedPosts ? 'Continue' : 'Write my first 3 posts';
      }
      if (rerunPostsBtn) {
        rerunPostsBtn.textContent = hasSavedPosts ? 'Run again (uses 1 run)' : '';
        rerunPostsBtn.hidden = !researchOn() || !isVerifiedUser(currentUser) || !hasSavedPosts;
        rerunPostsBtn.disabled = !activeAuds.length || researchBusy;
      }

      if (!activeAuds.length) {
        const empty = document.createElement('p');
        empty.className = 'wk-empty-card';
        empty.textContent = 'Keep at least one audience active so we know who to write for.';
        grid.appendChild(empty);
        return;
      }

      activeAuds.forEach((aud) => {
        const selected = aud.id === selectedAudienceId;
        const card = document.createElement('article');
        card.className = `wk-audience-card${selected ? ' is-selected' : ''}`;
        card.dataset.audienceId = aud.id;

        const head = document.createElement('div');
        head.className = 'wk-similar-head';
        const h2 = document.createElement('h2');
        h2.className = 'wk-section-title';
        h2.style.margin = '0';
        h2.textContent = aud.name;
        head.appendChild(h2);
        if (selected) {
          const pill = document.createElement('span');
          pill.className = 'wk-status-pill';
          pill.textContent = 'Selected for posts';
          head.appendChild(pill);
        }
        card.appendChild(head);

        const makeP = document.createElement('p');
        makeP.className = 'wk-entry-value';
        const makeLbl = document.createElement('strong');
        makeLbl.textContent = 'What to make: ';
        makeP.append(makeLbl, aud.what_to_make || '');
        card.appendChild(makeP);

        const buyP = document.createElement('p');
        buyP.className = 'wk-entry-value';
        const buyLbl = document.createElement('strong');
        buyLbl.textContent = 'Why they buy: ';
        buyP.append(buyLbl, aud.why_they_buy || '');
        card.appendChild(buyP);

        if (Array.isArray(aud.fit_signs) && aud.fit_signs.length) {
          const ul = document.createElement('ul');
          ul.className = 'wk-fit-signs';
          aud.fit_signs.slice(0, 3).forEach((sign) => {
            const li = document.createElement('li');
            li.textContent = sign;
            ul.appendChild(li);
          });
          card.appendChild(ul);
        }

        const metaP = document.createElement('p');
        metaP.className = 'wk-entry-meta';
        if (aud.where_they_are) metaP.append(`Where they are: ${aud.where_they_are}`);
        if (Array.isArray(aud.example_types) && aud.example_types.length) {
          metaP.append(` · Types: ${aud.example_types.join(', ')}`);
        }
        const href = safeHttpHref(aud.source_url);
        if (href) {
          const a = document.createElement('a');
          a.className = 'wk-source-link';
          a.href = href;
          a.target = '_blank';
          a.rel = 'noopener noreferrer';
          a.textContent = 'Source';
          metaP.append(' · ', a);
        }
        card.appendChild(metaP);

        card.appendChild(
          makeCardActions({
            confirmed: Boolean(aud._accepted || selected),
            rightLabel: 'Use this one',
            rightDoneLabel: 'Using this one ✓',
            initialValue: aud.name || '',
            fixLabel: `Fix audience ${aud.name}`,
            onRight: () => {
              selectedAudienceId = aud.id;
              aud._accepted = true;
              persistProfileEntryAction(aud.id, 'accept');
              renderAudiencesScreen();
            },
            onFixSave: (nextName) => {
              aud.name = nextName;
              aud._accepted = true;
              selectedAudienceId = aud.id;
              persistProfileEntryAction(aud.id, 'edit', {
                title: nextName,
                value: `${nextName}: ${aud.why_they_buy || ''}`,
              });
              renderAudiencesScreen();
            },
            onNotMe: () => {
              aud._dismissed = true;
              if (selectedAudienceId === aud.id) selectedAudienceId = null;
              persistProfileEntryAction(aud.id, 'dismiss');
              renderAudiencesScreen();
            },
          })
        );
        grid.appendChild(card);
      });
      updateRail(currentScreenName);
    }

    function copyDraftText(draft, btn) {
      const fullText = [draft.hook, '', draft.caption, '', draft.cta].filter(Boolean).join('\n');
      const done = () => {
        btn.textContent = 'Copied ✓';
        setTimeout(() => {
          btn.textContent = 'Copy';
        }, 2000);
      };
      if (navigator.clipboard?.writeText) {
        navigator.clipboard.writeText(fullText).then(done).catch(done);
      } else {
        done();
      }
    }

    function downloadDraftText(draft) {
      const fullText = [
        draft.hook,
        '',
        draft.caption,
        '',
        draft.cta,
        '',
        `Why this post: ${draft.why_this_post || ''}`,
      ].join('\n');
      const blob = new Blob([fullText], { type: 'text/plain;charset=utf-8' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `${draft.id || 'first-post'}.txt`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    }

    async function markDraftPosted(draft, btn) {
      if (!isVerifiedUser(currentUser) || !draft?.id) return;
      const errEl = document.getElementById('wkPostsError');
      if (errEl) errEl.hidden = true;
      btn.disabled = true;
      try {
        const resp = await fetch(`/api/v1/setup/posts/${encodeURIComponent(draft.id)}/posted`, {
          method: 'POST',
          credentials: 'same-origin',
          headers: authHeaders(),
          body: JSON.stringify({
            expected_owner: currentUser.id,
            expected_version: workspaceVersion || undefined,
          }),
        });
        const data = await resp.json().catch(() => ({}));
        if (!resp.ok) {
          if (errEl) {
            errEl.textContent = data.detail || 'Could not save posted status right now.';
            errEl.hidden = false;
          }
          btn.disabled = false;
          return;
        }
        workspaceVersion = Number(data.version || workspaceVersion);
        draft.posted = true;
        draft.posted_at = data.posted_at || new Date().toISOString();
        const nextText = document.getElementById('wkPostsNextText');
        if (nextText && data.what_happens_next) nextText.textContent = data.what_happens_next;
        renderPostsScreen();
      } catch (_) {
        btn.disabled = false;
      }
    }

    function renderPostsScreen() {
      const list = document.getElementById('wkPostsList');
      const nextBanner = document.getElementById('wkPostsNextBanner');
      const nextText = document.getElementById('wkPostsNextText');
      if (!list) return;
      list.textContent = '';

      const drafts = Array.isArray(postsData?.drafts) ? postsData.drafts : [];
      const title = document.getElementById('wkPostsTitle');
      if (title) {
        title.textContent = drafts.length === 1
          ? 'Your first post'
          : drafts.length ? `Your first ${drafts.length} posts` : 'Your first posts';
      }
      if (nextBanner) nextBanner.hidden = !drafts.length;
      if (nextText && postsData?.what_happens_next) {
        nextText.textContent = postsData.what_happens_next;
      }
      const openCreateBtn = document.getElementById('wkPostsOpenCreateBtn');
      if (openCreateBtn) {
        const nextUnposted = drafts.find((d) => d && d.id && !d.posted) || drafts.find((d) => d && d.id);
        openCreateBtn.href = nextUnposted
          ? `/today?from=setup&post=${encodeURIComponent(nextUnposted.id)}`
          : '/today';
      }

      drafts.forEach((draft, idx) => {
        const card = document.createElement('article');
        card.className = 'wk-post-card';
        card.dataset.postId = draft.id;

        const metaRow = document.createElement('div');
        metaRow.className = 'wk-similar-head';
        const badge = document.createElement('span');
        badge.className = 'wk-status-pill';
        badge.textContent = `Draft ${idx + 1} · ${draft.structure_name || draft.channel}`;
        metaRow.appendChild(badge);
        if (draft.offer_ref) {
          const refSpan = document.createElement('span');
          refSpan.className = 'wk-similar-domain';
          refSpan.textContent = draft.offer_ref;
          metaRow.appendChild(refSpan);
        }
        card.appendChild(metaRow);

        const photoHref = safeHttpHref(draft.photo_url);
        if (photoHref) {
          const media = document.createElement('div');
          media.className = 'wk-post-media';
          const img = document.createElement('img');
          img.src = photoHref;
          img.alt = draft.photo_alt || draft.offer_ref || 'Your photo';
          img.loading = 'lazy';
          media.appendChild(img);
          card.appendChild(media);
        }

        const hookEl = document.createElement('h2');
        hookEl.className = 'wk-post-hook';
        hookEl.textContent = draft.hook || '';
        const capEl = document.createElement('p');
        capEl.className = 'wk-post-caption';
        capEl.textContent = draft.caption || '';
        const ctaEl = document.createElement('p');
        ctaEl.className = 'wk-post-cta';
        ctaEl.textContent = draft.cta || '';
        const whyEl = document.createElement('p');
        whyEl.className = 'wk-post-why';
        const whyStrong = document.createElement('strong');
        whyStrong.textContent = 'Why this post: ';
        whyEl.append(whyStrong, draft.why_this_post || '');

        const actions = document.createElement('div');
        actions.className = 'wk-card-actions';

        const copyBtn = document.createElement('button');
        copyBtn.type = 'button';
        copyBtn.className = 'wk-btn wk-btn-outline wk-btn-sm';
        copyBtn.dataset.postAction = 'copy';
        copyBtn.textContent = 'Copy';
        copyBtn.addEventListener('click', () => copyDraftText(draft, copyBtn));

        const dlBtn = document.createElement('button');
        dlBtn.type = 'button';
        dlBtn.className = 'wk-btn wk-btn-outline wk-btn-sm';
        dlBtn.dataset.postAction = 'download';
        dlBtn.textContent = 'Download';
        dlBtn.addEventListener('click', () => downloadDraftText(draft));

        const postedBtn = document.createElement('button');
        postedBtn.type = 'button';
        postedBtn.className = `wk-btn wk-btn-outline wk-btn-sm${draft.posted ? ' is-confirmed' : ''}`;
        postedBtn.dataset.postAction = 'posted';
        postedBtn.textContent = draft.posted ? 'Posted ✓' : 'I posted this';
        postedBtn.disabled = Boolean(draft.posted);
        postedBtn.addEventListener('click', () => markDraftPosted(draft, postedBtn));

        const editInCreateLink = document.createElement('a');
        editInCreateLink.className = 'wk-btn wk-btn-outline wk-btn-sm';
        editInCreateLink.dataset.postAction = 'edit_in_create';
        editInCreateLink.href = `/today?from=setup&post=${encodeURIComponent(draft.id)}`;
        editInCreateLink.textContent = 'Edit in Create';

        actions.append(editInCreateLink, copyBtn, dlBtn, postedBtn);
        card.append(hookEl, capEl, ctaEl, whyEl, actions);
        list.appendChild(card);
      });
      renderPostsFeedbackCard(drafts);
      updateRail(currentScreenName);
    }

    async function saveSetupFeedback(patch) {
      if (!isVerifiedUser(currentUser)) return;
      const statusEl = document.getElementById('wkFeedbackStatus');
      const prev = postsData?.feedback && typeof postsData.feedback === 'object' ? postsData.feedback : {};
      const nextLocal = { ...prev, ...patch };
      if (postsData) postsData.feedback = nextLocal;
      renderPostsFeedbackCard(postsData?.drafts || []);
      try {
        const resp = await fetch('/api/v1/setup/feedback', {
          method: 'POST',
          credentials: 'same-origin',
          headers: authHeaders(),
          body: JSON.stringify({
            profile_right: nextLocal.profile_right || undefined,
            post_as_is: nextLocal.post_as_is || undefined,
            started_at: setupStartedAt || undefined,
            expected_owner: currentUser.id,
            expected_version: workspaceVersion || undefined,
          }),
        });
        const data = await resp.json().catch(() => ({}));
        if (resp.ok && data.feedback) {
          workspaceVersion = Number(data.version || workspaceVersion);
          if (postsData) postsData.feedback = data.feedback;
          renderPostsFeedbackCard(postsData?.drafts || [], 'Saved. Thanks for telling us.');
          trackEvent('setup_feedback', {
            profile_right: data.feedback.profile_right || null,
            post_as_is: data.feedback.post_as_is || null,
          });
        } else if (statusEl) {
          statusEl.textContent = data.detail || 'Could not save your answer right now.';
          statusEl.hidden = false;
        }
      } catch (_) {
        if (statusEl) {
          statusEl.textContent = 'Could not save your answer right now.';
          statusEl.hidden = false;
        }
      }
    }

    function renderPostsFeedbackCard(drafts, statusMsg = '') {
      const box = document.getElementById('wkPostsFeedbackCard');
      if (!box) return;
      if (!drafts.length || !isVerifiedUser(currentUser)) {
        box.hidden = true;
        box.textContent = '';
        return;
      }
      box.hidden = false;
      box.textContent = '';
      const fb = postsData?.feedback && typeof postsData.feedback === 'object' ? postsData.feedback : {};
      const questions = [
        {
          field: 'profile_right',
          label: 'Is this right about you?',
          options: [
            ['yes', 'Yes'],
            ['mostly', 'Mostly'],
            ['no', 'No'],
          ],
        },
        {
          field: 'post_as_is',
          label: 'Would you post this as-is?',
          options: [
            ['yes', 'Yes'],
            ['with_edits', 'With a few edits'],
            ['no', 'No'],
          ],
        },
      ];
      questions.forEach((q) => {
        const wrap = document.createElement('div');
        wrap.className = 'wk-feedback-q';
        wrap.dataset.feedbackField = q.field;
        const lbl = document.createElement('span');
        lbl.className = 'wk-feedback-label';
        lbl.textContent = q.label;
        const row = document.createElement('div');
        row.className = 'wk-feedback-opts';
        row.setAttribute('role', 'group');
        row.setAttribute('aria-label', q.label);
        q.options.forEach(([val, text]) => {
          const btn = document.createElement('button');
          btn.type = 'button';
          btn.className = 'wk-feedback-opt';
          btn.dataset.feedbackQuestion = q.field;
          btn.dataset.feedbackValue = val;
          btn.setAttribute('aria-pressed', fb[q.field] === val ? 'true' : 'false');
          btn.textContent = text;
          btn.addEventListener('click', () => saveSetupFeedback({ [q.field]: val }));
          row.appendChild(btn);
        });
        wrap.append(lbl, row);
        box.appendChild(wrap);
      });
      const st = document.createElement('p');
      st.id = 'wkFeedbackStatus';
      st.className = 'wk-feedback-status';
      st.setAttribute('role', 'status');
      st.setAttribute('aria-live', 'polite');
      const msg = statusMsg || (fb.answered_at ? 'Saved. Thanks for telling us.' : '');
      st.textContent = msg;
      st.hidden = !msg;
      box.appendChild(st);
    }

    async function startStep2(verifiedAccount, { rerun = false } = {}) {
      if (!researchOn()) return null;
      const targetUser = verifiedAccount || currentUser || window.museAccount?.current?.() || null;
      if (!isVerifiedUser(targetUser)) {
        saveSignupHandoff({
          from: 'wizard',
          website_url: profileData?.website_url || state.shop_urls?.[0] || '',
          creator_kind: profileData?.creator_kind || selectedKind(),
          goal: selectedGoal || state.goal || null,
        });
        window.museAccount?.open?.(
          'signup',
          'Create your free account to see who buys from you and your first posts.'
        );
        return null;
      }
      currentUser = targetUser;
      if (!rerun && researchData?.market_completed_at) {
        const errEl = document.getElementById('wkMarketError');
        if (errEl) errEl.hidden = true;
        renderMarketScreen();
        showScreen('market');
        return researchData;
      }
      if (researchBusy) return null;
      researchBusy = true;

      const errEl = document.getElementById('wkMarketError');
      const busyLogs = document.getElementById('wkMarketBusyLogs');
      if (errEl) errEl.hidden = true;
      railLogs = ['Checking your saved profile…', 'Finding similar websites and who buys…'];
      showScreen('market');
      if (busyLogs) {
        busyLogs.hidden = false;
        busyLogs.textContent = '';
        railLogs.forEach((line) => {
          const li = document.createElement('li');
          li.className = 'is-pending';
          li.textContent = line;
          busyLogs.appendChild(li);
        });
      }

      try {
        await pendingEntrySaves;
        const step1Entries = [];
        if (Array.isArray(profileData?.cards)) {
          profileData.cards.forEach((card) => {
            (card.entries || []).forEach((e) => {
              if (e && e.id && e.status !== 'dismissed') step1Entries.push(e);
            });
          });
        }
        const resp = await fetch('/api/v1/setup/market', {
          method: 'POST',
          credentials: 'same-origin',
          headers: authHeaders(),
          body: JSON.stringify({
            website_url: profileData?.website_url || state.shop_urls?.[0] || '',
            business_name: profileData?.business_name || state.business_name || '',
            entries: step1Entries.length ? step1Entries : undefined,
            rerun: Boolean(rerun),
            expected_owner: currentUser.id,
            expected_version: workspaceVersion || undefined,
          }),
        });
        const data = await resp.json().catch(() => ({}));
        if (!resp.ok) {
          if (busyLogs) busyLogs.hidden = true;
          if (researchData) renderMarketScreen();
          if (errEl) {
            errEl.textContent = data.detail || 'We could not finish researching your business just now. Please try again.';
            errEl.hidden = false;
          }
          return null;
        }
        const similarList = Array.isArray(data.similar_businesses)
          ? data.similar_businesses.map((s) => (s && typeof s === 'object' ? { ...s } : s))
          : [];
        syncSimilarWatchFlags(similarList, { isRevisit: false });
        researchData = {
          ...data,
          similar_businesses: similarList,
          market_completed_at: data.market_completed_at || new Date().toISOString(),
        };
        workspaceVersion = Number(data.version || workspaceVersion);
        railLogs = Array.isArray(data.log) ? data.log : [];
        if (busyLogs) busyLogs.hidden = true;
        renderMarketScreen();
        return data;
      } catch (_) {
        if (busyLogs) busyLogs.hidden = true;
        if (researchData) renderMarketScreen();
        if (errEl) {
          errEl.textContent = 'We could not finish researching your business right now. Please try again.';
          errEl.hidden = false;
        }
        return null;
      } finally {
        researchBusy = false;
        updateRail(currentScreenName);
      }
    }

    async function startStep4Posts({ rerun = false } = {}) {
      if (!isVerifiedUser(currentUser)) return null;
      if (!rerun && postsData?.posts_completed_at && postsData?.drafts?.length) {
        const errEl = document.getElementById('wkPostsError');
        if (errEl) errEl.hidden = true;
        renderPostsScreen();
        showScreen('posts');
        return postsData;
      }
      if (researchBusy) return null;
      researchBusy = true;
      const errEl = document.getElementById('wkPostsError');
      const retryBox = document.getElementById('wkPostsRetryBox');
      const busyLogs = document.getElementById('wkPostsBusyLogs');
      if (errEl) errEl.hidden = true;
      if (retryBox) retryBox.hidden = true;
      railLogs = ['Picking your channel playbook…', 'Drafting your first 3 posts…'];
      showScreen('posts');
      if (busyLogs) {
        busyLogs.hidden = false;
        busyLogs.textContent = '';
        railLogs.forEach((line) => {
          const li = document.createElement('li');
          li.className = 'is-pending';
          li.textContent = line;
          busyLogs.appendChild(li);
        });
      }

      async function completeSetupOnServer(fallbackIso, serverCompleted = false, serverVer = null) {
        if (Number.isFinite(Number(serverVer)) && Number(serverVer) > workspaceVersion) {
          workspaceVersion = Number(serverVer);
        }
        if (serverCompleted) {
          if (!state.completed_at) state.completed_at = fallbackIso;
          writeLocalOnboarding(state, currentUser);
          window.museModes?.noteSetup?.(currentUser.id, { document: { onboarding: state } });
          if (currentUser?.id && Number.isFinite(workspaceVersion) && workspaceVersion > 0) {
            window.dispatchEvent(
              new CustomEvent('muse:workspace-version', {
                detail: { owner: currentUser.id, version: workspaceVersion },
              })
            );
          }
          renderStarterPanel();
          return;
        }
        if (!state.completed_at && isVerifiedUser(currentUser)) {
          const kind = selectedKind();
          const bizType = state.business_type || KIND_TO_TYPE[kind] || 'products';
          const bizName =
            state.business_name ||
            profileData?.business_name ||
            deriveBusinessName(state.shop_urls?.[0] || '') ||
            'My business';
          try {
            const buildResp = await fetch('/api/v1/onboarding/build', {
              method: 'POST',
              credentials: 'same-origin',
              headers: authHeaders(),
              body: JSON.stringify({
                business_name: bizName,
                shop_urls: state.shop_urls || [],
                socials: state.socials || [],
                competitors: state.competitors || [],
                business_type: bizType,
                creator_kind: kind,
                goal: selectedGoal || state.goal || null,
                edit: false,
                step: 5,
              }),
            });
            if (buildResp.ok) {
              const built = await buildResp.json().catch(() => ({}));
              state.completed_at = built.completed_at || fallbackIso;
              if (Number.isFinite(Number(built.workspace?.version))) {
                workspaceVersion = Number(built.workspace.version);
              }
              if (built.workspace && window.museModes?.noteSetup) {
                window.museModes.noteSetup(currentUser.id, built.workspace);
              }
              if (currentUser?.id && Number.isFinite(workspaceVersion) && workspaceVersion > 0) {
                window.dispatchEvent(
                  new CustomEvent('muse:workspace-version', {
                    detail: { owner: currentUser.id, version: workspaceVersion },
                  })
                );
              }
            }
          } catch (_) {
            /* non-blocking */
          }
          if (!state.completed_at) state.completed_at = fallbackIso;
          writeLocalOnboarding(state, currentUser);
          renderStarterPanel();
        }
      }

      try {
        await pendingEntrySaves;
        const resp = await fetch('/api/v1/setup/posts', {
          method: 'POST',
          credentials: 'same-origin',
          headers: authHeaders(),
          body: JSON.stringify({
            audience_id: selectedAudienceId || undefined,
            channel: chosenMainChannel || undefined,
            goal: selectedGoal || state.goal || undefined,
            rerun: Boolean(rerun),
            expected_owner: currentUser.id,
            expected_version: workspaceVersion || undefined,
          }),
        });
        const data = await resp.json().catch(() => ({}));
        if (!resp.ok) {
          if (busyLogs) busyLogs.hidden = true;
          if (!rerun) {
            await completeSetupOnServer(
              new Date().toISOString(),
              Boolean(data.setup_completed),
              data.version
            );
          }
          if (postsData) renderPostsScreen();
          if (errEl) {
            errEl.textContent = data.detail || 'We could not draft your first posts right now. Please try again.';
            errEl.hidden = false;
          }
          if (retryBox) {
            retryBox.hidden = false;
            retryBox.dataset.rerun = rerun ? '1' : '0';
          }
          return null;
        }
        postsData = {
          ...data,
          posts_completed_at: data.posts_completed_at || new Date().toISOString(),
        };
        workspaceVersion = Number(data.version || workspaceVersion);
        await completeSetupOnServer(postsData.posts_completed_at, false, workspaceVersion);
        railLogs = Array.isArray(data.log) ? data.log : [];
        if (busyLogs) busyLogs.hidden = true;
        if (retryBox) retryBox.hidden = true;
        if (!rerun) {
          // Timed from the first setup start only. Step 2's finish is later than the start, so
          // using it made a slow setup look fast.
          trackEvent('setup_completed', {
            minutes: setupMinutesBucket(setupStartedAt, postsData.posts_completed_at),
          });
        }
        renderPostsScreen();
        return data;
      } catch (_) {
        if (busyLogs) busyLogs.hidden = true;
        if (!rerun) {
          await completeSetupOnServer(new Date().toISOString(), false, null);
        }
        if (postsData) renderPostsScreen();
        if (errEl) {
          errEl.textContent = 'We could not draft your first posts right now. Please try again.';
          errEl.hidden = false;
        }
        if (retryBox) {
          retryBox.hidden = false;
          retryBox.dataset.rerun = rerun ? '1' : '0';
        }
        return null;
      } finally {
        researchBusy = false;
        updateRail(currentScreenName);
      }
    }

    document.getElementById('wkPostsTryAgainBtn')?.addEventListener('click', () => {
      const box = document.getElementById('wkPostsRetryBox');
      startStep4Posts({ rerun: box?.dataset?.rerun === '1' });
    });

    // Clear hook for Claude's sign-up carry-over (setup_runs + email code):
    // once the account is verified, call window.museSetupResearch.startStep2(account).
    window.museSetupResearch = {
      startStep2,
    };

    // Wire Rail & Steps 2-4 buttons
    document.getElementById('wkRailFixBtn')?.addEventListener('click', () => {
      renderProfileScreen();
      showScreen('profile');
    });
    document.getElementById('wkRailMobileFixBtn')?.addEventListener('click', () => {
      renderProfileScreen();
      showScreen('profile');
    });
    document.querySelectorAll('#wkRailSteps .wk-rail-step-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        const target = btn.dataset.railTarget;
        if (target === 'profile') {
          renderProfileScreen();
          showScreen('profile');
        } else if (target === 'market' && researchData) {
          renderMarketScreen();
          showScreen('market');
        } else if (target === 'audiences' && researchData) {
          renderAudiencesScreen();
          showScreen('audiences');
        } else if (target === 'posts' && postsData) {
          renderPostsScreen();
          showScreen('posts');
        }
      });
    });
    document.getElementById('wkStartMarketBtn')?.addEventListener('click', async () => {
      await confirmReadFacts();
      startStep2(currentUser);
    });
    document.getElementById('wkRerunMarketBtn')?.addEventListener('click', () => startStep2(currentUser, { rerun: true }));
    document.getElementById('wkGuestGateSignupBtn')?.addEventListener('click', () => {
      saveSignupHandoff({
        from: 'wizard',
        website_url: profileData?.website_url || state.shop_urls?.[0] || '',
        creator_kind: profileData?.creator_kind || selectedKind(),
        goal: selectedGoal || state.goal || null,
      });
      window.museAccount?.open?.(
        'signup',
        'Create your free account to see who buys from you and your first posts.'
      );
    });
    document.getElementById('wkMarketBackBtn')?.addEventListener('click', () => {
      renderProfileScreen();
      showScreen('profile');
    });
    async function saveCheckedSimilarBusinesses() {
      const errEl = document.getElementById('wkMarketError');
      if (errEl) errEl.hidden = true;
      if (!isVerifiedUser(currentUser)) return true;
      const ownerAtStart = currentUser.id;
      const guard = window.museModes?.bindAsyncGuard?.();
      const isCurrent = () =>
        Boolean(ownerAtStart) &&
        currentUser?.id === ownerAtStart &&
        (!guard || (!guard.isSample && guard.isCurrent()));

      const allSimilar = Array.isArray(researchData?.similar_businesses)
        ? researchData.similar_businesses
        : [];
      const toRemove = allSimilar.filter(
        (site) =>
          site &&
          site._watchSaved === true &&
          (site._dismissed === true || site._watch !== true) &&
          safeHttpHref(site.url)
      );
      const toSave = allSimilar.filter(
        (site) =>
          site &&
          !site._dismissed &&
          site._watch === true &&
          !site._watchSaved &&
          safeHttpHref(site.url)
      );
      if (!toRemove.length && !toSave.length) return true;

      const btn = document.getElementById('wkToAudiencesBtn');
      if (btn) btn.disabled = true;
      let changedAny = false;
      let lastVersion = workspaceVersion;
      const errors = [];
      try {
        if (toRemove.length) {
          const removeGroups = [];
          const seenKeys = new Set();
          toRemove.forEach((site) => {
            const href = safeHttpHref(site.url);
            const key = compKey(href);
            if (!href || !key || seenKeys.has(key)) return;
            seenKeys.add(key);
            const urls = savedWatchUrls.get(key);
            if (!urls?.size) {
              errors.push("We couldn't update your watchlist. Try again.");
              return;
            }
            urls.forEach((url) => removeGroups.push({ key, url, name: site.name || site.domain || href }));
          });

          for (let i = 0; i < removeGroups.length; i += 12) {
            const chunk = removeGroups.slice(i, i + 12);
            const chunkUrls = chunk.map((g) => g.url);
            const chunkKeys = new Set(chunk.map((g) => g.key));
            let removedChunk = false;
            for (let attempt = 0; attempt < 2; attempt++) {
              try {
                const resp = await fetch('/api/v1/competitors/saved/remove', {
                  method: 'POST',
                  credentials: 'same-origin',
                  headers: {
                    'Content-Type': 'application/json',
                    'X-Muse-Owner': ownerAtStart,
                  },
                  body: JSON.stringify({ urls: chunkUrls }),
                });
                const data = await resp.json().catch(() => ({}));
                if (!isCurrent()) return false;
                if (resp.status === 409 && attempt === 0) {
                  let fresh = null;
                  if (typeof window.museAccount?.loadWorkspace === 'function') {
                    fresh = await window.museAccount
                      .loadWorkspace(ownerAtStart)
                      .catch(() => null);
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
                  if (!isCurrent()) return false;
                  if (fresh && typeof fresh === 'object') {
                    const freshVer = Number(fresh.version);
                    if (Number.isFinite(freshVer) && freshVer > lastVersion) {
                      lastVersion = freshVer;
                      workspaceVersion = freshVer;
                    }
                    continue;
                  }
                }
                // The endpoint returns names, with at least one per distinct site removed.
                const removed = Array.isArray(data?.removed) ? data.removed : [];
                if (!resp.ok || removed.length < chunkKeys.size ||
                    !removed.every((name) => typeof name === 'string' && name.trim())) {
                  errors.push(
                    chunk.length === 1
                      ? `We couldn't remove ${chunk[0].name}. Try again.`
                      : "We couldn't update your watchlist. Try again."
                  );
                  break;
                }
                removedChunk = true;
                changedAny = true;
                if (Number.isFinite(Number(data.version)) && Number(data.version) > lastVersion) {
                  lastVersion = Number(data.version);
                }
                // If an alias group straddles a chunk, keep it saved until all URLs succeed.
                chunk.forEach(({ key, url }) => {
                  const urls = savedWatchUrls.get(key);
                  urls.delete(url);
                  if (!urls.size) savedWatchUrls.delete(key);
                });
                chunkKeys.forEach((key) => {
                  if (savedWatchUrls.has(key)) chunkKeys.delete(key);
                });
                allSimilar.forEach((site) => {
                  const href = safeHttpHref(site?.url);
                  if (href && chunkKeys.has(compKey(href))) {
                    site._watchSaved = false;
                  }
                });
                state.competitors = Array.isArray(data.onboarding?.competitors)
                  ? data.onboarding.competitors
                  : (Array.isArray(state.competitors) ? state.competitors : []).filter(
                      (c) => !chunkKeys.has(compKey(c?.url))
                    );
                break;
              } catch (_) {
                if (!isCurrent()) return false;
                errors.push(
                  chunk.length === 1
                    ? `We couldn't remove ${chunk[0].name}. Try again.`
                    : "We couldn't update your watchlist. Try again."
                );
                break;
              }
            }
            if (!removedChunk) break;
          }
        }

        if (!errors.length) {
          for (const site of toSave) {
            try {
              const savedUrl = safeHttpHref(site.url);
              const resp = await fetch('/api/v1/competitors/saved', {
                method: 'PUT',
                credentials: 'same-origin',
                headers: {
                  'Content-Type': 'application/json',
                  'X-Muse-Owner': ownerAtStart,
                },
                body: JSON.stringify({
                  competitor_url: savedUrl,
                  name: site.name || site.domain || '',
                }),
              });
              const data = await resp.json().catch(() => ({}));
              if (!isCurrent()) return false;
              if (!resp.ok) {
                errors.push(
                  typeof data.detail === 'string' && data.detail.trim()
                    ? data.detail.trim()
                    : `Could not save ${site.name || site.domain || 'that site'}.`
                );
                continue;
              }
              site._watchSaved = true;
              rememberWatchUrl(safeHttpHref(data.competitor?.url) || savedUrl);
              changedAny = true;
              if (Number.isFinite(Number(data.version)) && Number(data.version) > lastVersion) {
                lastVersion = Number(data.version);
              }
              state.competitors = Array.isArray(state.competitors) ? state.competitors : [];
              if (!state.competitors.some((c) => c && compKey(c.url) === compKey(savedUrl))) {
                state.competitors.push({
                  name: site.name || site.domain || deriveBusinessName(savedUrl),
                  url: savedUrl,
                  selected: true,
                });
              }
            } catch (_) {
              if (!isCurrent()) return false;
              errors.push(`Could not save ${site.name || site.domain || 'that site'} right now.`);
            }
          }
        }

        if (changedAny && isCurrent()) {
          workspaceVersion = lastVersion;
          writeLocalOnboarding(state, currentUser);
          if (Number.isFinite(workspaceVersion) && workspaceVersion > 0) {
            window.dispatchEvent(
              new CustomEvent('muse:workspace-version', {
                detail: { owner: ownerAtStart, version: workspaceVersion },
              })
            );
          }
        }
        if (errors.length && errEl) {
          errEl.textContent = errors[0];
          errEl.hidden = false;
          return false;
        }
        return true;
      } finally {
        if (btn) btn.disabled = false;
      }
    }

    document.getElementById('wkToAudiencesBtn')?.addEventListener('click', async () => {
      // Continue keeps the offer summary unless the seller fixed or dropped it.
      const offer = researchData?.offer;
      if (offer && !offer._dismissed && !offer._accepted) {
        offer._accepted = true;
        // Awaited so the watchlist saves below start from the version this save returns.
        await persistProfileEntryAction('setup-run-offer-summary', 'accept');
      }
      const ok = await saveCheckedSimilarBusinesses();
      if (!ok) return;
      renderAudiencesScreen();
      showScreen('audiences');
    });
    document.getElementById('wkAudiencesBackBtn')?.addEventListener('click', () => {
      renderMarketScreen();
      showScreen('market');
    });
    document.getElementById('wkStartPostsBtn')?.addEventListener('click', () => startStep4Posts());
    document.getElementById('wkRerunPostsBtn')?.addEventListener('click', () => startStep4Posts({ rerun: true }));
    document.getElementById('wkPostsBackBtn')?.addEventListener('click', () => {
      renderAudiencesScreen();
      showScreen('audiences');
    });

    // Wire Screen 4 (recs + guest sign-up)
    document.getElementById('wkBackToProfileBtn')?.addEventListener('click', () => {
      renderProfileScreen();
      showScreen('profile');
    });
    document.getElementById('wkGuestSignupBtn')?.addEventListener('click', () => {
      saveSignupHandoff({
        from: 'wizard',
        website_url: profileData?.website_url || state.shop_urls?.[0] || '',
        creator_kind: profileData?.creator_kind || selectedKind(),
        goal: selectedGoal || state.goal || null,
      });
      window.museAccount?.open?.('signup', 'Create a free account to keep your profile. Your profile cards and post ideas stay ready after you sign in.');
    });

    // Initial screen: /welcome?edit=1 opens the profile directly; sellers with saved research
    // hydrate from GET /api/v1/profile and land on their latest finished step with 0 setup POSTs.
    // Fresh visitors do not fetch GET /api/v1/profile, keeping default /welcome at <=4 API calls.
    const savedResearchMeta = server.doc?.preferences?.profile_meta?.research;
    const hasSavedResearchInDoc = Boolean(
      savedResearchMeta &&
        typeof savedResearchMeta === 'object' &&
        (savedResearchMeta.market_completed_at || savedResearchMeta.posts_completed_at)
    );
    if (currentUser && (editParam || hasSavedResearchInDoc)) {
      try {
        const resp = await fetch('/api/v1/profile', {
          credentials: 'same-origin',
          headers: authHeaders(),
        });
        if (resp.ok) {
          profileData = await resp.json();
          workspaceVersion = Number(profileData.version || workspaceVersion);
          hydrateSavedResearch(profileData);
        }
      } catch (_) {}
      if (!editParam && researchOn()) {
        if (postsData && (postsData.posts_completed_at || postsData.drafts?.length)) {
          renderPostsScreen();
          showScreen('posts', { focus: false });
          return;
        }
        if (researchData?.market_completed_at) {
          renderMarketScreen();
          showScreen('market', { focus: false });
          return;
        }
      }
      if (editParam) {
        if (!profileData) {
          const fallbackKind = kindFor(state) || 'art';
          profileData = defaultSparseProfile(state.shop_urls?.[0] || '', fallbackKind, false, '');
          profileData.business_name = state.business_name || profileData.business_name;
          profileData.business_type = state.business_type || KIND_TO_TYPE[fallbackKind] || 'products';
        }
        renderProfileScreen();
        showScreen('profile', { focus: false });
        return;
      }
    }

    if (
      adoptedDemoHandoff &&
      isVerifiedUser(currentUser) &&
      !editParam &&
      !hasSavedResearchInDoc
    ) {
      await runProfileScan(adoptedDemoHandoff.website_url);
      if (
        researchOn() &&
        !profileData?.blocked &&
        !profileData?.completeness?.sparse &&
        !researchData?.market_completed_at
      ) {
        await window.museSetupResearch?.startStep2?.(currentUser);
      }
      return;
    }

    showScreen('link', { focus: false });
  }

  // =========================================================================
  // 2. HOME PAGE (/) SIGNED-IN WORKSPACE & HONEST EMPTY STATES
  // =========================================================================
  function captureCleanHomeState() {
    if (cleanHomeState || !document.getElementById('journey')) return;
    const textTargets = [];
    [
      '#activeWorkspaceKicker', '.workspace-kicker', '#activeWorkspaceLabel', '#activeAvatar',
      '.jr-eyebrow', '#journeyTitle', '#actionablePlaybookTitle', '#heroTitle', '#heroCategory', '#heroDesc',
      '#kpiArtworks', '#kpiPriceGap', '#kpiRoas', '#compDomainBadge', '#compSummaryText',
    ].forEach((sel) => {
      const el = document.querySelector(sel);
      if (el) textTargets.push([el, el.textContent]);
    });
    const hiddenTargets = ['#loggedOutHero', '.hero-bridge', '.ra-moves-strip']
      .map((sel) => document.querySelector(sel))
      .filter(Boolean)
      .map((el) => [el, Boolean(el.hidden)]);
    const childTargets = [];
    [
      '.monitoring-title', '.monitoring-right', '#loop-research .jr-card.c1',
      '#loop-research .jr-watch', '#sellerList', '#adGallery',
      '#loop-improve ol.jr-recos', '#channelStrip',
    ].forEach((sel) => {
      const el = document.querySelector(sel);
      if (el) childTargets.push([el, Array.from(el.childNodes)]);
    });
    document.querySelectorAll('.jr-stats > div, #loop-research .jr-card.c2').forEach((el) => {
      childTargets.push([el, Array.from(el.childNodes)]);
    });
    ['findingsContainer', 'insightsContainer', 'diagnosticsContainer', 'metaAdsContainer', 'reallocationsContainer', 'audiencesContainer'].forEach((id) => {
      const el = document.getElementById(id);
      if (el) childTargets.push([el, Array.from(el.childNodes)]);
    });
    const steerInput = document.getElementById('jrSteerInput');
    const compInput = document.getElementById('compUrlInput');
    cleanHomeState = {
      textTargets,
      hiddenTargets,
      childTargets,
      // #competitorSnapshotsNote is worded per visitor by index.html (refreshVisitorCopy).
      jrNotes: Array.from(document.querySelectorAll('#journey .jr-note:not(#competitorSnapshotsNote)')).map((el) => [el, el.textContent]),
      nextSpans: Array.from(document.querySelectorAll('#loop-iterate .jr-next-card span')).map((el) => [el, el.textContent]),
      steerPlaceholder: steerInput ? [steerInput, steerInput.placeholder] : null,
      compInput: compInput ? [compInput, compInput.value, compInput.placeholder] : null,
      chips: Array.from(document.querySelectorAll('.jr-chip-btn')).map((el) => [el, el.textContent, el.getAttribute('data-directive')]),
      refineChips: Array.from(document.querySelectorAll('.ms-refine-chips button')).map((el) => [el, el.textContent, el.getAttribute('data-refine')]),
    };
  }

  function resetSignedOutHomeWorkspace({ preserveMode = false } = {}) {
    syncFirstMoveCard(false);
    document.getElementById('ownWorkspaceOptionBtn')?.remove();
    document.getElementById('oldExampleCompetitorsNote')?.remove();
    window.__museApplySignedInWorkspace = null;
    lastRenderedUserId = null;
    if (!preserveMode) {
      try {
        if (localStorage.getItem(LOCAL_WORKSPACE_MODE_KEY) === 'own') {
          localStorage.removeItem(LOCAL_WORKSPACE_MODE_KEY);
        }
      } catch (_) {}
    }
    if (cleanHomeState) {
      cleanHomeState.textTargets.forEach(([el, text]) => { if (el) el.textContent = text; });
      cleanHomeState.hiddenTargets.forEach(([el, hidden]) => { if (el) el.hidden = hidden; });
      cleanHomeState.childTargets.forEach(([el, nodes]) => { if (el) el.replaceChildren(...nodes); });
      cleanHomeState.jrNotes.forEach(([el, text]) => { if (el) el.textContent = text; });
      cleanHomeState.nextSpans.forEach(([el, text]) => { if (el) el.textContent = text; });
      if (cleanHomeState.steerPlaceholder) {
        const [el, placeholder] = cleanHomeState.steerPlaceholder;
        if (el) el.placeholder = placeholder;
      }
      if (cleanHomeState.compInput) {
        const [el, value, placeholder] = cleanHomeState.compInput;
        if (el) { el.value = value; el.placeholder = placeholder; }
      }
      cleanHomeState.chips.forEach(([el, text, directive]) => {
        if (!el) return;
        el.textContent = text;
        if (directive === null) el.removeAttribute('data-directive');
        else el.setAttribute('data-directive', directive);
      });
      cleanHomeState.refineChips.forEach(([el, text, refine]) => {
        if (!el) return;
        el.textContent = text;
        if (refine === null) el.removeAttribute('data-refine');
        else el.setAttribute('data-refine', refine);
      });
    } else if (document.getElementById('journey')) {
      const loggedOutHero = document.getElementById('loggedOutHero');
      if (loggedOutHero) loggedOutHero.hidden = false;
      const heroBridge = document.querySelector('.hero-bridge');
      if (heroBridge) heroBridge.hidden = false;
      const movesStrip = document.querySelector('.ra-moves-strip');
      if (movesStrip) movesStrip.hidden = false;
    }
    try {
      window.dispatchEvent(new CustomEvent('muse:workspace-reset'));
    } catch (_) {}
  }

  function renderSignedInHomeWorkspace(onboarding, user, resumeStarter = false) {
    if (!document.getElementById('journey')) return;
    captureCleanHomeState();
    lastRenderedUserId = user?.id || null;

    const shopName = onboarding?.business_name || (user?.email ? `${user.email.split('@')[0]}’s Shop` : 'Your Shop');
    // A services business is not a shop; the steering chips (reco-actions.js) read this too.
    const services = onboarding?.business_type === 'services';
    document.documentElement.dataset.ownBusinessType = onboarding?.business_type || '';
    window.dispatchEvent(new CustomEvent('muse:own-business-type'));
    const summary = onboarding?.crawl_summary || null;
    // A malformed field must not stop this render: the page would keep the sample shop's content.
    const asList = (value) => (Array.isArray(value) ? value.filter((v) => v && typeof v === 'object') : []);
    const socials = asList(onboarding?.socials).filter((s) => s.confirmed !== false);
    const competitors = asList(onboarding?.competitors).filter((c) => c.selected !== false);
    const priceRange = summary?.price_range || '';
    const pagesCrawled = summary?.pages_crawled || 0;

    // 1. Topbar workspace label & kicker
    const kickerEl = document.getElementById('activeWorkspaceKicker') || document.querySelector('.workspace-kicker');
    if (kickerEl) kickerEl.textContent = services || onboarding?.business_type === 'both' ? 'Your business' : 'Your shop';
    const labelEl = document.getElementById('activeWorkspaceLabel');
    if (labelEl) labelEl.textContent = shopName;
    const avatarEl = document.getElementById('activeAvatar');
    if (avatarEl) {
      const initials = shopName
        .split(/\s+/)
        .filter(Boolean)
        .slice(0, 2)
        .map((w) => w.charAt(0).toUpperCase())
        .join('');
      avatarEl.textContent = initials || 'YS';
    }

    // Hide logged-out marketing hero for signed-in users viewing their own workspace
    const loggedOutHero = document.getElementById('loggedOutHero');
    if (loggedOutHero) loggedOutHero.hidden = true;
    const heroBridge = document.querySelector('.hero-bridge');
    if (heroBridge) heroBridge.hidden = true;

    // 2. Monitoring / Watchlist top bar — zero Sarabjit data
    const monTitle = document.querySelector('.monitoring-title');
    if (monTitle) {
      monTitle.textContent = '';
      const strong = document.createElement('strong');
      if (competitors.length > 0) {
        strong.textContent = `Watching ${competitors.length} ${competitors.length === 1 ? 'competitor' : 'competitors'}`;
        const details = document.createElement('span');
        details.className = 'monitoring-details';
        details.textContent = ` · ${competitors.map((c) => c.name || c.url).join(', ')}`;
        monTitle.append(strong, details);
      } else {
        strong.textContent = 'Watching 0 competitors';
        const addLink = document.createElement('a');
        addLink.href = '/welcome?step=3';
        addLink.style.marginLeft = '8px';
        addLink.style.color = '#a6f4c5';
        addLink.textContent = 'Choose competitors →';
        monTitle.append(strong, addLink);
      }
    }
    const monRight = document.querySelector('.monitoring-right');
    if (monRight) {
      // Only real facts here (pass 20): no zero count, and the sample shop stays in the account
      // menu's workspace switch instead of sitting above the seller's own week.
      monRight.textContent = '';
      if (pagesCrawled > 0) {
        const pill1 = document.createElement('span');
        pill1.className = 'monitoring-pill';
        pill1.textContent = `${pagesCrawled} website ${pagesCrawled === 1 ? 'page' : 'pages'} scanned`;
        monRight.append(pill1);
      }
    }

    // 3. Growth loop hero stats — honest counts from user's workspace only
    const eyebrow = document.querySelector('.jr-eyebrow');
    if (eyebrow) eyebrow.textContent = `${shopName} · your growth workspace`;
    const journeyTitle = document.getElementById('journeyTitle');
    if (journeyTitle) journeyTitle.textContent = resumeStarter ? 'Welcome back' : `Your week at ${shopName}`;
    const statsBoxes = document.querySelectorAll('.jr-stats > div');
    // Own home shows a stat only when it has a value (pass 19b): a row of zeros above
    // "Start here" read as failure. index.html hides [data-empty] boxes in the own workspace.
    const statValues = [pagesCrawled, competitors.length, socials.length, priceRange];
    statsBoxes.forEach((box, i) => {
      if (i < statValues.length && !statValues[i]) box.setAttribute('data-empty', '');
      else box.removeAttribute('data-empty');
    });
    if (statsBoxes.length >= 4) {
      statsBoxes[0].innerHTML = '';
      const s0Strong = document.createElement('strong');
      s0Strong.textContent = String(pagesCrawled);
      const s0Span = document.createElement('span');
      s0Span.textContent = 'pages scanned on your website';
      statsBoxes[0].append(s0Strong, s0Span);

      statsBoxes[1].innerHTML = '';
      const s1Strong = document.createElement('strong');
      s1Strong.textContent = String(competitors.length);
      const s1Span = document.createElement('span');
      s1Span.textContent = 'competitors on your watchlist';
      statsBoxes[1].append(s1Strong, s1Span);

      statsBoxes[2].innerHTML = '';
      const s2Strong = document.createElement('strong');
      s2Strong.textContent = String(socials.length);
      const s2Span = document.createElement('span');
      s2Span.textContent = 'confirmed social channels';
      statsBoxes[2].append(s2Strong, s2Span);

      statsBoxes[3].innerHTML = '';
      const s3Strong = document.createElement('strong');
      s3Strong.textContent = priceRange || 'Not found yet';
      const s3Span = document.createElement('span');
      s3Span.textContent = 'price range found on your website';
      statsBoxes[3].append(s3Strong, s3Span);
    }

    // 4. Research Stage Card 1: Your business
    const bizCard = document.querySelector('#loop-research .jr-card.c1');
    if (bizCard) {
      bizCard.textContent = '';
      const h = document.createElement('header');
      const h3 = document.createElement('h3');
      h3.textContent = 'Your business';
      h.appendChild(h3);
      bizCard.appendChild(h);

      if (!onboarding?.shop_urls?.length) {
        const p = document.createElement('p');
        p.className = 'jr-note';
        p.textContent = 'No shop URL connected yet. Scan your website or marketplace shop to load your catalog and prices.';
        const a = document.createElement('a');
        a.className = 'jr-action';
        a.href = '/welcome?step=1';
        a.textContent = 'Add your shop URL →';
        bizCard.append(p, a);
      } else {
        const bizRow = document.createElement('div');
        bizRow.className = 'jr-biz';
        const av = document.createElement('span');
        av.className = 'jr-avatar';
        av.textContent = avatarEl ? avatarEl.textContent : 'YS';
        const info = document.createElement('div');
        const st = document.createElement('strong');
        st.textContent = shopName;
        const sp = document.createElement('span');
        sp.textContent = `${onboarding.shop_urls[0]}${priceRange ? ` · Prices ${priceRange}` : ''}`;
        info.append(st, sp);
        bizRow.append(av, info);
        bizCard.appendChild(bizRow);

        const sellsLabel = document.createElement('p');
        sellsLabel.className = 'jr-label';
        sellsLabel.textContent = services ? 'Website pages' : 'Shop pages';
        const sellsPills = document.createElement('div');
        sellsPills.className = 'jr-pills';
        onboarding.shop_urls.forEach((u) => {
          const pill = document.createElement('span');
          pill.className = 'jr-pill star';
          try {
            pill.textContent = new URL(u).hostname.replace(/^www\./, '');
          } catch (_) {
            pill.textContent = u;
          }
          sellsPills.appendChild(pill);
        });
        bizCard.append(sellsLabel, sellsPills);

        const socLabel = document.createElement('p');
        socLabel.className = 'jr-label';
        socLabel.textContent = 'Confirmed socials';
        bizCard.appendChild(socLabel);
        if (socials.length > 0) {
          const socPills = document.createElement('div');
          socPills.className = 'jr-pills';
          socials.forEach((s) => {
            const pill = document.createElement('span');
            pill.className = 'jr-pill';
            pill.textContent = `${s.platform}: ${s.handle}`;
            socPills.appendChild(pill);
          });
          bizCard.appendChild(socPills);
        } else {
          const emptySoc = document.createElement('a');
          emptySoc.className = 'jr-action';
          emptySoc.href = '/welcome?step=2';
          emptySoc.textContent = 'Confirm your social handles →';
          bizCard.appendChild(emptySoc);
        }
      }
    }

    // 5. Research Stage Card 2: Competitor watchlist
    const sellerListEl = document.getElementById('sellerList');
    const watchPara = document.querySelector('#loop-research .jr-watch');
    if (watchPara) {
      watchPara.textContent = competitors.length
        ? `${competitors.length} ${competitors.length === 1 ? 'competitor' : 'competitors'} on your watchlist`
        : 'No competitors selected yet';
    }
    if (sellerListEl) {
      sellerListEl.textContent = '';
      // Outside the list: seller memory decorates every row of #sellerList by position.
      document.getElementById('oldExampleCompetitorsNote')?.remove();
      const examples = competitors.filter(isOldExampleCompetitor);
      if (examples.length) {
        const note = document.createElement('div');
        note.id = 'oldExampleCompetitorsNote';
        note.className = 'jr-note jr-example-note';
        note.setAttribute('data-own-only', '');
        note.setAttribute('role', 'note');
        const st = document.createElement('strong');
        const names = examples.map((c) => adLibraryQuery(c.name, c.url));
        st.textContent = `${names.join(', ').replace(/, ([^,]*)$/, ' and $1')} came from an example, not from your business.`;
        const sp = document.createElement('span');
        sp.textContent = ' They are directories and talent marketplaces that setup used to fill in. Remove them, then add businesses your customers compare you with. Neither uses a run. ';
        // Every example on either list goes, watched or not; the rest of the watchlist stays.
        const exampleUrls = asList(onboarding?.competitors).filter(isOldExampleCompetitor).map((c) => c.url);
        const label = examples.length === 1 ? 'Remove this example' : `Remove these ${examples.length} examples`;
        const remove = document.createElement('button');
        remove.type = 'button';
        remove.className = 'jr-mini';
        remove.id = 'removeOldExamplesBtn';
        remove.textContent = label;
        const status = document.createElement('span');
        status.className = 'jr-example-status';
        status.setAttribute('role', 'status');
        remove.addEventListener('click', async () => {
          if (!window.museCompetitors?.removeSaved) { status.textContent = ' Removing is not available on this page.'; return; }
          remove.disabled = true;
          remove.textContent = 'Removing…';
          status.textContent = '';
          const result = await window.museCompetitors.removeSaved(exampleUrls);
          if (result?.ok && result.onboarding && typeof result.onboarding === 'object') {
            renderSignedInHomeWorkspace(result.onboarding, user);
            const gone = (result.removed || []).join(', ').replace(/, ([^,]*)$/, ' and $1');
            window.museShell?.toast?.(gone ? `Removed ${gone} from your watchlist.` : 'Those examples were already gone.');
            return;
          }
          remove.disabled = false;
          remove.textContent = label;
          status.textContent = ` ${result?.detail || "We couldn't remove them. Try again."}`;
        });
        const a = document.createElement('a');
        a.href = '/welcome?step=3';
        a.textContent = 'Change competitors in setup →';
        note.append(st, sp, remove, ' ', a, status);
        sellerListEl.parentNode?.insertBefore(note, sellerListEl);
      }
      if (competitors.length === 0) {
        const li = document.createElement('li');
        li.className = 'jr-seller';
        const d = document.createElement('div');
        const st = document.createElement('strong');
        st.textContent = 'Your competitor watchlist is empty';
        const sp = document.createElement('span');
        sp.textContent = services
          ? 'Add 1 to 6 businesses your customers compare you with, to see their offers and new pages.'
          : 'Add 1 to 6 similar sellers to compare prices and catalog gaps.';
        d.append(st, sp);
        const a = document.createElement('a');
        a.className = 'jr-mini primary';
        a.href = '/welcome?step=3';
        a.textContent = 'Add competitors →';
        li.append(d, a);
        sellerListEl.appendChild(li);
      } else {
        competitors.forEach((comp) => {
          const li = document.createElement('li');
          li.className = 'jr-seller';
          // Analysis reads this, not the row's first link (that is the Meta Ad Library link).
          li.dataset.url = competitorUrl(comp.url);
          const d = document.createElement('div');
          const st = document.createElement('strong');
          st.textContent = comp.name || comp.url;
          const sp = document.createElement('span');
          sp.textContent = `${comp.url} · ${comp.reason || 'Watched competitor'}`;
          d.append(st, sp, competitorAdLinks(comp, li.dataset.url));
          const btn = document.createElement('button');
          btn.type = 'button';
          btn.className = 'jr-mini primary js-live-brief';
          btn.textContent = 'Analyze competitor →';
          li.append(d, btn);
          sellerListEl.appendChild(li);
        });
      }
    }

    // 6. Research Stage Card 3: Price comparison chart (honest user price range, no Sarabjit prices)
    const priceCards = document.querySelectorAll('#loop-research .jr-card.c2');
    const priceCard = priceCards.length > 1 ? priceCards[1] : null;
    if (priceCard) {
      priceCard.textContent = '';
      const h = document.createElement('header');
      const h3 = document.createElement('h3');
      h3.textContent = 'Your price positioning';
      h.appendChild(h3);
      priceCard.appendChild(h);

      if (priceRange) {
        const p = document.createElement('p');
        p.style.fontWeight = '700';
        p.style.fontSize = '1.05rem';
        p.textContent = `Your price range: ${priceRange}`;
        const sub = document.createElement('p');
        sub.className = 'jr-note';
        sub.textContent = `Found on ${pagesCrawled} pages of your website. Run a live analysis on a watched competitor to plot their price bar beside yours.`;
        priceCard.append(p, sub);
      } else {
        const p = document.createElement('p');
        p.className = 'jr-note';
        p.textContent = services
          ? 'We found no prices on your website. Many service businesses quote on request, so you can leave this empty.'
          : 'No public product prices detected yet. Scan your product pages so we can compare your price range with competitors.';
        const a = document.createElement('a');
        a.className = 'jr-action';
        a.href = '/welcome?step=1';
        a.textContent = services ? 'Scan my website again →' : 'Scan shop prices →';
        priceCard.append(p, a);
      }
    }

    // 7. Create Stage (#loop-create) & Improve Stage (#loop-improve) — zero Sarabjit data
    const adGallery = document.getElementById('adGallery');
    if (adGallery) {
      adGallery.textContent = '';
      const emptyP = document.createElement('p');
      emptyP.className = 'jr-note';
      emptyP.textContent = `No saved ads generated for ${shopName} yet. Pick an item from your catalog to create your first post.`;
      const createBtn = document.createElement('a');
      createBtn.className = 'jr-action';
      createBtn.href = '/create';
      createBtn.textContent = 'Create your first post →';
      const firstAdBtn = document.createElement('a');
      firstAdBtn.className = 'jr-action';
      firstAdBtn.href = window.museModes?.ownHref ? window.museModes.ownHref('/first-ad') : '/first-ad';
      firstAdBtn.textContent = 'Prepare your first ad →';
      adGallery.append(emptyP, createBtn, firstAdBtn);
    }

    const recosList = document.querySelector('#loop-improve ol.jr-recos');
    if (recosList) {
      recosList.textContent = '';
      const li = document.createElement('li');
      const badge = document.createElement('span');
      badge.className = 'jr-impact high';
      badge.textContent = 'Next move for your shop';
      const title = document.createElement('strong');
      const desc = document.createElement('p');
      const link = document.createElement('a');
      if (competitors.length > 0) {
        title.textContent = `Run your first competitor brief on ${competitors[0].name || competitors[0].url}`;
        desc.textContent = `Compare ${shopName}${priceRange ? ` (${priceRange})` : ''} against ${competitors[0].name || competitors[0].url} to unlock ranked recommendations.`;
        link.href = '#loop-research';
        link.textContent = 'Analyze watched competitor →';
      } else {
        title.textContent = 'Add a competitor to unlock ranked ideas';
        desc.textContent = 'Tell us which shops sell similar products so we can rank your best moves.';
        link.href = '/welcome?step=3';
        link.textContent = 'Choose competitors →';
      }
      li.append(badge, title, desc, link);
      recosList.appendChild(li);

      const adLi = document.createElement('li');
      const adBadge = document.createElement('span');
      adBadge.className = 'jr-impact medium';
      adBadge.textContent = 'First ad preparation';
      const adTitle = document.createElement('strong');
      adTitle.textContent = 'No ad running yet? Prepare your first ad';
      const adDesc = document.createElement('p');
      adDesc.textContent = 'Choose an outcome, review your wording, audience, and budget, and export a manual Ads Manager checklist. Nothing is published automatically.';
      const adLink = document.createElement('a');
      adLink.href = window.museModes?.ownHref ? window.museModes.ownHref('/first-ad') : '/first-ad';
      adLink.textContent = 'Prepare your first ad →';
      adLi.append(adBadge, adTitle, adDesc, adLink);
      recosList.appendChild(adLi);
    }
    const movesStrip = document.querySelector('.ra-moves-strip');
    if (movesStrip) movesStrip.hidden = true;

    // Update static notes in #journey so zero sample-shop references appear on a real account
    document.querySelectorAll('#journey .jr-note:not(#competitorSnapshotsNote)').forEach((noteEl) => {
      if (/SikhiArt|Nov 3|her website/i.test(noteEl.textContent || '')) {
        noteEl.textContent = `Workspace data for ${shopName}. Switch to "Sample shop" in the top bar anytime to view the demo examples.`;
      }
    });
    document.querySelectorAll('#loop-iterate .jr-next-card span').forEach((spanEl) => {
      if (/Empowering Women/i.test(spanEl.textContent || '')) {
        spanEl.textContent = `Pick your next ranked move for ${shopName}.`;
      }
    });

    // Update steer input and chips to derive from user's shop & competitors
    const steerInput = document.getElementById('jrSteerInput');
    if (steerInput) {
      steerInput.placeholder = competitors[0]
        ? `e.g. How do ${competitors[0].name || competitors[0].url}’s prices compare with mine?`
        : 'e.g. How do my prices compare with competitors?';
    }
    document.querySelectorAll('.jr-chip-btn').forEach((chip) => {
      if (/SikhiArt/i.test(chip.textContent || '')) {
        const compName = competitors[0]?.name || competitors[0]?.url || 'competitors';
        chip.textContent = `Why ${compName} entry`;
        chip.setAttribute('data-directive', `Look at why ${compName} starts at higher prices`);
      }
    });
    document.querySelectorAll('.ms-refine-chips button').forEach((btn) => {
      if (/Women/i.test(btn.textContent || '')) {
        btn.textContent = 'Featured series';
        btn.setAttribute('data-refine', 'Focus on my featured series');
      }
    });
    const compInput = document.getElementById('compUrlInput');
    if (compInput) {
      compInput.value = competitors[0]?.url || '';
      compInput.placeholder = competitors[0]?.url || 'https://competitor-shop.com';
    }
    const playbookTitle = document.getElementById('actionablePlaybookTitle');
    if (playbookTitle) playbookTitle.textContent = `Actionable Playbook for ${shopName}`;

    // 8. Full Workspace Hero & Panels — replace Sarabjit title, KPIs, and findings with user's own shop
    const heroTitle = document.getElementById('heroTitle');
    if (heroTitle) heroTitle.textContent = `${shopName} · Growth workspace`;
    const heroCat = document.getElementById('heroCategory');
    if (heroCat) heroCat.textContent = 'Signed-in Seller Workspace';
    const heroDesc = document.getElementById('heroDesc');
    if (heroDesc) {
      heroDesc.textContent = onboarding?.shop_urls?.length
        ? `Connected storefront: ${onboarding.shop_urls.join(', ')}. Switch to "Sample shop" in the top right anytime to view the sample demo.`
        : 'Finish shop setup to populate your storefront channels, prices, and competitors.';
    }
    const channelStrip = document.getElementById('channelStrip');
    if (channelStrip) {
      channelStrip.textContent = '';
      (onboarding?.shop_urls || []).forEach((u) => {
        const a = document.createElement('a');
        a.className = 'channel-chip ok';
        a.href = u;
        a.target = '_blank';
        a.rel = 'noopener';
        a.textContent = `✓ ${u}`;
        channelStrip.appendChild(a);
      });
      socials.forEach((s) => {
        const a = document.createElement('a');
        a.className = 'channel-chip social';
        a.href = s.url || '#';
        a.target = '_blank';
        a.rel = 'noopener';
        a.textContent = `${s.platform}: ${s.handle}`;
        channelStrip.appendChild(a);
      });
    }
    const kpiArtworks = document.getElementById('kpiArtworks');
    if (kpiArtworks) kpiArtworks.textContent = `${pagesCrawled} Pages`;
    const kpiPriceGap = document.getElementById('kpiPriceGap');
    if (kpiPriceGap) kpiPriceGap.textContent = priceRange || 'Add prices';
    const kpiRoas = document.getElementById('kpiRoas');
    if (kpiRoas) kpiRoas.textContent = 'Log 1 result';

    const compDomainBadge = document.getElementById('compDomainBadge');
    if (compDomainBadge) {
      compDomainBadge.textContent = competitors[0]?.name || competitors[0]?.url || 'No competitor selected';
    }
    const compSummaryText = document.getElementById('compSummaryText');
    if (compSummaryText) {
      compSummaryText.textContent = competitors.length
        ? `Ready to analyze ${competitors.map((c) => c.name || c.url).join(', ')}. Click "Analyze competitor" to generate your first brief.`
        : 'No competitor brief loaded yet. Add a competitor in onboarding to compare catalogs and prices.';
    }
    ['findingsContainer', 'insightsContainer', 'diagnosticsContainer', 'metaAdsContainer', 'reallocationsContainer', 'audiencesContainer'].forEach((id) => {
      const el = document.getElementById(id);
      // The dashboard's competitor ad check may already have filled this card for this seller.
      if (el && user?.id && el.dataset.ownSignalsOwner === user.id) return;
      if (el) {
        // Clear the sample's items. Only the ads card gets a line (a real public search link);
        // the others stay empty, never "No data yet" filler (Nav, Dec 4: "dead sections").
        el.textContent = '';
        if (id !== 'metaAdsContainer') return;
        const div = document.createElement('div');
        div.className = 'finding-item';
        div.setAttribute('data-empty', '');
        const firstComp = competitors[0] ? adLibraryQuery(competitors[0].name, competitors[0].url) : 'competitors';
        const pubUrl = adLibraryUrl(firstComp);
        div.innerHTML = `
          <div style="font-size:0.85rem;color:var(--text-muted);">Competitor ads have not been checked yet.</div>
          <div style="margin-top:6px;"><a class="jr-meta-ad-link" href="${safeUrl(pubUrl)}" target="_blank" rel="noopener noreferrer">Search public Meta Ad Library for ${esc(firstComp)} ↗</a></div>
        `;
        el.appendChild(div);
      }
    });
  }

  function hasSavedProfile(onboarding, doc) {
    const onb = onboarding || doc?.onboarding || null;
    if (onb && typeof onb === 'object') {
      if (typeof onb.website_url === 'string' && onb.website_url.trim()) return true;
      if (Array.isArray(onb.shop_urls) && onb.shop_urls.some((u) => typeof u === 'string' && u.trim())) {
        return true;
      }
    }
    const entries = doc?.preferences?.memory_entries;
    if (Array.isArray(entries) && entries.some((e) => e && typeof e === 'object' && e.status !== 'dismissed')) {
      return true;
    }
    const research = doc?.preferences?.profile_meta?.research;
    if (research && typeof research === 'object' && (research.market_completed_at || research.offer)) {
      return true;
    }
    return false;
  }

  function hasCompletedSetup(onboarding, doc) {
    return Boolean(
      onboarding?.completed_at ||
      doc?.onboarding?.completed_at ||
      doc?.preferences?.profile_meta?.research?.posts_completed_at ||
      hasSavedProfile(onboarding, doc)
    );
  }

  function injectLoginDialogSwitcher(onboarding, user, doc) {
    const loginDialog = document.getElementById('loginDialog');
    if (!loginDialog) return;
    const inner = loginDialog.querySelector('.dialog-inner');
    if (!inner) return;
    document.getElementById('ownWorkspaceOptionBtn')?.remove();

    const sampleOpt = inner.querySelector('[data-ws="sarabjit_singh"]');
    if (!sampleOpt) return;

    // Until setup is finished there is no workspace of their own to open: point to the wizard.
    const setupDone = hasCompletedSetup(onboarding, doc);
    const ownBtn = document.createElement('button');
    ownBtn.type = 'button';
    ownBtn.id = 'ownWorkspaceOptionBtn';
    ownBtn.className = 'workspace-option';
    const titleDiv = document.createElement('div');
    const nameStrong = document.createElement('div');
    nameStrong.style.fontWeight = '700';
    nameStrong.style.fontSize = '0.95rem';
    nameStrong.textContent = `🏪 ${onboarding?.business_name || (user?.email ? `${user.email.split('@')[0]}’s Shop` : 'Your Shop')}`;
    const subDiv = document.createElement('div');
    subDiv.style.fontSize = '0.8rem';
    subDiv.style.color = 'var(--text-muted)';
    subDiv.style.marginTop = '0.2rem';
    subDiv.textContent = setupDone
      ? ((onboarding?.shop_urls || []).join(' · ') || 'Your personal signed-in workspace')
      : 'Finish setup to open your own workspace.';
    titleDiv.append(nameStrong, subDiv);
    const badge = document.createElement('span');
    badge.className = 'badge green';
    badge.textContent = setupDone ? (['services', 'both'].includes(onboarding?.business_type) ? 'Your business' : 'Your shop') : 'Finish setup';
    ownBtn.append(titleDiv, badge);

    ownBtn.addEventListener('click', () => {
      if (!setupDone) {
        window.location.href = '/welcome';
        return;
      }
      try {
        localStorage.setItem(LOCAL_WORKSPACE_MODE_KEY, 'own');
      } catch (_) {}
      window.location.href = '/';
    });

    sampleOpt.parentNode.insertBefore(ownBtn, sampleOpt);

    if (!sampleOpt.dataset.wsBound) {
      sampleOpt.dataset.wsBound = '1';
      sampleOpt.addEventListener('click', () => {
        try {
          localStorage.setItem(LOCAL_WORKSPACE_MODE_KEY, 'sample');
        } catch (_) {}
      });
    }
  }

  // Signed in, setup not finished, viewing the demo: #setupHero says what to do next and replaces
  // the logged-out hero. Any other state hides it; restoreLoggedOut puts the logged-out hero back
  // where it belongs (guests and the sample view).
  const competitorUrl = (url) => (/^https?:\/\//i.test(url || '') ? url : `https://${url}`);

  // The own home's "This week" card (pass 20, Nov 30, DESIGN_CRITIQUE_NOV30.md): the weekly loop in
  // four rows, from data the page already has (no extra requests):
  //   Changed  saved competitor checks (preferences.competitor_checks) and the 1-run analysis;
  //   Move     seller memory's top ranked move (museSellerMemory, 'muse:moves-ready');
  //   Post     the one filled button: make the post (free);
  //   Result   the newest logged result (document.outcomes) and a link to log one.
  // It replaces "Start here" and the separate "Top next move" card.
  let thisWeekArgs = null;
  // Home reads campaigns only when the workspace holds an active one: one GET (Dec 22).
  async function loadActiveCampaigns(ownerId, doc) {
    const stored = Array.isArray(doc?.campaigns) ? doc.campaigns : [];
    if (!ownerId || !stored.some((c) => c && c.status === 'active')) return null;
    try {
      const resp = await fetch('/api/v1/campaigns', {
        credentials: 'same-origin',
        cache: 'no-store',
        headers: { 'X-Muse-Owner': ownerId },
      });
      if (!resp.ok) return null;
      const data = await resp.json();
      return Array.isArray(data?.campaigns) ? data.campaigns : null;
    } catch (_) {
      return null;
    }
  }
  const CAMPAIGN_STEP_KINDS = ['finish_draft', 'add_photo', 'prepare_draft', 'next_post', 'log_result'];
  const NEXT_CHANGE_KINDS = ['finish_post', 'wait', 'measure_next_time', 'change_opening', 'check_path', 'repeat_with_one_change'];
  const CAMPAIGN_CHANNEL_NAMES = {
    instagram: 'Instagram',
    facebook: 'Facebook',
    x: 'X',
    tiktok: 'TikTok',
    linkedin: 'LinkedIn',
    email: 'your newsletter',
    pinterest: 'Pinterest',
    google_business: 'Google Business',
  };
  const EXPERIMENT_ANGLE_LABELS = {
    question: 'Question opener',
    belief_vs_reality: 'Belief vs reality',
    client_problem: 'Client problem',
    behind_the_making: 'Behind the making',
    scene_or_use: 'Scene or use',
    gift_idea: 'Gift idea',
    detail_or_spec: 'Detail or spec',
    story_or_why: 'Story or why',
    seasonal_or_new: 'Seasonal or new',
    proof_or_result: 'Proof or result',
    excerpt: 'Excerpt',
    offer_or_cta: 'Offer or call to action',
  };
  // The Monday email's order: stored order, with a campaign that only asks for a review last.
  function campaignOrder(views) {
    return (Array.isArray(views) ? views : [])
      .filter((v) => v && v.campaign && v.campaign.status === 'active' && v.next_action)
      .sort((a, b) => Number(a.next_action.kind === 'review') - Number(b.next_action.kind === 'review'));
  }
  function campaignTitle(campaign) {
    const who = String(campaign?.audience_name || '').trim() || 'Your campaign';
    return `${who} on ${CAMPAIGN_CHANNEL_NAMES[campaign?.channel] || 'your channel'}`;
  }
  // Server-made links are site paths; anything else is ignored.
  function sameSiteHref(href) {
    return typeof href === 'string' && /^\/(?!\/)/.test(href) ? href : '';
  }

  function syncFirstMoveCard(show, onboarding, user, doc, campaignViews = null, starterNext = null) {
    const card = document.getElementById('firstMoveCard');
    if (!card) return;
    if (!show) {
      // Clear it too: a hidden card must not keep another account's shop names in the page.
      thisWeekArgs = null;
      card.textContent = '';
      card.hidden = true;
      const changesCard = document.getElementById('ownHomeChangesCard');
      if (changesCard) {
        changesCard.textContent = '';
        changesCard.hidden = true;
      }
      delete document.documentElement.dataset.thisWeek;
      return;
    }
    thisWeekArgs = { onboarding, user, doc, campaignViews, starterNext };
    const make = (tag, cls, text) => {
      const node = document.createElement(tag);
      if (cls) node.className = cls;
      if (text) node.textContent = text;
      return node;
    };
    const own = (path) => (window.museModes?.ownHref ? window.museModes.ownHref(path) : path);
    const formatDateWithOptions = (value, opts) => {
      if (typeof value !== 'string') return '';
      const trimmed = value.trim();
      if (!trimmed) return '';
      const dateOnly = /^(\d{4})-(\d{2})-(\d{2})$/.exec(trimmed);
      if (dateOnly) {
        const y = Number(dateOnly[1]);
        const m = Number(dateOnly[2]);
        const day = Number(dateOnly[3]);
        const d = new Date(Date.UTC(y, m - 1, day));
        if (
          Number.isNaN(d.getTime()) ||
          d.getUTCFullYear() !== y ||
          d.getUTCMonth() !== m - 1 ||
          d.getUTCDate() !== day
        ) {
          return '';
        }
        return d.toLocaleDateString('en-US', { ...opts, timeZone: 'UTC' });
      }
      const d = new Date(trimmed);
      return Number.isNaN(d.getTime()) ? '' : d.toLocaleDateString('en-US', opts);
    };
    const shortDate = (value) => formatDateWithOptions(value, { month: 'short', day: 'numeric' });
    const fullDate = (value) => formatDateWithOptions(value, { month: 'short', day: 'numeric', year: 'numeric' });
    const watched = (Array.isArray(onboarding?.competitors) ? onboarding.competitors : []).filter((c) => c && c.url && c.selected !== false);
    const first = watched[0] || null;
    const firstUrl = first ? competitorUrl(first.url) : '';
    const name = first ? (first.name || first.url) : '';
    const analyzed = Boolean(first && (doc?.briefs || {})[firstUrl]);
    const usage = window.museAccount?.getSnapshot?.()?.usage;
    const runsLeft = usage && Number.isFinite(usage.remaining) ? Math.max(0, usage.remaining) : null;
    const prefs = doc?.preferences && typeof doc.preferences === 'object' ? doc.preferences : {};
    const checks = prefs.competitor_checks && typeof prefs.competitor_checks === 'object'
      ? Object.values(prefs.competitor_checks).filter((c) => c && typeof c === 'object')
      : [];
    const outcomes = (Array.isArray(doc?.outcomes) ? doc.outcomes : []).filter((o) => o && typeof o === 'object' && o.title);

    card.textContent = '';
    const title = make('h2', '', "This week's plan");
    title.id = 'firstMoveTitle';
    const rows = make('ol', 'tw-rows');
    const row = (key, label, text, ...actions) => {
      const li = make('li', 'tw-row');
      li.dataset.row = key;
      const body = make('div', 'tw-body');
      body.append(make('span', 'tw-label', label));
      text.forEach((t, i) => body.append(make(i ? 'span' : 'strong', i ? 'tw-note' : '', t)));
      const acts = make('div', 'tw-actions');
      actions.filter(Boolean).forEach((a) => acts.append(a));
      li.append(body, acts);
      rows.append(li);
      return li;
    };
    const link = (text, href, cls = 'first-move-btn') => {
      const a = make('a', cls, text);
      a.href = href;
      return a;
    };

    // A post can reach the account before setup. Show its result without
    // inventing a weekly plan or depending on a draft in this browser.
    if (starterNext && !hasCompletedSetup(onboarding, doc)) {
      const starter = starterNext;
      const change = starter.next_change;
      const target = sameSiteHref(starter.recheck_href ?? starter.log_href);
      const actionable = target.startsWith('/progress?')
        && new URLSearchParams(target.slice('/progress?'.length)).get('post') === starter.post_id;
      const action = link(
        actionable ? (starter.recheck_href ? 'Update result' : 'Log how it did') : 'View results',
        own(actionable ? target : '/progress'),
        actionable ? 'first-move-btn primary' : 'first-move-btn'
      );
      const channel = CAMPAIGN_CHANNEL_NAMES[starter.channel] || 'your channel';
      const check = change?.kind === 'wait' ? fullDate(change.check_after) : '';
      title.textContent = 'Your first post';
      row('result', 'Result', [
        `You posted "${starter.title}" on ${channel}.`,
        check ? `Check again ${check}, or log your numbers now.` : change?.why,
        !check && !starter.log_href && change?.change,
      ].filter(Boolean), action);
      action.addEventListener('click', () => {
        trackEvent('this_week_result_opened', { from_move: false, from_campaign: false });
      });
      row('setup', 'Next', ['Finish setup to plan your next post.'],
        link('Finish setup', '/welcome', actionable ? 'first-move-btn' : 'first-move-btn primary'));
      card.append(title, rows);
      card.hidden = false;
      document.documentElement.dataset.thisWeek = '1';
      return;
    }

    // 1. Changed: what competitors did since the last free check, plus the paid analysis.
    const compLink = link('', own('/profile#competitors'));
    compLink.id = 'firstMoveCompetitorBtn';
    let changedText;
    let changedAction = null;
    if (!first) {
      changedText = ['Add a competitor so we can watch what changes.'];
      compLink.textContent = 'Add a competitor';
    } else {
      const done = checks.filter((c) => ['first_check', 'changed', 'unchanged'].includes(c.status));
      const latest = done.map((c) => c.checked_at).filter(Boolean).sort().pop();
      const changed = done.filter((c) => c.status === 'changed').map((c) => c.name || c.url);
      if (!done.length) {
        changedText = [`${watched.length === 1 ? name : `${watched.length} sites`}: not checked yet.`, 'Checking is free.'];
        changedAction = link('Check for changes', own('/digest'));
      } else if (changed.length) {
        changedText = [`New or updated pages at ${changed.slice(0, 2).join(' and ')}${changed.length > 2 ? ' and others' : ''}.`, latest ? `Checked ${shortDate(latest)}.` : ''];
        changedAction = link('See what changed', own('/digest'));
      } else {
        changedText = [`No changes at ${watched.length === 1 ? name : `your ${watched.length} competitors`}.`, latest ? `Checked ${shortDate(latest)}.` : ''];
        changedAction = link('Check again', own('/digest'));
      }
      if (analyzed) {
        changedText.push(`Your analysis of ${name} is saved. Viewing it is free.`);
        compLink.textContent = 'View analysis';
      } else {
        changedText.push(`Analyzing ${name} compares what they offer and charge with yours. Uses 1 run${runsLeft === null ? '' : ` (you have ${runsLeft} left)`}.`);
        compLink.textContent = `Analyze ${name} · 1 run`;
      }
    }
    row('changed', 'Changed', changedText.filter(Boolean), changedAction, compLink);

    // 2. Move and 3. Post: the top ranked move, and the one filled button.
    const memory = window.museSellerMemory?.getState?.() || null;
    const top = memory?.recommendResult?.recommendations?.[0] || null;
    const moveText = top
      ? [top.title || 'Your next move', top.action || '', `About ${top.estimated_minutes || 15} minutes.${top.over_budget ? ' Heads up: more than your weekly time.' : ''}`].filter(Boolean)
      : ['We are picking this week’s move.', 'We rank moves by your goal and your time.'];
    row('move', 'Move', moveText, link('Review profile', own('/profile'), 'first-move-btn tw-quiet'));

    const firstPosts = Array.isArray(prefs.profile_meta?.research?.first_posts)
      ? prefs.profile_meta.research.first_posts.filter((p) => p && typeof p === 'object' && p.id)
      : [];
    const nextSetupPostIdx = firstPosts.findIndex((p) => !p.posted);
    const nextSetupPost = nextSetupPostIdx >= 0 ? firstPosts[nextSetupPostIdx] : null;
    // True only when the Post button opens the ranked move in the editor (not a setup post).
    let postOpensMove = false;
    // An active campaign leads the Post row with its server-made next step (Dec 22). While a
    // posted post waits for its result, the Result row holds the one filled button instead.
    const focus = campaignOrder(campaignViews).find((v) => CAMPAIGN_STEP_KINDS.includes(v.next_action.kind)) || null;
    const focusAction = focus ? focus.next_action : null;
    // A campaign whose research changed only asks for a review; with nothing ahead of it, Home
    // says so, as the Monday email does (Codex review, Dec 22).
    const reviewFocus = focus
      ? null
      : campaignOrder(campaignViews).find((v) => v.next_action.kind === 'review' && sameSiteHref(v.next_action.href)) || null;
    let postRowHasButton = true;

    if (focus && focusAction.kind === 'log_result') {
      postRowHasButton = false;
      const waitDate = focus.next_change?.kind === 'wait' ? fullDate(focus.next_change.check_after) : '';
      const postNote = waitDate
        ? `Log how your last post did first, or check again ${waitDate}.`
        : 'Log how your last post did first. Then we set up the next one.';
      const li = row('post', 'Post', [`Next post for ${campaignTitle(focus.campaign)}`, postNote]);
      li.dataset.campaign = focus.campaign.id;
    } else if (focus && sameSiteHref(focusAction.href)) {
      const fresh = focusAction.kind === 'next_post' || focusAction.kind === 'prepare_draft';
      const label = fresh ? 'Write the next post' : focusAction.kind === 'add_photo' ? 'Add the photo' : 'Open this post';
      const post = link(label, own(sameSiteHref(focusAction.href)), 'first-move-btn primary');
      post.id = 'thisWeekPostBtn';
      const note = fresh ? `${campaignTitle(focus.campaign)}. Free: we build it from your saved research.` : campaignTitle(focus.campaign);
      const li = row('post', 'Post', [focusAction.label || label, note], post);
      li.dataset.campaign = focus.campaign.id;
    } else if (reviewFocus) {
      const post = link('Review the campaign', own(sameSiteHref(reviewFocus.next_action.href)), 'first-move-btn primary');
      post.id = 'thisWeekPostBtn';
      const li = row('post', 'Post', [reviewFocus.next_action.label || 'Your research changed. Review this campaign', campaignTitle(reviewFocus.campaign)], post);
      li.dataset.campaign = reviewFocus.campaign.id;
    } else if (nextSetupPost) {
      const postHref = own(`/today?from=setup&post=${encodeURIComponent(nextSetupPost.id)}`);
      const post = link('Open this post', postHref, 'first-move-btn primary');
      post.id = 'thisWeekPostBtn';
      row(
        'post',
        'Post',
        [
          `Post ${nextSetupPostIdx + 1} of ${firstPosts.length} is ready`,
          nextSetupPost.hook || 'Ready from setup. Review it and post it yourself.',
        ],
        post
      );
    } else {
      const href = top && typeof window.museSellerMemory?.topMoveHref === 'function' ? window.museSellerMemory.topMoveHref() : '';
      postOpensMove = Boolean(href);
      const post = link(top ? 'Make this post' : "Make this week's post", href || own('/today'), 'first-move-btn primary');
      post.id = 'thisWeekPostBtn';
      row('post', 'Post', [top ? 'We draft it from this move and your website.' : 'We draft it from your website.', 'Free. You review it and post it yourself.'], post);
    }

    // 4. Result: newest logged result, or a pre-filled log nudge for a recently posted setup post.
    const createdTime = item => Date.parse(item?.created_at || item?.date) || 0;
    const resultTime = item => Date.parse(item?.updated_at) || createdTime(item);
    const newest = outcomes.slice().sort((a, b) => resultTime(a) - resultTime(b)).pop();
    const postedSetupPosts = firstPosts
      .filter((p) => p.posted)
      .sort((a, b) => String(a.posted_at || '').localeCompare(String(b.posted_at || '')));
    const latestSetupPosted = postedSetupPosts.length ? postedSetupPosts[postedSetupPosts.length - 1] : null;
    // Updating yesterday's numbers must not hide a newer post that still needs a result.
    const newestOutcomeTs = outcomes.reduce((latest, item) => Math.max(latest, createdTime(item)), 0);
    const setupPostedNewer = Boolean(
      latestSetupPosted && (!newest || Date.parse(latestSetupPosted.posted_at) > newestOutcomeTs)
      && !outcomes.some(item => latestSetupPosted.id && item?.post_id === latestSetupPosted.id
        && resultTime(item) >= Date.parse(latestSetupPosted.posted_at))
    );
    let resultText;
    // The same words as the campaign cards and Create (Dec 24).
    const resultLinkLabel = 'Log how it did';
    let resultHref = own('/progress');
    // A campaign's posted post still waiting for its result: the link carries its post and
    // campaign ids, so the result moves that campaign on (as in the Monday email).
    const logView = campaignOrder(campaignViews).find((v) => sameSiteHref(v.log_href)) || null;
    // The starter post they marked posted (Dec 26). The server sends it only while it is the last
    // thing they did, never beside an active campaign.
    const starter = !focus && !logView && starterNext && typeof starterNext === 'object' ? starterNext : null;
    const starterLogHref = starter ? sameSiteHref(starter.log_href) : '';
    if (logView) {
      const logHref = sameSiteHref(logView.log_href);
      const params = new URLSearchParams(logHref.split('?')[1] || '');
      const loggedTitle = String(params.get('title') || 'your post').trim().slice(0, 80);
      const waitDate = logView.next_change?.kind === 'wait' ? fullDate(logView.next_change.check_after) : '';
      const logNote = waitDate
        ? `Check again ${waitDate}, or log how it did once you have numbers.`
        : 'Logging how it did takes 30 seconds.';
      resultText = [`You posted "${loggedTitle}". Log how it did`, logNote];
      resultHref = own(logHref);
    } else if (starterLogHref) {
      const starterWait = starter.next_change?.kind === 'wait' ? fullDate(starter.next_change.check_after) : '';
      resultText = [
        `You posted "${String(starter.title || 'your post').trim().slice(0, 80)}". Log how it did`,
        starterWait
          ? `Check again ${starterWait}, or log how it did once you have numbers.`
          : 'Logging how it did takes 30 seconds.',
      ];
      resultHref = own(starterLogHref);
    } else if (setupPostedNewer) {
      const postedTitle = String(latestSetupPosted.offer_ref || latestSetupPosted.hook || 'your post').trim().slice(0, 80);
      resultText = [`You posted "${postedTitle}". Log how it did`, 'Logging how it did takes 30 seconds.'];
      // The channel picks the right row in Results' log form (a pin is not an Instagram post).
      const postedChannel = String(latestSetupPosted.channel || '').trim().toLowerCase();
      const logParams = new URLSearchParams({ title: postedTitle });
      if (postedChannel) logParams.set('channel', postedChannel);
      if (latestSetupPosted.id) logParams.set('post', String(latestSetupPosted.id));
      resultHref = own(`/progress?${logParams}`);
    } else if (newest) {
      const typed = Array.isArray(newest.measured) || newest.status === 'unknown';
      if (typed && newest.status === 'unknown') {
        resultText = [`Last logged: ${newest.title} (numbers not known yet).`, newest.date ? `On ${shortDate(newest.date)}.` : ''];
      } else if (typed) {
        const allowed = new Set(newest.measured || []);
        const hasNum = (k) => allowed.has(k) && typeof newest[k] === 'number' && Number.isFinite(newest[k]);
        const bits = [];
        if (hasNum('signups')) bits.push(`${newest.signups} ${newest.signups === 1 ? 'new subscriber' : 'new subscribers'}`);
        if (hasNum('inquiries')) bits.push(`${newest.inquiries} ${newest.inquiries === 1 ? 'inquiry' : 'inquiries'}`);
        if (hasNum('bookings')) bits.push(`${newest.bookings} ${newest.bookings === 1 ? 'booking' : 'bookings'}`);
        if (hasNum('orders')) {
          // Results' words (countedCopies in progress.html): an author's orders are copies sold.
          const copies = newest.starter_goal === 'book_sales' || (onboarding?.creator_kind === 'books' && newest.starter_goal !== 'sale');
          const label = copies ? (newest.orders === 1 ? 'copy sold' : 'copies sold')
            : (newest.orders === 1 ? 'order' : 'orders');
          bits.push(`${newest.orders} ${label}`);
        }
        if (hasNum('clicks')) bits.push(`${newest.clicks} ${newest.clicks === 1 ? 'click' : 'clicks'}`);
        if (hasNum('reach')) bits.push(`${newest.reach} reached`);
        if (hasNum('revenue')) {
          const revStr = Number.isInteger(newest.revenue) ? String(newest.revenue) : Number(newest.revenue).toFixed(2);
          bits.push(`$${revStr} revenue`);
        }
        resultText = [`Last logged: ${newest.title}${bits.length ? ` (${bits.join(', ')})` : ''}.`, newest.date ? `On ${shortDate(newest.date)}.` : ''];
      } else {
        const bits = [];
        if (Number(newest.orders) > 0) bits.push(`${newest.orders} ${onboarding?.creator_kind === 'books' ? (Number(newest.orders) === 1 ? 'copy sold' : 'copies sold') : (Number(newest.orders) === 1 ? 'order' : 'orders')}`);
        if (Number(newest.clicks) > 0) bits.push(`${newest.clicks} ${Number(newest.clicks) === 1 ? 'click' : 'clicks'}`);
        resultText = [`Last logged: ${newest.title}${bits.length ? ` (${bits.join(', ')})` : ''}.`, newest.date ? `On ${shortDate(newest.date)}.` : ''];
      }
    } else {
      resultText = ['No results logged yet.', 'Posted something? Logging how it did takes 30 seconds.'];
    }
    row('result', 'Result', resultText.filter(Boolean), link(resultLinkLabel, resultHref, postRowHasButton ? 'first-move-btn' : 'first-move-btn primary'));

    // 5. Next test (Growth Memory P1): surface growth_memory.next_experiments[0] when present.
    const rawExps = Array.isArray(doc?.growth_memory?.next_experiments) ? doc.growth_memory.next_experiments : [];
    const nextExp = rawExps.find(
      (item) => item && typeof item === 'object' && typeof item.angle === 'string' && item.angle.trim() && typeof item.reason === 'string' && item.reason.trim()
    ) || null;
    if (nextExp) {
      const expAngle = nextExp.angle.trim().toLowerCase();
      const angleLabel = EXPERIMENT_ANGLE_LABELS[expAngle] || expAngle.replace(/_/g, ' ');
      const expReason = nextExp.reason.replace(/\u2014/g, ', ').replace(/\s+/g, ' ').trim().slice(0, 220);
      const expLi = row(
        'experiment',
        'Next test',
        [`Try: ${angleLabel}`, expReason],
        link("What we've learned", own('/profile#learned'), 'first-move-btn tw-quiet')
      );
      expLi.id = 'thisWeekExperimentRow';
      expLi.dataset.experimentAngle = expAngle;
    }

    // Campaign next change (Dec 22): show the server's why, keep, change, and wait check_after
    // date (never for other kinds). For measure_next_time, offer the safe log link.
    let nextChangeBox = null;
    // A starter post has no campaign: its box is named by its channel.
    const changeSource = focus || starter;
    const changeView = changeSource && changeSource.next_change && NEXT_CHANGE_KINDS.includes(changeSource.next_change.kind) ? changeSource : null;
    if (changeView) {
      const nc = changeView.next_change;
      nextChangeBox = make('div', 'tw-next-change');
      nextChangeBox.dataset.homeNextChange = changeView.campaign?.id || String(changeView.post_id || '');
      nextChangeBox.dataset.nextChangeKind = nc.kind;
      nextChangeBox.appendChild(make('span', 'tw-next-change-label', `Next change · ${changeView.campaign ? campaignTitle(changeView.campaign) : `Your starter post on ${CAMPAIGN_CHANNEL_NAMES[changeView.channel] || 'your channel'}`}`));
      if (typeof nc.why === 'string' && nc.why.trim()) {
        const whyNode = make('p', 'tw-next-change-why', nc.why.trim());
        whyNode.dataset.nextChangeWhy = '';
        nextChangeBox.appendChild(whyNode);
      }
      const facts = make('div', 'tw-next-change-facts');
      if (typeof nc.keep === 'string' && nc.keep.trim()) {
        const keepP = make('p', 'tw-next-change-kv');
        keepP.dataset.nextChangeKeep = '';
        keepP.append(make('strong', '', 'Keep: '), document.createTextNode(nc.keep.trim()));
        facts.appendChild(keepP);
      }
      if (typeof nc.change === 'string' && nc.change.trim()) {
        const changeP = make('p', 'tw-next-change-kv');
        changeP.dataset.nextChangeChange = '';
        changeP.append(make('strong', '', 'Change: '), document.createTextNode(nc.change.trim()));
        facts.appendChild(changeP);
      }
      const checkDate = nc.kind === 'wait' ? fullDate(nc.check_after) : '';
      if (checkDate) {
        const checkP = make('p', 'tw-next-change-kv');
        checkP.dataset.nextChangeCheckAfter = '';
        checkP.append(make('strong', '', 'Check again: '), document.createTextNode(checkDate));
        facts.appendChild(checkP);
      }
      if (facts.children.length) nextChangeBox.appendChild(facts);
      if (nc.kind === 'measure_next_time') {
        let ncLogHref = '';
        const target = changeView.recheck_href ?? changeView.log_href;
        if (typeof target === 'string' && target.trim()) {
          const safe = sameSiteHref(target.trim());
          if (safe.startsWith('/progress?') && new URLSearchParams(safe.split('?')[1]).has('post')) {
            ncLogHref = own(safe);
          }
        }
        if (ncLogHref) {
          const ncLink = link('Log how it did', ncLogHref, 'tw-next-change-link');
          ncLink.dataset.nextChangeLogLink = '';
          ncLink.addEventListener('click', () => {
            trackEvent('this_week_result_opened', { from_move: Boolean(top), from_campaign: Boolean(changeView.campaign) });
          });
          nextChangeBox.appendChild(ncLink);
        }
      }
    }

    // Activation funnel (Nov 30): which row the seller acts on. No names, text or links.
    // `from_move` on the Post row: its button opened the ranked move (a setup post is not a
    // move). On the other rows: a ranked move was on the card. Since Dec 4 the Move row has a
    // link too ("Review profile"); it had no name here, so its clicks went out as an event
    // called "undefined" (Dec 9 audit).
    const tracked = {
      changed: 'this_week_changes_opened',
      move: 'this_week_move_opened',
      post: 'this_week_post_opened',
      result: 'this_week_result_opened',
      experiment: 'this_week_experiment_opened',
    };
    rows.querySelectorAll('li.tw-row').forEach((li) => {
      const event = tracked[li.dataset.row];
      if (!event) return;
      const fromMove = li.dataset.row === 'post' ? postOpensMove : Boolean(top);
      // Dec 22: the Post button opened the active campaign's next step, or the Result link
      // logs a campaign's post.
      const fromCampaign = li.dataset.row === 'post' ? Boolean(focus || reviewFocus) : li.dataset.row === 'result' ? Boolean(logView) : false;
      const extraProps = li.dataset.row === 'experiment' && li.dataset.experimentAngle
        ? { angle: li.dataset.experimentAngle }
        : {};
      li.querySelectorAll('a').forEach((a) => a.addEventListener('click', () => {
        trackEvent(event, { from_move: fromMove, from_campaign: fromCampaign, ...extraProps });
      }));
    });
    if (nextChangeBox) card.append(title, nextChangeBox, rows);
    else card.append(title, rows);
    card.hidden = false;
    document.documentElement.dataset.thisWeek = '1';

    // Nav D3: second and final card on own Home: what changed at the sites they watch.
    const changesCard = document.getElementById('ownHomeChangesCard');
    if (changesCard) {
      changesCard.textContent = '';
      const head = make('div', 'own-changes-head');
      const h2 = make('h2', '', 'What changed at sites you watch');
      h2.id = 'ownHomeChangesTitle';
      head.appendChild(h2);
      changesCard.appendChild(head);

      const checksByKey = new Map();
      checks.forEach((chk) => {
        if (chk && chk.url) checksByKey.set(compKey(chk.url), chk);
      });
      const briefsObj = doc?.briefs && typeof doc.briefs === 'object' ? doc.briefs : {};
      const briefByKey = new Map();
      Object.entries(briefsObj).forEach(([k, v]) => {
        if (v && typeof v === 'object') briefByKey.set(compKey(k), v);
      });

      if (!watched.length) {
        changesCard.appendChild(
          make('p', 'own-changes-empty', 'You are not watching any competitor sites yet. Add one on your profile so we can watch for new pages and price shifts.')
        );
        const addCta = link('Add sites on Profile', own('/profile#competitors'), 'first-move-btn');
        changesCard.appendChild(addCta);
      } else {
        const ul = make('ul', 'own-changes-list');
        watched.forEach((comp) => {
          const url = competitorUrl(comp.url);
          const key = compKey(url);
          const chk = checksByKey.get(key) || null;
          const hasBrief = briefByKey.has(key);
          const li = make('li', 'own-change-row');
          const info = make('div', 'own-change-info');
          info.appendChild(make('strong', '', comp.name || comp.url));

          let statusLine = 'Not checked yet. Checking is free.';
          let badgeText = '';
          if (chk && chk.status === 'changed') {
            const addedCount = Number(chk.counts?.new_listing || (Array.isArray(chk.new_pages) ? chk.new_pages.length : 0));
            const datePart = chk.checked_at ? `Checked ${shortDate(chk.checked_at)}. ` : '';
            statusLine = `${datePart}${addedCount > 0 ? `${addedCount} new or updated ${addedCount === 1 ? 'page' : 'pages'} spotted.` : 'New or updated pages spotted.'}`;
            badgeText = 'Changed';
          } else if (chk && chk.status === 'unchanged') {
            statusLine = `${chk.checked_at ? `Checked ${shortDate(chk.checked_at)}. ` : ''}No changes since the previous check.`;
          } else if (chk && chk.status === 'first_check') {
            statusLine = `${chk.checked_at ? `First check ${shortDate(chk.checked_at)}. ` : ''}Baseline saved for future comparisons.`;
          }
          info.appendChild(make('span', '', statusLine));
          if (badgeText) info.appendChild(make('span', 'own-change-badge', badgeText));

          const actionLink = link(
            hasBrief ? 'View saved brief' : 'Open on Profile',
            own('/profile#competitors'),
            'first-move-btn'
          );
          li.append(info, actionLink);
          ul.appendChild(li);
        });
        changesCard.appendChild(ul);
        const foot = make('div', 'own-changes-foot');
        foot.append(
          link('Full weekly digest', own('/digest'), 'own-changes-link'),
          link('Manage sites you watch', own('/profile#competitors'), 'own-changes-link')
        );
        changesCard.appendChild(foot);
      }
      changesCard.hidden = false;
    }
  }
  // Seller memory finishes ranking after the card is drawn: redraw with the move (no network).
  document.addEventListener('muse:moves-ready', () => {
    if (!thisWeekArgs) return;
    const { onboarding, user, doc, campaignViews, starterNext } = thisWeekArgs;
    syncFirstMoveCard(true, onboarding, user, doc, campaignViews, starterNext);
  });

  let setupHeroHidLoggedOut = [];
  function syncSetupHero(show, restoreLoggedOut) {
    const setupHero = document.getElementById('setupHero');
    if (!setupHero) return;
    // The logged-out hero and its "Free demo below ... no account needed" line.
    const guestOnly = [document.getElementById('loggedOutHero'), document.querySelector('.hero-bridge')].filter(Boolean);
    if (show) {
      guestOnly.forEach((el) => {
        if (el.hidden) return;
        el.hidden = true;
        setupHeroHidLoggedOut.push(el);
      });
      const usage = window.museAccount?.getSnapshot?.()?.usage;
      const runs = document.getElementById('setupHeroRuns');
      if (runs) {
        runs.textContent = usage && Number.isFinite(usage.remaining) && Number.isFinite(usage.limit)
          ? `${Math.max(0, usage.remaining)} of ${usage.limit} runs left · research and ad drafts on your products`
          : 'Research and ad drafts on your products';
      }
    } else if (setupHeroHidLoggedOut.length) {
      if (restoreLoggedOut) setupHeroHidLoggedOut.forEach((el) => { el.hidden = false; });
      setupHeroHidLoggedOut = [];
    }
    setupHero.hidden = !show;
  }

  async function applyHomeModeState(modeStateOverride = null) {
    if (window.location.pathname === '/welcome') return;
    if (!document.getElementById('journey')) return;
    const seq = ++homeSyncEpoch;
    const query = new URLSearchParams(window.location.search || '');
    let modeState = modeStateOverride || window.museModes?.current?.() || {
      state: query.get('workspace') === 'sample' ? 'guest_sample' : 'guest_entry',
      isSample: query.get('workspace') === 'sample',
      isAuthenticated: false,
      isLoading: false,
      isError: false,
      isExpired: false,
      ownerId: null,
    };

    try { localStorage.removeItem(LOCAL_WORKSPACE_MODE_KEY); } catch (_) {}

    if (modeState.isLoading || modeState.isSample || modeState.ownerId !== lastRenderedUserId) {
      syncFirstMoveCard(false);
    }
    if (modeState.isLoading) return;
    if (modeState.isError || modeState.isExpired) {
      // Emptied, not only hidden: it holds the last owner's names and links.
      syncFirstMoveCard(false);
      const rd = document.getElementById('returningDashboard');
      if (rd) rd.hidden = true;
      const sf = document.getElementById('sampleAdFormatsGallery');
      if (sf) sf.hidden = true;
      window.museModes?.renderModeBanners?.();
      return;
    }

    const sf = document.getElementById('sampleAdFormatsGallery');
    if (sf) sf.hidden = modeState.state === 'account_own';

    if (!modeState.isAuthenticated) {
      homeSawSignedOut = true;
      window.museModes?.setSetupPending?.(null);
      syncSetupHero(false, true);
      syncFirstMoveCard(false);
      if (lastRenderedUserId || document.getElementById('ownWorkspaceOptionBtn')) {
        resetSignedOutHomeWorkspace({ preserveMode: modeState.isSample });
      }
      window.museModes?.renderModeBanners?.();
      return;
    }

    const guard = window.museModes?.bindAsyncGuard ? window.museModes.bindAsyncGuard() : { isCurrent: () => true };
    const server = await loadServerWorkspaceDoc();
    if (seq !== homeSyncEpoch || !guard.isCurrent()) return;
    if (server.authStatus === 'error' || server.authStatus === 'expired' || server.authStatus === 'loading') {
      syncFirstMoveCard(false);
      const rd = document.getElementById('returningDashboard');
      if (rd) rd.hidden = true;
      const sf2 = document.getElementById('sampleAdFormatsGallery');
      if (sf2) sf2.hidden = true;
      window.museModes?.renderModeBanners?.();
      return;
    }
    const snap = window.museAccount?.getSnapshot?.();
    if (snap && (snap.user?.id || null) !== (server.user?.id || null)) return;

    const isSignedIn = Boolean(server.user && server.user.id);
    const onboarding = isSignedIn ? (server.doc?.onboarding || null) : null;
    if (isSignedIn) {
      window.museModes?.noteOwnSite?.(server.user.id, server.doc);
    }

    const setupPending = isSignedIn && !hasCompletedSetup(onboarding, server.doc);
    const showStarter = Boolean(setupPending && !modeState.isSample && server.starterNext?.post_id);
    // An active campaign's next step is read before anything is drawn, so the page changes
    // owners in one step and never shows one owner's card beside another's workspace (Codex
    // review, Dec 22). One more read, only for a seller with an active campaign.
    const showWeek = Boolean(isSignedIn && !setupPending && !modeState.isSample);
    const campaignViews = showWeek ? await loadActiveCampaigns(server.user.id, server.doc) : null;
    if (seq !== homeSyncEpoch || !guard.isCurrent()) return;

    // Resume a saved first post before prompting for setup. Without one, a new
    // sign-in goes to the wizard and a return visit opens the labeled demo.
    if (setupPending && !showStarter) {
      const fromSignIn = window.location.pathname === '/account' || query.has('oauth');
      const canShowDemo = typeof window.museModes?.enterSampleMode === 'function';
      if (fromSignIn || (!modeState.isSample && (homeSawSignedOut || !canShowDemo))) {
        window.location.replace('/welcome');
        return;
      }
      if (!modeState.isSample) {
        // The mode subscriber would repeat this pass for the switch we are about to make.
        lastHandledHomeModeKey = `account_sample:${server.user.id}:1`;
        modeState = window.museModes.enterSampleMode();
        if (!modeState?.isSample) {
          window.location.replace('/welcome');
          return;
        }
        if (sf) sf.hidden = false;
      }
    }
    window.museModes?.setSetupPending?.(setupPending ? server.user.id : null);

    if (modeState.isSample) {
      if (lastRenderedUserId || document.getElementById('ownWorkspaceOptionBtn')) {
        resetSignedOutHomeWorkspace({ preserveMode: true });
      }
      if (isSignedIn) {
        injectLoginDialogSwitcher(onboarding, server.user, server.doc);
        const wsBar = document.getElementById('workspaceBar');
        const wsLabel = document.getElementById('activeWorkspaceLabel');
        if (wsBar) wsBar.hidden = false;
        if (wsLabel) {
          const ownIsSample = Boolean(window.museModes?.isOwnSiteSample?.(server.user.id));
          wsLabel.textContent = ownIsSample
            ? 'Art of Sarabjit Singh · Saved Nov 3 snapshot'
            : 'Art of Sarabjit Singh · Sample shop';
        }
      }
      window.museModes?.renderModeBanners?.();
    } else if (isSignedIn) {
      if (lastRenderedUserId && lastRenderedUserId !== server.user.id) {
        resetSignedOutHomeWorkspace({ preserveMode: true });
      }
      injectLoginDialogSwitcher(onboarding, server.user, server.doc);
      const applyFn = () => renderSignedInHomeWorkspace(onboarding || defaultOnboardingState(), server.user, showStarter);
      window.__museApplySignedInWorkspace = applyFn;
      applyFn();
    }
    syncSetupHero(Boolean(setupPending && modeState.isSample), Boolean(modeState.isSample));
    syncFirstMoveCard(showWeek || showStarter, onboarding, server.user, server.doc, campaignViews, server.starterNext);
  }

  let homeModeSubscribed = false;
  let lastHandledHomeModeKey = '';
  function ensureHomeModeSubscription() {
    if (homeModeSubscribed || !window.museModes?.subscribe) return;
    homeModeSubscribed = true;
    window.museModes.subscribe(async (modeState) => {
      if (window.location.pathname === '/welcome') return;
      if (!document.getElementById('journey')) return;
      const modeKey = `${modeState?.state || ''}:${modeState?.ownerId || ''}:${modeState?.isSample ? '1' : '0'}`;
      if (modeKey && modeKey === lastHandledHomeModeKey) return;
      lastHandledHomeModeKey = modeKey;
      await applyHomeModeState(modeState);
    });
  }

  async function initHomePageOnboardingSync() {
    if (window.location.pathname === '/welcome') return;
    if (!document.getElementById('journey')) return;
    if (window.museModes?.resolve) {
      const resolved = await window.museModes.resolve();
      const modeKey = `${resolved?.state || ''}:${resolved?.ownerId || ''}:${resolved?.isSample ? '1' : '0'}`;
      lastHandledHomeModeKey = modeKey;
      await applyHomeModeState(resolved);
      ensureHomeModeSubscription();
      return;
    }
    await applyHomeModeState();
  }

  // Listen for sign-in / sign-out events from account.js so signed-out views reset immediately
  window.addEventListener('muse:account-change', async (ev) => {
    if (window.location.pathname === '/welcome') return;
    if (window.museModes?.subscribe) {
      ensureHomeModeSubscription();
      return;
    }
    const seq = ++homeSyncEpoch;
    const user = ev?.detail?.user || null;
    if (!user) {
      resetSignedOutHomeWorkspace();
      return;
    }
    const query = new URLSearchParams(window.location.search || '');
    if (query.get('workspace') === 'sample') return;
    const server = await loadServerWorkspaceDoc();
    if (seq !== homeSyncEpoch) return;
    const snap = window.museAccount?.getSnapshot?.();
    if (snap && snap.user?.id !== user.id) return;
    // Authoritative check on server document: no cross-account local leak
    const onb = server.doc?.onboarding || null;
    if (!hasCompletedSetup(onb, server.doc)) {
      window.location.assign('/welcome');
    } else {
      injectLoginDialogSwitcher(onb, user, server.doc);
      renderSignedInHomeWorkspace(onb || defaultOnboardingState(), user);
    }
  });

  window.addEventListener('pageshow', (event) => {
    if (window.location.pathname === '/welcome') return;
    if (!document.getElementById('journey')) return;
    if (event.persisted) {
      if (lastRenderedUserId || document.getElementById('ownWorkspaceOptionBtn')) {
        resetSignedOutHomeWorkspace({ preserveMode: true });
      }
      window.museAccount?.refresh?.();
      initHomePageOnboardingSync();
    }
  });

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', () => {
      initWelcomePage();
      initHomePageOnboardingSync();
    });
  } else {
    initWelcomePage();
    initHomePageOnboardingSync();
  }
})();
