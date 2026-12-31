'use strict';
(() => {
  const $ = id => document.getElementById(id);
  const names = {
    instagram: 'Instagram',
    facebook: 'Facebook',
    x: 'X',
    tiktok: 'TikTok',
    linkedin: 'LinkedIn',
    email: 'Newsletter',
    pinterest: 'Pinterest',
    google_business: 'Google Business Profile',
  };
  const DEFAULT_CHANNEL_ORDER = [
    'instagram',
    'facebook',
    'x',
    'tiktok',
    'linkedin',
    'email',
    'pinterest',
    'google_business',
  ];
  const defaultFormat = ch => (ch === 'tiktok' ? 'video' : (ch === 'x' || ch === 'email') ? 'text' : 'image');
  const SAMPLE_DESTINATIONS = { pixels: 'Pixels', fineartamerica: 'Fine Art America', saatchi: 'Saatchi Art', website: 'Artist website', other: 'My shop / inquiry page' };
  const OWN_DESTINATIONS = { website: 'My website', booking: 'Booking or contact page', etsy: 'Etsy shop or listing', shopify: 'Shopify store', other: 'Other link' };
  const BOOK_DESTINATIONS = { website: 'Book page', booking: 'Events or contact page', etsy: 'Etsy listing', shopify: 'Author store', other: 'Bookstore link (Amazon, Bookshop.org…)' };
  const storageKey = 'muse-daily-v1';
  const standaloneVm = typeof window.museModes === 'undefined' && typeof window.museAccount === 'undefined';
  const isSampleMode = () => {
    if (window.museModes?.isSampleMode) return window.museModes.isSampleMode();
    try {
      if (typeof location === 'undefined') return false;
      const params = new URLSearchParams(location.search);
      if (params.get('workspace') === 'own') return false;
      if (params.get('workspace') === 'sample') return true;
      const idea = params.get('idea');
      const artwork = params.get('artwork');
      return Boolean((idea && !/^(own|shop|user):/i.test(idea)) || (artwork && !/^(own|shop|user):/i.test(artwork)));
    } catch (_) { return false; }
  };
  const safeURL = value => { try { const u = new URL(value); return ['https:', 'http:'].includes(u.protocol) && !u.username && !u.password ? u.href : ''; } catch { return ''; } };
  const originalSample = '/samples/ek_onkar_original.jpg';
  const sampleProduct = () => ({ title: 'Ek Onkar', description: 'An artwork by Sarabjit Singh exploring connection and equality through color and form.', seller: 'Art of Sarabjit Singh', collection: '', price: '', destination_url: 'https://sarabjit-singh.pixels.com/', destination: 'pixels' });
  // What the signed-in seller offers, from setup ("products", "services", "both" or null).
  let ownBusinessType = null;
  let ownCreatorKind = null;
  let ownTone = null;
  let ownVoiceTraits = [];
  let ownVoiceSamples = [];
  let ownSavedChannels = [];
  let setupPostChannel = '';
  let setupPostLabels = null;
  let moreChannelsOpen = false;
  const offersServices = () => ownBusinessType === 'services';
  const isBooks = () => ownCreatorKind === 'books';
  // Until the seller picks an item, the label says so instead of inventing an item name.
  const neutralProduct = (shopName = '', shopUrl = '') => {
    const services = offersServices();
    const books = isBooks();
    const pick = services ? 'choose a service or offer' : books ? 'choose a book' : 'choose an item';
    return {
      title: shopName ? `${shopName} · ${pick}` : pick.charAt(0).toUpperCase() + pick.slice(1),
      description: '',
      seller: shopName || '',
      collection: '',
      price: '',
      destination_url: safeURL(shopUrl) || '',
      destination: 'website',
      placeholder: true,
    };
  };
  // Placeholder titles saved by earlier versions of this page.
  const legacyPlaceholder = title => title === 'My studio item' || title === 'Featured Artwork' || /^Featured piece · /.test(title);
  // Drafts saved before the any-business wording can carry the sample's artwork title into a
  // seller's own workspace. Turn it back into the neutral "choose an item" placeholder.
  function retireArtistTitle(shopName = '') {
    if (isEffectiveSample()) return false;
    const title = String(state.product?.title || '').trim();
    if (title !== 'Featured Artwork' && title !== 'Ek Onkar') return false;
    const neutral = neutralProduct(shopName || (state.product?.seller === 'Art of Sarabjit Singh' ? '' : state.product?.seller || ''));
    state.product = { ...state.product, title: neutral.title, placeholder: true };
    if (state.product.seller === 'Art of Sarabjit Singh') state.product.seller = shopName || '';
    state.plans = {};
    return true;
  }
  function requestedHandoffId() {
    try {
      return typeof location !== 'undefined' ? new URLSearchParams(location.search).get('sm_handoff') : null;
    } catch (_) {
      return null;
    }
  }
  function readRecommendationHandoff(uid = window.museAccount?.getSnapshot?.()?.user?.id || window.museAccount?.current?.()?.id || null) {
    try {
      const hid = requestedHandoffId();
      if (!hid) return null;
      const ns = uid ? String(uid) : 'guest';
      const mode = isSampleMode() ? 'sample' : 'own';
      const raw = localStorage.getItem(`muse.sm.handoff.${encodeURIComponent(ns)}.${encodeURIComponent(hid)}`);
      const payload = raw ? JSON.parse(raw) : null;
      if (!payload || payload.owner_id !== ns || payload.workspace_mode !== mode) return null;
      return payload;
    } catch (_) {
      return null;
    }
  }
  // The visitor's starter post (Dec 22). Setup keeps it under muse.starter.v1:<owner> once that
  // owner adopts it (welcome.js), and /today?from=starter opens it here once per device. It comes
  // only from this owner's key: never from the URL, the server or the guest's sign-up note,
  // which setup asks about first.
  const STARTER_KEY_PREFIX = 'muse.starter.v1:';
  const STARTER_OPENED_PREFIX = 'muse.starter.opened.v1:';
  const STARTER_GOALS = new Set(['subscribers', 'book_sales', 'sale', 'call', 'reply', 'message']);
  let ownStarterResult = null;
  const STARTER_CHANNELS = { instagram: 'Instagram', facebook: 'Facebook', linkedin: 'LinkedIn', pinterest: 'Pinterest', email: 'Newsletter' };
  // A place to share is where the seller posts, so a link we pick is never one (VENUE_HOSTS in
  // demo-run.js). A link the seller or visitor typed is kept, one of these included (Dec 26).
  const VENUE_HOSTS = [
    'instagram.com', 'facebook.com', 'fb.com', 'linkedin.com', 'x.com', 'twitter.com',
    'tiktok.com', 'threads.net', 'pinterest.com', 'youtube.com', 'youtu.be', 'reddit.com',
    'meetup.com', 'eventbrite.com', 'discord.com', 'discord.gg', 'goodreads.com',
    'nextdoor.com', 'quora.com', 't.me', 'whatsapp.com', 'slack.com',
  ];
  const STARTER_LINES = {
    missing: 'We could not find a starter post for this account in this browser.',
    opened: 'We opened your starter post here before, so we kept your latest draft.',
    kept: 'Your draft here has your edits, so we kept it and did not open your starter post.',
    refused: 'The link in your starter post does not look right, so we left it out. Add the link buyers should use in Edit details.',
  };
  function starterText(value, max) {
    const clean = String(value ?? '').replace(/[\u0000-\u001f\u007f]+/g, ' ').replace(/\s+/g, ' ').trim();
    return Array.from(clean).slice(0, max).join('');
  }
  function starterLink(value) {
    try {
      const url = new URL(String(value || ''));
      return (url.protocol === 'https:' || url.protocol === 'http:') && !url.username && !url.password ? url.href : '';
    } catch (_) {
      return '';
    }
  }
  // The same checks as validStarter in welcome.js. The owner's own key has no age limit there
  // (readOwnStarter passes ignoreAge), so none here.
  function validStarter(raw) {
    if (!raw || typeof raw !== 'object' || raw.v !== 1) return null;
    const savedAt = Number(raw.saved_at);
    if (!(savedAt > 0)) return null;
    const title = starterText(raw.offer?.title, 120);
    const opening = String(raw.opening ?? '').replace(/[\u0000-\u0008\u000b-\u001f\u007f]+/g, '').trim().slice(0, 600);
    if (!title || !opening) return null;
    let action = null;
    if (raw.action?.kind === 'link' && starterLink(raw.action.url)) {
      action = { kind: 'link', label: starterText(raw.action.label, 120), url: starterLink(raw.action.url) };
    } else if (raw.action?.kind === 'reply') {
      action = { kind: 'reply', label: starterText(raw.action.label, 200) };
    }
    if (!action || !action.label) return null;
    return {
      saved_at: savedAt,
      flow_id: starterText(raw.flow_id, 40),
      title,
      goal: starterText(raw.goal, 20),
      channel: STARTER_CHANNELS[raw.channel] ? raw.channel : '',
      action,
      opening,
      reason: starterText(raw.reason, 300),
      photo_url: starterLink(raw.photo_url),
    };
  }
  function readOwnStarter(ownerId) {
    if (!ownerId) return null;
    try {
      return validStarter(JSON.parse(localStorage.getItem(STARTER_KEY_PREFIX + ownerId) || 'null'));
    } catch (_) {
      return null;
    }
  }
  // Once per device: Create remembers the starter's flow when it opens it.
  const starterFlow = starter => starter.flow_id || `saved-${starter.saved_at}`;
  function starterOpenedHere(ownerId, starter) {
    try {
      return localStorage.getItem(STARTER_OPENED_PREFIX + ownerId) === starterFlow(starter);
    } catch (_) {
      return false;
    }
  }
  function rememberStarterOpened(ownerId, starter) {
    try {
      localStorage.setItem(STARTER_OPENED_PREFIX + ownerId, starterFlow(starter));
    } catch (_) { /* Not remembered: the seller's edits still win on the next open. */ }
  }
  function isVenueHost(host) {
    const h = String(host || '').toLowerCase().replace(/\.+$/, '').replace(/^www\./, '');
    return VENUE_HOSTS.some(v => h === v || h.endsWith(`.${v}`));
  }
  // A page buyers can open: http(s), no credentials and a public name, never localhost or an IP
  // address (unsafeLink in demo-run.js). Enough for a link the seller or visitor typed.
  function publicLink(raw) {
    const href = safeURL(raw);
    if (!href) return '';
    // Match campaigns._public_host and the preview, including a final DNS dot.
    const host = new URL(href).hostname.toLowerCase().replace(/\.+$/, '');
    if (!host.includes('.') || /\.(?:localhost|local|internal|arpa|lan)$/.test(host)) return '';
    if (/^[\d.]+$/.test(host) || host.startsWith('[')) return '';
    return href;
  }
  // A photo loads automatically. Also reject local subdomains and trailing-dot local names.
  function starterPhotoLink(raw) {
    const href = publicLink(raw);
    if (!href) return '';
    const host = new URL(href).hostname.replace(/\.+$/, '');
    return host.includes('.') && !/\.(localhost|local)$/.test(host) ? href : '';
  }
  // A buyer's link we pick: a public page, never a place to share (buyerLink in demo-run.js).
  function pickedBuyerLink(raw) {
    const href = publicLink(raw);
    return href && !isVenueHost(new URL(href).hostname) ? href : '';
  }
  // A saved place as a page: its host (and port) without "www.", its path without a trailing
  // slash, and its query; the scheme doesn't make another page (_page in campaigns.py).
  function placePage(raw) {
    const href = safeURL(String(raw || ''));
    if (!href) return '';
    const u = new URL(href);
    u.hostname = u.hostname.replace(/\.+$/, '');
    return `${u.host.toLowerCase().replace(/^www\./, '')}${u.pathname.replace(/\/+$/, '')}${u.search}`;
  }
  // Every place the seller saved on any campaign (a community, event or submission page),
  // whatever its eligibility.
  function savedPlacePages(campaigns) {
    const pages = new Set();
    for (const c of Array.isArray(campaigns) ? campaigns : []) {
      for (const d of Array.isArray(c?.destinations) ? c.destinations : []) {
        const page = placePage(d?.url);
        if (page) pages.add(page);
      }
    }
    return pages;
  }
  // The saved shop links a draft tries for its buyer link, in order (MAX_SHOP_LINKS on the server).
  const MAX_SHOP_LINKS = 10;
  // Create's campaign fallbacks (a setup post's offer page, the saved offer page, the shop
  // links): the first candidate buyers can act on. An address on a venue host or a place the
  // seller saved on a campaign is a place to share, never the buyer's link (Dec 24, as the
  // server's create_post since Dec 23).
  function fallbackBuyerLink(candidates, places) {
    for (const raw of candidates) {
      const href = pickedBuyerLink(String(raw || ''));
      if (href && !places.has(placePage(href))) return href;
    }
    return '';
  }
  // Create's opening line is one line of up to 180 characters: the offer title, or the first
  // sentence of the visitor's opening. The rest of their words lead the caption, in order.
  function splitStarterOpening(opening, title) {
    const text = opening.replace(/\r\n?/g, '\n').trim();
    const breakAt = text.indexOf('\n');
    const line = (breakAt >= 0 ? text.slice(0, breakAt) : text).trim();
    const after = breakAt >= 0 ? text.slice(breakAt) : '';
    const max = 180;
    const titled = line.slice(0, title.length).toLowerCase() === title.toLowerCase()
      ? /^(?:[.!?]+(?=\s|$)|$)/.exec(line.slice(title.length))
      : null;
    const sentence = /^.*?[.!?](?=\s|$)/.exec(line);
    let end = line.length;
    if (titled && title.length + titled[0].length <= max) end = title.length + titled[0].length;
    else if (sentence && sentence[0].length <= max) end = sentence[0].length;
    else if (line.length > max) end = line.lastIndexOf(' ', max) > 0 ? line.lastIndexOf(' ', max) : max;
    return { hook: line.slice(0, end).trim(), rest: `${line.slice(end)}${after}`.trim() };
  }
  // The starter link has done its job once Create has handled it, so a reload or the stage bar
  // reopens the draft, not the link.
  function dropStarterParam() {
    try {
      const u = new URL(location.href);
      if (u.searchParams.get('from') !== 'starter') return;
      u.searchParams.delete('from');
      history.replaceState(history.state, '', `${u.pathname}${u.search}${u.hash}`);
    } catch (_) {}
  }
  const bootAsSample = standaloneVm || isSampleMode();
  const state = {
    product: bootAsSample ? sampleProduct() : neutralProduct(),
    original: bootAsSample ? originalSample : '',
    image: bootAsSample ? originalSample : '',
    imageMode: 'original',
    imageMeta: null,
    imageFrame: { fit: 'contain', x: 0, y: 0 },
    source: bootAsSample ? 'Suggested from the artist example' : 'Suggested from my workspace',
    shopWebsiteUrl: '', cta: '', why_this: '', idea_id: null,
    handoffId: null, handoff: null,
    setupPostId: null, setupPostTitle: '', draftBaselineText: '',
    // The starter this draft came from: {flow, title, channel, postId}. postId is set once the
    // account has it posted.
    starterPost: null,
    campaignId: null, campaignName: '', campaignOfferRef: '', campaignPostId: null,
    channel: 'instagram',
    format: 'image',
    goal: 'visits',
    salesGoal: null,
    performance: null,
    plans: {},
    edits: {},
    selected: 0,
    posted: {},
    copied: {},
    offers: {},
    busy: false,
    revision: 0,
    paint: 0,
    live: false,
    readiness: null,
  };

  const draftNamespace = 'daily';
  const CMP_ID_RE = /^cmp_[0-9a-f]{12}$/;
  const CPOST_ID_RE = /^cpost_[0-9a-f]{12}$/;
  let campaignPostState = null;
  let linkedCampaignEvidence = null;

  const EVIDENCE_CHANNEL_LABELS = {
    ...names,
    instagram_feed: 'Instagram',
    instagram_story: 'Instagram Story',
    instagram_reel: 'Instagram',
    facebook_feed: 'Facebook',
    shop_direct: 'Website',
  };

  function shortDate(value) {
    if (!value || typeof value !== 'string') return '';
    const d = new Date(value);
    if (Number.isNaN(d.getTime())) return '';
    return d.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
  }

  function formatMonthDay(value) {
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
      return d.toLocaleDateString('en-US', { month: 'short', day: 'numeric', timeZone: 'UTC' });
    }
    const d = new Date(trimmed);
    if (Number.isNaN(d.getTime())) return '';
    return d.toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
  }

  function isReportedNumber(value) {
    return typeof value === 'number' && Number.isFinite(value);
  }

  function formatRevenueValue(value) {
    const raw = String(value);
    if (Number.isInteger(value)) return `$${raw}`;
    if (/^-?\d+\.\d$/.test(raw)) return `$${raw}0`;
    return `$${raw}`;
  }

  function formatEvidenceMetrics(result) {
    if (!result || typeof result !== 'object') return [];
    const typed = Array.isArray(result.measured) || result.status === 'unknown';
    if (typed && result.status === 'unknown') return [];
    const allowed = typed ? new Set(result.measured || []) : null;
    const has = (key) => (!allowed || allowed.has(key)) && isReportedNumber(result[key]);
    const parts = [];
    if (has('signups')) {
      parts.push(
        `${result.signups} ${result.signups === 1 ? 'new subscriber' : 'new subscribers'}`
      );
    }
    if (has('inquiries')) {
      parts.push(`${result.inquiries} ${result.inquiries === 1 ? 'inquiry' : 'inquiries'}`);
    }
    if (has('bookings')) {
      parts.push(`${result.bookings} ${result.bookings === 1 ? 'booking' : 'bookings'}`);
    }
    if (has('orders')) {
      const unit = isBooks()
        ? (result.orders === 1 ? 'copy sold' : 'copies sold')
        : (result.orders === 1 ? 'order' : 'orders');
      parts.push(`${result.orders} ${unit}`);
    }
    if (has('clicks')) {
      parts.push(`${result.clicks} ${result.clicks === 1 ? 'click' : 'clicks'}`);
    }
    if (has('reach')) {
      parts.push(`${result.reach} reached`);
    }
    if (has('revenue')) {
      parts.push(`${formatRevenueValue(result.revenue)} revenue`);
    }
    return parts;
  }

  function evidenceChannelLabel(channel) {
    if (typeof channel !== 'string') return '';
    const trimmed = channel.trim();
    if (!trimmed) return '';
    const key = trimmed.toLowerCase();
    if (key === 'other') return '';
    return Object.hasOwn(EVIDENCE_CHANNEL_LABELS, key) ? EVIDENCE_CHANNEL_LABELS[key] : trimmed;
  }

  function buildLastResultParts(result) {
    const title =
      typeof result?.title === 'string' && result.title.trim() ? result.title.trim() : 'Your post';
    const chLabel = evidenceChannelLabel(result?.channel);
    const dateLabel = formatMonthDay(result?.date);
    const metrics = formatEvidenceMetrics(result);
    let contextSuffix = '';
    if (chLabel) contextSuffix += ` on ${chLabel}`;
    if (dateLabel) contextSuffix += `, ${dateLabel}`;
    const isUnknown = result?.status === 'unknown';
    const tail = isUnknown
      ? `${contextSuffix}, numbers not known yet`
      : metrics.length
      ? `${contextSuffix}: ${metrics.join(', ')}`
      : `${contextSuffix}, numbers not reported`;
    return { title, tail };
  }

  function safeLogHref(raw) {
    if (typeof raw !== 'string') return '';
    const trimmed = raw.trim();
    if (
      !trimmed ||
      trimmed.length > 2048 ||
      !trimmed.startsWith('/progress') ||
      trimmed.startsWith('//') ||
      /[\x00-\x20\x7f]/.test(trimmed)
    ) {
      return '';
    }
    const base =
      typeof location !== 'undefined' && location?.origin && location.origin !== 'null'
        ? location.origin
        : 'https://example.invalid';
    const resolved = safeURL(`${base}${trimmed}`);
    if (!resolved) return '';
    try {
      const u = new URL(resolved);
      if (u.origin !== base || u.pathname !== '/progress') return '';
      return `${u.pathname}${u.search}${u.hash}`;
    } catch (_) {
      return '';
    }
  }

  function extractCampaignEvidence(view) {
    const rawResult =
      view?.last_result && typeof view.last_result === 'object' ? view.last_result : null;
    const channel = view?.channel_history?.experiment_channel;
    const advice = view?.next_change;
    const experiment = channel && view?.campaign?.status === 'active' && !view.needs_review
      && channel === view.campaign.channel && advice?.kind === 'repeat_with_one_change'
      && typeof advice.why === 'string' && typeof advice.change === 'string'
      ? { channel, goal: view.campaign.goal, why: advice.why, change: advice.change }
      : null;
    return {
      experiment,
      researchCheckedAt:
        typeof view?.research_checked_at === 'string' ? view.research_checked_at : null,
      lastResult: rawResult
        ? {
            title: typeof rawResult.title === 'string' ? rawResult.title : null,
            channel: typeof rawResult.channel === 'string' ? rawResult.channel : null,
            date: typeof rawResult.date === 'string' ? rawResult.date : null,
            status: typeof rawResult.status === 'string' ? rawResult.status : null,
            measured: Array.isArray(rawResult.measured)
              ? rawResult.measured.filter((k) => typeof k === 'string')
              : null,
            signups: isReportedNumber(rawResult.signups) ? rawResult.signups : null,
            inquiries: isReportedNumber(rawResult.inquiries) ? rawResult.inquiries : null,
            bookings: isReportedNumber(rawResult.bookings) ? rawResult.bookings : null,
            orders: isReportedNumber(rawResult.orders) ? rawResult.orders : null,
            clicks: isReportedNumber(rawResult.clicks) ? rawResult.clicks : null,
            reach: isReportedNumber(rawResult.reach) ? rawResult.reach : null,
            revenue: isReportedNumber(rawResult.revenue) ? rawResult.revenue : null,
            post_id: typeof rawResult.post_id === 'string' ? rawResult.post_id : null,
          }
        : null,
      logHref: safeLogHref(view?.log_href),
    };
  }

  function isCampaignPostReadOnly() {
    return Boolean(campaignPostState && campaignPostState.serverPost?.status === 'posted');
  }

  function mapCampaignPostFormat(channel, rawFormat, hasPhoto) {
    const ch = String(channel || '').toLowerCase();
    const fmt = String(rawFormat || '').toLowerCase();
    if (ch === 'pinterest') return fmt.includes('video') ? 'video' : 'image';
    if (ch === 'tiktok' || fmt.includes('video') || fmt.includes('reel')) return 'video';
    if (ch === 'email' || ch === 'x' || fmt.includes('newsletter') || fmt.includes('text')) return 'text';
    if (ch === 'linkedin' && !hasPhoto) return 'text';
    return 'image';
  }

  function extractWordsFromPost(post) {
    return {
      hook: String(post?.hook || '').trim(),
      caption: String(post?.caption || '').trim(),
      cta: String(post?.cta || '').trim(),
      destination_url: String(post?.destination_url || '').trim(),
    };
  }

  function currentCampaignPostWords() {
    return {
      hook: String($('postHook')?.value || '').trim(),
      caption: String($('postCaption')?.value || '').trim(),
      cta: $('campaignPostCta') ? String($('campaignPostCta').value || '').trim() : String(state.cta || '').trim(),
      destination_url: $('campaignPostDestUrl') ? String($('campaignPostDestUrl').value || '').trim() : String(state.product.destination_url || '').trim(),
    };
  }

  function campaignPostDirtyChanges() {
    if (!campaignPostState || isCampaignPostReadOnly()) return {};
    const cur = currentCampaignPostWords();
    const base = campaignPostState.loadedWords || { hook: '', caption: '', cta: '', destination_url: '' };
    const diff = {};
    for (const key of ['hook', 'caption', 'cta', 'destination_url']) {
      if (cur[key] !== base[key]) diff[key] = cur[key];
    }
    // The seller typed or changed this link, so the server keeps it on the next draft as is,
    // a social or community page included (Dec 26). Only the seller's own edits set this.
    if ('destination_url' in diff && campaignPostState.linkFromSeller) diff.destination_source = 'seller';
    return diff;
  }

  function serverWordsDifferFromLoaded(serverPost, loadedWords) {
    if (!serverPost || !loadedWords) return true;
    const srv = extractWordsFromPost(serverPost);
    return (
      srv.hook !== loadedWords.hook ||
      srv.caption !== loadedWords.caption ||
      srv.cta !== loadedWords.cta ||
      srv.destination_url !== loadedWords.destination_url ||
      serverPost.status === 'posted'
    );
  }

  async function fetchCampaignsList(ownerId) {
    const resp = await fetch('/api/v1/campaigns', {
      credentials: 'same-origin',
      cache: 'no-store',
      headers: { 'X-Muse-Owner': ownerId },
    });
    const data = await resp.json().catch(() => ({}));
    return { ok: resp.ok, status: resp.status, data };
  }

  async function createOrResumeCampaignPost(ownerId, campaignId, requestId, initialVersion) {
    const send = async (version) => {
      const resp = await fetch(`/api/v1/campaigns/${encodeURIComponent(campaignId)}/posts`, {
        method: 'POST',
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json', 'X-Muse-Owner': ownerId },
        body: JSON.stringify({
          request_id: requestId,
          expected_owner: ownerId,
          expected_version: version,
        }),
      });
      const data = await resp.json().catch(() => ({}));
      return { ok: resp.ok, status: resp.status, data };
    };
    try {
      let res = await send(initialVersion);
      if (res.status === 409 && typeof res.data?.server_version === 'number') {
        res = await send(res.data.server_version);
      }
      if (res.ok && res.data?.post) {
        return {
          ok: true,
          post: res.data.post,
          created: Boolean(res.data.created),
          version: Number(res.data.version ?? initialVersion),
        };
      }
      const detail = typeof res.data?.detail === 'string' && res.data.detail.trim()
        ? res.data.detail.trim()
        : 'We could not prepare the next post right now. You can still write your draft below.';
      return { ok: false, status: res.status, detail };
    } catch (_) {
      return {
        ok: false,
        status: 0,
        detail: 'We could not reach the server to prepare the next post. You can still write your draft below.',
      };
    }
  }

  async function patchCampaignPost(changes, { showError = true } = {}) {
    if (!campaignPostState || !draftOwner || isEffectiveSample()) {
      return { ok: true, skipped: true };
    }
    const keys = Object.keys(changes || {});
    if (!keys.length) {
      return { ok: true, unchanged: true, post: campaignPostState.serverPost, version: campaignPostState.version };
    }
    const ownerAtStart = draftOwner;
    const epochAtStart = draftEpoch;
    const { campaignId, postId } = campaignPostState;
    const send = async (version) => {
      const resp = await fetch(
        `/api/v1/campaigns/${encodeURIComponent(campaignId)}/posts/${encodeURIComponent(postId)}`,
        {
          method: 'PATCH',
          credentials: 'same-origin',
          headers: { 'Content-Type': 'application/json', 'X-Muse-Owner': ownerAtStart },
          body: JSON.stringify({
            ...changes,
            expected_owner: ownerAtStart,
            expected_version: version,
          }),
        }
      );
      const data = await resp.json().catch(() => ({}));
      return { ok: resp.ok, status: resp.status, data };
    };

    try {
      let res = await send(campaignPostState.version);
      if (!currentOwner(epochAtStart, ownerAtStart)) return { ok: false, aborted: true };

      if (res.status === 409) {
        const fresh = await fetchCampaignsList(ownerAtStart);
        if (!currentOwner(epochAtStart, ownerAtStart)) return { ok: false, aborted: true };
        const freshViews = Array.isArray(fresh.data?.campaigns) ? fresh.data.campaigns : [];
        const freshView = freshViews.find(v => v?.campaign?.id === campaignId);
        const freshPost = Array.isArray(freshView?.posts)
          ? freshView.posts.find(p => p && p.id === postId)
          : null;
        const freshVersion =
          typeof fresh.data?.version === 'number'
            ? fresh.data.version
            : (typeof res.data?.server_version === 'number' ? res.data.server_version : null);

        if (freshView) {
          campaignPostState.evidence = extractCampaignEvidence(freshView);
        }

        if (freshPost && serverWordsDifferFromLoaded(freshPost, campaignPostState.loadedWords)) {
          if (keys.length === 1 && keys[0] === 'status' && changes.status === 'posted' && freshPost.status === 'posted') {
            if (typeof freshVersion === 'number') campaignPostState.version = freshVersion;
            campaignPostState.serverPost = freshPost;
            campaignPostState.loadedWords = extractWordsFromPost(freshPost);
            return { ok: true, post: freshPost, version: campaignPostState.version };
          }
          const msg = 'This post changed on another device. Reload to see it.';
          if (showError) {
            notice(msg, true);
            draftStatus(msg);
          }
          return { ok: false, status: 409, conflict: true, detail: msg };
        }

        if (typeof freshVersion === 'number') {
          campaignPostState.version = freshVersion;
          res = await send(freshVersion);
          if (!currentOwner(epochAtStart, ownerAtStart)) return { ok: false, aborted: true };
        }
      }

      if (!res.ok) {
        const detail = typeof res.data?.detail === 'string' && res.data.detail.trim()
          ? res.data.detail.trim()
          : 'We could not save this post right now. Your edits are still here.';
        if (showError) notice(detail, true);
        return { ok: false, status: res.status, detail };
      }

      const updatedPost = res.data?.post || campaignPostState.serverPost;
      const nextVersion = typeof res.data?.version === 'number' ? res.data.version : campaignPostState.version;
      campaignPostState.version = nextVersion;
      campaignPostState.serverPost = updatedPost;
      campaignPostState.loadedWords = extractWordsFromPost(updatedPost);
      if ('destination_url' in changes) campaignPostState.linkFromSeller = false;
      state.cta = String(updatedPost.cta || '').trim();
      state.product.destination_url = safeURL(updatedPost.destination_url || '') || '';
      if ($('campaignPostDestUrl') && typeof updatedPost.destination_url === 'string' && 'destination_url' in changes) {
        $('campaignPostDestUrl').value = updatedPost.destination_url;
      }
      window.dispatchEvent?.(new CustomEvent('muse:workspace-version', { detail: { owner: ownerAtStart, version: nextVersion } }));
      return { ok: true, post: updatedPost, version: nextVersion };
    } catch (_) {
      const msg = 'We could not reach the server to save this post. Your edits are still here.';
      if (showError) notice(msg, true);
      return { ok: false, status: 0, detail: msg };
    }
  }

  function savedPagePhotoCandidates(wsDoc) {
    const seen = new Set();
    const list = [];
    const add = (url, title, sourceUrl, sourceLabel) => {
      const clean = safeURL(url) || (imageSource(url) && !inline(url) ? url : '');
      if (!clean || seen.has(clean)) return;
      seen.add(clean);
      list.push({
        id: `own-photo-${list.length + 1}`,
        title: String(title || 'Saved page photo').slice(0, 140),
        image_data_url: clean,
        image_url: clean,
        source_url: safeURL(sourceUrl) || '',
        source_label: sourceLabel || 'From your pages',
        width: null,
        height: null,
        is_low_res: false,
        provenance: 'website',
      });
    };
    const entries = Array.isArray(wsDoc?.preferences?.memory_entries) ? wsDoc.preferences.memory_entries : [];
    for (const e of entries) {
      if (e && typeof e === 'object' && e.status !== 'dismissed' && typeof e.image === 'string') {
        add(e.image, e.title || e.value, e.source_url || e.url, 'From your pages');
      }
    }
    const res = wsDoc?.preferences?.profile_meta?.research || {};
    const allPosts = [
      ...(Array.isArray(res.first_posts) ? res.first_posts : []),
      ...(Array.isArray(res.past_posts) ? res.past_posts : []),
      ...(Array.isArray(wsDoc?.campaign_posts) ? wsDoc.campaign_posts : []),
    ];
    for (const p of allPosts) {
      if (p && typeof p === 'object' && typeof p.photo_url === 'string' && p.photo_url) {
        add(p.photo_url, p.offer_ref || p.hook || 'Saved post photo', p.offer_source_url || p.destination_url || '', 'From your posts');
      }
    }
    return list;
  }

  function syncCampaignPostReadOnly() {
    const hasCpost = Boolean(campaignPostState);
    const ro = isCampaignPostReadOnly();
    const hookEl = $('postHook');
    const capEl = $('postCaption');
    const ctaEl = $('campaignPostCta');
    const destEl = $('campaignPostDestUrl');
    if (hookEl) {
      hookEl.readOnly = ro;
      hookEl.setAttribute?.('aria-readonly', String(ro));
    }
    if (capEl) {
      capEl.readOnly = ro;
      capEl.setAttribute?.('aria-readonly', String(ro));
      capEl.maxLength = hasCpost ? 1200 : 2200;
    }
    if (ctaEl) {
      ctaEl.readOnly = ro;
      ctaEl.setAttribute?.('aria-readonly', String(ro));
    }
    if (destEl) {
      destEl.readOnly = ro;
      destEl.setAttribute?.('aria-readonly', String(ro));
    }
    const reviewedEl = $('reviewed');
    if (ro) {
      if (reviewedEl) {
        reviewedEl.checked = true;
        reviewedEl.disabled = true;
      }
      if ($('format')) $('format').disabled = true;
      document.querySelectorAll?.('[data-channel], #moreChannelsBtn').forEach(b => { b.disabled = true; });
      if ($('changeItemToggle')) $('changeItemToggle').disabled = true;
      if ($('openSetup')) $('openSetup').disabled = true;
      if ($('photo')) $('photo').disabled = true;
      if ($('uploadPhotoLabel')) $('uploadPhotoLabel').hidden = true;
      if ($('noPhotoAddBtn')) $('noPhotoAddBtn').disabled = true;
      if ($('museImage')) $('museImage').disabled = true;
      if ($('useOriginal')) $('useOriginal').disabled = true;
      if ($('musePlan')) $('musePlan').disabled = true;
      if ($('saveAccountDraft')) $('saveAccountDraft').disabled = true;
      if ($('loadAccountDraft')) $('loadAccountDraft').disabled = true;
      if ($('todayFrameControls')) $('todayFrameControls').hidden = true;
    } else if (!state.busy) {
      if (reviewedEl) reviewedEl.disabled = false;
      if ($('format')) $('format').disabled = false;
      document.querySelectorAll?.('[data-channel], #moreChannelsBtn').forEach(b => { b.disabled = false; });
      if ($('changeItemToggle')) $('changeItemToggle').disabled = false;
      if ($('openSetup')) $('openSetup').disabled = false;
      if ($('photo')) $('photo').disabled = false;
      if ($('uploadPhotoLabel')) $('uploadPhotoLabel').hidden = false;
      if ($('noPhotoAddBtn')) $('noPhotoAddBtn').disabled = false;
      if ($('saveAccountDraft')) $('saveAccountDraft').disabled = false;
      if ($('loadAccountDraft')) $('loadAccountDraft').disabled = false;
      if ($('todayFrameControls')) $('todayFrameControls').hidden = false;
    }
  }

  const SKIP_REASON_OPTIONS = [
    { key: 'not_my_voice', label: 'Not my voice' },
    { key: 'not_true', label: 'Not true for me' },
    { key: 'wrong_audience', label: 'Wrong audience' },
    { key: 'no_time', label: 'No time right now' },
    { key: 'other', label: 'Other' },
  ];
  const SKIP_REASON_LABELS = Object.fromEntries(SKIP_REASON_OPTIONS.map(o => [o.key, o.label]));
  const DEPRIORITIZING_SKIP_REASONS = new Set(['not_my_voice', 'not_true']);
  const DRAFT_EVIDENCE_LABELS = {
    fact: 'From your page',
    reading: 'Our reading',
    buyer_search: 'Buyer search',
    competitor: 'Similar business',
    audience: 'Our reading',
  };
  const LINE_SOURCE_LABELS = {
    suggestion: 'Suggested',
    own_words: 'Your words',
    ask: 'Your turn',
    fact: 'Saved fact',
  };

  function shortEvidenceSource(url) {
    const clean = safeURL(url);
    if (!clean) return '';
    try {
      const parsed = new URL(clean);
      const host = parsed.hostname.replace(/^www\./i, '');
      const path = parsed.pathname && parsed.pathname !== '/' ? parsed.pathname.replace(/\/+$/, '') : '';
      const full = path ? `${host}${path}` : host;
      return full.length > 42 ? `${full.slice(0, 39)}...` : full;
    } catch (_) {
      return '';
    }
  }

  function structureFollowsWords(post) {
    if (!post || typeof post !== 'object') return false;
    const sName = String(post.structure_name || '').trim();
    if (!sName || post.cell_match === 'none') return false;
    const asks = Array.isArray(post.structure_asks) ? post.structure_asks.filter(Boolean) : [];
    const steps = asks.length
      ? asks
      : (Array.isArray(post.structure_steps) ? post.structure_steps.filter(Boolean) : []);
    const fillable = steps.length > 1 ? steps.length - 1 : steps.length;
    const lineSources = Array.isArray(post.line_sources) ? post.line_sources.filter(Boolean) : [];
    if (lineSources.length) {
      const realStepSources = lineSources.filter(
        s => s === 'suggestion' || s === 'own_words' || s === 'ask'
      );
      if (!realStepSources.length) return false;
      if (fillable > 0 && lineSources.length < fillable) return false;
      return true;
    }
    const hSrc = String(post.hook_source || '').toLowerCase();
    const cSrc = String(post.caption_source || '').toLowerCase();
    if (hSrc === 'fact' || cSrc === 'fact') return false;
    return Boolean(hSrc || cSrc);
  }

  function renderSkipReasonBar(post) {
    const bar = $('skipReasonBar');
    if (!bar || typeof document.createElement !== 'function') return;
    const show = Boolean(
      campaignPostState
      && post
      && String(post.status || '').toLowerCase() === 'skipped'
      && !isEffectiveSample()
    );
    bar.hidden = !show;
    bar.replaceChildren?.();
    if (!show) return;

    const currentReason = String(post.skip_reason || '').trim();
    const prompt = document.createElement('p');
    prompt.className = 'today-skip-reason-prompt';
    prompt.textContent = 'Why skip this? (optional)';
    bar.append(prompt);

    const chips = document.createElement('div');
    chips.className = 'today-skip-reason-chips';
    SKIP_REASON_OPTIONS.forEach(({ key, label }) => {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'quiet today-skip-chip';
      btn.setAttribute('data-skip-reason', key);
      btn.setAttribute('aria-pressed', String(currentReason === key));
      btn.textContent = label;
      btn.disabled = Boolean(state.busy);
      btn.addEventListener('click', async () => {
        if (state.busy || !campaignPostState || isCampaignPostReadOnly()) return;
        const active = String(campaignPostState.serverPost?.skip_reason || '').trim();
        if (active === key) return;
        lock(true);
        try {
          const res = await patchCampaignPost({ skip_reason: key });
          if (!res.ok) return;
          if (campaignPostState?.serverPost && !campaignPostState.serverPost.skip_reason) {
            campaignPostState.serverPost = { ...campaignPostState.serverPost, skip_reason: key };
          }
          persist();
          render();
        } finally {
          lock(false);
        }
      });
      chips.append(btn);
    });
    bar.append(chips);

    if (currentReason && SKIP_REASON_LABELS[currentReason]) {
      const saved = document.createElement('p');
      saved.className = 'today-skip-reason-status';
      saved.setAttribute('data-skip-reason-status', currentReason);
      saved.setAttribute('role', 'status');
      saved.setAttribute('aria-live', 'polite');
      saved.textContent = DEPRIORITIZING_SKIP_REASONS.has(currentReason)
        ? `Saved: ${SKIP_REASON_LABELS[currentReason]}. We'll try a different angle next time.`
        : `Saved: ${SKIP_REASON_LABELS[currentReason]}.`;
      bar.append(saved);
    }
  }

  function renderCampaignPostEvidence(container, evidence, draft) {
    if (!container || typeof document.createElement !== 'function') return;
    const researchDate = formatMonthDay(evidence?.researchCheckedAt);
    const lastResult = evidence?.lastResult || null;
    const logHref = safeLogHref(evidence?.logHref);
    const experiment = draft?.status === 'draft' && evidence?.experiment
      && evidence.experiment.channel === draft.channel && draft.channel === state.channel
      && (!draft.goal || draft.goal === evidence.experiment.goal)
      ? evidence.experiment : null;
    const lineSources = Array.isArray(draft?.line_sources)
      ? draft.line_sources.filter(s => typeof s === 'string' && s.trim())
      : [];
    const draftEvidence = Array.isArray(draft?.evidence)
      ? draft.evidence.filter(item => item && typeof item === 'object' && typeof item.text === 'string' && item.text.trim())
      : [];
    const key = JSON.stringify({ researchDate, lastResult, logHref, experiment, lineSources, draftEvidence });
    if (!container.hidden && container.dataset?.evidenceKey === key) return;

    container.hidden = false;
    if (container.dataset) container.dataset.evidenceKey = key;
    container.replaceChildren?.();

    const heading = document.createElement('p');
    heading.className = 'eyebrow';
    heading.textContent = 'What this is based on';
    container.append(heading);

    if (lineSources.length) {
      const sourceRow = document.createElement('div');
      sourceRow.className = 'today-cpost-line-sources';
      sourceRow.setAttribute('data-draft-line-sources', '');
      lineSources.forEach((src, idx) => {
        const chip = document.createElement('span');
        chip.className = 'today-cpost-source-chip';
        chip.setAttribute('data-line-source', src);
        const lineName = idx === 0 ? 'Opening' : `Line ${idx + 1}`;
        const label = LINE_SOURCE_LABELS[src] || src;
        chip.textContent = `${lineName}: ${label}`;
        sourceRow.append(chip);
      });
      container.append(sourceRow);
    }

    if (draftEvidence.length) {
      const list = document.createElement('ul');
      list.className = 'today-cpost-evidence-list';
      list.setAttribute('data-draft-evidence-list', '');
      draftEvidence.forEach((item) => {
        const kind = String(item.kind || '').trim();
        const text = String(item.text || '').trim();
        if (!text) return;
        const li = document.createElement('li');
        li.className = 'today-cpost-evidence-item';
        li.setAttribute('data-evidence-kind', kind || 'note');

        const tag = document.createElement('span');
        tag.className = 'today-cpost-evidence-tag';
        tag.textContent = DRAFT_EVIDENCE_LABELS[kind] || 'Saved note';

        const body = document.createElement('span');
        body.className = 'today-cpost-evidence-text';
        body.textContent = text;
        li.append(tag, body);

        const safeSource = safeURL(item.source_url || '');
        if (safeSource) {
          const link = document.createElement('a');
          link.className = 'today-cpost-evidence-source';
          link.setAttribute('data-evidence-source-link', '');
          link.href = safeSource;
          link.target = '_blank';
          link.rel = 'noopener noreferrer';
          link.textContent = shortEvidenceSource(safeSource);
          li.append(link);
        }
        list.append(li);
      });
      if (list.children.length) container.append(list);
    }

    if (researchDate) {
      const researchLine = document.createElement('p');
      researchLine.className = 'today-cpost-evidence-line';
      researchLine.setAttribute('data-evidence-research', '');
      researchLine.textContent = `Research checked ${researchDate}`;
      container.append(researchLine);
    }

    if (lastResult) {
      const { title, tail } = buildLastResultParts(lastResult);
      const resultLine = document.createElement('p');
      resultLine.className = 'today-cpost-evidence-line today-cpost-evidence-result';
      resultLine.setAttribute('data-evidence-last-result', '');

      const prefixSpan = document.createElement('span');
      prefixSpan.textContent = 'Last result: ';
      const titleSpan = document.createElement('span');
      titleSpan.className = 'today-cpost-evidence-title';
      titleSpan.setAttribute('data-evidence-result-title', '');
      titleSpan.title = title;
      titleSpan.textContent = title;
      const tailSpan = document.createElement('span');
      tailSpan.textContent = tail;

      resultLine.append(prefixSpan, titleSpan, tailSpan);
      container.append(resultLine);
    } else {
      const emptyRow = document.createElement('div');
      emptyRow.className = 'today-cpost-evidence-empty';
      emptyRow.setAttribute('data-evidence-no-result', '');

      const emptyText = document.createElement('span');
      emptyText.className = 'today-cpost-evidence-line';
      emptyText.textContent = 'No result logged yet';
      emptyRow.append(emptyText);

      if (logHref) {
        const logLink = document.createElement('a');
        logLink.className = 'today-cpost-evidence-log-link';
        logLink.setAttribute('data-evidence-log-link', '');
        logLink.href = logHref;
        logLink.textContent = 'Log how it did';
        emptyRow.append(logLink);
      }
      container.append(emptyRow);
    }
    if (experiment) {
      const line = document.createElement('p');
      line.className = 'today-cpost-evidence-line';
      line.setAttribute('data-evidence-experiment', '');
      const suggestion = document.createElement('strong');
      suggestion.textContent = experiment.change;
      line.append(experiment.why + ' ', suggestion);
      container.append(line);
    }
  }

  function renderCampaignPostUi() {
    const fields = $('campaignPostFields');
    const guide = $('campaignPostGuide');
    const evidenceBox = $('campaignPostEvidence');
    const skipBtn = $('skipCampaignPost');
    const bringBackBtn = $('bringBackCampaignPost');
    const markBtn = $('markPosted');
    const weekSection = typeof document.querySelector === 'function' ? document.querySelector('.week') : null;
    const hasCpost = Boolean(campaignPostState);

    if (fields) fields.hidden = !hasCpost;
    if (weekSection) weekSection.hidden = hasCpost;

    if (!hasCpost) {
      if (guide) {
        guide.hidden = true;
        guide.replaceChildren?.();
      }
      if (evidenceBox) {
        if (linkedCampaignEvidence && state.campaignId) {
          renderCampaignPostEvidence(evidenceBox, linkedCampaignEvidence);
        } else {
          evidenceBox.hidden = true;
          if (evidenceBox.dataset) delete evidenceBox.dataset.evidenceKey;
          evidenceBox.replaceChildren?.();
        }
      }
      renderSkipReasonBar(null);
      if (skipBtn) skipBtn.hidden = true;
      if (bringBackBtn) bringBackBtn.hidden = true;
      if (markBtn) markBtn.hidden = false;
      return;
    }

    const post = campaignPostState.serverPost || {};
    renderCampaignPostEvidence(evidenceBox, campaignPostState.evidence, post);
    const status = String(post.status || 'draft').toLowerCase();
    const postedDate = status === 'posted' ? shortDate(post.posted_at || '') : '';
    const match = String(post.cell_match || 'none');
    const isRevisit = Boolean(post.revisit);
    const angleReason = String(post.angle_reason || '').trim();

    if (guide && typeof document.createElement === 'function') {
      guide.hidden = false;
      guide.replaceChildren?.();
      if (guide.dataset) {
        guide.dataset.cellMatch = match;
        guide.dataset.structureId = String(post.structure_id || '');
        guide.dataset.revisit = String(isRevisit);
      }

      const heading = document.createElement('p');
      heading.className = 'eyebrow';
      heading.textContent = 'Where this draft came from';
      guide.append(heading);

      const origin = document.createElement('p');
      origin.className = 'today-cpost-origin';
      const chName = names[post.channel] || post.channel || 'this channel';
      if (match === 'exact') {
        origin.textContent = `Built from your saved research and our ${chName} guide. No new research was run.`;
      } else if (match === 'other_kind') {
        origin.textContent = 'Built from your saved research and a guide written for another kind of seller. Check that the angle fits your work. No new research was run.';
      } else {
        origin.textContent = 'There is no playbook for this channel and goal yet, so this draft uses your saved research only. No new research was run.';
      }
      guide.append(origin);

      // Setup suggested some of these words (Dec 27): say so, and ask the seller to check them.
      if (post.hook_source === 'suggestion' || post.caption_source === 'suggestion') {
        const suggested = document.createElement('p');
        suggested.className = 'today-cpost-suggested';
        suggested.setAttribute('data-cpost-suggested', 'true');
        const offerName = String(post.offer_ref || '').trim() || 'your offer';
        suggested.textContent = `We suggested some of these words for ${offerName}, from your profile and how similar businesses describe their work. Make sure they're true for you before you post.`;
        guide.append(suggested);
      }

      if (angleReason) {
        const reasonP = document.createElement('p');
        reasonP.className = 'today-cpost-angle-reason';
        reasonP.setAttribute('data-cpost-angle-reason', 'true');
        const strong = document.createElement('strong');
        strong.textContent = 'Why this angle: ';
        const textSpan = document.createElement('span');
        textSpan.textContent = angleReason;
        reasonP.append(strong, textSpan);
        guide.append(reasonP);
      }
      if (isRevisit) {
        const rev = document.createElement('p');
        rev.className = 'today-cpost-revisit';
        rev.setAttribute('data-cpost-revisit', 'true');
        rev.textContent = 'Every angle for this offer has been used once, so this draft comes back to this one.';
        guide.append(rev);
      }

      const sName = String(post.structure_name || '').trim();
      // The seller-facing asks (playbook v2, Dec 27); a draft made before then has only the
      // playbook's steps, which it lists as before.
      const asks = Array.isArray(post.structure_asks) ? post.structure_asks.filter(Boolean) : [];
      const steps = asks.length
        ? asks
        : (Array.isArray(post.structure_steps) ? post.structure_steps.filter(Boolean) : []);
      if (sName && match !== 'none') {
        const titleP = document.createElement('p');
        const follows = structureFollowsWords(post);
        titleP.setAttribute('data-cpost-structure-label', follows ? 'follows' : 'guide-only');
        const strong = document.createElement('strong');
        if (follows) {
          strong.textContent = `Structure: ${sName}`;
          titleP.append(strong);
        } else {
          strong.textContent = `Guide for this angle: ${sName}`;
          const noteSpan = document.createElement('span');
          noteSpan.className = 'today-cpost-muted';
          noteSpan.textContent = " (these words don't follow every step yet)";
          titleP.append(strong, noteSpan);
        }
        guide.append(titleP);
      }
      if (steps.length) {
        const ol = document.createElement('ol');
        ol.className = 'today-cpost-steps';
        steps.forEach((step) => {
          const li = document.createElement('li');
          li.textContent = String(step);
          ol.append(li);
        });
        guide.append(ol);
      }

      if (status === 'posted') {
        const roNote = document.createElement('p');
        roNote.className = 'today-cpost-readonly-note';
        roNote.setAttribute('data-cpost-readonly', 'true');
        roNote.textContent = postedDate
          ? `Posted ${postedDate}. This post is read-only. You can still copy, download, or log results.`
          : 'Posted. This post is read-only. You can still copy, download, or log results.';
        guide.append(roNote);
      } else if (status === 'skipped') {
        const skNote = document.createElement('p');
        skNote.className = 'today-cpost-readonly-note';
        skNote.setAttribute('data-cpost-skipped', 'true');
        skNote.textContent = 'This post is skipped. Bring it back to draft when you want to use it.';
        guide.append(skNote);
      }
    }

    renderSkipReasonBar(post);

    const postedEl = $('postedStatus');
    const logEl = $('logResultLink');
    if (status === 'posted') {
      if (markBtn) markBtn.hidden = true;
      if (skipBtn) skipBtn.hidden = true;
      if (bringBackBtn) bringBackBtn.hidden = true;
      if (postedEl) {
        if (postedEl.dataset) postedEl.dataset.postState = 'posted';
        postedEl.textContent = postedDate ? `Posted ${postedDate}` : 'Posted';
      }
      if (logEl) {
        logEl.href = buildLogResultHref();
        logEl.hidden = false;
      }
    } else if (status === 'skipped') {
      if (markBtn) markBtn.hidden = true;
      if (skipBtn) skipBtn.hidden = true;
      if (bringBackBtn) bringBackBtn.hidden = false;
      if (postedEl) {
        if (postedEl.dataset) postedEl.dataset.postState = 'skipped';
        postedEl.textContent = 'Skipped';
      }
      if (logEl) logEl.hidden = true;
    } else {
      if (markBtn) markBtn.hidden = false;
      if (skipBtn) skipBtn.hidden = false;
      if (bringBackBtn) bringBackBtn.hidden = true;
    }
  }

  function openCampaignPost(view, post, version, shopName) {
    const campaign = view?.campaign || {};
    const cmpChannel = String(post?.channel || campaign.channel || '').toLowerCase();
    const rawPhoto = String(post?.photo_url || '').trim();
    const photoUrl = imageSource(rawPhoto) ? rawPhoto : safeURL(rawPhoto);
    const words = extractWordsFromPost(post);
    const title = String(post?.offer_ref || campaign.offer_ref || words.hook || shopName || 'Your campaign post').trim().slice(0, 180);

    campaignPostState = {
      campaignId: String(post.campaign_id || campaign.id),
      postId: String(post.id),
      version: Number(version || 0),
      serverPost: cloneDraft(post),
      loadedWords: { ...words },
      evidence: extractCampaignEvidence(view),
      // True once the seller types or changes the link here (campaignPostDirtyChanges).
      linkFromSeller: false,
    };

    applyingDraft = true;
    try {
      state.campaignId = campaignPostState.campaignId;
      state.campaignName = String(campaign.audience_name || '').trim();
      state.campaignOfferRef = title;
      state.campaignPostId = campaignPostState.postId;
      state.setupPostId = null;
      setupPostLabels = null;
      state.setupPostTitle = title.slice(0, 120);
      if (Object.hasOwn(names, cmpChannel)) {
        state.channel = cmpChannel;
        setupPostChannel = cmpChannel;
      }
      state.format = mapCampaignPostFormat(state.channel, post?.format, Boolean(photoUrl));
      state.selected = 0;
      state.draftBaselineText = `${words.hook}\n${words.caption}`.trim();
      state.cta = words.cta;
      state.product = {
        title,
        description: words.caption.slice(0, 1500),
        seller: shopName || state.product.seller || '',
        collection: '',
        price: '',
        destination_url: safeURL(words.destination_url) || '',
        destination: 'website',
        placeholder: false,
      };
      if (photoUrl) {
        state.original = photoUrl;
        state.image = photoUrl;
        state.imageMode = 'original';
      } else {
        state.original = '';
        state.image = '';
        state.imageMode = 'original';
      }
      state.source = 'From your campaign';
      state.why_this = `Drafted from your saved research for ${state.campaignName || 'this campaign'}. Edit the words before you post.`;
      ['image', 'video', 'text'].forEach(fmt => {
        state.edits[`${state.channel}:0:${fmt}`] = { hook: words.hook, caption: words.caption };
      });
      state.plans = {};
      if ($('campaignPostCta')) $('campaignPostCta').value = words.cta;
      if ($('campaignPostDestUrl')) $('campaignPostDestUrl').value = words.destination_url;
      if (post.status === 'posted') {
        state.posted[postIdentity()] = String(post.posted_at || new Date().toISOString());
      }
      setImportFailLine(false);
      populateSetup();
      render();
    } finally {
      applyingDraft = false;
    }
    persist();
  }

  function editorDocument() { return { schema: 1, ...Object.fromEntries(['product', 'original', 'image', 'imageMode', 'imageMeta', 'imageFrame', 'source', 'channel', 'selected', 'format', 'goal', 'salesGoal', 'performance', 'plans', 'edits', 'posted', 'copied', 'offers', 'cta', 'why_this', 'idea_id', 'handoffId', 'handoff', 'setupPostId', 'setupPostTitle', 'starterPost', 'draftBaselineText', 'campaignId', 'campaignName', 'campaignOfferRef', 'campaignPostId'].map(key => [key, state[key]])) }; }
  const isDraftObject = value => !!value && typeof value === 'object' && !Array.isArray(value);
  function applyDocument(data) {
    if (!data || (data.schema !== undefined && data.schema !== 1) || typeof data.product?.title !== 'string' || (data.original !== '' && !imageSource(data.original) && !safeURL(data.original))) throw new Error('Unsupported daily draft.');
    for (const key of ['plans', 'edits', 'posted', 'copied', 'offers']) if (data[key] !== undefined && !isDraftObject(data[key])) throw new Error('Invalid daily draft fields.');
    state.plans = {}; state.edits = {}; state.posted = {}; state.copied = {}; state.offers = {}; state.performance = null; state.salesGoal = null; state.cta = ''; state.why_this = ''; state.idea_id = null; state.handoffId = null; state.handoff = null; state.setupPostId = null; state.setupPostTitle = ''; state.starterPost = null; state.draftBaselineText = ''; state.campaignId = null; state.campaignName = ''; state.campaignOfferRef = ''; state.campaignPostId = null; state.imageMeta = null; state.imageFrame = { fit: 'contain', x: 0, y: 0 };
      for (const key of ['product', 'original', 'imageMeta', 'imageFrame', 'source', 'salesGoal', 'performance', 'posted', 'copied', 'offers', 'cta', 'why_this', 'idea_id', 'handoffId', 'handoff', 'setupPostId', 'setupPostTitle', 'starterPost', 'draftBaselineText', 'campaignId', 'campaignName', 'campaignOfferRef', 'campaignPostId']) if (data[key] !== undefined) state[key] = data[key];
      if (state.campaignId && !CMP_ID_RE.test(String(state.campaignId))) state.campaignId = null;
      if (state.campaignPostId && !CPOST_ID_RE.test(String(state.campaignPostId))) state.campaignPostId = null;
      if (!isDraftObject(state.handoff)) state.handoff = null;
      if (!isDraftObject(state.starterPost)) state.starterPost = null;
      if (!isDraftObject(state.imageFrame)) state.imageFrame = { fit: 'contain', x: 0, y: 0 };
      state.channel = Object.hasOwn(names, data.channel) ? data.channel : 'instagram';
      state.format = ['image', 'video', 'text'].includes(data.format) ? data.format : 'image';
      state.goal = ['visits', 'inquiries', 'sales'].includes(data.goal) ? data.goal : 'visits';
      if (data.plans && typeof data.plans === 'object') state.plans = data.plans;
      if (data.edits && typeof data.edits === 'object') state.edits = data.edits;
      const posts = state.plans[state.channel]?.posts;
      state.selected = Array.isArray(posts) && Number.isInteger(data.selected) && data.selected >= 0 && data.selected < posts.length ? data.selected : 0;
      state.image = (imageSource(data.image) || safeURL(data.image)) ? data.image : state.original;
      state.imageMode = data.imageMode === 'live' ? 'live' : 'original';
      state.product.destination_url = safeURL(state.product.destination_url);
      state.product.destination = normalizeDestination(state.product.destination);

    state.revision += 1; $('reviewed').checked = false; populateSetup(); render();
  }
  function persist() { persistDraft(); }

  // Editor-local adapter: keep this contract aligned in creator.js and today.js.
  let draftReady = false, draftOwner = null, draftOwnerBound = false, draftEpoch = 0, cloudBusy = false;
  let activeSampleMode = isSampleMode(), todayInitializedOnce = false;
  let cloudBase, conflictValue, recoveryDraft, applyingDraft = false;
  const cloneDraft = value => JSON.parse(JSON.stringify(value));
  const draftStatus = text => { $('draftStatus').textContent = text; };
  const isEffectiveSample = () => (typeof activeSampleMode === 'boolean' ? activeSampleMode : isSampleMode());
  const activeDestinations = () => isEffectiveSample() ? SAMPLE_DESTINATIONS : isBooks() ? BOOK_DESTINATIONS : OWN_DESTINATIONS;
  const normalizeDestination = key => Object.hasOwn(activeDestinations(), key) ? key : 'other';
  const shopLabel = key => activeDestinations()[normalizeDestination(key)];
  function syncDestinationOptions() {
    const select = $('destination');
    if (typeof select.replaceChildren === 'function') {
      select.replaceChildren();
      for (const [value, label] of Object.entries(activeDestinations())) {
        const option = document.createElement('option');
        option.value = value; option.textContent = label;
        select.append(option);
      }
    }
    state.product.destination = normalizeDestination(state.product.destination);
    select.value = state.product.destination;
  }
  const offerWords = () => offersServices() ? 'service or offer' : isBooks() ? 'book' : ownBusinessType === 'both' ? 'product or service' : 'product';
  // The sample artist keeps its wording; a seller's own workspace gets labels that fit what they offer.
  function applyOfferWording() {
    const sample = isEffectiveSample();
    const services = !sample && offersServices();
    const both = !sample && ownBusinessType === 'both';
    const books = !sample && isBooks();
    const find = selector => (typeof document.querySelector === 'function' ? document.querySelector(selector) : null);
    const swap = (el, ownText, attr) => {
      if (!el || !el.dataset) return;
      const key = attr ? `sample${attr}` : 'sampleText';
      if (el.dataset[key] === undefined) el.dataset[key] = attr ? (el.getAttribute?.(attr) || '') : el.textContent;
      const text = sample ? el.dataset[key] : ownText;
      if (attr) el.setAttribute?.(attr, text); else el.textContent = text;
    };
    swap($('changeItemToggle'), books ? 'Change book' : services ? 'Change service' : 'Change item');
    const syncCtxToggleLabel = () => {
      const ctxToggle = find('#smStudioContextBar .ms-context-toggle');
      if (ctxToggle && String(ctxToggle.textContent || '').trim() === 'Edit') {
        ctxToggle.textContent = 'Details';
      }
    };
    syncCtxToggleLabel();
    const ctxBarEl = $('smStudioContextBar');
    if (ctxBarEl && !ctxBarEl._museDetailsObserved && typeof MutationObserver === 'function') {
      ctxBarEl._museDetailsObserved = true;
      new MutationObserver(syncCtxToggleLabel).observe(ctxBarEl, { childList: true, subtree: true, characterData: true });
    }
    swap($('todaySampleLink'), books ? 'Try sample example' : 'Try sample shop');
    swap(find('#noPhoto span'), books ? 'Add a cover or photo to finish this post.' : 'Add a photo to finish this post.');
    swap(find('label[for="productLink"]'), books ? 'Book page or bookstore link' : 'Link people should visit');
    swap(find('label[for="sellerName"]'), books ? 'Your author name' : (services || both) ? 'Your name / business' : 'Your name / shop');
    swap(find('#goal option[value="visits"]'), books ? 'Book page visits' : services ? 'Website visits' : both ? 'Website or shop visits' : 'Shop visits');
    swap(find('#goal option[value="sales"]'), books ? 'Copies sold' : 'Sales');
    swap($('quickFindItems'), books ? 'Find books' : services ? 'Find items on my site' : both ? 'Find items or pages' : 'Find products');
    const saveSiteLabel = $('saveShopWebsite')?.parentElement;
    if (saveSiteLabel && saveSiteLabel.lastChild && saveSiteLabel.lastChild.nodeType === 3) {
      saveSiteLabel.lastChild.textContent = books ? ' Remember this as my website when I find books' : ' Remember this as my website when I find items';
    }
    swap($('findItems'), books ? 'Find books' : 'Find items');
    swap($('saveWebsiteOnlyBtn'), 'Save website only');
    swap($('setupTitle'), books ? 'Your book' : 'Your item');
    swap(find('label[for="productName"]'), books ? 'Book title' : 'Item');
    swap($('manualItem'), books ? 'Start with another book' : 'Start with another item');
    swap(find('#itemForm button.primary'), books ? 'Use this book' : 'Use this item');
    swap($('itemHint'), books
      ? 'Choose the book page or bookstore link for this book. Each destination keeps its own price and link.'
      : `Choose the page for this ${offerWords()}. Each destination keeps its own price and link.`);
    swap($('sceneNote'), 'AI scenes can change details in your photo. Compare with your original.');
    const prompt = $('scenePrompt');
    if (prompt?.dataset) {
      const samplePrompt = 'A simple, softly lit room. Keep attention on the artwork.';
      const nextPrompt = sample
        ? samplePrompt
        : books
          ? 'A simple, softly lit reading setting. Keep attention on the book.'
          : `A simple, softly lit setting. Keep attention on the ${offerWords()}.`;
      const previousDefault = prompt.dataset.defaultPrompt || samplePrompt;
      // Refresh defaults without replacing a scene the seller has written.
      if (prompt.value === previousDefault) prompt.value = nextPrompt;
      prompt.dataset.defaultPrompt = nextPrompt;
    }
    swap($('productName'), books ? 'Name the book you are sharing' : services ? 'Name the service or offer' : both ? 'Name the product or service' : 'Name the item you are sharing', 'placeholder');
    swap(find('label[for="shopUrl"]'), books ? 'Author website or book link' : services ? 'Website or page link' : both ? 'Website or shop link' : 'Shop or product link');
    swap($('readListing'), books ? 'Use this book page' : services ? 'Use this page' : both ? 'Use this page or listing' : 'Use this listing');
    swap($('shopUrl'), books ? 'https://your-author-site.com' : (services || both) ? 'https://your-website.com' : 'https://your-shop.com', 'placeholder');
    swap($('quickShopUrl'), books ? 'https://your-author-site.com' : (services || both) ? 'https://your-website.com' : 'https://your-shop.com', 'placeholder');
    swap($('researchSavedLink'), 'Open your full workspace →');
    swap($('researchSavedLink'), '/', 'href');
    swap(find('#resultsDetails > p.muted'), (services || books) ? 'From your channel insights or website. Saved on this device.' : both ? 'From your channel insights, shop or website. Saved on this device.' : 'From your channel insights or shop. Saved on this device.');
    const salesInput = $('sales');
    const salesLabel = salesInput?.parentElement;
    if (salesLabel && salesLabel.firstChild && salesLabel.firstChild.nodeType === 3) {
      salesLabel.firstChild.textContent = books ? 'Copies sold' : 'Sales';
    }
    swap(find('label[for="salesGoal"]'), books ? 'Weekly copies sold goal (optional)' : services ? 'Weekly client goal (optional)' : both ? 'Weekly sales or bookings goal (optional)' : 'Weekly sales target (optional)');
    swap($('collectionLabel'), books ? 'Series (optional)' : 'Collection (optional)');
    const seriesList = $('series');
    if (seriesList && typeof seriesList.replaceChildren === 'function' && typeof document.createElement === 'function') {
      seriesList.replaceChildren();
      if (sample) {
        for (const label of ['Featured Collection', 'Abstracts']) {
          const opt = document.createElement('option');
          opt.value = label;
          if (typeof seriesList.append === 'function') seriesList.append(opt);
          else if (typeof seriesList.appendChild === 'function') seriesList.appendChild(opt);
        }
      }
    }
    swap(find('.sources > p'), books
      ? 'Starter drafts use your book and channel guidance. Live AI can write a fresh plan once you turn it on below. A post or a goal does not guarantee copies sold.'
      : services
        ? 'Starter drafts use your offer and channel guidance. Live AI can write a fresh plan once you turn it on below. A post or a goal does not guarantee client inquiries or sales.'
        : both
          ? 'Starter drafts use your product or service and channel guidance. Live AI can write a fresh plan once you turn it on below. A post or a goal does not guarantee sales or bookings.'
          : 'Starter drafts use your item and channel guidance. Live AI can write a fresh plan once you turn it on below. A post or a sales target does not guarantee sales.');
  }
  const deviceKey = () => `muse-editor-v1:${draftNamespace}:${isEffectiveSample() ? 'sample' : (draftOwner ? 'account:' + encodeURIComponent(draftOwner) : 'guest')}`;
  function persistDraft() {
    if (!draftReady || applyingDraft) return;
    try { localStorage.setItem(deviceKey(), JSON.stringify(editorDocument())); draftStatus(`Saved on this device.${!isEffectiveSample() && draftOwner ? ' Save to account to open it on another device.' : ''}`); return true; }
    catch { draftStatus('Device storage failed or is full. Download a backup now, or save to your account before closing.'); return false; }
  }
  // Once the editor knows its workspace, say where the draft lives instead of leaving a loading line,
  // offer account saving only where it applies, and offer recovery only when there is something to recover.
  function settleDraftStatus() {
    const sample = isEffectiveSample();
    draftStatus(sample
      ? 'Sample shop drafts stay on this device and never mix with your own.'
      : draftOwner
        ? 'Your draft is kept on this device as you edit. Save to account to open it on another device.'
        : 'Your draft is kept on this device as you edit. Sign in to save it to an account.');
    $('saveAccountDraft').hidden = sample;
    $('loadAccountDraft').hidden = sample;
    try { $('recoverDraft').hidden = !(recoveryDraft || localStorage.getItem(deviceKey() + ':before-load')); } catch { /* leave the button as it is */ }
  }
  function installDocument(data) {
    const previous = cloneDraft(editorDocument());
    applyingDraft = true;
    try { applyDocument(cloneDraft(data)); }
    catch (error) { applyDocument(previous); throw error; }
    finally { applyingDraft = false; }
  }
  function recoverDevice() {
    try {
      const requestedIdea = typeof location !== 'undefined' ? new URLSearchParams(location.search).get('idea') : null;
      settleDraftStatus();
      if (isEffectiveSample() && requestedIdea && findPreviewSpec(requestedIdea)) return false;
      const raw = localStorage.getItem(deviceKey()) || (!isEffectiveSample() && !draftOwner ? localStorage.getItem(storageKey) : null);
      if (raw) { installDocument(JSON.parse(raw)); draftStatus('Recovered this device’s draft. Review before sharing.'); return true; }
      return false;
    } catch { draftStatus('Could not recover device storage. Keep this tab open; download a backup or load your account draft.'); return false; }
  }
  function currentOwner(epoch, owner) {
    return draftReady && epoch === draftEpoch && owner === draftOwner && owner === window.museAccount?.getSnapshot()?.user?.id;
  }
  async function accountDraft(action) {
    const api = window.museAccount;
    if (!draftReady || cloudBusy || state.busy) return;
    if (isEffectiveSample()) {
      draftStatus('Sample shop mode stays separate from your account drafts. Choose Back to my workspace to save or load your own drafts.');
      return;
    }
    if (!draftOwner || !api) { api?.open?.('signin'); draftStatus('Sign in, then choose Save to account or Load from account. Device drafts are not transferred automatically.'); return; }
    if (campaignPostState && action === 'save') {
      if (isCampaignPostReadOnly()) {
        draftStatus('This post is already posted. Its words are saved.');
        return;
      }
      cloudBusy = true;
      try {
        const dirty = campaignPostDirtyChanges();
        if (!Object.keys(dirty).length) {
          draftStatus('Your campaign post is already saved to your account.');
          return;
        }
        const res = await patchCampaignPost(dirty);
        if (res.ok) {
          persistDraft();
          render();
          draftStatus('Saved to your account. Reload or open another device to see these words.');
          notice('Campaign post saved to your account.');
        }
      } finally {
        cloudBusy = false;
      }
      return;
    }
    const epoch = draftEpoch, owner = draftOwner;
    const local = cloneDraft(editorDocument());
    cloudBusy = true;
    try {
      await api.refresh?.();
      if (!currentOwner(epoch, owner)) return;
      // Always read first: preserve every other editor and unknown workspace field.
      const workspace = await api.loadWorkspace(owner);
      if (workspace?.owner_id !== undefined && workspace.owner_id !== owner) {
        const error = new Error('The account changed in another tab. Reload your workspace.');
        error.status = 409;
        throw error;
      }
      await api.refresh?.();
      if (!currentOwner(epoch, owner)) return;
      const documentValue = workspace.document || {};
      if (!isDraftObject(documentValue) || (documentValue.documents !== undefined && !isDraftObject(documentValue.documents))) throw new Error('Unsupported account workspace. Nothing was replaced.');
      const remote = documentValue.documents?.[draftNamespace];
      const fingerprint = JSON.stringify(remote);
      if (action === 'load') {
        if (state.busy || JSON.stringify(editorDocument()) !== JSON.stringify(local)) { draftStatus('Your draft changed while loading. Retry Load from account when ready; your edits are intact.'); return; }
        if (!remote) { draftStatus('No account draft for this editor yet. Save this draft first.'); return; }
        // Backup must succeed before replacing unsaved work.
        if (fingerprint === JSON.stringify(local)) { cloudBase = fingerprint; draftStatus('Account draft loaded (already matches this device; previous backup unchanged).'); return; }
        localStorage.setItem(deviceKey() + ':before-load', JSON.stringify(local));
        recoveryDraft = cloneDraft(local); $('recoverDraft').hidden = false;
        installDocument(remote); cloudBase = fingerprint; conflictValue = undefined;
        $('replaceAccountDraft').hidden = true;
        if (persistDraft()) draftStatus('Account draft loaded. Recover previous device draft if needed.');
      } else {
        if ((remote !== undefined || cloudBase !== undefined) && fingerprint !== JSON.stringify(local) && fingerprint !== cloudBase && !(action === 'replace' && fingerprint === conflictValue)) {
          conflictValue = fingerprint; $('replaceAccountDraft').hidden = false;
          draftStatus('A different account draft exists. Download a backup, then Load from account or explicitly Replace account draft. Your device draft is unchanged.'); return;
        }
        if (!currentOwner(epoch, owner)) return;
        // Refresh again after the GET to catch account changes in another tab.
        await api.refresh?.();
        if (!currentOwner(epoch, owner)) return;
        const saved = await api.saveWorkspace({ ...documentValue, documents: { ...documentValue.documents, [draftNamespace]: local } }, owner);
        if (saved?.owner_id !== undefined && saved.owner_id !== owner) {
          const error = new Error('The account changed while saving. Reload your workspace.');
          error.status = 409;
          throw error;
        }
        if (!currentOwner(epoch, owner)) return;
        cloudBase = JSON.stringify(local); conflictValue = undefined; $('replaceAccountDraft').hidden = true;
        draftStatus('Saved to your account. Later edits stay on this device until you save again.');
      }
    } catch (error) {
      if (/account changed/i.test(error?.message || '')) api.refresh?.().catch?.(() => {});
      if (!currentOwner(epoch, owner)) return;
      if (/account changed/i.test(error?.message || '')) { conflictValue = undefined; $('replaceAccountDraft').hidden = true; draftStatus('Account changed in another tab. Your draft is intact on this device; reload or sign back into your original account.'); }
      else if (error.status === 409) { conflictValue = undefined; $('replaceAccountDraft').hidden = true; draftStatus('Save conflict: another device saved first. Your draft is intact. Download a backup, then Load from account or Save to account to compare again.'); }
      else draftStatus(`Account operation failed. Your draft is intact. Retry, or download a backup before closing. ${error.message || ''}`);
    } finally { cloudBusy = false; }
  }
  function initDrafts() {
    $('saveAccountDraft').addEventListener('click', () => accountDraft('save'));
    $('loadAccountDraft').addEventListener('click', () => accountDraft('load'));
    $('replaceAccountDraft').addEventListener('click', () => accountDraft('replace'));
    $('downloadDraft').addEventListener('click', () => saveBlob(new Blob([JSON.stringify(editorDocument())], { type: 'application/json' }), 'draft-backup.json'));
    $('recoverDraft').addEventListener('click', () => {
      if (!draftReady || cloudBusy || state.busy) return;
      try { const prior = recoveryDraft || JSON.parse(localStorage.getItem(deviceKey() + ':before-load') || 'null'); if (prior) { installDocument(prior); persistDraft(); } else draftStatus('No previous device draft is available.'); }
      catch { draftStatus('Could not recover the previous draft. Keep your downloaded backup.'); }
    });
    const start = () => {
      draftOwner = window.museAccount?.getSnapshot()?.user?.id || null;
      draftOwnerBound = true;
      if (standaloneVm) { draftReady = true; recoverDevice(); }
      window.addEventListener?.('muse:account-change', event => {
        if ((event.detail?.user?.id || null) === draftOwner) {
          if (!draftReady) {
            draftEpoch += 1; cloudBase = undefined; conflictValue = undefined; $('replaceAccountDraft').hidden = true;
            draftReady = true; document.querySelector?.('main')?.removeAttribute('hidden');
            $('draftBoundaryStatus').textContent = ''; persistDraft();
          }
          return;
        }
        const stored = persistDraft();
        // A new document lifetime prevents pending editor jobs from writing under a new owner.
        draftReady = false; draftEpoch += 1; state.revision += 1; state.paint += 1; state.live = false;
        document.querySelector?.('main')?.setAttribute('hidden', '');
        draftStatus('Account changed. Reloading the editor for this account…');
        document.querySelectorAll('dialog').forEach(dialog => dialog.close());
        if (stored) window.location?.reload();
        else $('draftBoundaryStatus').textContent = 'Unsaved work is held privately in this tab because device storage failed. Do not close it. Sign back into the previous account to recover and download it.';
      });
    };
    if (window.museAccount?.ready) window.museAccount.ready().then(start);
    else start();
    window.addEventListener?.('pagehide', persistDraft);
    window.addEventListener?.('pageshow', event => { if (event.persisted) window.location?.reload(); });
  }
  let setupBackup = null;
  const inline = value => typeof value === 'string' && /^data:image\/(jpeg|png|webp);base64,[A-Za-z0-9+/=]+$/.test(value) && value.length <= 4000000;
  const mediaAsset = value => typeof value === 'string' && /^\/api\/v1\/account\/media\/[0-9a-f]{32}\.(png|jpg|webp)$/.test(value);
  const imageSource = value => inline(value) || mediaAsset(value) || /^\/samples\/[a-zA-Z0-9_.-]+$/.test(value || '');
  const isOfflineNow = () => Boolean(window.museShell?.isOffline?.() || (typeof navigator !== 'undefined' && navigator.onLine === false));
  const DEFAULT_PREVIEWS = [
    {
      insight_id: 'idea-1-empowering-women',
      source: 'ranked_idea',
      placement: 'instagram_feed',
      goal: 'story',
      headline: 'Sikh Women of Strength: Mai Bhago & Kaur Legacy',
      caption: 'While mainstream Sikh art galleries feature warrior heroes, our Empowering Women series honors the courage, devotion, and leadership of Sikh women across history. Archival museum-grade prints starting at $18. Tap to discover the full collection on Pixels.',
      cta: 'Explore series',
      image_ref: '/samples/naam_japo_restored_gallery_live.webp',
      why_this: 'SikhiArt has 8 shop collections for warriors and saints, but zero for women. Lead with your unique collection.',
      product_name: 'Mai Bhago: Empowering Women'
    },
    {
      insight_id: 'idea-2-starter-prints',
      source: 'ranked_idea',
      placement: 'instagram_feed',
      goal: 'visit',
      headline: 'Timeless Sikh Heritage Art from $14',
      caption: 'Museum-grade fine art shouldn’t require a $100+ commitment. Start your art wall with authentic archival prints on luster paper, beginning at just $14. Handcrafted with reverence.',
      cta: 'Shop prints from $14',
      image_ref: '/samples/ek_onkar_collector_room_live.webp',
      why_this: '3 of 4 competitors start at $60+. Leading with $14 prints wins gift and first-time buyers.',
      product_name: 'Ek Onkar luster print ($14)'
    },
    {
      insight_id: 'idea-3-gift-ready',
      source: 'ranked_idea',
      placement: 'instagram_feed',
      goal: 'gift',
      headline: 'The Thoughtful Spiritual Gift That Lasts a Lifetime',
      caption: 'Looking for a meaningful housewarming, wedding, or Gurpurab gift? A fine art print of the Golden Temple brings peace and timeless reflection into any home. Custom gift notes available with every order.',
      cta: 'Send as a gift',
      image_ref: '/samples/golden_temple_holiday_gift_live.webp',
      why_this: 'Competitors use gift seasonal wording but charge $60–$129+. You can offer curated $20–$50 gifts.',
      product_name: 'Harmandir Sahib Golden Temple print'
    },
    {
      insight_id: 'idea-4-home-titles',
      source: 'ranked_idea',
      placement: 'facebook_feed',
      goal: 'visit',
      headline: 'Listing Optimization: \'For Your Home\' Decor Titles',
      caption: 'Search visibility update for your shop: Add \'for your home\' to high-intent titles to capture buyers searching for sacred decor rather than generic paintings.',
      cta: 'Update listings',
      image_ref: '/samples/kirat_karo_collector_room_live.webp',
      why_this: 'SikhiArt adds \'for Your Home\' to almost every title to rank in Google & Etsy home decor searches.',
      product_name: 'Ek Onkar Sacred Sikh Art Print for Your Home'
    },
    {
      insight_id: 'idea-5-painting-story',
      source: 'ranked_idea',
      placement: 'instagram_feed',
      goal: 'story',
      headline: 'The Story Behind Ek Onkar: One Infinite Creator',
      caption: 'Behind every brushstroke is a meditation on unity. When I painted this Ek Onkar piece, I wanted the sacred symbol to emerge from quiet gold and deep crimson, a daily reminder that the Divine dwells in all creation. What feeling does it bring to your quiet space?',
      cta: 'Read the story',
      image_ref: '/samples/diptych_ek_onkar_kirat_karo_live.webp',
      why_this: 'Competitors post impersonal product specs. A five-sentence story behind the art builds true emotional connection.',
      product_name: 'Ek Onkar: One Infinite Creator'
    }
  ];

  function findPreviewSpec(id) {
    if (!id || typeof id !== 'string') return null;
    return DEFAULT_PREVIEWS.find((p) => p.insight_id === id) || null;
  }

  function promptPhotoUpload() {
    $('photo')?.click();
  }
  function notice(message, error = false, busy = false, action = null) {
    const el = $('notice');
    if (!el) return;
    el.hidden = false;
    el.className = error ? 'error' : (busy ? 'busy' : '');
    if (!action) {
      el.textContent = message;
      return;
    }
    if (typeof el.replaceChildren === 'function' && typeof document.createElement === 'function') {
      el.replaceChildren();
      const span = document.createElement('span');
      span.textContent = message;
      if (el.append) el.append(span); else if (el.appendChild) el.appendChild(span);
      if (typeof action.onClick === 'function') {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.textContent = action.text || 'Continue';
        btn.className = 'secondary notice-action-btn';
        btn.addEventListener('click', action.onClick);
        if (el.append) el.append(btn); else if (el.appendChild) el.appendChild(btn);
      } else if (action.href) {
        const a = document.createElement('a');
        a.href = action.href;
        a.textContent = action.text;
        a.className = 'notice-action';
        if (a.style) {
          a.style.marginLeft = '8px';
          a.style.fontWeight = 'bold';
          a.style.color = 'inherit';
          a.style.textDecoration = 'underline';
        }
        if (el.append) el.append(a); else if (el.appendChild) el.appendChild(a);
      }
      if (!el.childNodes?.length) el.textContent = message;
    } else {
      el.textContent = message;
    }
  }

  function markIdeaExported() {
    try {
      const ideaId = state.idea_id || (typeof location !== 'undefined' ? new URLSearchParams(location.search).get('idea') : null);
      const uid = window.museAccount?.getSnapshot?.()?.user?.id || null;
      const ACTIONS_KEY = uid ? `muse.actions.${uid}` : 'muse.actions';
      const raw = localStorage.getItem(ACTIONS_KEY) || '{}';
      const all = typeof raw === 'string' && raw ? JSON.parse(raw) : {};
      const actionKey = ideaId || 'today-post';
      all[actionKey] = {
        ...(all[actionKey] || {}),
        status: 'done',
        title: state.product.title || 'Today’s Post',
        href: location.pathname + location.search,
        page: location.pathname,
        at: new Date().toISOString()
      };
      localStorage.setItem(ACTIONS_KEY, JSON.stringify(all));
      if (typeof window.dispatchEvent === 'function') {
        window.dispatchEvent(new StorageEvent('storage', { key: ACTIONS_KEY }));
      }
      window.museTrack?.('idea_done', { action_id: actionKey, idea_id: ideaId });
    } catch (_) {}
    const logLink = $('logResultLink');
    const logHref = buildLogResultHref();
    if (logLink) {
      logLink.href = logHref;
      logLink.hidden = false;
    }
    notice('Post exported. Paste it into your channel.', false, false, resultAction(logHref));
  }

  function currentPostState() {
    const id = postIdentity();
    if (state.posted && state.posted[id]) return 'posted';
    if (state.copied && state.copied[id]) return 'copied';
    return 'ready';
  }

  function recordDraftCopied() {
    const id = postIdentity();
    if (!isDraftObject(state.copied)) state.copied = {};
    state.copied[id] = new Date().toISOString();
    // Keep per-owner copied state for linked campaign draft rows without ever marking posted.
    const linkedId = state.campaignPostId || state.setupPostId;
    if (draftOwner && linkedId && !isEffectiveSample()) {
      try {
        const key = `muse.postCopied.v1:${encodeURIComponent(draftOwner)}`;
        const raw = localStorage.getItem(key);
        const map = raw ? JSON.parse(raw) : {};
        if (map && typeof map === 'object') {
          map[String(linkedId)] = state.copied[id];
          localStorage.setItem(key, JSON.stringify(map));
        }
      } catch (_) {}
    }
  }

  // The words on screen are the starter's own post: not another post of the week's plan, another
  // channel's draft or a new item, which this draft can also hold.
  function isStarterPost() {
    const from = state.starterPost;
    return Boolean(
      from && from.flow && !campaignPostState && !state.setupPostId && !state.campaignId &&
      state.selected === 0 && state.channel === from.channel && state.product?.title === from.title
    );
  }

  // Count code points like the server. Splitting an emoji breaks encodeURIComponent.
  const resultTitleHint = value => Array.from(String(value || '').trim()).slice(0, 80).join('')
    .replace(/[\uD800-\uDFFF]/gu, '\uFFFD');

  // Mirror outcomes._same_starter for a post saved only on this device. Results
  // receives the first 80 characters and records a feed or story as the channel.
  // Keep only a unique match in memory, never an account result id in the draft.
  function findDeviceStarterResult(ws, owner) {
    const rows = ws?.document?.outcomes;
    if (ws?.owner_id !== owner || !Array.isArray(rows)) return null;
    const starter = readOwnStarter(owner);
    if (!starter?.channel || !STARTER_GOALS.has(starter.goal)) return null;
    const normalize = value => typeof value === 'string' ? value.trim().replace(/\s+/g, ' ').toLowerCase() : '';
    const title = normalize(resultTitleHint(starter.title));
    const matches = rows.filter(row => {
      if (!row || row.post_id || row.campaign_id || row.starter_goal !== starter.goal
          || !(Array.isArray(row.measured) || row.status === 'unknown') || normalize(row.title) !== title) return false;
      const platform = normalize(row.channel).replace(/^(instagram|facebook)_(feed|story)$/, '$1');
      return platform === starter.channel;
    });
    if (matches.length !== 1) return null;
    const { id, created_at } = matches[0];
    if (typeof id !== 'string' || !/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(id)
        || !created_at || rows.filter(row => row?.id === id).length !== 1) return null;
    return { owner, id, flow: starterFlow(starter), title: starter.title, channel: starter.channel, goal: starter.goal };
  }

  const isStarterUpdate = href => href?.startsWith('/progress?result=');
  const resultAction = href => ({ href, text: isStarterUpdate(href) ? 'Update result' : 'Log how it did' });

  function buildLogResultHref() {
    const postId = state.campaignPostId || state.setupPostId || (isStarterPost() ? state.starterPost.postId : '');
    const titleHint = resultTitleHint((postId && state.setupPostTitle) || state.product?.title);
    if (!titleHint) return state.campaignId ? `/progress?campaign=${encodeURIComponent(state.campaignId)}` : '/progress';
    const parts = [
      `title=${encodeURIComponent(titleHint)}`,
      `channel=${encodeURIComponent(state.channel || '')}`,
    ];
    if (postId) parts.push(`post=${encodeURIComponent(postId)}`);
    if (!postId && isStarterPost() && draftOwner && !isEffectiveSample()) {
      const starter = readOwnStarter(draftOwner);
      if (starter && starterFlow(starter) === state.starterPost.flow && starter.title === state.product.title) {
        const prior = ownStarterResult;
        if (prior && prior.owner === draftOwner && window.museAccount?.getSnapshot?.()?.user?.id === draftOwner
            && prior.flow === state.starterPost.flow && prior.title === starter.title
            && prior.goal === starter.goal && prior.goal === state.starterPost.goal
            && prior.channel === starter.channel && prior.channel === state.channel) {
          return `/progress?result=${encodeURIComponent(prior.id)}`;
        }
        parts.push('from=starter');
      }
    }
    if (state.campaignId && CMP_ID_RE.test(state.campaignId)) parts.push(`campaign=${encodeURIComponent(state.campaignId)}`);
    return `/progress?${parts.join('&')}`;
  }

  function renderCampaignHandoffBar() {
    const bar = $('todayCampaignBar');
    if (!bar) return;
    if (isEffectiveSample() || !state.campaignId || !CMP_ID_RE.test(state.campaignId)) {
      bar.hidden = true;
      bar.replaceChildren?.();
      return;
    }
    bar.hidden = false;
    bar.replaceChildren?.();
    const meta = document.createElement('div');
    meta.className = 'ms-campaign-handoff-meta';
    const label = document.createElement('span');
    label.className = 'ms-campaign-handoff-label';
    label.textContent = `Campaign: ${state.campaignName || 'Active campaign'}`;
    const details = document.createElement('span');
    const bits = [names[state.channel] || state.channel];
    if (state.campaignOfferRef || state.product?.title) bits.push(state.campaignOfferRef || state.product.title);
    details.textContent = bits.filter(Boolean).join(' · ');
    meta.append(label, details);

    const back = document.createElement('a');
    back.id = 'backToCampaignLink';
    back.className = 'ms-campaign-handoff-back';
    back.href = `/profile?campaign=${encodeURIComponent(state.campaignId)}#campaigns`;
    back.textContent = '← Back to campaign';
    back.addEventListener('click', () => { persist(); });

    bar.append(meta, back);
  }

  function applyIdea(spec) {
    if (!spec) return;
    state.idea = spec;
    state.idea_id = spec.insight_id;
    state.why_this = spec.why_this || '';
    state.product.title = spec.product_name || spec.headline;
    state.source = 'Recommended research move';
    if (spec.image_ref && imageSource(spec.image_ref)) {
      state.original = spec.image_ref;
      state.image = spec.image_ref;
      state.imageMode = 'original';
    }
    if (spec.placement === 'facebook_feed') {
      state.channel = 'facebook';
    } else {
      state.channel = 'instagram';
    }
    document.querySelectorAll?.('[data-channel]').forEach((b) => {
      b.setAttribute('aria-pressed', String(b.dataset.channel === state.channel));
    });
    $('postHook').value = spec.headline;
    $('postCaption').value = spec.caption;
    $('itemTitle').textContent = state.product.title;
    $('dailyReason').textContent = spec.why_this || 'Start with your work. We’ll help with the words.';
    state.cta = spec.cta || '';
    state.edits[`${state.channel}:0:${state.format}`] = { hook: spec.headline, caption: spec.caption };
    render();
    persist();
  }
  let changeItemManual = null;
  function hasSavedWebsiteOrItem() {
    if (isEffectiveSample()) return true;
    const hasSite = Boolean(safeURL(state.shopWebsiteUrl));
    const hasItem = Boolean(
      state.product &&
      !state.product.placeholder &&
      !legacyPlaceholder(state.product.title || '') &&
      String(state.product.title || '').trim()
    );
    return hasSite || hasItem;
  }
  function setChangeItemOpen(open, { manual = false } = {}) {
    if (manual) changeItemManual = Boolean(open);
    const panel = $('todayWebsiteBar');
    const toggle = $('changeItemToggle');
    if (panel) panel.hidden = !open;
    if (toggle) toggle.setAttribute('aria-expanded', String(Boolean(open)));
  }
  function syncChangeItemDisclosure() {
    if (changeItemManual !== null) {
      setChangeItemOpen(changeItemManual);
      return;
    }
    setChangeItemOpen(!hasSavedWebsiteOrItem());
  }
  function setImportNote(message = '') {
    const note = $('todayImportNote');
    if (!note) return;
    note.textContent = message;
    note.hidden = !message;
  }
  function setImportFailLine(show = false) {
    const line = $('todayImportFailLine');
    if (!line) return;
    if (!show) {
      line.hidden = true;
      line.textContent = '';
      return;
    }
    const books = isBooks();
    const services = offersServices();
    const prefix = books || services ? "We couldn't read your website." : "We couldn't read your shop.";
    const actionLabel = books ? 'Add a book yourself' : services ? 'Add a service yourself' : 'Add an item yourself';
    line.textContent = '';
    const msg = document.createElement('span');
    msg.textContent = prefix;
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'today-fail-add-btn';
    btn.textContent = actionLabel;
    btn.addEventListener('click', () => openSetup());
    line.append(msg, btn);
    line.hidden = false;
  }
  function computeEditedShare(baseline, current) {
    const norm = (s) => String(s || '').trim().replace(/\s+/g, ' ');
    const a = norm(baseline);
    const b = norm(current);
    if (!a || a === b) return 'none';
    const wa = a.split(' ');
    const wb = b.split(' ');
    const counts = new Map();
    wa.forEach((w) => counts.set(w, (counts.get(w) || 0) + 1));
    let overlap = 0;
    wb.forEach((w) => {
      const c = counts.get(w) || 0;
      if (c > 0) {
        overlap += 1;
        counts.set(w, c - 1);
      }
    });
    const denom = Math.max(wa.length, wb.length, 1);
    const changed = 1 - overlap / denom;
    if (changed <= 0) return 'none';
    return changed < 0.5 ? 'under_half' : 'over_half';
  }
  // Even a single word or ID can look like a label. Only the reviewed
  // categories may leave the browser. Parity is pinned by the playbook test.
  const DRAFT_LABELS = {
    angle: new Set(["behind_the_making", "belief_vs_reality", "client_problem", "detail_or_spec", "excerpt", "gift_idea", "offer_or_cta", "proof_or_result", "question", "scene_or_use", "seasonal_or_new", "story_or_why"]),
    hook_source: new Set(["ask", "fact", "none", "own_words", "suggestion"]),
    cell_id: new Set(["email.newsletter.readers", "google_business.post.local", "instagram.feed.readers", "instagram.feed.sales", "linkedin.post.leads", "pinterest.pin.sales"]),
    structure_id: new Set(["behind-the-book", "excerpt-why-cta", "gift-idea-cta", "myth-reality", "note-excerpt-link", "problem-change-lesson", "reader-question-cta", "room-idea", "scene-detail-cta", "seasonal-update", "service-detail-button", "story-proof-cta", "what-style-use"]),
  };
  function draftAnalyticsLabels() {
    const labels = {};
    const campaignPost = campaignPostState?.serverPost;
    const post = campaignPost || (state.setupPostId && setupPostLabels);
    if (!post || typeof post !== 'object') return labels;
    for (const [key, allowed] of Object.entries(DRAFT_LABELS)) {
      const fallback = key === 'cell_id' && campaignPost ? campaignPostState?.campaign?.cell_id : null;
      const value = post[key] || fallback;
      if (allowed.has(value)) labels[key] = value;
    }
    return labels;
  }
  const LABELED_ACTIVATION_EVENTS = new Set([
    'post_copied',
    'post_downloaded',
    'post_marked_posted',
    'post_skipped',
  ]);
  function trackActivation(eventName, extra = {}) {
    const labels = LABELED_ACTIVATION_EVENTS.has(eventName) ? draftAnalyticsLabels() : {};
    window.museTrack?.(eventName, {
      page: 'today',
      workspace: isEffectiveSample() ? 'sample' : 'own',
      platform: state.channel || 'instagram',
      from_move: Boolean(state.handoffId || state.handoff || state.idea_id),
      ...labels,
      ...extra,
    });
  }
  // The workspace mode is applied more than once per load (the mode subscription and resolve()
  // both call applyTodayMode), so post_started counted guests and the sample twice. Once per
  // workspace, owner and idea per page load (Dec 9 audit).
  let postStartedKey = '';
  function trackPostStarted(props) {
    const key = JSON.stringify([activeSampleMode, draftOwner || '', props.idea_id || '']);
    if (key === postStartedKey) return;
    postStartedKey = key;
    window.museTrack?.('post_started', props);
  }
  function syncCustomPostLink() {
    const link = $('customPostLink');
    if (!link) return;
    const parts = [];
    if (isEffectiveSample()) {
      parts.push('workspace=sample');
      if (state.idea_id) parts.push(`idea=${encodeURIComponent(state.idea_id)}`);
    } else {
      if (draftOwner) parts.push('workspace=own');
      // A workspace refresh briefly resets the draft before it puts the handoff back; the
      // page's own sm_handoff keeps the move attached through that window.
      const handoffId = state.handoffId || requestedHandoffId();
      if (handoffId) parts.push(`sm_handoff=${encodeURIComponent(handoffId)}`);
      else parts.push('from=today');
    }
    const href = `/create${parts.length ? `?${parts.join('&')}` : ''}`;
    link.href = href;
    link.setAttribute('data-mode-link', href);
  }
  function carryToCustomPost() {
    const ns = draftOwner ? String(draftOwner) : 'guest';
    const mode = isEffectiveSample() ? 'sample' : 'own';
    try {
      const copy = currentCopy();
      const carryKey = `muse.today.carry.${encodeURIComponent(ns)}.${mode}`;
      sessionStorage.setItem(carryKey, JSON.stringify({
        owner_id: ns,
        workspace_mode: mode,
        title: state.product.placeholder ? '' : (state.product.title || ''),
        seller: state.product.seller || '',
        description: state.product.description || '',
        price: state.product.price || '',
        destination: state.product.destination || 'other',
        destination_url: safeURL(state.product.destination_url) || '',
        collection: state.product.collection || '',
        hook: copy.hook || '',
        caption: copy.caption || '',
        channel: state.channel || 'instagram',
        original: state.original || '',
        image: state.image || '',
        imageMeta: state.imageMeta || null,
      }));
    } catch (_) {}
    if (state.handoffId && !isEffectiveSample()) {
      try {
        const key = `muse.sm.handoff.${encodeURIComponent(ns)}.${encodeURIComponent(state.handoffId)}`;
        const raw = localStorage.getItem(key);
        const payload = raw ? JSON.parse(raw) : null;
        if (payload && payload.owner_id === ns && payload.workspace_mode === mode) {
          if (!state.product.placeholder && state.product.title) payload.product_name = state.product.title;
          if (state.product.destination) payload.destination = state.product.destination;
          const destUrl = safeURL(state.product.destination_url);
          if (destUrl) { payload.destination_url = destUrl; payload.product_link = destUrl; }
          if (state.product.price) payload.price_claim = state.product.price;
          localStorage.setItem(key, JSON.stringify(payload));
        }
      } catch (_) {}
    }
  }

  function applyRecommendationHandoff(handoff, placesToShare = new Set(), shopLinks = []) {
    if (!handoff) return;
    // This move is a new post even when a recovered draft has the same title and channel.
    campaignPostState = null;
    linkedCampaignEvidence = null;
    state.starterPost = null;
    state.setupPostId = null;
    state.setupPostTitle = '';
    state.campaignId = null;
    state.campaignName = '';
    state.campaignOfferRef = '';
    state.campaignPostId = null;
    if (!isSampleMode() && (state.original === originalSample || state.product.title === 'Ek Onkar')) {
      state.original = '';
      state.image = '';
      state.imageMode = 'original';
      if (state.product.seller === 'Art of Sarabjit Singh') state.product.seller = '';
      retireArtistTitle(handoff.business_name || '');
    }
    const existingTitle = String(state.product.title || '').trim();
    const isGenericTitle = !existingTitle || existingTitle === 'Ek Onkar' || existingTitle === 'Featured Artwork' || Boolean(state.product.placeholder);
    if (handoff.business_name) state.product.seller = handoff.business_name;
    if (handoff.product_name && (handoff.product_name !== handoff.business_name || isGenericTitle)) {
      // A different item can use its own page or the seller's saved shop, never the
      // last item's checkout. Keep a seller's existing link for the same item.
      if (existingTitle.toLowerCase() !== String(handoff.product_name).trim().toLowerCase()) {
        const destination = normalizeDestination(handoff.destination || 'website');
        Object.assign(state.product, {
          description: '',
          price: '',
          collection: '',
          destination,
          destination_url: ['website', 'other'].includes(destination)
            ? fallbackBuyerLink(shopLinks, placesToShare) : '',
        });
      }
      state.product.title = handoff.product_name;
      delete state.product.placeholder;
    }
    if (handoff.price_claim !== undefined && handoff.price_claim !== '') {
      state.product.price = handoff.price_claim;
    }
    if (handoff.destination) {
      state.product.destination = normalizeDestination(handoff.destination);
    }
    const rawUrl = handoff.destination_url || handoff.product_link || '';
    const isVideo = /^move-(share|most-watched)-video$/.test(handoff.recommendation_id || handoff.id || '');
    const handoffUrl = isVideo ? publicLink(rawUrl) : fallbackBuyerLink([rawUrl], placesToShare);
    if (handoffUrl) {
      state.product.destination_url = handoffUrl;
    }
    if (handoff.channel && Object.hasOwn(names, String(handoff.channel).toLowerCase())) {
      state.channel = String(handoff.channel).toLowerCase();
      state.format = defaultFormat(state.channel);
    }
    state.goal = handoff.goal === 'gift' || offersServices() ? 'inquiries' : 'visits';
    state.selected = 0;
    state.idea_id = handoff.recommendation_id || handoff.id || null;
    state.handoffId = handoff.id || requestedHandoffId() || null;
    state.handoff = {
      id: state.handoffId,
      recommendation_id: handoff.recommendation_id || handoff.id || null,
      title: handoff.title || '',
      why_this_fits: handoff.why_this_fits || '',
      over_budget: Boolean(handoff.over_budget),
      action: handoff.action || '',
      channel: handoff.channel || '',
    };
    state.why_this = handoff.why_this_fits || '';
    state.cta = handoff.cta || '';
    state.source = 'Selected recommendation';
    const hook = handoff.title || (state.product.placeholder ? '' : state.product.title) || (isSampleMode() ? 'Featured Artwork' : 'Something new to share');
    const caption = handoff.action || state.product.description || 'Share your work directly with buyers.';
    state.draftBaselineText = `${hook}\n${caption}`.trim();
    ['image', 'video', 'text'].forEach((fmt) => {
      state.edits[`${state.channel}:0:${fmt}`] = { hook, caption };
    });
    state.plans = {};
    state.revision += 1;
    populateSetup();
    render();
    persist();
  }
  // Words the seller typed: the draft differs from every text the page put there itself (a
  // handoff's words, the plan's post or the item).
  function draftWordsEdited() {
    const norm = value => String(value || '').replace(/\s+/g, ' ').trim();
    const copy = currentCopy();
    const words = norm(`${copy.hook} ${copy.caption}`);
    if (!words) return false;
    const post = currentPost();
    return ![
      state.draftBaselineText,
      post ? `${post.hook || ''} ${post.caption || ''}` : '',
      `${state.product?.title || ''} ${state.product?.description || ''}`,
    ].some(text => norm(text) === words);
  }
  // A new draft from the starter: its offer as the item, the visitor's opening and customer
  // action line as the words, its channel when Create offers it, and its link as the
  // destination. The visitor pasted or kept that link on the home page, so it stays even on a
  // social or community page (Dec 26, Nav: a typed link is always kept). Only an address that
  // isn't a public web page is left out: returns true then.
  function openStarter(starter, shopName, savedChannel) {
    const link = starter.action.kind === 'link' ? publicLink(starter.action.url) : '';
    const refused = starter.action.kind === 'link' && !link;
    const photo = starterPhotoLink(starter.photo_url);
    const { hook, rest } = splitStarterOpening(starter.opening, starter.title);
    campaignPostState = null;
    linkedCampaignEvidence = null;
    applyingDraft = true;
    try {
      if (Object.hasOwn(names, starter.channel)) {
        state.channel = starter.channel;
        setupPostChannel = starter.channel;
      } else if (savedChannel) {
        state.channel = savedChannel;
      }
      let actionLine = starter.action.label;
      if (link) actionLine += state.channel === 'instagram' ? ' (link in bio).' : ': ' + link;
      const caption = rest ? rest + '\n\n' + actionLine : actionLine;
      state.format = defaultFormat(state.channel);
      state.selected = 0;
      state.product = {
        title: starter.title,
        description: '',
        seller: shopName || state.product.seller || '',
        collection: '',
        price: '',
        destination_url: link,
        destination: link && starter.goal === 'call' ? 'booking' : 'website',
        placeholder: false,
      };
      state.original = photo;
      state.image = photo;
      state.imageMode = 'original';
      state.imageMeta = null;
      state.imageFrame = { fit: 'contain', x: 0, y: 0 };
      state.source = 'From your starter post';
      state.why_this = refused
        ? 'From your starter post. Add the link buyers should use before you post.'
        : starter.reason || 'From your starter post. Edit the words, then copy them when they are ready.';
      state.cta = starter.action.label;
      state.idea_id = null;
      state.handoffId = null;
      state.handoff = null;
      state.setupPostId = null;
      setupPostLabels = null;
      state.setupPostTitle = starter.title;
      state.starterPost = {
        flow: starterFlow(starter), title: starter.title, channel: state.channel,
        goal: starter.goal, postId: '',
      };
      state.campaignId = null;
      state.campaignName = '';
      state.campaignOfferRef = '';
      state.campaignPostId = null;
      state.draftBaselineText = `${hook}\n${caption}`;
      state.offers = {};
      state.edits = {};
      ['image', 'video', 'text'].forEach(fmt => { state.edits[`${state.channel}:0:${fmt}`] = { hook, caption }; });
      // The week's other posts come from the local starter plan: opening the starter sends nothing.
      state.plans = { [state.channel]: starterPlanForToday(state.product) };
      invalidate();
      setImportFailLine(false);
      populateSetup();
      render();
    } finally {
      applyingDraft = false;
    }
    persist();
    return refused;
  }
  const BUSY_BUTTONS = ['musePlan', 'museImage', 'findItems', 'readListing', 'getPost', 'sharePost'];
  let lockedFocus = null;
  function lock(busy, activeId = '') {
    if (busy && document.activeElement && document.activeElement !== document.body) {
      lockedFocus = document.activeElement;
    }
    state.busy = busy;
    document.querySelectorAll('button, input, select, textarea').forEach(el => { el.disabled = busy; });
    for (const id of BUSY_BUTTONS) $(id)?.setAttribute('aria-busy', String(Boolean(busy && activeId === id)));
    document.body.classList.toggle('exporting', busy);
    if (!busy) {
      syncCampaignPostReadOnly();
      syncAccountLive();
    }
    if (!busy && lockedFocus && document.contains(lockedFocus) && !lockedFocus.disabled) {
      try { lockedFocus.focus({ preventScroll: true }); } catch {}
      lockedFocus = null;
    }
  }
  function invalidate() { state.revision += 1; if (!isCampaignPostReadOnly()) $('reviewed').checked = false; }
  function currentPlan() { return state.plans[state.channel]; }
  function currentPost() { return currentPlan()?.posts?.[state.selected] || null; }
  const editKey = () => `${state.channel}:${state.selected}:${state.format}`;
  function currentCopy() { return { hook: $('postHook').value.trim(), caption: $('postCaption').value.trim() }; }
  function saveEdit() {
    if (isCampaignPostReadOnly()) return;
    const copy = currentCopy();
    if (campaignPostState) {
      ['image', 'video', 'text'].forEach(fmt => { state.edits[`${state.channel}:0:${fmt}`] = copy; });
    } else {
      state.edits[editKey()] = copy;
    }
    invalidate();
    $('copyCount').textContent = `${$('postCaption').value.length} characters`;
    persist();
    paint();
  }
  function formatCopy(post) {
    const stored = state.edits[editKey()];
    if (stored) return stored;
    if (!post) return { hook: state.product.title, caption: state.product.description };
    return { hook: post.hook, caption: post.caption };
  }
  function postIdentity() { return JSON.stringify([state.product.title, state.product.destination_url, state.channel, state.format, state.selected, currentCopy()]); }
  async function jsonRequest(path, payload, live = false, owner = null) {
    if (isOfflineNow()) throw new Error('You appear to be offline. Your edits are saved on this device. Reconnect and try again.');
    const control = new AbortController(); const timer = setTimeout(() => control.abort(), live ? 285000 : 45000);
    try {
      const init = { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload), signal: control.signal };
      if (owner) init.headers['X-Muse-Owner'] = owner;
      const shell = window.museShell;
      // Saved-mode requests retry on network/5xx errors; billed live requests never auto-retry.
      const response = !live && shell?.fetch ? await shell.fetch(path, init, { safe: true, timeoutMs: 45000 }) : await fetch(path + (live ? '?live=true' : ''), init);
      if (live) { shell?.syncCredits?.(); if (response.headers?.get?.('X-Muse-Fallback')) shell?.toast?.('Live AI was unavailable, so we showed saved results. No run was used.', 'warn'); }
      let data; try { data = await response.json(); } catch { throw new Error('The server could not finish. Your edits are still here.'); }
      if (!response.ok) {
        const detail = typeof data.detail === 'string' && !/<html|traceback/i.test(data.detail) ? data.detail : '';
        // The status travels with the message: a refused website scan (429) is not a finished try.
        const fail = (message) => Object.assign(new Error(message), { status: response.status });
        if (response.status === 401 || response.status === 403) throw fail(detail || 'Your session expired before we started, so no run was used. Sign in again; your edits are still here.');
        if (response.status === 402 || response.status === 429) throw fail(detail || 'You have reached your current run allowance. Check your plan or wait a moment; your edits are still here.');
        if (response.status >= 500) throw fail(detail || 'Live AI is unavailable right now. No run was used and your edits are still here. Please try again shortly.');
        throw fail(detail || 'Check the item details and try again.');
      }
      return data;
    } catch (error) {
      if (error.name === 'AbortError') throw new Error(live ? 'This timed out and may still be finishing. Check your saved results before starting another paid request.' : 'That site is taking too long. Enter your item below.');
      if (isOfflineNow() || /failed to fetch|networkerror/i.test(error?.message || '')) throw new Error("You appear to be offline, or we couldn't connect. Your edits are still here. Reconnect and try again.");
      throw error;
    }
    finally { clearTimeout(timer); }
  }
  function planPayload(live) { return { product: { title: state.product.title, description: state.product.description, price: state.product.price || undefined, destination_url: safeURL(state.product.destination_url) || undefined, seller: state.product.seller, collection: state.product.collection }, channels: [state.channel], goal: state.goal, business_type: isEffectiveSample() ? undefined : (ownBusinessType || 'products'), creator_kind: isEffectiveSample() ? undefined : (ownCreatorKind || undefined), tone: isEffectiveSample() ? undefined : (ownTone || undefined), voice_traits: isEffectiveSample() ? [] : ownVoiceTraits, voice_samples: isEffectiveSample() ? [] : ownVoiceSamples, sales_goal: state.salesGoal || undefined, performance: state.performance || undefined, use_muse: live }; }
  async function buildPlan(live = false, force = false) {
    if (state.busy) return;
    if (live && !liveReady()) return;
    if (!force && !live && currentPlan()) { render(); return; }
    // No item chosen yet: the local starter plan, never "Meet <placeholder label>" from the server.
    if (!live && state.product.placeholder) { state.plans[state.channel] = starterPlanForToday(state.product); state.selected = 0; invalidate(); render(); persist(); return; }
    const channel = state.channel; const revision = state.revision;
    const guard = window.museModes?.bindAsyncGuard?.();
    const user = window.museAccount?.getSnapshot?.()?.user;
    if (draftOwner && user?.id !== draftOwner) return;
    if (guard && (!guard.isCurrent() || guard.isSample !== isEffectiveSample())) return;
    const owner = !isEffectiveSample() && user?.email_verified ? draftOwner : null;
    const shouldLock = live || force;
    if (shouldLock) lock(true, live ? 'musePlan' : '');
    if (live) notice('Writing three posts from your item and goal…', false, true);
    try {
      const plan = await jsonRequest('/api/v1/content-plan', planPayload(live), live, owner);
      if (guard && !guard.isCurrent()) return;
      if (!Array.isArray(plan.posts) || plan.posts.length !== 3) throw new Error('No usable plan came back. Your existing post is unchanged.');
      if (state.revision !== revision || state.channel !== channel) return;
      state.plans[channel] = plan; state.selected = 0;
      if (live) { for (const key of Object.keys(state.edits)) if (key.startsWith(channel + ':')) delete state.edits[key]; notice('Your plan is ready. Check the words and make them yours.'); }
      invalidate(); render(); persist();
    } catch (error) { if (!guard || guard.isCurrent()) notice(error.message, true); }
    finally { if (shouldLock) lock(false); }
  }
  function render() {
    applyOfferWording();
    const plan = currentPlan(); const post = currentPost(); const copy = formatCopy(post);
    const sellerLabel = String(state.product.seller || '').trim();
    const titleText = String(state.product.title || '');
    if ($('itemBusiness')) {
      const showBiz = Boolean(sellerLabel && !titleText.toLowerCase().includes(sellerLabel.toLowerCase()));
      $('itemBusiness').textContent = showBiz ? sellerLabel : '';
      $('itemBusiness').hidden = !showBiz;
      if ($('itemBusinessSep')) $('itemBusinessSep').hidden = !showBiz;
    }
    $('itemTitle').textContent = titleText;
    $('itemSource').textContent = state.source;
    const banner = $('todayMoveBanner');
    if (banner) {
      const activeHandoff = state.handoff && state.handoff.title ? state.handoff : null;
      banner.hidden = !activeHandoff;
      if (activeHandoff) {
        banner.classList?.toggle?.('is-over-budget', Boolean(activeHandoff.over_budget));
        if ($('todayMoveTitle')) $('todayMoveTitle').textContent = activeHandoff.title;
        if ($('todayMoveReason')) {
          const prefix = activeHandoff.over_budget ? 'Heads up' : 'Why this fits';
          $('todayMoveReason').textContent = activeHandoff.why_this_fits ? `${prefix}: ${activeHandoff.why_this_fits}` : '';
        }
      }
    }
    $('dailyReason').textContent = state.why_this || `Start with ${state.product.title || 'your item'} on ${names[state.channel]}. Review, take it with you, done.`;
    $('postHook').value = copy.hook || ''; $('postCaption').value = copy.caption || ''; $('copyCount').textContent = `${(copy.caption || '').length} characters`;
    $('format').value = state.format;
    syncChannelPicker();
    document.querySelectorAll('[data-channel]').forEach(button => button.setAttribute('aria-pressed', String(button.dataset.channel === state.channel)));
    $('planMode').textContent = campaignPostState ? 'Saved campaign draft' : (plan?.mode === 'muse' ? 'Muse Spark draft' : 'Starter draft');
    const linkWords = isEffectiveSample() ? 'shop link' : 'link';
    const tips = {
      instagram: `Use the image for Feed. Put your ${linkWords} in your profile or a Story link sticker.`,
      facebook: `Add your ${linkWords} to the caption. Check linked Instagram sharing before posting twice.`,
      x: 'Keep one clear point and one link. Add an image description when you upload.',
      tiktok: 'Start with a visual hook. Use vertical video and captions; add suitable audio in TikTok.',
      linkedin: `Add your ${linkWords} to the post. Lead with the point, and reply to the comments you get.`,
      email: `Use the opening line as your subject and keep your ${linkWords} in the email text.`,
      pinterest: `Use a vertical image or short video. Put your ${linkWords} in the pin's destination link field, not in the description.`,
      google_business: `Add a real photo and a short update. Put your ${linkWords} in the post's button.`
    };
    $('channelTip').textContent = tips[state.channel];
    const sampleWords = isEffectiveSample();
    $('visualDirection').textContent = post?.visual_direction || (sampleWords ? 'Show the original artwork clearly, then a detail and your invitation.' : 'Show your photo clearly, then one detail and your invitation.');
    const url = safeURL(state.product.destination_url); $('destinationLink').hidden = !url; if (url) $('destinationLink').href = url; else $('destinationLink').removeAttribute?.('href');
    $('destinationLink').textContent = `${shopLabel(state.product.destination)} ↗`;
    $('offerNote').textContent = state.product.price ? `${state.product.price} · confirm before posting` : 'No price included';
    $('imageNote').textContent = state.imageMode === 'live' ? (sampleWords ? 'Muse scene · compare artwork details' : 'Muse scene · compare it with your photo') : 'Original image · fitted without cropping';
    const label = state.format === 'text' ? 'Copy ready-to-post text' : state.format === 'video' ? 'Get short video + caption' : 'Get photo + caption'; $('getPost').textContent = label;
    $('deliveryNote').textContent = state.format === 'video' ? `Makes a silent 6-second ${sampleWords ? 'artwork clip' : 'clip from your image'}. Add voice or audio in your app. You post it yourself.` : state.format === 'text' ? (state.channel === 'email' ? 'Copies your newsletter text. Paste it into your email tool and send it yourself.' : 'Copies your post. Instagram, TikTok and Pinterest need a visual; use this text with your image or video.') : 'Downloads the image and copies your text. You post from your account.';
    const pState = currentPostState();
    const postedEl = $('postedStatus');
    if (postedEl) {
      if (postedEl.dataset) postedEl.dataset.postState = pState;
      postedEl.textContent = pState === 'posted' ? 'You marked posted' : pState === 'copied' ? 'Copied (not posted yet)' : 'Ready';
    }
    const logEl = $('logResultLink');
    if (logEl) {
      const action = resultAction(buildLogResultHref());
      if (isStarterUpdate(action.href)) logEl.hidden = false;
      else if (isStarterUpdate(logEl.getAttribute?.('href'))) logEl.hidden = pState === 'ready';
      logEl.href = action.href;
      logEl.textContent = action.text;
    }
    renderCampaignHandoffBar();
    renderCampaignPostUi();
    syncCampaignPostReadOnly();
    syncShareButton();
    $('noPhoto').hidden = !!state.image || state.format === 'text';
    if ($('noPhotoSavedBtn')) {
      $('noPhotoSavedBtn').hidden = isEffectiveSample() || isCampaignPostReadOnly() || !todayWebsiteCandidates.length;
    }
    if ($('visualFooter')) $('visualFooter').hidden = !state.image;
    if ($('uploadPhotoText')) $('uploadPhotoText').textContent = state.image ? 'Change photo' : 'Add photo';
    syncCustomPostLink();
    syncChangeItemDisclosure();
    $('planCards').replaceChildren();
    const postsList = plan?.posts || [];
    for (const [i, item] of postsList.entries()) {
      const button = document.createElement('button'); button.type = 'button'; button.className = 'plan-card'; button.setAttribute('aria-pressed', String(i === state.selected));
      const timing = document.createElement('span'); timing.textContent = `${item.day_offset === 0 ? 'TODAY' : `IN ${item.day_offset} DAYS`} · ${names[item.channel]} · ${(i === state.selected ? state.format : item.format).toUpperCase()}`;
      const title = document.createElement('strong'); title.textContent = state.edits[`${state.channel}:${i}:${item.format}`]?.hook || item.hook;
      const tip = document.createElement('span'); tip.textContent = item.posting_tip;
      button.append(timing, title, tip);
      button.addEventListener('click', () => { if (state.busy) return; state.selected = i; state.format = item.format; invalidate(); render(); persist(); });
      button.addEventListener('keydown', event => {
        const delta = event.key === 'ArrowRight' ? 1 : event.key === 'ArrowLeft' ? -1 : 0;
        if (!delta || !postsList.length || state.busy) return;
        event.preventDefault();
        const nextIdx = (i + delta + postsList.length) % postsList.length;
        state.selected = nextIdx;
        state.format = postsList[nextIdx].format;
        invalidate(); render(); persist();
        $('planCards').querySelectorAll('.plan-card')[nextIdx]?.focus();
      });
      $('planCards').append(button);
    }
    const svcPerf = !sampleWords && offersServices();
    const bothPerf = !sampleWords && ownBusinessType === 'both';
    const booksPerf = !sampleWords && isBooks();
    const clickLabel = (svcPerf || bothPerf || booksPerf) ? 'link clicks' : 'shop clicks';
    const copiesWord = n => (Number(n) === 1 ? 'copy sold' : 'copies sold');
    const perfOutcomeLabel = booksPerf ? copiesWord(state.performance?.sales) : svcPerf ? 'clients' : bothPerf ? 'sales or bookings' : 'sales';
    const goalOutcomeLabel = booksPerf ? copiesWord(state.salesGoal) : svcPerf ? 'clients' : bothPerf ? 'sales or bookings' : 'sales';
    $('insightTitle').textContent = state.performance ? `${state.performance.clicks} ${clickLabel} · ${state.performance.sales} ${perfOutcomeLabel}` : 'Give people one clear next step.';
    $('insightAction').textContent = plan?.insight?.next_action || (booksPerf ? 'Post once, then note the visits or reader replies it brings.' : 'Post once, then note the visits or inquiries it brings.');
    $('resultsSource').textContent = (state.performance ? 'Your last-7-days counts · no post-level attribution' : 'No performance data added') + (state.salesGoal ? ` · weekly goal: ${state.salesGoal} ${goalOutcomeLabel}${plan?.insight?.sales_remaining != null ? ` · ${plan.insight.sales_remaining} to go` : ''}` : '');
    $('sources').replaceChildren();
    for (const source of plan?.sources || []) { const url = safeURL(source.url); if (!url) continue; const a = document.createElement('a'); a.href = url; a.target = '_blank'; a.rel = 'noopener noreferrer'; a.textContent = source.title; $('sources').append(a); }
    paint();
  }
  function isStarterPhoto(src) {
    return Boolean(state.starterPost && !state.imageMeta && src === state.original && safeURL(src));
  }
  function prepareStarterPhoto(image, src) {
    if (!isStarterPhoto(src)) return;
    // Allow canvas export without third-party credentials or a referring page.
    image.crossOrigin = 'anonymous';
    image.referrerPolicy = 'no-referrer';
  }
  function loadImage(src) {
    return new Promise((resolve, reject) => {
      const image = new Image();
      prepareStarterPhoto(image, src);
      image.onload = () => resolve(image);
      image.onerror = () => reject(new Error('We could not open the photo. Choose a JPEG, PNG or WebP.'));
      image.src = src;
    });
  }
  function fitText(ctx, text, x, y, width, size, maxLines = 2) {
    ctx.font = `${size}px Georgia`; const words = String(text).split(/\s+/); const lines = []; let line = '';
    for (const word of words) { const next = line ? `${line} ${word}` : word; if (ctx.measureText(next).width > width && line) { lines.push(line); line = word; } else line = next; }
    if (line) lines.push(line);
    if (lines.length > maxLines && size > 26) return fitText(ctx, text, x, y, width, size - 2, maxLines);
    lines.slice(0, maxLines).forEach((value, i) => ctx.fillText(value, x, y + i * (size + 10)));
  }
  async function layout(height, src = state.image, copy = currentCopy()) {
    const canvas = document.createElement('canvas'); canvas.width = 1080; canvas.height = height; const ctx = canvas.getContext('2d');
    ctx.fillStyle = '#f6f3eb'; ctx.fillRect(0, 0, 1080, height); ctx.fillStyle = '#253d34'; ctx.font = '25px sans-serif'; ctx.fillText((state.product.seller || 'Made with care').slice(0, 50), 80, 95);
    if (src) {
      const image = await loadImage(src);
      const area = { x: 80, y: 150, w: 920, h: height - 520 };
      const frame = isDraftObject(state.imageFrame) ? state.imageFrame : { fit: 'contain', x: 0, y: 0 };
      const scale = frame.fit === 'cover'
        ? Math.max(area.w / image.width, area.h / image.height)
        : Math.min(area.w / image.width, area.h / image.height);
      const w = image.width * scale;
      const h = image.height * scale;
      const offX = (Math.max(-50, Math.min(50, Number(frame.x) || 0)) / 100) * Math.abs(area.w - w);
      const offY = (Math.max(-50, Math.min(50, Number(frame.y) || 0)) / 100) * Math.abs(area.h - h);
      ctx.save?.();
      ctx.beginPath?.();
      ctx.rect?.(area.x, area.y, area.w, area.h);
      ctx.clip?.();
      ctx.drawImage(image, area.x + (area.w - w) / 2 + offX, area.y + (area.h - h) / 2 + offY, w, h);
      ctx.restore?.();
    }
    ctx.fillStyle = '#253d34'; fitText(ctx, copy.hook || state.product.title, 80, height - 280, 880, 46, 3);
    const canvasCta = state.campaignPostId ? (state.cta || '') : (state.cta || currentPost()?.cta || 'Explore the work');
    ctx.font = '24px sans-serif'; ctx.fillText(canvasCta.slice(0, 55), 80, height - 95); return canvas;
  }
  function canvasHeight() { return state.format === 'video' ? 1920 : state.channel === 'pinterest' ? 1620 : 1350; }
  function paint() {
    const token = ++state.paint;
    const src = state.image;
    layout(canvasHeight(), src).then(canvas => {
      if (token !== state.paint) return;
      const preview = $('postCanvas');
      preview.width = canvas.width;
      preview.height = canvas.height;
      preview.getContext('2d').drawImage(canvas, 0, 0);
    }).catch(error => {
      if (token !== state.paint) return;
      // A site can allow a preview but refuse canvas export. Offer an upload and keep the words.
      if (src === state.image && isStarterPhoto(src)) {
        state.original = '';
        state.image = '';
        render();
        persist();
      }
      notice(error.message, true);
    });
  }
  function exportFilename(suffix) {
    const stem = String(state.product?.title || 'post').replace(/[^a-z0-9]+/gi, '-').replace(/^-+|-+$/g, '').slice(0, 45) || 'post';
    return `${stem}-${state.channel}-${suffix}`;
  }
  function saveBlob(blob, suffix) { const url = URL.createObjectURL(blob); const a = document.createElement('a'); a.href = url; a.download = exportFilename(suffix); document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(url), 2000); }
  function captionText() {
    const copy = currentCopy();
    const url = safeURL(state.product.destination_url);
    let text = `${copy.hook}\n\n${copy.caption}`;
    const cta = state.campaignPostId ? state.cta : (state.cta || currentPost()?.cta);
    if (cta && !text.includes(cta)) text += `\n\n${cta}`;
    if (url && ['facebook', 'x', 'linkedin', 'email'].includes(state.channel) && !text.includes(url)) text += `\n\n${url}`;
    const hasBioCue = /profile link|link in my profile/i.test(text) || (isStarterPost() && /link in bio/i.test(text));
    if (url && ['instagram', 'tiktok'].includes(state.channel) && !hasBioCue) {
      text += isEffectiveSample() ? '\n\nExplore the work through the link in my profile.' : `\n\nLearn more about this ${offerWords()} through the link in my profile.`;
    }
    return text;
  }
  async function tryClipboardCopy(text) {
    if (typeof navigator === 'undefined' || typeof navigator.clipboard?.writeText !== 'function') return false;
    let timeout;
    try {
      await Promise.race([navigator.clipboard.writeText(text), new Promise((_, reject) => { timeout = setTimeout(() => reject(new Error('Clipboard unavailable')), 1500); })]);
      return true;
    } catch {
      return false;
    } finally {
      clearTimeout(timeout);
    }
  }
  async function copyText() {
    const text = captionText();
    const ok = await tryClipboardCopy(text);
    if (ok) return true;
    saveBlob(new Blob([text], { type: 'text/plain' }), 'caption.txt');
    return false;
  }
  function preferredVideoMime() {
    if (typeof MediaRecorder === 'undefined' || typeof MediaRecorder.isTypeSupported !== 'function') return 'video/mp4';
    const mime = ['video/mp4', 'video/webm;codecs=vp9', 'video/webm'].find(type => MediaRecorder.isTypeSupported(type));
    return mime ? mime.split(';')[0] : 'video/mp4';
  }
  function canShareCurrentFormat() {
    if (typeof navigator === 'undefined' || typeof navigator.share !== 'function') return false;
    if (state.format === 'text') {
      if (typeof navigator.canShare === 'function') {
        try { return Boolean(navigator.canShare({ text: 'test' })); } catch { return false; }
      }
      return true;
    }
    if (typeof navigator.canShare !== 'function' || typeof File !== 'function') return false;
    try {
      const mime = state.format === 'video' ? preferredVideoMime() : 'image/png';
      const ext = state.format === 'video' ? (mime === 'video/mp4' ? 'mp4' : 'webm') : 'png';
      const probe = new File([new Uint8Array([0])], `post.${ext}`, { type: mime });
      return Boolean(navigator.canShare({ files: [probe] }));
    } catch {
      return false;
    }
  }
  function syncShareButton() {
    const btn = $('sharePost');
    if (!btn) return;
    btn.hidden = !canShareCurrentFormat();
  }
  // `prompts: false` skips the bracketed playbook prompts: "I posted this" comes after the post
  // is already out, so it never stops there (Dec 26). Copy text, Get post and Share keep the
  // check, and its notice offers `anyway` (Dec 27, Nav: avoid friction): "Copy anyway" accepts
  // the prompts for this post and runs the action again, which then skips only that check.
  function reviewed({ needPhoto = true, prompts: checkPrompts = true, anyway = null } = {}) {
    if (needPhoto && state.format !== 'text' && !state.image) {
      const msg = isBooks()
        ? 'Add a cover or photo first.'
        : offersServices()
        ? 'Add a photo first.'
        : 'Add the matching product photo first.';
      notice(msg, true, false, { text: 'Add photo', onClick: promptPhotoUpload });
      return false;
    }
    if (!isCampaignPostReadOnly() && !$('reviewed').checked) { notice('Check the image, words and destination, then tick the review box.', true); $('reviewed').focus(); return false; }
    if (!currentCopy().hook || !currentCopy().caption) { notice('Add an opening line and caption.', true); return false; }
    if (checkPrompts && campaignPostState && !campaignPostState.promptsAccepted && !isCampaignPostReadOnly()) {
      // Only the playbook's own prompts stop here: brackets in the seller's writing are fine.
      const prompts = campaignPostPrompts(campaignPostState.serverPost);
      const words = currentCampaignPostWords();
      for (const [field, id] of [['hook', 'postHook'], ['caption', 'postCaption'], ['cta', 'campaignPostCta']]) {
        if (prompts.some(prompt => words[field].includes(prompt))) {
          notice('Replace the prompt in brackets with your own words first.', true, false, anywayAction(anyway));
          $(id)?.focus();
          return false;
        }
      }
    }
    if (state.channel === 'x' && captionText().length > 280) { notice('Shorten your X post to 280 characters including the link.', true); return false; }
    return true;
  }
  // The prompts in brackets a campaign draft can hold, exactly as the server writes them
  // (playbooks.opening_ask and next_step_asks): every seller-facing ask but the last, which is
  // the call to action (`structure_asks`, playbook v2, Dec 27). A draft made before then holds
  // the v1 prompts built from the playbook's steps, so those are matched as well.
  function campaignPostPrompts(post) {
    const asks = Array.isArray(post?.structure_asks) ? post.structure_asks : [];
    const steps = Array.isArray(post?.structure_steps) ? post.structure_steps : [];
    const prompts = asks.slice(0, -1).map(ask => {
      const text = typeof ask === 'string' ? ask.trim() : '';
      return text ? `[${text}]` : '';
    }).filter(Boolean);
    const older = steps.slice(0, -1).map((step, index) => {
      const text = typeof step === 'string' ? step.trim() : '';
      const ask = index === 0 ? text.replace(/^hook:\s*/i, '') : text;
      return ask ? `[${ask[0].toUpperCase()}${ask.slice(1)}]` : '';
    }).filter(Boolean);
    // Newsletter prompts can be shortened to their field labels during editing.
    for (const label of ['Subject', 'Preheader']) {
      if (older.some(prompt => prompt.startsWith(`[${label}:`))) older.push(`[${label}]`);
    }
    return [...prompts, ...older];
  }
  // The prompt notice's "… anyway" button (secondary, like every notice action). Pressing it
  // accepts the prompts for the post on screen, a flag on its campaignPostState that is never
  // saved, so opening another post (or reloading) asks again, and runs the action once. A busy
  // page, or a press after another post opened, runs nothing.
  function anywayAction(anyway) {
    const post = campaignPostState;
    if (!post || !anyway || typeof anyway.run !== 'function') return null;
    let pressed = false;
    return {
      text: anyway.text,
      onClick: () => {
        if (pressed || state.busy || campaignPostState !== post) return;
        pressed = true;
        post.promptsAccepted = true;
        anyway.run();
      },
    };
  }
  async function makeClip() {
    if (typeof MediaRecorder === 'undefined' || typeof HTMLCanvasElement.prototype.captureStream !== 'function') throw new Error('Video export is unavailable in this browser. Download a photo or follow the video direction in your plan.');
    const source = await layout(1920); const canvas = document.createElement('canvas'); canvas.width = 1080; canvas.height = 1920; const ctx = canvas.getContext('2d'); ctx.drawImage(source, 0, 0);
    const stream = canvas.captureStream(12); const mime = ['video/mp4', 'video/webm;codecs=vp9', 'video/webm'].find(type => MediaRecorder.isTypeSupported(type));
    if (!mime) { stream.getTracks().forEach(track => track.stop()); throw new Error('No supported video format. Use the photo export or your phone camera.'); }
    return new Promise((resolve, reject) => {
      const chunks = []; let frame = 0; let animation; const recorder = new MediaRecorder(stream, { mimeType: mime, videoBitsPerSecond: 3000000 });
      const cleanup = () => { cancelAnimationFrame(animation); stream.getTracks().forEach(track => track.stop()); };
      recorder.ondataavailable = event => { if (event.data.size) chunks.push(event.data); };
      recorder.onerror = () => { cleanup(); reject(new Error('Video export failed. Your photo and words are still ready.')); };
      recorder.onstop = () => { cleanup(); const blob = new Blob(chunks, { type: mime.split(';')[0] }); if (!blob.size) reject(new Error('Video export was empty. Try the photo format.')); else resolve(blob); };
      recorder.start(); const started = performance.now();
      const draw = () => { ctx.drawImage(source, 0, 0); frame += 1; const seconds = (performance.now() - started) / 1000; const alpha = .1 + .05 * Math.sin(frame / 12); ctx.fillStyle = `rgba(39,83,68,${alpha})`; ctx.fillRect(80, 1825, Math.min(920, seconds / 6 * 920), 5); if (seconds >= 6) recorder.stop(); else animation = requestAnimationFrame(draw); }; animation = requestAnimationFrame(draw);
    });
  }
  async function getPost() {
    if (state.busy || !reviewed({ anyway: { text: 'Get post anyway', run: getPost } })) return; lock(true, 'getPost');
    try {
      if (campaignPostState && !isCampaignPostReadOnly()) {
        const dirty = campaignPostDirtyChanges();
        if (Object.keys(dirty).length) {
          const saved = await patchCampaignPost(dirty);
          if (!saved.ok) return;
        }
      }
      if (state.format === 'text') { const copied = await copyText(); recordDraftCopied(); persist(); render(); trackActivation(copied ? 'post_copied' : 'post_downloaded'); notice(copied ? 'Text ready. Paste it into your post.' : 'We saved your text as a .txt file. Open it and paste it into your post.'); return; }
      notice(state.format === 'video' ? 'Preparing your six-second clip… Keep this tab open.' : 'Preparing your post…', false, true);
      const blob = state.format === 'video' ? await makeClip() : await new Promise(async (resolve, reject) => { try { (await layout(canvasHeight())).toBlob(value => value ? resolve(value) : reject(new Error('Could not export the image.')), 'image/png'); } catch (error) { reject(error); } });
      saveBlob(blob, state.format === 'video' ? `clip.${blob.type === 'video/mp4' ? 'mp4' : 'webm'}` : 'feed.png'); const copied = await copyText();
      recordDraftCopied(); persist(); render();
      trackActivation('post_downloaded');
      markIdeaExported();
      notice(`${state.format === 'video' ? 'Clip' : 'Image'} downloaded. ${copied ? 'Caption copied' : 'Caption downloaded'}. Open ${names[state.channel]} and add your post.`);
    } catch (error) { notice(error.message, true); } finally { lock(false); }
  }
  async function sharePost() {
    if (state.busy || !reviewed({ anyway: { text: 'Share anyway', run: sharePost } }) || !canShareCurrentFormat()) return;
    lock(true, 'sharePost');
    let captionCopied = false;
    const fmt = state.format || 'image';
    const platform = state.channel || 'instagram';
    try {
      if (campaignPostState && !isCampaignPostReadOnly()) {
        const dirty = campaignPostDirtyChanges();
        if (Object.keys(dirty).length) {
          const saved = await patchCampaignPost(dirty);
          if (!saved.ok) return;
        }
      }
      const caption = captionText();
      if (fmt === 'text') {
        captionCopied = await tryClipboardCopy(caption);
        await navigator.share({ text: caption });
      } else {
        notice(fmt === 'video' ? 'Preparing your six-second clip to share… Keep this tab open.' : 'Preparing your post to share…', false, true);
        const blob = fmt === 'video'
          ? await makeClip()
          : await new Promise(async (resolve, reject) => {
              try {
                (await layout(canvasHeight())).toBlob(
                  value => value ? resolve(value) : reject(new Error('Could not export the image.')),
                  'image/png'
                );
              } catch (error) {
                reject(error);
              }
            });
        const mime = fmt === 'video' ? (blob.type || preferredVideoMime()) : 'image/png';
        const ext = fmt === 'video' ? (mime === 'video/mp4' ? 'mp4' : 'webm') : 'png';
        const suffix = fmt === 'video' ? `clip.${ext}` : 'feed.png';
        const file = new File([blob], exportFilename(suffix), { type: mime });
        if (!navigator.canShare?.({ files: [file] })) {
          throw new Error('This browser cannot share that file type. Use Download instead.');
        }
        captionCopied = await tryClipboardCopy(caption);
        await navigator.share({ files: [file], text: caption });
      }
      if (captionCopied) recordDraftCopied();
      persist();
      render();
      trackActivation('post_shared', {
        platform,
        format: fmt,
        outcome: 'shared',
        caption_copied: Boolean(captionCopied),
      });
      notice(
        captionCopied
          ? "Caption copied. If the app doesn't show it, paste it in."
          : 'Shared to your app. Copy your text below if you need it.'
      );
    } catch (error) {
      if (error?.name === 'AbortError') {
        const el = $('notice');
        if (el) {
          el.hidden = true;
          el.className = '';
          el.textContent = '';
        }
        trackActivation('post_shared', {
          platform,
          format: fmt,
          outcome: 'cancelled',
          caption_copied: Boolean(captionCopied),
        });
      } else {
        trackActivation('post_shared', {
          platform,
          format: fmt,
          outcome: 'failed',
          caption_copied: Boolean(captionCopied),
        });
        notice(error?.message || 'We could not open the share sheet. Use Download or Copy text instead.', true);
      }
    } finally {
      lock(false);
    }
  }
  function populateSetup() {
    syncDestinationOptions();
    const p = state.product; $('productName').value = p.placeholder ? '' : p.title; $('sellerName').value = p.seller || ''; $('productDescription').value = p.description || ''; $('destination').value = p.destination || 'other'; $('price').value = p.price || ''; $('productLink').value = p.destination_url || ''; $('collection').value = p.collection || ''; $('goal').value = state.goal; $('salesGoal').value = state.salesGoal || '';
  }
  function openSetup() {
    if (state.busy) return;
    setupBackup = JSON.parse(JSON.stringify({ product: state.product, original: state.original, image: state.image, imageMode: state.imageMode, source: state.source, goal: state.goal, salesGoal: state.salesGoal, performance: state.performance, plans: state.plans, edits: state.edits, offers: state.offers, selected: state.selected }));
    populateSetup(); $('setup').showModal();
  }
  function cancelSetup() { if (state.busy) return; if (setupBackup) Object.assign(state, setupBackup); setupBackup = null; invalidate(); render(); $('setup').close(); }
  async function applyItem(event) {
    event.preventDefault(); if (state.busy) return;
    const url = $('productLink').value.trim(); if (url && !safeURL(url)) { notice('Use a complete http or https listing link.', true); return; }
    const product = { title: $('productName').value.trim(), seller: $('sellerName').value.trim(), description: $('productDescription').value.trim(), price: $('price').value.trim(), destination_url: safeURL(url), destination: $('destination').value, collection: $('collection').value.trim() };
    if (!product.title) return;
    if (product.title !== state.product.title) state.starterPost = null;
    if (campaignPostState && !isCampaignPostReadOnly()) {
      // The post's link changes only when the seller changed it in this dialog. Saving other
      // details sends nothing for the link, not even the same page spelled another way (Dec 26).
      const linkBefore = String((setupBackup ? setupBackup.product : state.product)?.destination_url || '');
      const linkChanged = url !== linkBefore;
      const keptLink = state.product.destination_url;
      state.product = { ...state.product, ...product, placeholder: false };
      if (linkChanged) {
        campaignPostState.linkFromSeller = true;
        if ($('campaignPostDestUrl')) $('campaignPostDestUrl').value = product.destination_url || '';
      } else {
        state.product.destination_url = keptLink;
      }
      setupBackup = null; invalidate(); $('setup').close(); render(); persist();
      return;
    }
    if (product.title !== state.product.title && state.original === originalSample) { state.original = ''; state.image = ''; state.source = 'Your item · add a matching photo'; }
    state.product = product; state.goal = $('goal').value; state.salesGoal = Number($('salesGoal').value) || null; state.plans = {}; state.edits = {}; state.selected = 0; setupBackup = null; invalidate(); $('setup').close(); await buildPlan(false, true); persist();
  }
  function draftDestination() {
    const old = state.product.destination; state.offers[old] = { price: $('price').value, url: $('productLink').value };
    const next = $('destination').value; const offer = state.offers[next] || { price: '', url: '' }; state.product.destination = next; $('price').value = offer.price; $('productLink').value = offer.url;
    $('itemHint').textContent = isEffectiveSample()
      ? `${shopLabel(next)} keeps its own price and link. Choose a matching listing; other shops may carry different work.`
      : `${shopLabel(next)} keeps its own price and link. Choose the matching page for this ${offerWords()}.`;
  }
  const TODAY_SAMPLE_ORIGINALS = [
    { id: 'sample-orig-ek-onkar', title: 'Ek Onkar: Original artwork', image_data_url: '/samples/ek_onkar_original.jpg', source_url: 'https://www.artofsarabjitsingh.com/guru-nanak-dev-ekonkar.html', source_label: 'Art of Sarabjit Singh · Original artwork', width: 900, height: 900, is_low_res: false, provenance: 'sample_original' },
    { id: 'sample-orig-naam-japo', title: 'Naam Japo: Original artwork', image_data_url: '/samples/naam_japo_original.jpg', source_url: 'https://www.artofsarabjitsingh.com/', source_label: 'Art of Sarabjit Singh · Original artwork', width: 900, height: 900, is_low_res: false, provenance: 'sample_original' },
    { id: 'sample-orig-kirat-karo', title: 'Kirat Karo: Original artwork', image_data_url: '/samples/kirat_karo_original.jpg', source_url: 'https://www.artofsarabjitsingh.com/', source_label: 'Art of Sarabjit Singh · Original artwork', width: 900, height: 900, is_low_res: false, provenance: 'sample_original' }
  ];
  const TODAY_SAMPLE_GENERATED = [
    { id: 'sample-gen-ek-onkar', title: 'Ek Onkar collector room (Saved AI scene)', image_data_url: '/samples/ek_onkar_collector_room_live.webp', source_url: 'https://www.artofsarabjitsingh.com/guru-nanak-dev-ekonkar.html', source_label: 'Saved AI ad example (not original painting)', width: 1024, height: 1024, is_low_res: false, provenance: 'sample_generated' },
    { id: 'sample-gen-naam-japo', title: 'Naam Japo gallery wall (Saved AI scene)', image_data_url: '/samples/naam_japo_restored_gallery_live.webp', source_url: 'https://www.artofsarabjitsingh.com/', source_label: 'Saved AI ad example (not original painting)', width: 1024, height: 1024, is_low_res: false, provenance: 'sample_generated' },
    { id: 'sample-gen-kirat-karo', title: 'Kirat Karo collector room (Saved AI scene)', image_data_url: '/samples/kirat_karo_collector_room_live.webp', source_url: 'https://www.artofsarabjitsingh.com/', source_label: 'Saved AI ad example (not original painting)', width: 1024, height: 1024, is_low_res: false, provenance: 'sample_generated' }
  ];
  const IMAGE_EMPTY_MSG = 'We couldn’t retrieve an image from this page. Try an artwork/product link or upload a photo.';
  let todayImageSource = isEffectiveSample() ? 'sample' : 'website';
  let todayWebsiteCandidates = [];
  let todayImgController = null;
  let todayImgSeq = 0;

  function abortTodayImageFetch() {
    todayImgSeq += 1;
    if (todayImgController) {
      try { todayImgController.abort(); } catch {}
      todayImgController = null;
    }
  }

  function syncTodayFrameControls() {
    const f = isDraftObject(state.imageFrame) ? state.imageFrame : { fit: 'contain', x: 0, y: 0 };
    if ($('todayCropToggle')) $('todayCropToggle').textContent = f.fit === 'cover' ? 'Fill / Crop (active)' : 'Fit full image';
    if ($('todayFrameX')) $('todayFrameX').value = String(Number.isFinite(Number(f.x)) ? Number(f.x) : 0);
    if ($('todayFrameY')) $('todayFrameY').value = String(Number.isFinite(Number(f.y)) ? Number(f.y) : 0);
  }

  function formatTodayImageNote(meta) {
    if (!meta) return '';
    const dims = meta.width && meta.height ? `${meta.width} × ${meta.height} px` : 'Size unknown';
    if (meta.isLowRes) {
      return isEffectiveSample()
        ? `Low-res web preview (${dims}): fine for social posts, not for printing.`
        : `Low-res web preview (${dims}): best for social posts.`;
    }
    if (meta.provenance === 'sample_original') return `Original artwork preview (${dims}) · Sample studio.`;
    if (meta.provenance === 'sample_generated') return `Saved AI ad example (${dims}) · Staging example.`;
    if (meta.provenance === 'upload') return `Uploaded photo (${dims}) · Kept on this device.`;
    return `Selected from your website (${dims}) · Confirm it matches your work.`;
  }

  async function selectTodayCandidateImage(item) {
    if (!item || !item.image_data_url) return;
    if (!isEffectiveSample() && item.provenance?.startsWith('sample_')) return;
    if (isCampaignPostReadOnly()) return;
    state.original = item.image_data_url;
    state.image = item.image_data_url;
    state.imageMode = item.provenance === 'sample_generated' ? 'live' : 'original';
    state.imageFrame = { fit: 'contain', x: 0, y: 0 };
    state.imageMeta = {
      id: item.id || '',
      title: String(item.title || 'Selected image').slice(0, 160),
      sourceUrl: safeURL(item.source_url) || '',
      imageUrl: safeURL(item.image_url) || '',
      width: item.width || null,
      height: item.height || null,
      isLowRes: Boolean(item.is_low_res),
      provenance: item.provenance || 'website',
      confirmed: true,
    };
    state.source = formatTodayImageNote(state.imageMeta);
    syncTodayFrameControls();
    invalidate();
    render();
    renderTodayImagePicker();
    persist();
    if (campaignPostState && item.provenance !== 'upload') {
      const candidatePhotoUrl =
        safeURL(item.image_url || '') ||
        safeURL(item.image_data_url || '') ||
        (imageSource(item.image_data_url) && !inline(item.image_data_url) ? item.image_data_url : '');
      if (candidatePhotoUrl && candidatePhotoUrl !== (campaignPostState.serverPost?.photo_url || '')) {
        const res = await patchCampaignPost({ photo_url: candidatePhotoUrl }, { showError: false });
        if (!res.ok) {
          notice(res.detail || 'Choose one of your saved photos.', true);
          return;
        }
        notice('Photo saved to your campaign post.');
        return;
      }
    }
    notice('Image selected. You can reposition, crop, or swap it anytime.');
  }

  function renderTodayCandidateCard(item) {
    const card = document.createElement('div');
    card.className = 'muse-image-card' + (state.original && state.original === item.image_data_url ? ' is-selected' : '');
    const img = document.createElement('img');
    prepareStarterPhoto(img, item.image_data_url);
    img.src = item.image_data_url;
    img.alt = String(item.title || 'Product candidate');
    card.append(img);

    const titleEl = document.createElement('strong');
    titleEl.textContent = String(item.title || 'Found on page');
    card.append(titleEl);

    const metaEl = document.createElement('span');
    metaEl.className = 'muse-image-meta';
    const dims = item.width && item.height ? `${item.width} × ${item.height} px` : 'Dimensions unknown';
    metaEl.textContent = item.source_label ? `${item.source_label} · ${dims}` : dims;
    card.append(metaEl);

    if (item.is_low_res) {
      const warn = document.createElement('span');
      warn.className = 'muse-image-warn';
      warn.textContent = isEffectiveSample()
        ? `Low-resolution web preview (${dims}): fine for social posts, not for printing.`
        : `Low-resolution web preview (${dims}): best for social posts.`;
      card.append(warn);
    }

    const srcHref = safeURL(item.source_url);
    if (srcHref) {
      const a = document.createElement('a');
      a.href = srcHref;
      a.target = '_blank';
      a.rel = 'noopener noreferrer';
      a.textContent = 'Source page ↗';
      card.append(a);
    }

    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'secondary';
    btn.textContent = state.original === item.image_data_url ? 'Selected ✓' : 'Use this image';
    btn.setAttribute('data-use-image-id', String(item.id || ''));
    btn.addEventListener('click', () => selectTodayCandidateImage(item));
    card.append(btn);
    return card;
  }

  function renderTodayImagePicker() {
    const picker = $('todayImagePicker');
    const grid = $('todayImageCandidatesGrid');
    const status = $('todayImagePickerStatus');
    const sampleBtn = $('todayImgSrcSampleBtn');
    const websiteBtn = $('todayImgSrcWebsiteBtn');
    const confirmEl = $('todayImagePickerConfirm');
    if (!picker || !grid || !status) return;

    const inSample = isEffectiveSample();
    if (sampleBtn) sampleBtn.hidden = !inSample;
    if (!inSample && todayImageSource === 'sample') todayImageSource = 'website';
    if (websiteBtn) websiteBtn.classList.toggle('is-active', todayImageSource === 'website');
    if (sampleBtn) sampleBtn.classList.toggle('is-active', inSample && todayImageSource === 'sample');
    if (confirmEl) confirmEl.textContent = state.imageMeta ? formatTodayImageNote(state.imageMeta) : '';

    grid.replaceChildren();
    if (inSample && todayImageSource === 'sample') {
      status.textContent = 'Checked-in sample artwork (originals separated from saved AI examples).';
      const origHeading = document.createElement('div');
      origHeading.className = 'muse-image-group-title';
      origHeading.textContent = 'Original artwork';
      grid.append(origHeading);
      for (const art of TODAY_SAMPLE_ORIGINALS) grid.append(renderTodayCandidateCard(art));

      const genHeading = document.createElement('div');
      genHeading.className = 'muse-image-group-title';
      genHeading.textContent = 'Saved generated ad examples';
      grid.append(genHeading);
      for (const art of TODAY_SAMPLE_GENERATED) grid.append(renderTodayCandidateCard(art));
      return;
    }

    if (!todayWebsiteCandidates.length) {
      if (!status.dataset.explicitMessage) {
        status.textContent = isEffectiveSample()
          ? 'Enter your shop or product URL above to browse verified images, or upload your own photo.'
          : 'Enter your website or one of its pages above to see its images, or upload your own photo.';
      }
      return;
    }
    status.textContent = `Found ${todayWebsiteCandidates.length} image option${todayWebsiteCandidates.length === 1 ? '' : 's'} on your page. Select “Use this image” to apply.`;
    for (const item of todayWebsiteCandidates) grid.append(renderTodayCandidateCard(item));
  }

  async function useReference(url, { preserveExisting = false, selectIfEmpty = true } = {}) {
    const ownerEpoch = draftEpoch;
    const safe = safeURL(url); if (!safe) throw new Error('Enter a complete shop or listing link.');
    abortTodayImageFetch();
    const seq = ++todayImgSeq;
    const controller = typeof AbortController !== 'undefined' ? new AbortController() : null;
    todayImgController = controller;
    const statusEl = $('todayImagePickerStatus');
    if (statusEl) {
      delete statusEl.dataset.explicitMessage;
      statusEl.textContent = isEffectiveSample() ? 'Checking this page for product & artwork images…' : isBooks() ? 'Checking this page for book images…' : 'Checking this page for product images…';
    }
    try {
      const response = await fetch('/api/v1/product-reference', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ url: safe }),
        signal: controller?.signal,
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Could not read listing.');
      if (ownerEpoch !== draftEpoch || seq !== todayImgSeq) return;

      const hadPhoto = Boolean(state.original);
      const hasEdits = Object.keys(state.edits || {}).length > 0;
      if (!preserveExisting || (!hasEdits && !hadPhoto)) {
        state.product = { title: data.title || new URL(safe).hostname, description: data.description || '', price: data.price_hint || '', seller: (isBooks() && state.product?.seller) ? state.product.seller : new URL(safe).hostname, destination_url: safeURL(data.url) || safe, destination: isBooks() ? 'website' : 'other', collection: '' };
        state.offers = {}; state.plans = {}; state.selected = 0; state.performance = null;
        if (!preserveExisting) state.edits = {};
      }

      const candidates = Array.isArray(data.image_candidates) && data.image_candidates.length
        ? data.image_candidates
        : (inline(data.image_data_url) ? [{ id: 'web-1', image_data_url: data.image_data_url, source_url: data.url || safe, title: data.title || new URL(safe).hostname, width: data.image_width || null, height: data.image_height || null, is_low_res: Boolean(data.is_low_res), provenance: 'website' }] : []);
      todayWebsiteCandidates = candidates;
      const emptyImgMsg = isBooks() ? 'We couldn’t retrieve an image from this page. Try a book link or upload a cover photo.' : IMAGE_EMPTY_MSG;
      if (!candidates.length && statusEl) {
        statusEl.dataset.explicitMessage = '1';
        statusEl.textContent = emptyImgMsg;
      }
      if (!preserveExisting) {
        const first = candidates[0] || null;
        state.original = first ? first.image_data_url : '';
        state.image = state.original;
        state.imageMode = 'original';
        state.imageMeta = first ? { id: first.id, title: first.title, sourceUrl: safeURL(first.source_url) || safe, imageUrl: safeURL(first.image_url) || '', width: first.width || null, height: first.height || null, isLowRes: Boolean(first.is_low_res), provenance: 'website', confirmed: true } : null;
        state.source = first ? formatTodayImageNote(state.imageMeta) : (isBooks() ? `From ${new URL(safe).hostname} · check book details` : `From ${new URL(safe).hostname} · check product facts`);
      } else if (!hadPhoto && selectIfEmpty && candidates[0]) {
        const first = candidates[0];
        state.original = first.image_data_url;
        state.image = first.image_data_url;
        state.imageMode = 'original';
        state.imageMeta = { id: first.id, title: first.title, sourceUrl: safeURL(first.source_url) || safe, imageUrl: safeURL(first.image_url) || '', width: first.width || null, height: first.height || null, isLowRes: Boolean(first.is_low_res), provenance: 'website', confirmed: true };
        state.source = formatTodayImageNote(state.imageMeta);
      }
      invalidate(); populateSetup(); renderTodayImagePicker();
      if ($('importStatus')) $('importStatus').textContent = candidates.length ? (data.source_note || (isBooks() ? 'Book page ready. Choose an image or check details.' : 'Listing ready. Choose an image or check details.')) : emptyImgMsg;
    } catch (err) {
      if (err?.name === 'AbortError') return;
      if (ownerEpoch !== draftEpoch || seq !== todayImgSeq) return;
      todayWebsiteCandidates = [];
      if (statusEl) {
        statusEl.dataset.explicitMessage = '1';
        statusEl.textContent = isBooks() ? 'We couldn’t retrieve an image from this page. Try a book link or upload a cover photo.' : IMAGE_EMPTY_MSG;
      }
      renderTodayImagePicker();
      throw err;
    } finally {
      if (todayImgController === controller) todayImgController = null;
    }
  }
  async function readListing() {
    if (state.busy) return;
    const books = isBooks();
    lock(true, 'readListing'); $('importStatus').classList?.add?.('busy'); $('importStatus').textContent = books ? 'Reading book page details…' : 'Reading listing details…';
    try { await useReference($('shopUrl').value); notice(books ? 'Book page selected. Check its details, then use this book.' : 'Listing selected. Check its details, then use this item.'); }
    catch (error) { $('importStatus').textContent = error.message; }
    finally { $('importStatus').classList?.remove?.('busy'); lock(false); }
  }
  async function persistShopWebsiteUrl(rawUrl) {
    const clean = safeURL(rawUrl);
    const books = isBooks();
    if (!clean) { notice(books ? 'Enter a valid website starting with https:// or http://.' : 'Enter a valid shop website starting with https:// or http://.', true); return false; }
    const mode = window.museModes?.current?.();
    if (!mode || mode.state !== 'account_own' || !mode.ownerId || !window.museAccount?.loadWorkspace || !window.museAccount?.saveWorkspace) {
      notice(books ? 'Sign in and switch to My workspace to save your website across visits.' : 'Sign in and switch to My workspace to save your shop website across visits.', true);
      return false;
    }
    const guard = window.museModes.bindAsyncGuard();
    try {
      const ws = await window.museAccount.loadWorkspace(mode.ownerId);
      if (!guard.isCurrent()) return false;
      const existingDoc = ws?.document && typeof ws.document === 'object' ? ws.document : {};
      const existingOnb = existingDoc.onboarding && typeof existingDoc.onboarding === 'object' ? existingDoc.onboarding : {};
      const currentUrls = Array.isArray(existingOnb.shop_urls) ? existingOnb.shop_urls.filter(Boolean) : [];
      const nextUrls = [clean, ...currentUrls.filter((u) => u !== clean)].slice(0, 6);
      const nextDoc = { ...existingDoc, onboarding: { ...existingOnb, shop_urls: nextUrls } };
      await window.museAccount.saveWorkspace(nextDoc, mode.ownerId);
      if (!guard.isCurrent()) return false;
      state.shopWebsiteUrl = clean;
      if ($('savedShopWebsiteNote')) $('savedShopWebsiteNote').textContent = `Saved website: ${clean}`;
      if ($('quickShopUrl') && !$('quickShopUrl').value) $('quickShopUrl').value = clean;
      notice(books ? `Saved ${clean} as your website in My workspace.` : `Saved ${clean} as your shop website in My workspace.`);
      return true;
    } catch (error) {
      if (guard.isCurrent()) notice(error?.message || (books ? 'Could not save your website right now.' : 'Could not save your shop website right now.'), true);
      return false;
    }
  }
  function listingChoices(data) {
    const items = (data?.discovered_catalog_items || []).filter(item => safeURL(item.url));
    const products = items.filter(item => ['products', 'listings'].includes(item.bucket));
    return products.length ? products : items;
  }
  // An import clears the three-post plan when it replaces the item. buildPlan returns early
  // while the page is locked, so release the lock first and let it take its own. A plan the
  // seller already has (which may be a paid Muse plan) is kept, never rebuilt.
  async function planAfterImport() {
    lock(false);
    if (!currentPlan()) await buildPlan(false, true);
  }
  function renderListingChoices(choices) {
    $('importItems').replaceChildren();
    for (const [i, item] of choices.entries()) { const button = document.createElement('button'); button.type = 'button'; button.textContent = `${i === 0 ? 'Suggested: ' : ''}${item.title || 'View listing'}`; button.addEventListener('click', async () => { if (state.busy) return; lock(true, 'readListing'); try { await useReference(item.url, { preserveExisting: true, selectIfEmpty: false }); render(); await planAfterImport(); persist(); } catch (error) { $('importStatus').textContent = error.message; notice(error.message, true); } finally { lock(false); } }); $('importItems').append(button); }
  }

  // First visit on this device. The account workspace says when the seller has a saved shop
  // website (see autoImportPending in workspace-modes.js). When My workspace opens here with
  // that signal and a draft that is still the untouched placeholder, the seller's own listings
  // are brought in without a click, once per device. The scan is a public crawl (no Muse run) and
  // does not lock the page; only the short step that applies the first listing does.
  let autoImportRunning = false;
  function placeholderDraft(shopName = '') {
    if (state.original || state.image || Object.keys(state.edits || {}).length) return false;
    const title = state.product?.title || '';
    return Boolean(state.product?.placeholder) || legacyPlaceholder(title) || title === neutralProduct(shopName).title || title === neutralProduct().title;
  }
  async function autoImportSavedShop(owner, shopName = '', workspace = null) {
    const modes = window.museModes;
    if (autoImportRunning || !owner || !modes?.autoImportPending?.(owner, 'today', workspace)) return;
    const url = safeURL(state.shopWebsiteUrl);
    // Nothing to bring in, or the seller is already working on something here: do not ask again.
    if (!url || !placeholderDraft(shopName)) { modes.finishAutoImport?.(owner, 'today'); return; }
    // The scan looks for product listings; a services website has none to find.
    if (offersServices()) {
      modes.finishAutoImport?.(owner, 'today');
      if ($('importStatus')) $('importStatus').textContent = 'Name a service or offer below, or paste a link to one of your pages.';
      return;
    }
    // Busy or offline: try again on the next visit.
    if (state.busy || isOfflineNow()) return;
    const epoch = draftEpoch;
    const host = new URL(url).hostname.replace(/^www\./, '');
    const current = () => epoch === draftEpoch && draftReady && draftOwner === owner && !isEffectiveSample();
    const status = text => { if ($('importStatus')) $('importStatus').textContent = text; };
    const books = isBooks();
    const count = n => books ? `${n} book${n === 1 ? '' : 's'}` : `${n} listing${n === 1 ? '' : 's'}`;
    let tried = false;
    autoImportRunning = true;
    const looking = books
      ? `Looking for your books on ${host}, your saved website. You can keep working.`
      : `Looking for your listings on ${host}, your saved shop website. You can keep working.`;
    status(looking);
    notice(looking, false, true);
    try {
      const data = await jsonRequest('/api/v1/ingest-storefront', { website_url: url, business_name: shopName || host, max_urls_per_source: 20 });
      if (!current()) return;
      const choices = listingChoices(data);
      if (!choices.length) {
        tried = true;
        const missingMsg = books
          ? `We could not find books on ${host} automatically. Paste a book link below, or choose “Enter details manually”.`
          : `We could not find listings on ${host} automatically. Paste a product link below, or choose “Enter details manually”.`;
        status(books ? 'No books found automatically. Paste a book link or enter your book below.' : 'No listings found automatically. Paste a product link or enter your item below.');
        setImportNote(missingMsg);
        setImportFailLine(true);
        setChangeItemOpen(false);
        return;
      }
      setImportNote('');
      setImportFailLine(false);
      renderListingChoices(choices);
      if (state.busy || !placeholderDraft(shopName)) {
        // The seller started on something while the scan ran: offer the listings, change nothing.
        tried = true;
        status(`Found ${count(choices.length)} on ${host}. Choose one to use it.`);
        notice(books
          ? `Found ${count(choices.length)} on ${host}. Choose “Change book” to pick one. Your draft is unchanged.`
          : `Found ${count(choices.length)} on ${host}. Choose “Change item” to pick one. Your draft is unchanged.`);
        return;
      }
      let opened = true;
      lock(true, 'findItems');
      try { await useReference(choices[0].url, { preserveExisting: true, selectIfEmpty: false }); }
      catch { opened = false; }
      finally { lock(false); }
      if (!current()) return;
      if (!opened) {
        tried = true;
        status(`Found ${count(choices.length)} on ${host}. Choose one to use it.`);
        setImportNote(`Found ${count(choices.length)} on ${host}, but could not open the first one. Paste a link below or choose “Enter details manually”.`);
        setImportFailLine(true);
        setChangeItemOpen(false);
        return;
      }
      // A workspace refresh can cancel the listing read; try again on the next visit.
      if (placeholderDraft(shopName)) return;
      tried = true;
      setImportFailLine(false);
      state.source = books ? `From ${host} · check book details` : `From ${host} · check product facts`;
      state.why_this = '';
      render();
      await planAfterImport();
      if (!current()) return;
      persist();
      setChangeItemOpen(false);
      status(books
        ? `Books loaded from ${host}. Choose an image in “Choose an image” or select another book.`
        : `Listings loaded from ${host}. Choose an image in “Choose an image” or select another listing.`);
      notice(books
        ? `Started with “${state.product.title}” from ${host}. Choose an image below, or choose “Change book” to pick another book.`
        : `Started with “${state.product.title}” from ${host}. Choose an image below, or choose “Change item” to pick another listing.`);
    } catch (error) {
      if (!current()) return;
      // Too many scans from this connection: Muse did not try, so the next visit tries again.
      if (error?.status === 429) {
        status(error.message);
        notice(error.message);
        return;
      }
      tried = true;
      status(`We could not read ${host} automatically. ${error?.message || ''}`.trim());
      setImportNote(books
        ? `We could not read ${host} automatically. Choose “Find books” below to try again, or enter your book manually.`
        : `We could not read ${host} automatically. Choose “Find products” below to try again, or enter your item manually.`);
      setImportFailLine(true);
      setChangeItemOpen(false);
    } finally {
      autoImportRunning = false;
      if (tried) modes.finishAutoImport?.(owner, 'today');
      // Abandoned part-way (workspace switched or refreshed): never leave "Looking…" on screen.
      if ($('importStatus')?.textContent === looking) status(books ? 'Pick a book from your website, or enter one below.' : 'Pick from your shop, or enter an item below.');
      if ($('notice')?.textContent === looking) { $('notice').hidden = true; $('notice').className = ''; $('notice').textContent = ''; }
    }
  }
  async function findItems(sourceOverride = '') {
    const ownerEpoch = draftEpoch;
    if (state.busy) return;
    const raw = (typeof sourceOverride === 'string' && sourceOverride ? sourceOverride : ($('shopUrl')?.value || $('quickShopUrl')?.value || '')).trim();
    const url = safeURL(raw);
    const books = isBooks();
    if (!url) {
      $('importStatus').textContent = books ? 'Enter a full website URL.' : 'Enter a full shop URL.';
      notice(books ? 'Enter your author website starting with https://.' : 'Enter your shop website starting with https://.', true);
      ($('quickShopUrl') || $('shopUrl'))?.focus?.();
      return;
    }
    if ($('shopUrl')) $('shopUrl').value = url;
    if ($('quickShopUrl')) $('quickShopUrl').value = url;
    lock(true, 'findItems'); $('importStatus').classList?.add?.('busy'); $('importStatus').textContent = books ? 'Finding a book for your next post…' : 'Finding a product for your next post…'; $('importItems').replaceChildren();
    notice(books ? 'Scanning your website for books… Your current draft stays intact.' : 'Scanning your website for products… Your current draft stays intact.', false, true);
    try {
      const data = await jsonRequest('/api/v1/ingest-storefront', { website_url: url, business_name: new URL(url).hostname, max_urls_per_source: 20 });
      if (ownerEpoch !== draftEpoch) return;
      const choices = listingChoices(data);
      const fetched = (data.channels || []).some(channel => channel.status === 'fetched');
      if (fetched && $('saveShopWebsite')?.checked && !isEffectiveSample()) {
        await persistShopWebsiteUrl(url);
      }
      if (!choices.length) {
        $('importStatus').textContent = books ? 'No books found. Paste a book link or enter one below.' : 'No items found. Paste a product link or enter one below.';
        notice(books ? 'No book pages came back automatically. Enter your book details below; your draft is still here.' : 'No product listings came back automatically. Enter your item details below; your draft is still here.');
        return;
      }
      renderListingChoices(choices);
      await useReference(choices[0].url, { preserveExisting: true, selectIfEmpty: false });
      if (ownerEpoch !== draftEpoch) return;
      render();
      await planAfterImport();
      persist();
      $('importStatus').textContent = books ? 'Books loaded. Choose an image in “Choose an image” or select a book.' : 'Listings loaded. Choose an image in “Choose an image” or select a listing.';
      notice('Website scanned. Your draft and photo are kept; choose an image below when ready.');
    } catch (error) {
      $('importStatus').textContent = error.message;
      notice(`${error.message} Your existing draft is intact.`, true);
    } finally { $('importStatus').classList?.remove?.('busy'); lock(false); }
  }
  async function upload(file) {
    const ownerEpoch = draftEpoch;
    if (!file || state.busy) return; if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type) || file.size > 10000000) { notice('Choose a JPEG, PNG or WebP under 10 MB.', true); return; }
    const url = URL.createObjectURL(file); lock(true);
    try { const image = await loadImage(url); if (ownerEpoch !== draftEpoch) return; const canvas = document.createElement('canvas'); const scale = Math.min(1, 1400 / Math.max(image.width, image.height)); canvas.width = Math.round(image.width * scale); canvas.height = Math.round(image.height * scale); const ctx = canvas.getContext('2d'); ctx.fillStyle = '#fff'; ctx.fillRect(0, 0, canvas.width, canvas.height); ctx.drawImage(image, 0, 0, canvas.width, canvas.height); const data = canvas.toDataURL('image/jpeg', .8); if (!inline(data)) throw new Error('Try a smaller photo.'); state.original = data; state.image = data; state.imageMode = 'original'; state.imageFrame = { fit: 'contain', x: 0, y: 0 }; state.imageMeta = { id: 'upload-local', title: file.name || 'Uploaded product photo', sourceUrl: '', width: image.width, height: image.height, isLowRes: Math.min(image.width, image.height) < 600 || Math.max(image.width, image.height) < 800, provenance: 'upload', confirmed: true }; state.source = formatTodayImageNote(state.imageMeta); syncTodayFrameControls(); invalidate(); render(); renderTodayImagePicker(); persist(); notice('Photo ready. Check your post and take it with you.'); }
    catch (error) { notice(error.message, true); } finally { URL.revokeObjectURL(url); lock(false); }
  }
  // Signed-in accounts with verified emails and runs left unlock live Muse AI (1 run per live request).
  function syncAccountLive(snapshot = window.museAccount?.getSnapshot?.()) {
    const toggle = $('liveMode');
    const note = $('readinessNote');
    const musePlanBtn = $('musePlan');
    const planLabel = $('musePlan');
    const configured = state.readiness ? state.readiness.provider_key_configured === true : null;
    if (configured === false) {
      state.live = false;
      if (toggle) { toggle.checked = false; toggle.disabled = true; }
      if (musePlanBtn) musePlanBtn.disabled = true;
      if (note) note.textContent = 'Live AI is not available yet. Starter plans and exports (0 runs) still work.';
      return;
    }
    const eligible = !!(snapshot?.user?.email_verified && snapshot?.live_available);
    const hasAccountReq = state.readiness?.accounts_required === true || typeof window.museAccount !== 'undefined';
    if (hasAccountReq) {
      state.live = eligible && (toggle ? toggle.checked !== false || !state.live : true);
      if (!eligible) state.live = false;
      if (toggle) { toggle.disabled = !eligible; toggle.checked = eligible && state.live; }
      if (musePlanBtn) musePlanBtn.disabled = !eligible;
    } else if (toggle) {
      toggle.disabled = false;
    }
    if (!note) return;
    if (snapshot?.auth_status === 'error' || snapshot?.auth_status === 'expired') {
      note.textContent = 'Account check needs attention above. Local editing uses 0 runs.';
      return;
    }
    if (!snapshot?.user) {
      note.textContent = 'Starter plans & editing use 0 runs. Sign in with a verified email for live AI (1 run per live request).';
      return;
    }
    if (!snapshot.user.email_verified) {
      note.textContent = `Signed in as ${snapshot.user.email || 'your account'}. Verify your email to unlock live AI (1 run per live request). Starter plans use 0 runs.`;
      return;
    }
    if (!snapshot.live_available) {
      note.textContent = `Signed in as ${snapshot.user.email || 'your account'} · 0 live runs left (${snapshot.runs_remaining ?? 0}). Starter plans & exports use 0 runs.`;
      return;
    }
    const runs = snapshot?.usage && Number.isFinite(snapshot.usage.remaining) ? Math.max(0, snapshot.usage.remaining) : snapshot?.runs_remaining;
    const runsText = typeof runs === 'number' ? `${runs} run${runs === 1 ? '' : 's'} remaining` : 'active plan';
    note.textContent = `Signed in as ${snapshot.user.email || 'your account'} · ${runsText} · 1 run per live request · Starter plans use 0 runs.`;
    void planLabel;
  }
  if (typeof window.addEventListener === 'function') {
    window.addEventListener('muse:account-change', (event) => syncAccountLive(event.detail));
    window.addEventListener('account-change', (event) => syncAccountLive(event.detail));
  }
  function liveReady() {
    if (!state.readiness?.provider_key_configured) { notice('Live AI is not available yet. Starter drafts still work with 0 runs.', true); return false; }
    const needsAccount = state.readiness?.accounts_required === true || typeof window.museAccount !== 'undefined';
    if (!needsAccount) {
      if (!state.live) { notice('Turn on live AI above (uses 1 run per live request) first.', true); return false; }
      return true;
    }
    if (window.museAccount?.liveReady?.() !== true) {
      const snap = window.museAccount?.getSnapshot?.();
      if (!snap?.user) notice('Sign in to use live AI (1 run per request). Manual editing uses 0 runs.', true);
      else if (!snap.user.email_verified) notice('Verify your email to unlock live AI (1 run per request).', true);
      else notice('No live runs remaining on your plan right now. Starter plans use 0 runs.', true);
      return false;
    }
    if ($('liveMode') && !$('liveMode').checked) { notice('Turn on live AI above (1 run per live request) first.', true); return false; }
    state.live = true;
    return true;
  }
  async function museImage() {
    const ownerEpoch = draftEpoch;
    if (state.busy || !liveReady()) return; if (!state.original) { notice('Add your original photo first.', true, false, { text: 'Add photo', onClick: promptPhotoUpload }); return; }
    lock(true, 'museImage'); notice('Creating a new scene. This is a paid image request…', false, true);
    try {
      let data = state.original; if (!inline(data)) { const response = await fetch(data); if (!response.ok) throw new Error('Could not load your source photo.'); data = await new Promise((resolve, reject) => { response.blob().then(blob => { const reader = new FileReader(); reader.onload = () => resolve(reader.result); reader.onerror = reject; reader.readAsDataURL(blob); }).catch(reject); }); }
      const copy = currentCopy(); const prompt = $('scenePrompt').value.trim(); if (!prompt || !copy.hook || !copy.caption) throw new Error('Add a scene, opening line and caption first.');
      if (ownerEpoch !== draftEpoch) return;
      const response = await jsonRequest('/api/v1/generate-ads', { product: { title: state.product.title, description: state.product.description, price: state.product.price || undefined, image_base64: data }, draft: false, placements: ['instagram_feed'], variants_per_placement: 1, use_comfyui: false, muse_workflow_mode: 'product_visuals', brief: { product_title: state.product.title, positioning_hook: copy.hook, estimated_paid_calls: 1, preserve_product_note: 'Compare with original before posting.', variants: [{ variant_id: 'daily1', placement: 'instagram_feed', include: true, headline: copy.hook.slice(0, 120), primary_text: copy.caption.slice(0, 600), image_prompt: prompt }] } }, true);
      const creative = response.creatives?.[0];
      const assetUrl = mediaAsset(creative?.media_asset_url) ? creative.media_asset_url : '';
      const inlineUrl = inline(creative?.media_data_url) ? creative.media_data_url : '';
      const nextImage = assetUrl || inlineUrl;
      if (!creative || String(creative.produced_by).startsWith('demo-cache') || !nextImage) throw new Error('No usable new image delivered. Check completion before regenerating. Your original is still here.');
      let chosenImage = nextImage;
      try {
        await loadImage(chosenImage);
      } catch (imgErr) {
        if (assetUrl && inlineUrl) {
          chosenImage = inlineUrl;
          await loadImage(chosenImage);
        } else {
          throw imgErr;
        }
      }
      if (ownerEpoch !== draftEpoch) return;
      state.image = chosenImage; state.imageMode = 'live'; invalidate(); render(); persist(); notice(isEffectiveSample() ? 'New scene ready. Compare the artwork with your original before using it.' : 'New scene ready. Compare the image with your original before using it.');
    } catch (error) { notice(error.message, true); } finally { lock(false); }
  }
  $('openSetup')?.addEventListener('click', openSetup);
  $('changeItemToggle')?.addEventListener('click', () => {
    const panel = $('todayWebsiteBar');
    const nextOpen = panel ? panel.hidden : true;
    setChangeItemOpen(nextOpen, { manual: true });
    if (nextOpen) $('quickShopUrl')?.focus();
  });
  // render() keeps the href current; rebuilding it here could catch the draft mid-refresh.
  $('customPostLink')?.addEventListener('click', carryToCustomPost);
  $('closeSetup').addEventListener('click', cancelSetup);
  $('setup').addEventListener('cancel', event => { event.preventDefault(); cancelSetup(); });
  $('itemForm').addEventListener('submit', applyItem); $('destination').addEventListener('change', draftDestination);
  $('manualItem').addEventListener('click', () => { if (state.busy) return; state.product = { title: '', description: '', seller: '', collection: '', price: '', destination_url: '', destination: 'other' }; state.original = ''; state.image = ''; state.imageMode = 'original'; state.plans = {}; state.edits = {}; state.offers = {}; state.performance = null; state.source = 'Your item'; invalidate(); populateSetup(); render(); $('productName').focus(); });
  $('findItems').addEventListener('click', findItems); $('readListing').addEventListener('click', readListing);
  $('photo').addEventListener('change', event => upload(event.target.files?.[0]));
  if ($('noPhotoAddBtn')) $('noPhotoAddBtn').addEventListener('click', promptPhotoUpload);
  if ($('noPhotoSavedBtn')) {
    $('noPhotoSavedBtn').addEventListener('click', () => {
      if (state.busy || isCampaignPostReadOnly()) return;
      todayImageSource = 'website';
      setChangeItemOpen(true, { manual: true });
      renderTodayImagePicker();
      $('todayImagePicker')?.scrollIntoView?.({ block: 'nearest' });
    });
  }
  for (const id of ['postHook', 'postCaption']) $(id).addEventListener('input', saveEdit);
  const channelButtons = [...document.querySelectorAll('[data-channel]')];
  const channelButtonMap = new Map(channelButtons.map(b => [b.dataset.channel, b]));
  const visibleChannelButtons = () => {
    if (standaloneVm) return channelButtons;
    const primaryRow = $('channelPrimaryRow');
    const moreTray = $('channelMoreTray');
    const list = [];
    if (primaryRow?.querySelectorAll) list.push(...primaryRow.querySelectorAll('[data-channel]'));
    if (moreTray && !moreTray.hidden && moreTray.querySelectorAll) list.push(...moreTray.querySelectorAll('[data-channel]'));
    return list.length ? list : channelButtons;
  };
  function syncChannelPicker() {
    if (standaloneVm) return;
    const primaryRow = $('channelPrimaryRow');
    const moreTray = $('channelMoreTray');
    const moreBtn = $('moreChannelsBtn');
    if (!primaryRow || !moreTray || !moreBtn || !channelButtonMap.size) return;

    const ordered = [];
    const addUnique = ch => {
      if (ch && channelButtonMap.has(ch) && !ordered.includes(ch)) ordered.push(ch);
    };
    ownSavedChannels.forEach(addUnique);
    addUnique(setupPostChannel);
    DEFAULT_CHANNEL_ORDER.forEach(addUnique);

    let primary = ordered.slice(0, 3);
    if (!moreChannelsOpen && state.channel && channelButtonMap.has(state.channel) && !primary.includes(state.channel)) {
      primary = [...primary.slice(0, 2), state.channel];
    }
    const secondary = ordered.filter(ch => !primary.includes(ch));

    const currentPrimary = [...(primaryRow.querySelectorAll?.('[data-channel]') || [])].map(b => b.dataset.channel);
    const currentSecondary = [...(moreTray.querySelectorAll?.('[data-channel]') || [])].map(b => b.dataset.channel);
    const orderChanged =
      currentPrimary.length !== primary.length ||
      currentSecondary.length !== secondary.length ||
      primary.some((ch, i) => currentPrimary[i] !== ch) ||
      secondary.some((ch, i) => currentSecondary[i] !== ch);

    if (orderChanged) {
      const activeEl = typeof document !== 'undefined' ? document.activeElement : null;
      const hadFocus = Boolean(activeEl && (primaryRow.contains?.(activeEl) || moreTray.contains?.(activeEl)));
      primaryRow.replaceChildren(...primary.map(ch => channelButtonMap.get(ch)), moreBtn);
      moreTray.replaceChildren(...secondary.map(ch => channelButtonMap.get(ch)));
      if (hadFocus && activeEl && (primaryRow.contains?.(activeEl) || moreTray.contains?.(activeEl))) {
        activeEl.focus?.();
      }
    }
    moreTray.hidden = !moreChannelsOpen || secondary.length === 0;
    moreBtn.hidden = secondary.length === 0;
    moreBtn.setAttribute('aria-expanded', String(moreChannelsOpen));
    moreBtn.textContent = moreChannelsOpen ? 'Fewer channels' : 'More channels';
  }
  $('moreChannelsBtn')?.addEventListener('click', () => {
    if (state.busy) return;
    moreChannelsOpen = !moreChannelsOpen;
    syncChannelPicker();
    if (moreChannelsOpen) {
      $('channelMoreTray')?.querySelector?.('[data-channel]')?.focus?.();
    } else {
      $('moreChannelsBtn')?.focus?.();
    }
  });
  channelButtons.forEach((button) => {
    button.addEventListener('click', async () => {
      if (state.busy) return;
      state.channel = button.dataset.channel;
      state.selected = 0;
      state.format = defaultFormat(state.channel);
      channelButtons.forEach(b => b.setAttribute('aria-pressed', String(b.dataset.channel === state.channel)));
      invalidate(); await buildPlan(); persist();
    });
    button.addEventListener('keydown', event => {
      const delta = event.key === 'ArrowRight' ? 1 : event.key === 'ArrowLeft' ? -1 : 0;
      if (!delta || state.busy) return;
      event.preventDefault();
      const visible = visibleChannelButtons();
      const idx = visible.indexOf(button);
      if (idx < 0) return;
      const next = visible[(idx + delta + visible.length) % visible.length];
      next.focus();
      next.click();
    });
  });
  $('format').addEventListener('change', () => { state.format = $('format').value; invalidate(); render(); persist(); });
  if ($('campaignPostCta')) {
    $('campaignPostCta').addEventListener('input', () => {
      if (isCampaignPostReadOnly()) return;
      state.cta = $('campaignPostCta').value.trim();
      invalidate();
      persist();
      paint();
    });
  }
  if ($('campaignPostDestUrl')) {
    $('campaignPostDestUrl').addEventListener('input', () => {
      if (isCampaignPostReadOnly()) return;
      if (campaignPostState) campaignPostState.linkFromSeller = true;
      const clean = safeURL($('campaignPostDestUrl').value.trim());
      state.product.destination_url = clean || '';
      const link = $('destinationLink');
      if (link) {
        link.hidden = !clean;
        if (clean) link.href = clean;
        else link.removeAttribute?.('href');
      }
      if ($('productLink')) $('productLink').value = clean || '';
      invalidate();
      persist();
    });
  }
  $('getPost').addEventListener('click', getPost);
  if ($('sharePost')) $('sharePost').addEventListener('click', sharePost);
  // Copy text. A named function, so the prompt notice's "Copy anyway" can run it again.
  async function copyPost() {
    if (state.busy || !reviewed({ needPhoto: false, anyway: { text: 'Copy anyway', run: copyPost } })) return;
    if (campaignPostState && !isCampaignPostReadOnly()) {
      const dirty = campaignPostDirtyChanges();
      if (Object.keys(dirty).length) {
        lock(true);
        try {
          const saved = await patchCampaignPost(dirty);
          if (!saved.ok) return;
        } finally {
          lock(false);
        }
      }
    }
    const copied = await copyText();
    recordDraftCopied();
    persist();
    render();
    trackActivation(copied ? 'post_copied' : 'post_downloaded');
    notice(copied ? 'Post copied. Paste it into your channel.' : 'Caption downloaded.');
  }
  $('copyOnly').addEventListener('click', copyPost);
  // "I posted this" waits for this call with the page locked, so a request that never answers
  // gives up here and Create keeps the device's posted state ("on this device").
  const MARK_POSTED_TIMEOUT_MS = 8000;
  async function markSetupPostPostedOnServer(postId) {
    if (!postId || !draftOwner || isEffectiveSample()) return false;
    const ctrl = typeof AbortController === 'function' ? new AbortController() : null;
    const timer = ctrl ? setTimeout(() => ctrl.abort(), MARK_POSTED_TIMEOUT_MS) : null;
    try {
      const resp = await fetch(`/api/v1/setup/posts/${encodeURIComponent(postId)}/posted`, {
        method: 'POST',
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json', 'X-Muse-Owner': draftOwner },
        body: JSON.stringify({ expected_owner: draftOwner }),
        ...(ctrl ? { signal: ctrl.signal } : {}),
      });
      return Boolean(resp.ok);
    } catch (_) {
      /* the device posted state is already saved */
      return false;
    } finally {
      if (timer) clearTimeout(timer);
    }
  }
  // The starter post's words stay in this browser. Its title, channel and date go to the account,
  // so a result can name the post and Home can say what to change next (Dec 26).
  async function saveStarterPosted(from) {
    if (!draftOwner || isEffectiveSample()) return false;
    const owner = draftOwner;
    const ctrl = typeof AbortController === 'function' ? new AbortController() : null;
    const timer = ctrl ? setTimeout(() => ctrl.abort(), MARK_POSTED_TIMEOUT_MS) : null;
    try {
      const resp = await fetch('/api/v1/starter-posts', {
        method: 'POST',
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json', 'X-Muse-Owner': owner },
        body: JSON.stringify({
          flow_id: from.flow, title: from.title, channel: from.channel, expected_owner: owner,
          starter_goal: STARTER_GOALS.has(from.goal) ? from.goal : undefined,
        }),
        ...(ctrl ? { signal: ctrl.signal } : {}),
      });
      if (!resp.ok) return false;
      const saved = await resp.json();
      if (typeof saved?.post_id !== 'string' || !saved.post_id || draftOwner !== owner) return false;
      if (state.starterPost?.flow === from.flow) state.starterPost = { ...state.starterPost, postId: saved.post_id };
      persist();
      if ($('logResultLink')) $('logResultLink').href = buildLogResultHref();
      // Your context (seller-memory.js) saves at this version next, instead of a conflict.
      window.dispatchEvent?.(new CustomEvent('muse:workspace-version', { detail: { owner, version: saved.version } }));
      return true;
    } catch (_) {
      return false; // the posted state on this device is already saved
    } finally {
      if (timer) clearTimeout(timer);
    }
  }
  $('markPosted').addEventListener('click', async () => {
    if (state.busy || !reviewed({ needPhoto: false, prompts: false })) return;
    if (campaignPostState) {
      if (isCampaignPostReadOnly()) return;
      const alreadyPosted = Boolean(state.posted[postIdentity()]);
      const baseline = state.draftBaselineText || '';
      const finalCopy = `${$('postHook')?.value || ''}\n${$('postCaption')?.value || ''}`;
      lock(true);
      try {
        const dirty = campaignPostDirtyChanges();
        if (Object.keys(dirty).length) {
          const saved = await patchCampaignPost(dirty);
          if (!saved.ok) return;
        }
        const postedRes = await patchCampaignPost({ status: 'posted' });
        if (!postedRes.ok) return;
        state.posted[postIdentity()] = String(postedRes.post?.posted_at || new Date().toISOString());
        persist();
        render();
        if (!alreadyPosted) trackActivation('post_marked_posted', { edited_share: computeEditedShare(baseline, finalCopy) });
        markIdeaExported();
        const progressHref = buildLogResultHref();
        const postedDate = shortDate(postedRes.post?.posted_at || '');
        notice(
          postedDate
            ? `Posted ${postedDate}. Log how it did when results come in.`
            : 'Marked posted. Log how it did when results come in.',
          false,
          false,
          { href: progressHref, text: 'Log how it did' }
        );
      } finally {
        lock(false);
      }
      return;
    }
    // A second tap on a post already marked posted (same item, channel, format and words) is
    // not a second publication, so it is not counted again (Dec 9 audit).
    const alreadyPosted = Boolean(state.posted[postIdentity()]);
    state.posted[postIdentity()] = new Date().toISOString();
    persist();
    render();
    const post = currentPost();
    const baseline =
      state.draftBaselineText ||
      (post ? `${post.hook || ''}\n${post.caption || ''}` : `${state.product?.title || ''}\n${state.product?.description || ''}`);
    const finalCopy = `${$('postHook')?.value || ''}\n${$('postCaption')?.value || ''}`;
    if (!alreadyPosted) trackActivation('post_marked_posted', { edited_share: computeEditedShare(baseline, finalCopy) });
    markIdeaExported();
    // Retrying the post save now would create a second, disconnected result link.
    const existing = buildLogResultHref();
    if (isStarterUpdate(existing)) {
      notice('You already saved a result for this post.', false, false, resultAction(existing));
      return;
    }
    let savedToServer = false;
    if (state.setupPostId) {
      lock(true);
      try {
        savedToServer = await markSetupPostPostedOnServer(state.setupPostId);
      } finally {
        lock(false);
      }
    } else if (isStarterPost()) {
      lock(true);
      try {
        savedToServer = await saveStarterPosted(state.starterPost);
      } finally {
        lock(false);
      }
    }
    const progressHref = buildLogResultHref();
    notice(
      savedToServer
        ? 'Marked posted. Log how it did when results come in.'
        : 'Marked posted on this device. You’re done for today. Add results when you have them.',
      false,
      false,
      { href: progressHref, text: 'Log how it did' }
    );
  });
  if ($('skipCampaignPost')) {
    $('skipCampaignPost').addEventListener('click', async () => {
      if (state.busy || !campaignPostState || isCampaignPostReadOnly()) return;
      lock(true);
      try {
        const res = await patchCampaignPost({ status: 'skipped' });
        if (!res.ok) return;
        trackActivation('post_skipped');
        persist();
        render();
        const backHref = `/profile?campaign=${encodeURIComponent(campaignPostState.campaignId)}#campaigns`;
        notice('Post skipped. You can bring it back from your campaign anytime.', false, false, {
          href: backHref,
          text: 'Back to campaign →',
        });
      } finally {
        lock(false);
      }
    });
  }
  if ($('bringBackCampaignPost')) {
    $('bringBackCampaignPost').addEventListener('click', async () => {
      if (state.busy || !campaignPostState || isCampaignPostReadOnly()) return;
      lock(true);
      try {
        const res = await patchCampaignPost({ status: 'draft' });
        if (!res.ok) return;
        persist();
        render();
        notice('Brought this post back to draft.');
      } finally {
        lock(false);
      }
    });
  }
  $('downloadPlan').addEventListener('click', () => { const plan = currentPlan(); if (!plan || state.busy) return; const rows = plan.posts.map((post, i) => { const edited = state.edits[`${state.channel}:${i}:${post.format}`]; return `${post.day_offset === 0 ? 'Today' : `In ${post.day_offset} days`} · ${names[post.channel]} · ${post.format}\n${edited?.hook || post.hook}\n${edited?.caption || post.caption}\n${post.visual_direction}\n${post.posting_tip}`; }); saveBlob(new Blob([`${state.product.title}\n${plan.mode === 'muse' ? 'Muse Spark plan' : 'Starter plan'} · manual posting\n\n${rows.join('\n\n')}\n\nDestination: ${safeURL(state.product.destination_url)}\nSuggested days, not scheduled posts. Add only offers you can fulfill.`], { type: 'text/plain' }), 'posting-plan.txt'); });
  $('resultsForm').addEventListener('submit', async event => { event.preventDefault(); if (state.busy) return; const values = {}; for (const key of ['views', 'clicks', 'inquiries', 'sales']) values[key] = Number($(key).value) || 0; if (Object.values(values).some(value => !Number.isSafeInteger(value) || value < 0)) { notice('Use whole, non-negative counts.', true); return; } state.performance = values; state.plans = {}; invalidate(); await buildPlan(false, true); persist(); $('resultsDetails').open = false; });
  $('clearResults').addEventListener('click', async () => { if (state.busy) return; state.performance = null; for (const key of ['views', 'clicks', 'inquiries', 'sales']) $(key).value = ''; state.plans = {}; invalidate(); await buildPlan(false, true); persist(); $('resultsDetails').open = false; });
  $('liveMode')?.addEventListener('change', () => { state.live = !!$('liveMode').checked; });
  $('musePlan').addEventListener('click', () => buildPlan(true, true)); $('museImage').addEventListener('click', museImage);
  $('useOriginal').addEventListener('click', () => { if (state.busy) return; state.image = state.original; state.imageMode = 'original'; invalidate(); render(); persist(); });
  if ($('quickFindItems')) {
    $('quickFindItems').addEventListener('click', () => findItems($('quickShopUrl')?.value?.trim() || ''));
  }
  if ($('saveWebsiteOnlyBtn')) {
    $('saveWebsiteOnlyBtn').addEventListener('click', () => {
      persistShopWebsiteUrl($('quickShopUrl')?.value?.trim() || $('shopUrl')?.value?.trim() || '');
    });
  }
  if ($('todayManualBtn')) {
    $('todayManualBtn').addEventListener('click', () => {
      openSetup();
      $('productName')?.focus();
      $('productName')?.select?.();
    });
  }
  if ($('todaySampleLink')) {
    $('todaySampleLink').addEventListener('click', (event) => {
      if (window.museModes?.enterSampleMode) {
        event.preventDefault();
        window.museModes.enterSampleMode({ sample: 'sarabjit_singh' });
      }
    });
  }

  function starterLinkLine(ch, url, fallback) {
    if (!url) return fallback;
    if (ch === 'pinterest') return 'Use the pin link to see full details.';
    if (ch === 'google_business') return 'Use the button on this post to see details or get in touch.';
    if (ch === 'instagram' || ch === 'tiktok') return fallback;
    return `See details at ${url}.`;
  }

  function starterPlanForToday(product = state.product) {
    if (!isEffectiveSample()) return ownStarterPlan(product);
    const title = product.title || 'your piece';
    const shop = product.seller || 'your studio';
    const ch = state.channel || 'instagram';
    const fmt0 = defaultFormat(ch);
    const fmt2 = ch === 'email' ? 'text' : ch === 'tiktok' ? 'video' : 'image';
    const fmt5 = ch === 'email' ? 'text' : 'video';
    const linkLine = ch === 'pinterest'
      ? 'Use the pin link to see available formats.'
      : ch === 'google_business'
        ? 'Use the button on this post to explore available formats.'
        : product.destination_url ? `Explore details at ${product.destination_url}.` : 'Save or reply to ask about available formats.';
    return {
      mode: 'starter',
      insight: { next_action: `Share ${title} once on ${names[ch] || ch}, then note visits or replies.` },
      sources: [],
      posts: [
        { day_offset: 0, channel: ch, format: fmt0, hook: `Closer look at ${title}`, caption: `Sharing ${title} from ${shop}. ${product.description || ''} ${linkLine}`.trim(), visual_direction: 'Lead with your clear artwork photo, then add one close-up detail.', posting_tip: 'Lead with the main artwork.' },
        { day_offset: 2, channel: ch, format: fmt2, hook: `Behind ${title}: materials & story`, caption: `Collectors love knowing what inspired ${title}. Tell people what drew you to this piece and how it fits in a room.`, visual_direction: 'Show texture, brushwork, or studio corner.', posting_tip: 'Add one short studio story.' },
        { day_offset: 5, channel: ch, format: fmt5, hook: `In a quiet space · ${title}`, caption: `A calm look at ${title} from ${shop}. ${linkLine}`, visual_direction: 'Slow 6-second crop reveal from detail to full work.', posting_tip: 'Use short vertical framing.' },
      ],
    };
  }

  // A seller's own starter posts: no art wording, and no made-up item name while nothing is chosen.
  function ownStarterPlan(product = state.product) {
    const ch = state.channel || 'instagram';
    const fmt0 = defaultFormat(ch);
    const fmt2 = ch === 'email' ? 'text' : ch === 'tiktok' ? 'video' : 'image';
    const fmt5 = ch === 'email' ? 'text' : 'video';
    const named = !product.placeholder && !legacyPlaceholder(product.title || '');
    const title = named ? product.title : '';
    const shop = product.seller || 'my business';
    const url = safeURL(product.destination_url);
    if (offersServices()) {
      const linkLine = ch === 'pinterest'
        ? 'Use the pin link to learn more.'
        : ch === 'google_business'
          ? 'Use the button on this post to learn more or book.'
          : url ? `Learn more or get in touch at ${url}.` : 'Message me to ask how this could work for you.';
      const lead = named ? `${title}${product.description ? `: ${product.description}` : '.'}` : `A quick note on what ${shop} does and who it is for.`;
      return {
        mode: 'starter',
        insight: { next_action: `Share one post on ${names[ch] || ch}, then note replies, messages or calls booked.` },
        sources: [],
        posts: [
          { day_offset: 0, channel: ch, format: fmt0, hook: named ? `Who ${title} is for` : `What ${shop} helps with`, caption: `${lead} ${linkLine}`.trim(), visual_direction: 'Use a clear photo of you, your team or an example of the work. A simple card with your headline works too.', posting_tip: 'Say who it is for in the first line.' },
          { day_offset: 2, channel: ch, format: fmt2, hook: 'A recent project, in plain words', caption: 'How a recent project went: what the client needed, what changed, and what made the difference.', visual_direction: 'Show the work itself, such as a screen, a page or a before and after, with client details removed.', posting_tip: 'Ask the client first. Use only results you can show.' },
          { day_offset: 5, channel: ch, format: fmt5, hook: named ? `How ${title} works` : `How working with ${shop} goes`, caption: `A short look at how working together goes, from the first conversation to the finished work. ${linkLine}`, visual_direction: 'A 6-second clip of your photo with the hook on screen.', posting_tip: 'Use short vertical framing.' },
        ],
      };
    }
    if (ownBusinessType === 'both') {
      const linkLine = ch === 'pinterest'
        ? 'Use the pin link to see details or book.'
        : ch === 'google_business'
          ? 'Use the button on this post to see details or book.'
          : url ? `See details or book at ${url}.` : 'Save this post or reply to ask about products and bookings.';
      const thing = named ? title : `what ${shop} makes and offers`;
      return {
        mode: 'starter',
        insight: { next_action: `Share one post on ${names[ch] || ch}, then note visits, replies or bookings.` },
        sources: [],
        posts: [
          { day_offset: 0, channel: ch, format: fmt0, hook: named ? `Closer look at ${title}` : `New from ${shop}`, caption: `${named ? `Sharing ${title} from ${shop}.` : `What is new at ${shop}.`} ${product.description || ''} ${linkLine}`.replace(/\s+/g, ' ').trim(), visual_direction: 'Lead with a clear photo of what you make or offer, then add one close-up detail.', posting_tip: 'Lead with the product or experience.' },
          { day_offset: 2, channel: ch, format: fmt2, hook: named ? `Behind ${title}` : `Behind the scenes at ${shop}`, caption: `People like knowing what goes into ${thing}. Share how it is made or what a session looks like, and who it is for.`, visual_direction: 'Show materials, a detail, or people working with you.', posting_tip: 'Add one short story.' },
          { day_offset: 5, channel: ch, format: fmt5, hook: named ? `A quick look · ${title}` : `A quick look · ${shop}`, caption: `A short look at ${thing}. ${linkLine}`, visual_direction: 'Slow 6-second crop reveal from a detail to the full view.', posting_tip: 'Use short vertical framing.' },
        ],
      };
    }
    if (isBooks()) {
      const linkLine = ch === 'pinterest'
        ? 'Use the pin link to read more about the book.'
        : ch === 'google_business'
          ? 'Use the button on this post to read more about the book.'
          : url ? `Read more at ${url}.` : 'Save this post or reply to ask where to find the book.';
      const bookLabel = named ? title : (product.seller ? `a book by ${product.seller}` : 'my book');
      return {
        mode: 'starter',
        insight: { next_action: `Share one post on ${names[ch] || ch}, then note visits, replies or copies sold.` },
        sources: [],
        posts: [
          { day_offset: 0, channel: ch, format: fmt0, hook: named ? `Meet ${title}.` : `A book by ${shop}`, caption: `${named ? `${title} by ${shop}.` : `Sharing ${bookLabel}.`} ${product.description || ''} ${linkLine}`.replace(/\s+/g, ' ').trim(), visual_direction: 'Use a clear photo of the book cover or the book in natural light.', posting_tip: 'Lead with the book cover and one plain line about what it explores.' },
          { day_offset: 2, channel: ch, format: fmt2, hook: named ? `The story behind ${title}.` : `The story behind ${bookLabel}.`, caption: `Readers like knowing what sparked ${bookLabel}. Share a short note about why you wrote it.`, visual_direction: 'Show the book on your desk or a notebook page next to it.', posting_tip: 'Add one short note in your own voice.' },
          { day_offset: 5, channel: ch, format: fmt5, hook: named ? `What stays with you after reading a book like ${title}?` : `A question for readers of ${shop}.`, caption: `Invite readers to reply with what draws them to a story like ${bookLabel}. ${linkLine}`, visual_direction: 'Slow 6-second crop reveal of the book cover with your question on screen.', posting_tip: 'Use short vertical framing.' },
        ],
      };
    }
    const linkLine = starterLinkLine(ch, url, 'Save this post or reply to ask about it.');
    const thing = named ? title : `what ${shop} makes`;
    return {
      mode: 'starter',
      insight: { next_action: `Share one post on ${names[ch] || ch}, then note visits or replies.` },
      sources: [],
      posts: [
        { day_offset: 0, channel: ch, format: fmt0, hook: named ? `Closer look at ${title}` : `New from ${shop}`, caption: `${named ? `Sharing ${title} from ${shop}.` : `Something new from ${shop}.`} ${product.description || ''} ${linkLine}`.replace(/\s+/g, ' ').trim(), visual_direction: 'Lead with your clearest photo of the item, then add one close-up detail.', posting_tip: 'Lead with the item itself.' },
        { day_offset: 2, channel: ch, format: fmt2, hook: named ? `Behind ${title}` : `Behind the scenes at ${shop}`, caption: `People like knowing what goes into ${thing}. Tell them what inspired it and who it is for.`, visual_direction: 'Show materials, a detail, or where the work happens.', posting_tip: 'Add one short story.' },
        { day_offset: 5, channel: ch, format: fmt5, hook: named ? `A quiet look · ${title}` : `A quiet look · ${shop}`, caption: `A calm look at ${thing}. ${linkLine}`, visual_direction: 'Slow 6-second crop reveal from a detail to the whole item.', posting_tip: 'Use short vertical framing.' },
      ],
    };
  }

  function resetToNeutralToday(shopName = '', shopUrl = '') {
    const services = offersServices();
    const books = isBooks();
    state.product = neutralProduct(shopName, shopUrl);
    state.original = '';
    state.image = '';
    state.imageMode = 'original';
    state.source = shopName ? `My workspace · ${shopName}` : 'Suggested from my workspace';
    state.why_this = services
      ? 'Name one service or offer under Change item, or start with the posts below.'
      : books
        ? (shopName
          ? `Start with one book by ${shopName}, or use Change book to bring in books from your website.`
          : 'Add your website below, choose a book, or enter details manually.')
        : ownBusinessType === 'both'
          ? (shopName
            ? `Start with one product or service from ${shopName}, or use Change item to bring in pages from your website.`
            : 'Add your website below, choose a product or service, or enter details manually.')
          : shopName
            ? `Start with one item from ${shopName}, or use Change item to bring in items from your website.`
            : 'Add your website below, choose an item, or enter details manually.';
    // People who sell a service usually want a conversation, not a shop visit.
    if (services && state.goal === 'visits') state.goal = 'inquiries';
    state.offers = {};
    state.plans = { [state.channel]: starterPlanForToday(state.product) };
    state.edits = {};
    state.selected = 0;
    state.performance = null;
    state.revision += 1;
    if ($('reviewed')) $('reviewed').checked = false;
    populateSetup();
    render();
  }

  let todayModeSeq = 0;
  let lastAppliedModeKey = '';
  async function applyTodayMode(modeState) {
    const s = modeState || window.museModes?.current?.() || { state: 'guest_entry', isSample: isSampleMode(), isLoading: false, isError: false, isExpired: false, ownerId: null };
    if (s.isLoading || s.isError || s.isExpired) {
      ownStarterResult = null;
      lastAppliedModeKey = '';
      draftReady = false;
      if ($('todayWebsiteSaveRow')) $('todayWebsiteSaveRow').hidden = true;
      return;
    }

    const nextOwner = s.ownerId || window.museAccount?.getSnapshot()?.user?.id || null;
    if (draftOwnerBound && nextOwner !== draftOwner) {
      return;
    }

    const modeKey = `${s.state || ''}:${nextOwner || ''}:${s.isSample ? '1' : '0'}`;
    if (todayInitializedOnce && modeKey === lastAppliedModeKey) {
      return;
    }
    const seq = ++todayModeSeq;
    lastAppliedModeKey = modeKey;

    if (todayInitializedOnce && draftReady && activeSampleMode !== !!s.isSample) {
      persistDraft();
    }
    // Listings found for one workspace must not stay on offer in the other.
    if (activeSampleMode !== !!s.isSample) {
      $('importItems')?.replaceChildren?.();
      changeItemManual = null;
      setImportNote('');
    }
    activeSampleMode = !!s.isSample;
    draftOwner = nextOwner;
    draftOwnerBound = true;
    abortTodayImageFetch();
    todayWebsiteCandidates = [];
    todayImageSource = activeSampleMode ? 'sample' : 'website';
    if ($('todayImagePickerStatus')) delete $('todayImagePickerStatus').dataset.explicitMessage;

    if ($('todayWebsiteSaveRow')) $('todayWebsiteSaveRow').hidden = s.state !== 'account_own';
    if ($('todaySampleLink')) $('todaySampleLink').hidden = !!s.isSample;

    const requestedIdea = typeof location !== 'undefined' ? new URLSearchParams(location.search).get('idea') : null;
    const ideaSpec = requestedIdea ? findPreviewSpec(requestedIdea) : null;

    ownBusinessType = null;
    ownCreatorKind = null;
    ownTone = null;
    ownVoiceTraits = [];
    ownVoiceSamples = [];
    ownSavedChannels = [];
    ownStarterResult = null;
    setupPostChannel = '';
    moreChannelsOpen = false;
    linkedCampaignEvidence = null;
    setImportFailLine(false);
    if (s.isSample) {
      // Signed in but setup not finished: say this is demo data and point to the wizard.
      if (s.state === 'account_sample') window.museModes?.checkSetupPending?.(s.ownerId);
      let restored = false;
      applyingDraft = true;
      try {
        state.product = sampleProduct();
        state.original = originalSample;
        state.image = originalSample;
        state.imageMode = 'original';
        state.source = 'Suggested from the artist example';
        state.why_this = '';
        state.handoffId = null;
        state.handoff = null;
        state.campaignId = null;
        state.campaignName = '';
        state.campaignOfferRef = '';
        state.campaignPostId = null;
        campaignPostState = null;
        state.offers = {};
        state.plans = {};
        state.edits = {};
        state.selected = 0;
        restored = recoverDevice();
        if (ideaSpec) {
          applyIdea(ideaSpec);
          trackPostStarted({ idea_id: requestedIdea, source: 'today' });
        } else if (!restored) {
          state.plans = { [state.channel]: starterPlanForToday(state.product) };
          populateSetup();
          render();
          trackPostStarted({ idea_id: null, goal: state.goal || 'daily', source: 'today' });
        }
      } finally {
        applyingDraft = false;
        todayInitializedOnce = true;
      }
      draftReady = true;
      syncTodayFrameControls();
      renderTodayImagePicker();
      syncChangeItemDisclosure();
      buildPlan();
      return;
    }

    // account_own or guest_entry
    let recovered = false;
    applyingDraft = true;
    try {
      recovered = recoverDevice();
      if (!recovered) {
        resetToNeutralToday('', '');
      }
      trackPostStarted({ idea_id: null, goal: state.goal || 'daily', source: 'today' });
    } finally {
      applyingDraft = false;
      todayInitializedOnce = true;
    }
    draftReady = true;
    // Setup, Home and the week-2 email link to one of the seller's first posts
    // (/today?from=setup&post=…), which lives in their account. Signed out, often on a phone, say
    // so instead of leaving a blank draft; signing in reloads this page into the post.
    if (!s.ownerId && !s.isSample) {
      let linked = null;
      try { linked = new URLSearchParams(location.search); } catch (_) { linked = null; }
      if ((linked?.get('from') === 'setup' && linked.get('post')) || (linked?.get('from') === 'campaign' && linked.get('campaign')) || CPOST_ID_RE.test(linked?.get('post') || '')) {
        notice('Sign in to open this post from your setup.', false, false, {
          text: 'Sign in',
          onClick: () => window.museAccount?.open?.('signin', 'Sign in to open your post.'),
        });
      } else if (linked?.get('from') === 'starter') {
        // The starter lives under the owner's key. Signing in reloads this page, which then
        // opens it as it would for an owner who arrived signed in.
        notice('Sign in to open your starter post.', false, false, {
          text: 'Sign in',
          onClick: () => window.museAccount?.open?.('signin', 'Sign in to open your starter post.'),
        });
      }
    }

    let savedShop = null;
    let placesToShare = new Set();
    let shopLinks = [];
    if (s.state === 'account_own' && s.ownerId && window.museAccount?.loadWorkspace) {
      const guard = window.museModes?.bindAsyncGuard?.() || { isCurrent: () => true };
      try {
        const ws = await window.museAccount.loadWorkspace(s.ownerId);
        if (seq !== todayModeSeq || !guard.isCurrent()) return;
        ownStarterResult = findDeviceStarterResult(ws, s.ownerId);
        window.museModes?.noteSetup?.(s.ownerId, ws);
        const onb = ws?.document?.onboarding || {};
        const shopUrls = Array.isArray(onb.shop_urls) ? onb.shop_urls : [];
        const shopName = String(onb.business_name || '').trim();
        ownBusinessType = ['products', 'services', 'both'].includes(onb.business_type) ? onb.business_type : null;
        ownCreatorKind = ['art', 'books', 'services', 'mix', 'creator'].includes(onb.creator_kind) ? onb.creator_kind : null;
        const rawTone = String(ws?.document?.preferences?.taste?.tone || '').trim();
        ownTone = rawTone || null;
        // Dec 8: a new draft starts on the seller's own channel (LinkedIn for a consultant,
        // Newsletter for an author, etc.), never over a recovered draft; a setup post's or a
        // move handoff's channel still wins.
        ownSavedChannels = [];
        for (const rawCh of (Array.isArray(ws?.document?.preferences?.access?.channels) ? ws.document.preferences.access.channels : [])) {
          const normCh = String(rawCh || '').trim().toLowerCase();
          if (Object.hasOwn(names, normCh) && !ownSavedChannels.includes(normCh)) ownSavedChannels.push(normCh);
        }
        const savedChannel = ownSavedChannels[0] || '';
        const startOnSavedChannel = () => {
          if (!savedChannel || state.channel === savedChannel) return;
          state.channel = savedChannel;
          state.format = defaultFormat(savedChannel);
          state.selected = 0;
        };
        const rawEntries = Array.isArray(ws?.document?.preferences?.memory_entries)
          ? ws.document.preferences.memory_entries
          : [];
        const activeEntries = rawEntries.filter(e => e && typeof e === 'object' && e.status !== 'dismissed');
        ownVoiceTraits = activeEntries
          .filter(e => e.status === 'accepted' && String(e.key || '').startsWith('voice.trait.') && String(e.value || '').trim())
          .map(e => String(e.value).trim())
          .slice(0, 6);
        ownVoiceSamples = activeEntries
          .filter(e => e.status === 'accepted' && String(e.key || '').startsWith('voice.sample.') && String(e.value || '').trim())
          .map(e => String(e.value).trim())
          .slice(0, 4);
        const requestedParams = (() => {
          try {
            return typeof URLSearchParams === 'function' && typeof location !== 'undefined'
              ? new URLSearchParams(location.search)
              : { get: () => null };
          } catch (_) {
            return { get: () => null };
          }
        })();
        const requestedFrom = requestedParams.get('from') || '';
        const requestedPostParam = requestedParams.get('post') || '';
        const isRequestedCpost = CPOST_ID_RE.test(requestedPostParam);
        const requestedSetupPostId = requestedFrom === 'setup' && !isRequestedCpost ? requestedPostParam : '';
        const rawRequestedCampaign = requestedParams.get('campaign') || '';
        const requestedCampaignId = CMP_ID_RE.test(rawRequestedCampaign) ? rawRequestedCampaign : '';
        const requestedProfileItemId = requestedParams.get('item') || '';
        const researchMeta = ws?.document?.preferences?.profile_meta?.research || {};
        const setupFirstPosts = [
          ...(Array.isArray(researchMeta.first_posts) ? researchMeta.first_posts : []),
          ...(Array.isArray(researchMeta.past_posts) ? researchMeta.past_posts : []),
        ];
        const workspaceCampaigns = Array.isArray(ws?.document?.campaigns) ? ws.document.campaigns : [];
        placesToShare = savedPlacePages(workspaceCampaigns);
        shopLinks = shopUrls.slice(0, MAX_SHOP_LINKS);
        let matchedSetupPost = requestedSetupPostId
          ? setupFirstPosts.find(p => p && typeof p === 'object' && String(p.id || '') === requestedSetupPostId) || null
          : null;
        let matchedCampaign = requestedCampaignId
          ? workspaceCampaigns.find(c => c && typeof c === 'object' && c.id === requestedCampaignId) || null
          : null;
        if (!matchedCampaign && matchedSetupPost) {
          matchedCampaign = workspaceCampaigns.find(
            c => c && typeof c === 'object' && c.status === 'active' && (
              (Array.isArray(c.draft_ids) && c.draft_ids.includes(String(matchedSetupPost.id))) ||
              (c.audience_id && c.audience_id === matchedSetupPost.audience_id)
            )
          ) || null;
        }
        const savedPhotos = savedPagePhotoCandidates(ws?.document);
        if (savedPhotos.length) todayWebsiteCandidates = savedPhotos;

        let openedCampaignPost = false;
        let campaignPostRefusal = '';
        let matchedCampaignView = null;
        if (isRequestedCpost || (requestedFrom === 'campaign' && requestedCampaignId)) {
          const cmpList = await fetchCampaignsList(s.ownerId);
          if (seq !== todayModeSeq || !guard.isCurrent()) return;
          const views = cmpList.ok && Array.isArray(cmpList.data?.campaigns) ? cmpList.data.campaigns : [];
          const cmpVersion = typeof cmpList.data?.version === 'number' ? cmpList.data.version : Number(ws?.version || 0);

          if (isRequestedCpost) {
            let foundView = null;
            let foundPost = null;
            for (const v of views) {
              if (requestedCampaignId && v?.campaign?.id !== requestedCampaignId) continue;
              const match = (Array.isArray(v?.posts) ? v.posts : []).find(p => p && p.id === requestedPostParam);
              if (match) {
                foundView = v;
                foundPost = match;
                break;
              }
            }
            if (foundView && foundPost) {
              matchedCampaign = foundView.campaign;
              matchedCampaignView = foundView;
              if (
                campaignPostState &&
                campaignPostState.postId === foundPost.id &&
                campaignPostState.campaignId === foundView.campaign.id &&
                JSON.stringify(campaignPostState.serverPost) === JSON.stringify(foundPost)
              ) {
                campaignPostState.version = cmpVersion;
                campaignPostState.evidence = extractCampaignEvidence(foundView);
                renderCampaignPostUi();
              } else {
                openCampaignPost(foundView, foundPost, cmpVersion, shopName);
              }
              openedCampaignPost = true;
            } else {
              campaignPostState = null;
              state.campaignPostId = null;
              campaignPostRefusal = 'We could not find that campaign post. Reload or open your campaign.';
            }
          } else if (requestedFrom === 'campaign' && requestedCampaignId) {
            const targetView = views.find(v => v?.campaign?.id === requestedCampaignId) || null;
            if (targetView) {
              matchedCampaign = targetView.campaign;
              matchedCampaignView = targetView;
              const na = targetView.next_action || {};
              const ownPosts = Array.isArray(targetView.posts) ? targetView.posts : [];
              if (na.post_id && CPOST_ID_RE.test(na.post_id)) {
                const existingPost = ownPosts.find(p => p && p.id === na.post_id) || null;
                if (existingPost) {
                  try {
                    const u = new URL(location.href);
                    u.searchParams.set('from', 'campaign');
                    u.searchParams.set('campaign', targetView.campaign.id);
                    u.searchParams.set('post', existingPost.id);
                    history.replaceState(history.state, '', `${u.pathname}${u.search}${u.hash}`);
                  } catch (_) {}
                  openCampaignPost(targetView, existingPost, cmpVersion, shopName);
                  openedCampaignPost = true;
                }
              } else if (na.kind === 'next_post' || na.kind === 'prepare_draft') {
                const requestId = `next-${targetView.campaign.id}-${ownPosts.length}`;
                const createdRes = await createOrResumeCampaignPost(
                  s.ownerId,
                  targetView.campaign.id,
                  requestId,
                  cmpVersion
                );
                if (seq !== todayModeSeq || !guard.isCurrent()) return;
                if (createdRes.ok && createdRes.post) {
                  try {
                    const u = new URL(location.href);
                    u.searchParams.set('from', 'campaign');
                    u.searchParams.set('campaign', targetView.campaign.id);
                    u.searchParams.set('post', createdRes.post.id);
                    history.replaceState(history.state, '', `${u.pathname}${u.search}${u.hash}`);
                  } catch (_) {}
                  openCampaignPost(targetView, createdRes.post, createdRes.version, shopName);
                  openedCampaignPost = true;
                } else {
                  campaignPostState = null;
                  state.campaignPostId = null;
                  campaignPostRefusal = createdRes.detail || '';
                }
              } else if (na.post_id && !CPOST_ID_RE.test(na.post_id)) {
                const linkedSetup = setupFirstPosts.find(
                  p => p && typeof p === 'object' && String(p.id || '') === String(na.post_id)
                ) || null;
                if (linkedSetup) {
                  matchedSetupPost = linkedSetup;
                }
              }
            } else if (!cmpList.ok && typeof cmpList.data?.detail === 'string' && cmpList.data.detail.trim()) {
              campaignPostRefusal = cmpList.data.detail.trim();
            }
          }
        } else {
          campaignPostState = null;
          state.campaignPostId = null;
        }
        if (!openedCampaignPost && matchedSetupPost && matchedCampaign && !matchedCampaignView) {
          const cmpList = await fetchCampaignsList(s.ownerId);
          if (seq !== todayModeSeq || !guard.isCurrent()) return;
          const views = cmpList.ok && Array.isArray(cmpList.data?.campaigns) ? cmpList.data.campaigns : [];
          matchedCampaignView = views.find(v => v?.campaign?.id === matchedCampaign.id) || null;
        }
        linkedCampaignEvidence = (!openedCampaignPost && matchedCampaignView)
          ? extractCampaignEvidence(matchedCampaignView)
          : null;
        const offerEntries = activeEntries.filter(e => /^(offer\.item\.|books\.|services\.)/.test(String(e.key || '')));
        let chosenProfileItem = null;
        if (requestedProfileItemId) {
          chosenProfileItem = activeEntries.find(e => e.id === requestedProfileItemId) || null;
        }
        if (!chosenProfileItem && offerEntries.length) {
          const scoreItem = e =>
            (e.status === 'accepted' ? 16 : 0) +
            (e.image ? 8 : 0) +
            (e.price ? 4 : 0) +
            ((e.title || e.value) ? 2 : 0) +
            (e.url ? 1 : 0);
          chosenProfileItem = [...offerEntries].sort((a, b) => scoreItem(b) - scoreItem(a))[0] || null;
        }
        state.shopWebsiteUrl = shopUrls.find(Boolean) || '';
        savedShop = { name: shopName, workspace: ws };
        if ($('savedShopWebsiteNote')) {
          $('savedShopWebsiteNote').textContent = state.shopWebsiteUrl
            ? `Saved website: ${state.shopWebsiteUrl}`
            : 'No website saved in My workspace yet.';
        }
        if ($('quickShopUrl') && !$('quickShopUrl').value && state.shopWebsiteUrl) $('quickShopUrl').value = state.shopWebsiteUrl;
        if ($('shopUrl') && !$('shopUrl').value && state.shopWebsiteUrl) $('shopUrl').value = state.shopWebsiteUrl;
        // /today?from=starter, from setup's starter panel: this owner's starter, once per device.
        // A draft opened after it on this device, or words the seller typed, are never replaced.
        let starterToOpen = null;
        let starterLine = '';
        if (requestedFrom === 'starter') {
          const starter = readOwnStarter(s.ownerId);
          if (!starter) starterLine = STARTER_LINES.missing;
          else if (recovered && starterOpenedHere(s.ownerId, starter)) starterLine = STARTER_LINES.opened;
          else if (recovered && draftWordsEdited()) starterLine = STARTER_LINES.kept;
          else starterToOpen = starter;
        }
        if (openedCampaignPost) {
          /* already populated and rendered via openCampaignPost */
        } else if (matchedSetupPost) {
          campaignPostState = null;
          state.campaignPostId = null;
          const sameRecoveredPost = recovered && state.setupPostId === String(matchedSetupPost.id);
          const setupHook = String(matchedSetupPost.hook || '').trim();
          const setupCaption = [matchedSetupPost.caption, matchedSetupPost.cta]
            .map(s => String(s || '').trim())
            .filter(Boolean)
            .join('\n\n');
          const setupTitle = String(matchedSetupPost.offer_ref || matchedCampaign?.offer_ref || setupHook || shopName || 'Your first post').trim().slice(0, 180);
          const rawChannel = String(matchedSetupPost.channel || matchedCampaign?.channel || '').toLowerCase();
          const rawFormat = String(matchedSetupPost.format || '').toLowerCase();
          applyingDraft = true;
          try {
            if (matchedCampaign) {
              state.campaignId = matchedCampaign.id;
              state.campaignName = String(matchedCampaign.audience_name || matchedSetupPost.audience_name || '').trim();
              state.campaignOfferRef = String(matchedCampaign.offer_ref || setupTitle).trim();
            } else if (!sameRecoveredPost) {
              state.campaignId = null;
              state.campaignName = '';
              state.campaignOfferRef = '';
            }
            if (Object.hasOwn(names, rawChannel)) setupPostChannel = rawChannel;
            if (!sameRecoveredPost) {
              if (Object.hasOwn(names, rawChannel)) {
                state.channel = rawChannel;
              }
              if (rawChannel === 'pinterest' && rawFormat.includes('text')) {
                state.format = 'image';
              } else if (rawFormat.includes('text') || rawFormat.includes('newsletter') || rawChannel === 'email') {
                state.format = 'text';
              } else if (rawFormat.includes('video') || rawFormat.includes('reel') || rawChannel === 'tiktok') {
                state.format = 'video';
              } else if (rawChannel === 'x') {
                state.format = 'text';
              } else {
                state.format = 'image';
              }
              state.selected = 0;
              state.setupPostId = String(matchedSetupPost.id);
              setupPostLabels = {
                angle: matchedSetupPost.angle || '',
                hook_source: matchedSetupPost.hook_source || '',
                cell_id: matchedSetupPost.cell_id || matchedSetupPost.lineage_tag?.cell_id
                  || matchedSetupPost.lineage_tag?.playbook_cell_id || '',
                structure_id: matchedSetupPost.structure_id || matchedSetupPost.lineage_tag?.variant_id
                  || matchedSetupPost.lineage_tag?.structure_id || '',
              };
              state.setupPostTitle = setupTitle.slice(0, 120);
              state.draftBaselineText = `${setupHook}\n${setupCaption}`.trim();
              // The buyer's link: the post's offer page, else the first usable shop link. A place
              // to share (a venue host, or a community or event saved on a campaign) is never
              // the buyer's link (Dec 22 growth review; Dec 24 for these fallbacks).
              const destUrl = fallbackBuyerLink([matchedSetupPost.offer_source_url, ...shopLinks], placesToShare);
              state.product = {
                title: setupTitle,
                description: setupCaption.slice(0, 1500),
                seller: shopName || state.product.seller || '',
                collection: '',
                price: state.product.price || '',
                destination_url: destUrl,
                destination: 'website',
                placeholder: false,
              };
              const rawPhoto = String(matchedSetupPost.photo_url || '').trim();
              const photoUrl = imageSource(rawPhoto) ? rawPhoto : safeURL(rawPhoto);
              if (photoUrl) {
                state.original = photoUrl;
                state.image = photoUrl;
                state.imageMode = 'original';
              } else {
                state.original = '';
                state.image = '';
                state.imageMode = 'original';
              }
              state.source = matchedCampaign ? 'From your campaign' : 'From your setup';
              state.why_this = String(matchedSetupPost.why_this_post || 'Drafted during setup. Edit or copy when ready.');
              state.cta = String(matchedSetupPost.cta || '');
              ['image', 'video', 'text'].forEach(fmt => {
                state.edits[`${state.channel}:0:${fmt}`] = { hook: setupHook, caption: setupCaption };
              });
              state.plans = {};
            }
            setImportFailLine(false);
            populateSetup();
            render();
            if (matchedSetupPost.posted || matchedSetupPost.posted_at) {
              const copyNow = currentCopy();
              if (!sameRecoveredPost || (copyNow.hook === setupHook && copyNow.caption === setupCaption)) {
                state.posted[postIdentity()] = String(matchedSetupPost.posted_at || new Date().toISOString());
                const postedEl = $('postedStatus');
                if (postedEl) {
                  if (postedEl.dataset) postedEl.dataset.postState = 'posted';
                  postedEl.textContent = 'You marked posted';
                }
              }
            }
          } finally {
            applyingDraft = false;
          }
          persist();
        } else if (requestedFrom === 'campaign' && matchedCampaign) {
          const sameRecoveredCampaign = recovered && state.campaignId === matchedCampaign.id && !state.setupPostId;
          const rawAudiences = Array.isArray(researchMeta.audiences) ? researchMeta.audiences : [];
          const audCard = rawAudiences.find(a => a && a.id === matchedCampaign.audience_id) || null;
          const cmpChannel = String(matchedCampaign.channel || '').toLowerCase();
          const cmpTitle = String(matchedCampaign.offer_ref || shopName || 'Your campaign post').trim().slice(0, 180);
          applyingDraft = true;
          try {
            state.campaignId = matchedCampaign.id;
            state.campaignName = String(matchedCampaign.audience_name || audCard?.name || '').trim();
            state.campaignOfferRef = cmpTitle;
            if (Object.hasOwn(names, cmpChannel)) setupPostChannel = cmpChannel;
            if (!sameRecoveredCampaign) {
              if (Object.hasOwn(names, cmpChannel)) {
                state.channel = cmpChannel;
                state.format = defaultFormat(cmpChannel);
              }
              state.selected = 0;
              state.setupPostId = null;
              setupPostLabels = null;
              state.setupPostTitle = cmpTitle.slice(0, 120);
              const draftHook = String(audCard?.what_to_make || cmpTitle).trim().slice(0, 120);
              const draftCaption = String(
                audCard?.why_they_buy || `Share ${cmpTitle} with ${state.campaignName || 'your buyers'}.`
              ).trim();
              state.draftBaselineText = `${draftHook}\n${draftCaption}`.trim();
              // The buyer's link: this offer's own page, else the first usable shop link. Never
              // the page an audience was seen on, or a place to share: a venue host, or a
              // community or event saved on a campaign (Dec 22 growth review; Dec 24 here).
              const savedOffer = researchMeta.offer && typeof researchMeta.offer === 'object' ? researchMeta.offer : {};
              const offerPage = String(savedOffer.title || '').trim() === String(matchedCampaign.offer_ref || '').trim()
                ? savedOffer.source_url
                : '';
              const destUrl = fallbackBuyerLink([offerPage, ...shopLinks], placesToShare);
              state.product = {
                title: cmpTitle,
                description: draftCaption.slice(0, 1500),
                seller: shopName || state.product.seller || '',
                collection: '',
                price: '',
                destination_url: destUrl,
                destination: 'website',
                placeholder: false,
              };
              state.original = '';
              state.image = '';
              state.imageMode = 'original';
              state.source = 'From your campaign';
              state.why_this = audCard
                ? [audCard.what_to_make, audCard.why_they_buy].filter(Boolean).join(' · ')
                : 'Started from your campaign.';
              state.cta = '';
              ['image', 'video', 'text'].forEach(fmt => {
                state.edits[`${state.channel}:0:${fmt}`] = { hook: draftHook, caption: draftCaption };
              });
              state.plans = {};
            }
            setImportFailLine(false);
            populateSetup();
            render();
          } finally {
            applyingDraft = false;
          }
          persist();
          if (campaignPostRefusal) notice(campaignPostRefusal, true);
        } else if (starterToOpen) {
          if (openStarter(starterToOpen, shopName, savedChannel)) starterLine = STARTER_LINES.refused;
          rememberStarterOpened(s.ownerId, starterToOpen);
        } else if (chosenProfileItem && (requestedProfileItemId || !recovered || placeholderDraft(shopName))) {
          const itemTitle = String(chosenProfileItem.title || chosenProfileItem.value || '').trim();
          if (itemTitle) {
            const freshDraft = !recovered || placeholderDraft(shopName);
            applyingDraft = true;
            try {
              if (freshDraft) startOnSavedChannel();
              state.product = {
                title: itemTitle.slice(0, 180),
                description: String(chosenProfileItem.data?.description || '').trim().slice(0, 1500),
                seller: shopName || state.product.seller || '',
                collection: '',
                price: String(chosenProfileItem.price || '').trim().slice(0, 40),
                destination_url: fallbackBuyerLink([chosenProfileItem.url, chosenProfileItem.source_url, ...shopLinks], placesToShare),
                destination: 'website',
                placeholder: false,
              };
              state.source = chosenProfileItem.status === 'accepted' ? 'From your profile' : 'From your pages';
              state.why_this = 'Drafted from your profile. Edit or copy when ready.';
              state.plans = {};
              setImportFailLine(false);
              populateSetup();
            } finally {
              applyingDraft = false;
            }
          }
        } else if (!recovered && (shopName || state.shopWebsiteUrl || ownBusinessType || ownCreatorKind)) {
          applyingDraft = true;
          try {
            startOnSavedChannel();
            resetToNeutralToday(shopName, state.shopWebsiteUrl);
          } finally {
            applyingDraft = false;
          }
        } else {
          // Account refresh supplies wording, not a new edit or a replacement save status.
          applyingDraft = true;
          try { retireArtistTitle(shopName); applyOfferWording(); syncChangeItemDisclosure(); }
          finally { applyingDraft = false; }
        }
        if (campaignPostRefusal && !openedCampaignPost && !(requestedFrom === 'campaign' && matchedCampaign)) {
          notice(campaignPostRefusal, true);
        }
        if (requestedFrom === 'starter') {
          if (starterLine) notice(starterLine);
          dropStarterParam();
        }
        const stageCmp = matchedCampaign || workspaceCampaigns.find(c => c && c.status === 'active') || workspaceCampaigns[0] || null;
        window.museShell?.setStageContext?.({
          ownerId: s.ownerId,
          businessName: shopName,
          campaignId: state.campaignId || stageCmp?.id || '',
          campaignName: state.campaignName || stageCmp?.audience_name || '',
          campaignChannel: state.campaignId ? state.channel : (stageCmp?.channel || ''),
          postHref: typeof location !== 'undefined' ? (location.pathname + location.search) : '/today',
        });
      } catch {
        if (seq !== todayModeSeq) return;
        if ($('savedShopWebsiteNote')) $('savedShopWebsiteNote').textContent = isBooks() ? 'Add a website above to import your books.' : 'Add a shop website above to import your products.';
      }
    }
    const hid = requestedHandoffId();
    const handoff = readRecommendationHandoff(s.ownerId);
    if (hid && state.handoffId === hid && state.handoff) {
      render();
    } else if (handoff) {
      applyRecommendationHandoff(handoff, placesToShare, shopLinks);
    } else if (hid) {
      state.handoffId = null;
      state.handoff = null;
      render();
    }
    syncTodayFrameControls();
    renderTodayImagePicker();
    syncChangeItemDisclosure();
    if (!campaignPostState) {
      buildPlan();
      // Only after this account's workspace loaded, and never over a recommendation handoff.
      if (savedShop && !handoff) autoImportSavedShop(s.ownerId, savedShop.name, savedShop.workspace);
    }
  }

  if ($('todayImgSrcWebsiteBtn')) $('todayImgSrcWebsiteBtn').addEventListener('click', () => { todayImageSource = 'website'; renderTodayImagePicker(); });
  if ($('todayImgSrcSampleBtn')) $('todayImgSrcSampleBtn').addEventListener('click', () => { if (!isEffectiveSample()) return; todayImageSource = 'sample'; renderTodayImagePicker(); });
  if ($('todayCropToggle')) $('todayCropToggle').addEventListener('click', () => {
    const cur = isDraftObject(state.imageFrame) ? state.imageFrame : { fit: 'contain', x: 0, y: 0 };
    state.imageFrame = { ...cur, fit: cur.fit === 'cover' ? 'contain' : 'cover' };
    syncTodayFrameControls(); paint(); persist();
  });
  if ($('todayFrameX')) $('todayFrameX').addEventListener('input', (e) => {
    const cur = isDraftObject(state.imageFrame) ? state.imageFrame : { fit: 'contain', x: 0, y: 0 };
    state.imageFrame = { ...cur, x: Number(e.target.value) || 0 };
    paint(); persist();
  });
  if ($('todayFrameY')) $('todayFrameY').addEventListener('input', (e) => {
    const cur = isDraftObject(state.imageFrame) ? state.imageFrame : { fit: 'contain', x: 0, y: 0 };
    state.imageFrame = { ...cur, y: Number(e.target.value) || 0 };
    paint(); persist();
  });
  if ($('todayFrameReset')) $('todayFrameReset').addEventListener('click', () => {
    state.imageFrame = { fit: 'contain', x: 0, y: 0 };
    syncTodayFrameControls(); paint(); persist();
  });

  if (standaloneVm) {
    populateSetup(); render(); initDrafts(); syncTodayFrameControls(); renderTodayImagePicker();
    const requestedIdea = typeof location !== 'undefined' ? new URLSearchParams(location.search).get('idea') : null;
    const ideaSpec = requestedIdea ? findPreviewSpec(requestedIdea) : null;
    if (ideaSpec) {
      applyIdea(ideaSpec);
      trackPostStarted({ idea_id: requestedIdea, source: 'today' });
    } else {
      trackPostStarted({ idea_id: null, goal: state.goal || 'daily', source: 'today' });
    }
    buildPlan();
  } else {
    initDrafts();
    if (window.museModes?.subscribe) window.museModes.subscribe((m) => { applyTodayMode(m); });
    if (window.museModes?.resolve) window.museModes.resolve().then((m) => { applyTodayMode(m); });
    else applyTodayMode();
  }

  fetch('/api/v1/readiness').then(response => response.json()).then(data => { state.readiness = data; syncAccountLive(); }).catch(() => { if ($('readinessNote')) $('readinessNote').textContent = 'Could not check server configuration. Your draft is still available.'; });
  window.museDailySnapshot = () => JSON.parse(JSON.stringify({ product: state.product, channel: state.channel, format: state.format, copy: currentCopy(), cta: state.campaignPostId ? state.cta : (state.cta || currentPost()?.cta || ''), why_this: state.why_this, idea_id: state.idea_id, plan: currentPlan(), performance: state.performance, imageMode: state.imageMode, imageMeta: state.imageMeta, imageFrame: state.imageFrame, source: state.source, campaignId: state.campaignId, setupPostId: state.setupPostId, campaignPostId: state.campaignPostId, campaignPostStatus: campaignPostState?.serverPost?.status || null, campaignPostSkipReason: campaignPostState?.serverPost?.skip_reason || null, campaignPostStructureId: campaignPostState?.serverPost?.structure_id || null, campaignPostCellMatch: campaignPostState?.serverPost?.cell_match || null, campaignPostRevisit: Boolean(campaignPostState?.serverPost?.revisit), postState: currentPostState() }));
})();
