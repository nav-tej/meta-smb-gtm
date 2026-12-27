'use strict';
/**
 * Signed-out home: a free scan, then the visitor's own first post before any account (Dec 22).
 *
 * - Their post comes first (Dec 27): after a scan the page lands on the post and its save
 *   button, then the choices behind it, then what we read. The sample shop steps aside until
 *   they ask for it. With no offer found, naming one comes first.
 * - A shop link we can't read (Etsy, Amazon) is still the visitor's own link: a post meant to
 *   sell ends with it. Any other link they pasted is one tap away, never filled in for them.
 * - The scan calls the existing guarded POST /api/v1/profile/scan (reserve_scan_crawls + SSRF
 *   checks). No new endpoint, model, crawl or publishing call. A 429 detail shows verbatim.
 * - The preview uses only what the scan returned (an offer's title, its page's description,
 *   the site's own buttons and links) or the visitor's own words, and labels every guess.
 *   A link we pick from the scan is never a place to share (a social profile, community or
 *   event page). A link the visitor types is theirs and is kept, one of those included (Dec 26).
 * - "Save my post" keeps the preview in muse.signup_handoff.v1: this browser, 2 hours,
 *   bound to the signed-in owner when there is one. Setup reopens it for review and asks
 *   first when the note has no owner. Nothing runs research before the seller says so.
 * - The sample dossier stays separate and labelled "Sample shop · Nov 3".
 * - Events carry only fixed values (page, step, kind, research, source), never URLs or text.
 * - Copy says "we" (never "Muse"), with no em dashes.
 */
(() => {
  const SIGNUP_HANDOFF_KEY = 'muse.signup_handoff.v1';
  const STARTER_VERSION = 1;
  const OPENING_MAX = 600;

  // Business kinds setup understands (KIND_TO_TYPE in welcome.js). The visitor's pick wins.
  const KIND_CHIPS = {
    art: 'Art or handmade',
    books: 'Books or writing',
    services: 'Services or consulting',
    mix: 'Products and services',
  };

  const KIND_LABELS = {
    art: 'art or handmade work',
    handmade: 'handmade goods or products',
    books: 'books or writing',
    author: 'books or writing',
    services: 'services or consulting',
    mix: 'products and services',
    creator: 'creator content or products',
  };

  // The one question whose answer changes the post's customer action.
  const GOALS = {
    books: [
      { id: 'subscribers', label: 'New subscribers', goal: 'subscribers' },
      { id: 'book_sales', label: 'Book sales', goal: 'sales' },
    ],
    services: [
      { id: 'reply', label: 'A qualified reply', goal: 'leads' },
      { id: 'call', label: 'A booked call', goal: 'leads' },
    ],
    other: [
      { id: 'sale', label: 'A sale', goal: 'sales' },
      { id: 'message', label: 'A message from a buyer', goal: 'leads' },
    ],
  };

  const CHANNEL_NAMES = {
    instagram: 'Instagram',
    facebook: 'Facebook',
    linkedin: 'LinkedIn',
    pinterest: 'Pinterest',
    email: 'Newsletter',
  };
  const SCAN_CHANNEL_IDS = {
    instagram: 'instagram',
    facebook: 'facebook',
    linkedin: 'linkedin',
    pinterest: 'pinterest',
    newsletter: 'email',
    substack: 'email',
    email: 'email',
    mailchimp: 'email',
    beehiiv: 'email',
    convertkit: 'email',
    buttondown: 'email',
  };
  const SIGNUP_CHANNELS = new Set(['newsletter', 'substack', 'email', 'mailchimp', 'beehiiv', 'convertkit', 'buttondown']);

  // A place to share is where the seller posts, so a link we pick is never one (Dec 22 growth
  // review). A link the visitor types is kept, one of these included (Dec 26, Nav's call:
  // buyers who order by Instagram DM, a TikTok or Facebook shop, or WhatsApp act there).
  const VENUE_HOSTS = [
    'instagram.com', 'facebook.com', 'fb.com', 'linkedin.com', 'x.com', 'twitter.com',
    'tiktok.com', 'threads.net', 'pinterest.com', 'youtube.com', 'youtu.be', 'reddit.com',
    'meetup.com', 'eventbrite.com', 'discord.com', 'discord.gg', 'goodreads.com',
    'nextdoor.com', 'quora.com', 't.me', 'whatsapp.com', 'slack.com',
  ];

  const PREVIEW_EVENT_VALUES = {
    page: ['home', 'welcome'],
    kind: [...Object.keys(KIND_LABELS), 'auto'],
    research: ['on', 'off', 'unknown'],
    source: ['scan', 'typed'],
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

  let selectedKind = '';
  let selectedFormatId = 'feed_4x5';
  let scanBusy = false;
  let lastScan = null; // the scan's answer, or { manual: true } when the visitor names an offer
  let showSampleDossier = false;
  let samplePageAsked = false; // the visitor asked for the sample shop below their own result
  let facts = null; // what the preview may use, read once per scan
  let preview = null; // the visitor's choices and edits
  let flowId = '';
  let previewShownFor = '';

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

  // Preview events keep only listed values: nothing the visitor typed or a link can get through.
  function trackPreview(eventName, props) {
    const safe = {};
    Object.entries(PREVIEW_EVENT_VALUES).forEach(([key, allowed]) => {
      if (allowed.includes(props[key])) safe[key] = props[key];
    });
    try {
      if (typeof window.museTrack === 'function') window.museTrack(eventName, safe);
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

  function isVenueHost(host) {
    const h = String(host || '').toLowerCase().replace(/^www\./, '');
    return VENUE_HOSTS.some((v) => h === v || h.endsWith(`.${v}`));
  }

  // An address buyers can't safely open: not http(s), credentials in it, or no public name
  // (localhost, a local name, an IP address or a host without a dot).
  function unsafeLink(url) {
    if (url.protocol !== 'http:' && url.protocol !== 'https:') return true;
    if (url.username || url.password) return true;
    const host = url.hostname.toLowerCase();
    if (!host.includes('.') || host === 'localhost' || host.endsWith('.local')) return true;
    return /^[\d.]+$/.test(host) || host.startsWith('[');
  }

  // A link we pick from the scan for buyers: http(s), a public name, never a place to share.
  function buyerLink(raw) {
    const href = safeHttpHref(raw);
    if (!href) return '';
    try {
      const url = new URL(href);
      return unsafeLink(url) || isVenueHost(url.hostname) ? '' : url.href;
    } catch (_) {
      return '';
    }
  }

  // A link the visitor typed: their choice, so a social or community page is kept too (Dec 26).
  // Only a malformed or unsafe address is refused.
  function checkPastedLink(raw) {
    const trimmed = String(raw || '').trim();
    if (!trimmed) return { error: 'Paste the page buyers should use.' };
    const candidate = /^https?:\/\//i.test(trimmed) ? trimmed : `https://${trimmed}`;
    let url;
    try {
      url = new URL(candidate);
    } catch (_) {
      return { error: 'That link does not look right. Paste a full web address.' };
    }
    if (unsafeLink(url)) return { error: 'That link does not look right. Paste a full web address.' };
    return { url: url.href };
  }

  function displayLink(href) {
    try {
      const url = new URL(href);
      const path = url.pathname === '/' ? '' : url.pathname.replace(/\/$/, '');
      const shown = `${url.hostname.replace(/^www\./, '')}${path}`;
      return shown.length > 60 ? `${shown.slice(0, 57)}...` : shown;
    } catch (_) {
      return '';
    }
  }

  function cleanText(raw, max) {
    return String(raw ?? '')
      .replace(/[\u0000-\u001f\u007f]+/g, ' ')
      .replace(/\s+/g, ' ')
      .trim()
      .slice(0, max);
  }

  function randomId() {
    try {
      const bytes = new Uint8Array(8);
      window.crypto.getRandomValues(bytes);
      return Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('');
    } catch (_) {
      return `${Date.now().toString(16)}${Math.random().toString(16).slice(2, 10)}`;
    }
  }

  function currentUser() {
    return window.museAccount?.getSnapshot?.()?.user || null;
  }

  function isVerified(user) {
    return Boolean(user && user.id && user.email_verified !== false);
  }

  function researchState(scan) {
    if (scan && scan.research_run === true) return 'on';
    if (scan && scan.research_run === false) return 'off';
    return 'unknown';
  }

  function activeKind() {
    if (selectedKind) return selectedKind;
    const scanned = lastScan && !lastScan.manual ? String(lastScan.creator_kind || '') : '';
    return KIND_LABELS[scanned] ? scanned : '';
  }

  function goalsFor(kind) {
    if (kind === 'books' || kind === 'author') return GOALS.books;
    if (kind === 'services') return GOALS.services;
    return GOALS.other;
  }

  function readHandoff() {
    try {
      const value = JSON.parse(localStorage.getItem(SIGNUP_HANDOFF_KEY) || 'null');
      return value && typeof value === 'object' ? value : null;
    } catch (_) {
      return null;
    }
  }

  // Shops added on home (index.html) ride along; an older starter never does.
  function writeHandoff(next) {
    const prev = readHandoff() || {};
    const competitors = Array.isArray(prev.competitors) ? prev.competitors.slice(-6) : [];
    try {
      localStorage.setItem(SIGNUP_HANDOFF_KEY, JSON.stringify({ ...next, competitors, at: Date.now() }));
      return true;
    } catch (_) {
      return false;
    }
  }

  // The scanned link and business kind carry over. Research never starts on its own.
  function saveScanHandoff({ websiteUrl, creatorKind }) {
    const cleanUrl = normalizeWebsiteInput(websiteUrl);
    if (!cleanUrl && !creatorKind) return;
    writeHandoff({
      from: 'home_demo',
      website_url: cleanUrl || '',
      creator_kind: creatorKind || null,
      want_research: false,
    });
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

  function signupMessage(research, withStarter) {
    if (withStarter) {
      return research === 'on'
        ? 'Create your free account to keep your starter post. Confirm your email in this browser and setup reopens it. You choose whether to run the free research step.'
        : 'Create your free account to keep your starter post. Confirm your email in this browser and setup reopens it for review.';
    }
    return research === 'on'
      ? 'Create your free account to set up your own business. Setup asks before it checks similar businesses for you.'
      : 'Create your free account to set up your own business. No card. Nothing is posted for you.';
  }

  // A click toward sign-up, not an account: sign-up is `signup_submitted`.
  function openSignup(sourceStep, kind, withStarter) {
    trackSafe('demo_signup_clicked', sourceStep, kind || 'auto');
    if (isVerified(currentUser())) {
      window.location.assign('/welcome');
      return;
    }
    if (typeof window.museAccount?.open === 'function') {
      window.museAccount.open('signup', signupMessage(researchState(lastScan), withStarter));
    } else {
      window.location.assign('/welcome');
    }
  }

  // The sample dossier's "Create free account". A starter saved in this flow stays as it is.
  function openSignupForStep2(sourceStep) {
    const saved = readHandoff();
    if (!(saved?.from === 'home_starter' && saved?.starter?.flow_id && saved.starter.flow_id === flowId)) {
      const websiteUrl =
        lastScan && !lastScan.manual
          ? lastScan.website_url
          : normalizeWebsiteInput(document.getElementById('demoShopUrlInput')?.value || '');
      saveScanHandoff({ websiteUrl, creatorKind: activeKind() || null });
    }
    openSignup(sourceStep || 'sample_signup', activeKind() || 'auto', false);
  }

  // ---------------------------------------------------------------------------------------
  // What the preview may use: only fields the scan returned.
  // ---------------------------------------------------------------------------------------
  function cardById(scan, id) {
    return (Array.isArray(scan?.cards) ? scan.cards : []).find((c) => c && c.id === id) || null;
  }

  function activeEntries(card) {
    return (Array.isArray(card?.entries) ? card.entries : []).filter((e) => e && e.status !== 'dismissed');
  }

  function stripArrow(text) {
    return text.replace(/\s*[→>]+\s*$/, '').trim();
  }

  function emptyFacts() {
    return { offers: [], cta: null, free: null, contacts: {}, channels: [], signup: null, buyer: null, shop: null };
  }

  // A link we could not read tells us one thing: where the visitor sells or posts.
  function pastedLinkFacts(scan) {
    const next = emptyFacts();
    const entry = activeEntries(cardById(scan, 'where_you_sell')).find((e) => e.data?.from_pasted_link === true);
    if (!entry) return next;
    const raw = String(entry.key || '').replace(/^channels\./, '').toLowerCase();
    const id = SCAN_CHANNEL_IDS[raw];
    if (id) next.channels.push({ id, text: cleanText(entry.value, 80), pasted: true });
    const url = buyerLink(entry.url);
    const name = cleanText(entry.label, 40);
    // Their Etsy or Amazon page is where buyers get it. A social profile is a place to share.
    if (url && name) next.shop = { name, url };
    return next;
  }

  function readFacts(scan) {
    const sell = cardById(scan, 'what_you_sell');
    const offers = activeEntries(sell)
      .map((e) => {
        const title = cleanText(e.title || String(e.value || '').replace(/\s*\([^)]*\)\s*$/, ''), 120);
        return {
          key: String(e.key || ''),
          title,
          description: cleanText(e.data?.description, 240),
          url: buyerLink(e.url),
          sourceUrl: safeHttpHref(e.source_url || e.url || ''),
        };
      })
      .filter((o) => o.title)
      .slice(0, 6);

    let cta = null;
    const main = sell?.main_offer;
    if (main && main.status !== 'dismissed') {
      const label = stripArrow(cleanText(main.data?.cta || main.title || main.value, 80));
      const url = buyerLink(main.url || main.source_url);
      if (label && url) cta = { label, url };
    }

    let free = null;
    const freeEntry = (Array.isArray(sell?.free_resources) ? sell.free_resources : []).find(
      (e) => e && e.status !== 'dismissed'
    );
    if (freeEntry) {
      const label = cleanText(freeEntry.title || freeEntry.value, 80);
      const url = buyerLink(freeEntry.url || freeEntry.source_url);
      if (label && url) free = { label, url };
    }

    const contacts = {};
    const channels = [];
    let signup = null;
    activeEntries(cardById(scan, 'where_you_sell')).forEach((e) => {
      const key = String(e.key || '');
      if (key.startsWith('contact.')) {
        const kind = key.slice('contact.'.length);
        const url = buyerLink(e.url || e.source_url);
        if (url && !contacts[kind]) contacts[kind] = { label: stripArrow(cleanText(e.title, 80)), url };
      } else if (key.startsWith('channels.')) {
        const raw = key.slice('channels.'.length).toLowerCase();
        const id = SCAN_CHANNEL_IDS[raw];
        if (id && !channels.some((c) => c.id === id)) channels.push({ id, text: cleanText(e.value, 80) });
        if (!signup && SIGNUP_CHANNELS.has(raw)) {
          const url = buyerLink(e.url);
          if (url) signup = { label: 'Join my newsletter', url };
        }
      }
    });

    let buyer = null;
    const who = activeEntries(cardById(scan, 'who_its_for')).find((e) => {
      const key = String(e.key || '');
      return key === 'audience.hint' || (key.startsWith('audience.') && key !== 'audience_hypothesis');
    });
    if (who) {
      const text = cleanText(who.value, 120);
      if (text) {
        buyer = { text, from: who.confidence === 'inferred' || who.kind === 'interpretation' ? 'guess' : 'site' };
      }
    }
    return { offers, cta, free, contacts, channels, signup, buyer, shop: null };
  }

  function guessGoal(kind) {
    const inferred = lastScan && !lastScan.manual ? lastScan.goal_inference?.goals?.[0] : null;
    const evidence = cleanText(inferred?.evidence?.[0]?.label, 140);
    if (kind === 'services') {
      if (facts.cta) return { id: 'call', why: `your site's main button, "${facts.cta.label}"` };
      if (facts.contacts.booking) return { id: 'call', why: 'a booking link on your site' };
      return { id: 'reply', why: '' };
    }
    if (kind === 'books' || kind === 'author') {
      if (inferred?.goal === 'subscribers') return { id: 'subscribers', why: evidence };
      if (inferred?.goal === 'sales' || inferred?.goal === 'readers') return { id: 'book_sales', why: evidence };
      return { id: 'book_sales', why: '' };
    }
    if (inferred?.goal === 'leads') return { id: 'message', why: evidence };
    if (inferred?.goal === 'sales') return { id: 'sale', why: evidence };
    return { id: 'sale', why: '' };
  }

  // ---------------------------------------------------------------------------------------
  // The visitor's preview: choices, edits and what follows from them.
  // ---------------------------------------------------------------------------------------
  function initPreview(scan) {
    flowId = randomId();
    previewShownFor = '';
    facts = !scan || scan.manual ? emptyFacts() : scan.blocked ? pastedLinkFacts(scan) : readFacts(scan);
    const first = facts.offers[0] || null;
    preview = {
      offerIndex: first ? 0 : -1,
      offerTitle: first ? first.title : '',
      offerEdited: false,
      goalId: '',
      goalWhy: '',
      goalFrom: 'guess',
      channel: '',
      channelFrom: '',
      channelText: '',
      buyer: facts.buyer ? facts.buyer.text : '',
      buyerFrom: facts.buyer ? facts.buyer.from : '',
      linkUrl: '',
      linkGoal: '',
      linkError: '',
      useReply: false,
      showLinkInput: false,
      opening: '',
      openingEdited: false,
    };
    applyGoalGuess();
    pickDefaultChannel();
    preview.opening = openingFor(currentOffer());
  }

  function applyGoalGuess() {
    const options = goalsFor(activeKind());
    const guess = guessGoal(activeKind());
    preview.goalId = options.some((o) => o.id === guess.id) ? guess.id : options[0].id;
    preview.goalWhy = guess.why;
    preview.goalFrom = 'guess';
    preview.useReply = false;
  }

  function currentGoal() {
    const options = goalsFor(activeKind());
    return options.find((o) => o.id === preview.goalId) || options[0];
  }

  function pickDefaultChannel() {
    if (preview.channelFrom === 'you') return;
    const goalId = currentGoal().id;
    // A post for new subscribers goes where people are not subscribed yet.
    const found = facts.channels.filter((c) => !(goalId === 'subscribers' && c.id === 'email'));
    preview.channel = found[0] ? found[0].id : '';
    preview.channelFrom = found[0] ? (found[0].pasted ? 'link' : 'site') : '';
    preview.channelText = found[0] ? found[0].text : '';
  }

  function currentOffer() {
    const base = preview.offerIndex >= 0 ? facts.offers[preview.offerIndex] : null;
    const title = cleanText(preview.offerTitle, 120);
    if (!title) return null;
    return {
      key: base ? base.key : '',
      title,
      // A renamed offer keeps its page and link, but not words written about something else.
      description: base && !preview.offerEdited ? base.description : '',
      url: base ? base.url : '',
      sourceUrl: base ? base.sourceUrl : '',
      fromScan: Boolean(base),
      edited: Boolean(base && preview.offerEdited),
    };
  }

  function openingFor(offer) {
    if (!offer) return '';
    const end = /[.!?]$/.test(offer.title) ? '' : '.';
    if (!offer.description) return `${offer.title}${end}`;
    if (offer.description.toLowerCase().startsWith(offer.title.toLowerCase())) return offer.description;
    return `${offer.title}${end} ${offer.description}`;
  }

  function replyAction(offer) {
    const about = offer ? ` about ${offer.title}` : '';
    return preview.channel === 'email'
      ? { kind: 'reply', label: `Reply to this email if you'd like to hear more${about}.` }
      : { kind: 'reply', label: `Reply or send me a message if you'd like to hear more${about}.` };
  }

  const PASTED_LINK_LABELS = {
    call: 'Book a call',
    subscribers: 'Join my list',
    book_sales: 'Get the book',
    sale: 'See it here',
    message: 'Send me a message',
  };

  function currentAction() {
    const offer = currentOffer();
    const goalId = currentGoal().id;
    if (preview.useReply) return replyAction(offer);
    if (preview.linkUrl && preview.linkGoal === goalId) {
      return { kind: 'link', label: PASTED_LINK_LABELS[goalId] || 'See it here', url: preview.linkUrl, from: 'you' };
    }
    if (goalId === 'reply' || goalId === 'message') return replyAction(offer);
    if (goalId === 'call') {
      if (facts.cta) return { kind: 'link', label: facts.cta.label, url: facts.cta.url, from: 'site' };
      const booking = facts.contacts.booking;
      if (booking) return { kind: 'link', label: booking.label || 'Book a call', url: booking.url, from: 'site' };
      if (facts.contacts.contact) {
        return { kind: 'link', label: 'Get in touch', url: facts.contacts.contact.url, from: 'site' };
      }
      return { kind: 'missing' };
    }
    if (goalId === 'subscribers') {
      if (facts.free) return { kind: 'link', label: `Get the ${facts.free.label}`, url: facts.free.url, from: 'site' };
      if (facts.signup) return { kind: 'link', label: facts.signup.label, url: facts.signup.url, from: 'site' };
      return { kind: 'missing' };
    }
    if (offer?.url) return { kind: 'link', label: `See ${offer.title}`, url: offer.url, from: 'site' };
    if (offer && facts.shop) {
      return { kind: 'link', label: `Find it on ${facts.shop.name}`, url: facts.shop.url, from: 'you', pasted: true };
    }
    return { kind: 'missing' };
  }

  // The website or shop link the visitor pasted to be read. Offered as one tap, never filled in.
  function pastedSite() {
    if (!lastScan || lastScan.manual) return '';
    const checked = checkPastedLink(lastScan.website_url);
    return checked.error ? '' : checked.url;
  }

  function pageWord(key) {
    if (key.startsWith('books.')) return 'on your books page';
    if (key.startsWith('services.')) return 'on your services page';
    if (key.startsWith('offer.')) return 'in your shop';
    return 'on your site';
  }

  function reasonFor(offer, goal, action) {
    if (!offer) return '';
    const where = offer.fromScan ? `${offer.title} is ${pageWord(offer.key)}` : `You named ${offer.title}`;
    let tail = 'so it needs the link buyers should use. Add it, or ask for a reply.';
    if (action.kind === 'link') {
      tail =
        action.from === 'site'
          ? 'so the post ends with the link from your own site.'
          : action.pasted
            ? `so the post ends with your ${facts.shop.name} link.`
            : 'so the post ends with the link you added.';
    } else if (action.kind === 'reply') {
      tail = 'so the post asks for a reply instead of sending people away.';
    }
    return `${where}, and you want ${goal.label.toLowerCase()}, ${tail}`;
  }

  function actionLine(action) {
    if (action.kind === 'link') return `${action.label}: ${action.url}`;
    if (action.kind === 'reply') return action.label;
    return '';
  }

  // ---------------------------------------------------------------------------------------
  // What the free scan read. It backs the post up, so it sits under it.
  // ---------------------------------------------------------------------------------------
  function buildKindChips() {
    // Without a guess there is nothing to correct, so the row asks instead.
    const guessed = Boolean(activeKind());
    const row = el(
      'div',
      {
        class: 'demo-chips-row',
        role: 'group',
        'aria-label': guessed ? 'Pick business type if our guess is off' : 'What do you offer?',
      },
      el('span', { class: 'demo-chips-label' }, guessed ? 'Not right? Pick one:' : 'What do you offer?')
    );
    Object.entries(KIND_CHIPS).forEach(([kind, label]) => {
      const btn = el(
        'button',
        {
          type: 'button',
          class: 'demo-type-chip',
          'data-shop-type': kind,
          'aria-pressed': selectedKind === kind ? 'true' : 'false',
        },
        label
      );
      btn.addEventListener('click', () => {
        selectedKind = selectedKind === kind ? '' : kind;
        if (lastScan && !lastScan.manual) {
          saveScanHandoff({ websiteUrl: lastScan.website_url || '', creatorKind: activeKind() || null });
        }
        applyGoalGuess();
        preview.linkUrl = '';
        pickDefaultChannel();
        renderStage();
      });
      row.appendChild(btn);
    });
    return row;
  }

  function buildStep1Card(data) {
    const card = el('article', { class: 'demo-card', id: 'demoStep1Result' });
    const pagesRead = Number(data.pages_read || data.scan_summary?.pages_read || 0);
    const visibleCards = (Array.isArray(data.cards) ? data.cards : []).filter(
      (c) => c && !c.hidden && Array.isArray(c.entries) && c.entries.length > 0
    );
    const totalEntries = visibleCards.reduce((sum, c) => sum + c.entries.length, 0);

    card.appendChild(
      el(
        'div',
        { class: 'demo-card-head' },
        el('h2', { class: 'demo-card-title' }, `What we read on ${data.business_name || 'your website'}`),
        el('div', { class: 'demo-badge-row' }, truthPill('Live', 'live'))
      )
    );

    const siteHref = safeHttpHref(data.website_url);
    if (siteHref) {
      card.appendChild(
        el(
          'p',
          { class: 'demo-card-sub' },
          'Website read: ',
          el('a', { class: 'demo-source-link', href: siteHref, target: '_blank', rel: 'noopener noreferrer' }, siteHref)
        )
      );
    }

    const stats = el('div', { class: 'demo-stats-row' });
    if (pagesRead > 0) {
      stats.appendChild(statPill(String(pagesRead), pagesRead === 1 ? 'page read' : 'pages read', 'Live', 'live'));
    }
    stats.appendChild(
      statPill(String(totalEntries), totalEntries === 1 ? 'detail found' : 'details found', 'Live', 'live')
    );
    card.appendChild(stats);

    const kind = activeKind();
    if (kind && KIND_LABELS[kind]) {
      const reason =
        !selectedKind && data.kind_reason && typeof data.kind_reason.text === 'string' && data.kind_reason.text.trim()
          ? ` ${data.kind_reason.text.trim()}`
          : '';
      card.appendChild(
        el(
          'p',
          { class: 'demo-kind-note', id: 'demoKindGuess' },
          selectedKind
            ? `Got it, we will treat this as ${KIND_LABELS[kind]}. Updated to your pick.`
            : `We think you offer ${KIND_LABELS[kind]}.${reason}`
        )
      );
    }
    card.appendChild(buildKindChips());

    if (visibleCards.length) {
      const details = el('details', { class: 'demo-read-details', id: 'demoStep1Cards' });
      details.appendChild(
        el('summary', {}, `Everything we read (${totalEntries} ${totalEntries === 1 ? 'detail' : 'details'})`)
      );
      const grid = el('div', { class: 'demo-facts-grid' });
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
          grid.appendChild(box);
        }
      });
      if (grid.children.length) {
        details.appendChild(grid);
        card.appendChild(details);
      }
    }
    return card;
  }

  // ---------------------------------------------------------------------------------------
  // The preview card: the visitor's post and its save button, then the choices behind it.
  // ---------------------------------------------------------------------------------------
  function promiseText(research) {
    if (isVerified(currentUser())) {
      return research === 'on'
        ? 'Setup opens this post for review next. Checking similar businesses is optional, free the first time, and we ask before running it.'
        : 'Setup opens this post for review next. Nothing is posted for you.';
    }
    const keep =
      'Free account, no card. Confirm your email in this browser and setup reopens this post for review. We keep it here for 2 hours. Nothing is posted for you.';
    return research === 'on'
      ? `${keep} After that, setup can check similar businesses and who buys from you. That step is optional and free the first time, and we ask before running it.`
      : keep;
  }

  // Said once, beside the offer we ask for: why the post starts from their words.
  function blockedNote(scan) {
    const line =
      cleanText((Array.isArray(scan.status_lines) ? scan.status_lines : [])[0], 160).replace(/\bwww\./g, '') ||
      'We could not read that link automatically.';
    return facts.shop || facts.channels.length
      ? `${line} We kept your link, and your post starts from your words.`
      : `${line} If the link is wrong, paste another one above. Or start from your own words here.`;
  }

  function offerExample() {
    const kind = activeKind();
    if (kind === 'services') return 'Two-week operations audit';
    if (kind === 'books' || kind === 'author') return 'the title of your book';
    if (kind === 'art' || kind === 'handmade' || facts.shop) return 'Blue stoneware mug';
    return 'a print, a book or a service';
  }

  function buildOfferStep() {
    const step = el('section', { class: 'demo-pv-step', id: 'demoOfferStep' });
    step.appendChild(el('h3', { class: 'demo-pv-label' }, facts.offers.length ? 'The offer' : 'What is this post about?'));
    if (!facts.offers.length) {
      step.appendChild(
        el(
          'p',
          { class: 'demo-pv-note', id: 'demoNoOfferNote' },
          lastScan?.blocked || lastScan?.manual
            ? 'Name one thing you sell or offer, in your words.'
            : 'We did not find a clear offer on your pages. Name one thing you sell or offer.'
        )
      );
    }
    if (facts.offers.length > 1) {
      const select = el('select', { id: 'demoOfferSelect', class: 'demo-pv-select', 'aria-label': 'Pick an offer we found' });
      facts.offers.forEach((offer, index) => {
        const option = el('option', { value: String(index) }, offer.title);
        if (index === preview.offerIndex) option.selected = true;
        select.appendChild(option);
      });
      select.addEventListener('change', () => {
        preview.offerIndex = Number(select.value);
        preview.offerTitle = facts.offers[preview.offerIndex].title;
        preview.offerEdited = false;
        const input = document.getElementById('demoOfferTitle');
        if (input) input.value = preview.offerTitle;
        refreshPreview({ offerChanged: true });
      });
      step.appendChild(select);
    }
    const titleInput = el('input', {
      id: 'demoOfferTitle',
      class: 'demo-pv-input',
      type: 'text',
      maxlength: '120',
      autocomplete: 'off',
      'aria-label': 'Offer name',
      placeholder: `For example: ${offerExample()}`,
    });
    titleInput.value = preview.offerTitle;
    titleInput.addEventListener('input', () => {
      preview.offerTitle = titleInput.value;
      const base = preview.offerIndex >= 0 ? facts.offers[preview.offerIndex] : null;
      preview.offerEdited = Boolean(base && cleanText(titleInput.value, 120) !== base.title);
      refreshPreview({ offerChanged: true });
    });
    step.appendChild(titleInput);
    step.appendChild(el('p', { class: 'demo-pv-tag', id: 'demoOfferSource' }));
    return step;
  }

  // The one question whose answer changes how the post ends.
  function buildGoalStep() {
    const step = el('fieldset', { class: 'demo-pv-step demo-pv-goals', id: 'demoGoalStep' });
    step.appendChild(el('legend', { class: 'demo-pv-label' }, 'What should this post get you?'));
    const goalRow = el('div', { class: 'demo-goal-row' });
    goalsFor(activeKind()).forEach((option) => {
      const id = `demoGoal_${option.id}`;
      const input = el('input', { type: 'radio', name: 'demoGoal', id, value: option.id, class: 'demo-goal-input' });
      input.checked = preview.goalId === option.id;
      input.addEventListener('change', () => {
        if (!input.checked) return;
        preview.goalId = option.id;
        preview.goalFrom = 'you';
        preview.useReply = false;
        preview.showLinkInput = false;
        preview.linkError = '';
        pickDefaultChannel();
        const select = document.getElementById('demoChannelSelect');
        if (select) select.value = preview.channel;
        refreshPreview();
      });
      goalRow.appendChild(el('label', { class: 'demo-goal-chip', for: id }, input, el('span', {}, option.label)));
    });
    step.appendChild(goalRow);
    step.appendChild(el('p', { class: 'demo-pv-tag', id: 'demoGoalNote' }));
    return step;
  }

  function buildChannelStep() {
    const step = el('section', { class: 'demo-pv-step', id: 'demoChannelStep' });
    step.appendChild(el('label', { class: 'demo-pv-label', for: 'demoChannelSelect' }, 'Where will you post it?'));
    const select = el('select', { id: 'demoChannelSelect', class: 'demo-pv-select' });
    select.appendChild(el('option', { value: '' }, 'Pick where you will post'));
    const found = new Map(facts.channels.map((c) => [c.id, c.pasted ? ' (your link)' : ' (on your site)']));
    [...found.keys(), ...Object.keys(CHANNEL_NAMES).filter((id) => !found.has(id))].forEach((id) => {
      select.appendChild(el('option', { value: id }, `${CHANNEL_NAMES[id]}${found.get(id) || ''}`));
    });
    select.value = preview.channel;
    select.addEventListener('change', () => {
      preview.channel = select.value;
      preview.channelFrom = select.value ? 'you' : '';
      refreshPreview();
    });
    step.append(select, el('p', { class: 'demo-pv-tag', id: 'demoChannelNote' }));
    return step;
  }

  function buildDetails() {
    const buyerInput = el('input', {
      id: 'demoBuyerInput',
      class: 'demo-pv-input',
      type: 'text',
      maxlength: '120',
      autocomplete: 'off',
      placeholder: 'Who is this post for?',
    });
    buyerInput.value = preview.buyer;
    buyerInput.addEventListener('input', () => {
      preview.buyer = buyerInput.value;
      preview.buyerFrom = cleanText(buyerInput.value, 120) ? 'you' : '';
      refreshPreview();
    });
    const buyer = el('section', { class: 'demo-pv-step', id: 'demoBuyerStep' });
    buyer.append(
      el('label', { class: 'demo-pv-label', for: 'demoBuyerInput' }, "Who it's for"),
      buyerInput,
      el('p', { class: 'demo-pv-tag', id: 'demoBuyerNote' })
    );
    const why = el(
      'dl',
      { class: 'demo-pv-step demo-pv-details', id: 'demoPreviewFacts' },
      el('dt', {}, 'Why this post'),
      el('dd', { id: 'demoPreviewWhy' }),
      el('dt', {}, 'Source'),
      el('dd', { id: 'demoPreviewSource' })
    );
    return [buyer, why];
  }

  function takeLink(raw) {
    const result = checkPastedLink(raw);
    if (result.error) {
      preview.linkError = result.error;
    } else {
      preview.linkUrl = result.url;
      preview.linkGoal = currentGoal().id;
      preview.linkError = '';
      preview.useReply = false;
      preview.showLinkInput = false;
      showSaveError('');
    }
    refreshPreview();
  }

  function buildLinkBox() {
    const box = el('div', { class: 'demo-link-box', id: 'demoLinkBox', hidden: true });
    box.appendChild(el('label', { class: 'demo-pv-mini', for: 'demoPreviewLinkInput' }, 'The link buyers should use'));
    const site = pastedSite();
    if (site) {
      const useSite = el(
        'button',
        { type: 'button', class: 'demo-btn-outline', id: 'demoUseSiteBtn' },
        `Use ${displayLink(site)}`
      );
      useSite.addEventListener('click', () => takeLink(site));
      box.appendChild(useSite);
    }
    const linkInput = el('input', {
      id: 'demoPreviewLinkInput',
      class: 'demo-pv-input',
      type: 'url',
      inputmode: 'url',
      maxlength: '500',
      autocomplete: 'off',
      placeholder: site ? 'Or paste another page' : 'https://your-site.com/page',
    });
    linkInput.value = preview.linkUrl;
    linkInput.addEventListener('keydown', (ev) => {
      if (ev.key === 'Enter') {
        ev.preventDefault();
        takeLink(linkInput.value);
      }
    });
    box.appendChild(linkInput);
    box.appendChild(el('p', { class: 'demo-pv-error', id: 'demoLinkError', role: 'alert', hidden: true }));
    const useLink = el('button', { type: 'button', class: 'demo-btn-text', id: 'demoUseLinkBtn' }, 'Use this link');
    useLink.addEventListener('click', () => takeLink(linkInput.value));
    const useReply = el('button', { type: 'button', class: 'demo-btn-text', id: 'demoUseReplyBtn' }, 'Ask for a reply instead');
    useReply.addEventListener('click', () => {
      preview.useReply = true;
      preview.showLinkInput = false;
      preview.linkError = '';
      showSaveError('');
      refreshPreview();
    });
    box.appendChild(el('div', { class: 'demo-link-actions' }, useLink, useReply));
    return box;
  }

  // The words are the point: the box grows with them instead of hiding lines.
  function fitOpening(box) {
    if (!box || !box.isConnected) return;
    box.style.height = 'auto';
    const border = box.offsetHeight - box.clientHeight;
    box.style.height = `${Math.min(box.scrollHeight + border, 320)}px`;
  }

  function buildPostStep(research) {
    const step = el('section', { class: 'demo-pv-post', id: 'demoPostStep', 'aria-label': 'Your post' });
    step.appendChild(
      el('p', { class: 'demo-pv-note', id: 'demoPostEmpty', hidden: true }, 'Name your offer above to see your post.')
    );
    const body = el('div', { class: 'demo-post-body', id: 'demoPostBody' });
    const opening = el('textarea', {
      id: 'demoPreviewOpening',
      class: 'demo-pv-textarea',
      rows: '3',
      maxlength: String(OPENING_MAX),
      'aria-label': 'Post opening',
    });
    opening.value = preview.opening;
    opening.addEventListener('input', () => {
      preview.opening = opening.value;
      preview.openingEdited = true;
      fitOpening(opening);
      refreshPreview();
    });
    const changeLink = el('button', { type: 'button', class: 'demo-btn-text', id: 'demoChangeLinkBtn', hidden: true }, 'Use a different link');
    changeLink.addEventListener('click', () => {
      preview.showLinkInput = true;
      refreshPreview();
      document.getElementById('demoPreviewLinkInput')?.focus();
    });
    body.append(
      opening,
      el('p', { class: 'demo-pv-tag', id: 'demoOpeningHint', hidden: true }),
      el('p', { class: 'demo-post-action', id: 'demoPreviewAction' }),
      buildLinkBox(),
      changeLink
    );
    step.appendChild(body);

    const save = el('button', { type: 'button', class: 'demo-btn-primary', id: 'demoSaveStarterBtn' }, 'Save my post');
    save.addEventListener('click', saveStarter);
    step.append(
      el('p', { class: 'demo-pv-error', id: 'demoSaveError', role: 'alert', hidden: true }),
      el('div', { class: 'demo-actions-row' }, save),
      el('p', { class: 'demo-card-sub demo-pv-promise', id: 'demoStarterPromise' }, promiseText(research))
    );
    return step;
  }

  function buildPreviewCard() {
    const research = researchState(lastScan);
    const found = facts.offers.length > 0;
    const card = el('article', { class: 'demo-card is-preview', id: 'demoPreviewCard', 'data-research': research });
    card.appendChild(
      el(
        'div',
        { class: 'demo-card-head' },
        el('h2', { class: 'demo-card-title' }, 'Your first post'),
        el('div', { class: 'demo-badge-row' }, truthPill(found ? 'From your pages' : 'Your words', 'live'))
      )
    );
    card.appendChild(
      lastScan?.blocked
        ? el('p', { class: 'demo-card-sub', id: 'demoBlockedNote' }, blockedNote(lastScan))
        : el(
            'p',
            { class: 'demo-card-sub' },
            found ? 'Written only from what we read on your pages. Change any word.' : 'Written only from what you tell us.'
          )
    );

    // Their post and the save button lead. With nothing found, we need the offer's name first.
    const main = el('div', { class: 'demo-pv-main' });
    const side = el('div', { class: 'demo-pv-side' }, el('h3', { class: 'demo-pv-side-title' }, 'Change anything'));
    if (found) {
      main.appendChild(buildPostStep(research));
      side.appendChild(buildOfferStep());
    } else {
      main.append(buildOfferStep(), buildPostStep(research));
    }
    // We read nothing, so there is no guess about what they do unless their shop link says it.
    if (lastScan?.manual || (lastScan?.blocked && !facts.shop)) side.appendChild(buildKindChips());
    side.append(buildGoalStep(), buildChannelStep(), ...buildDetails());
    card.appendChild(el('div', { class: 'demo-pv-grid' }, main, side));
    return card;
  }

  // One quiet way back to the sample shop, under the visitor's own result.
  function buildSampleRow() {
    const sample = el(
      'button',
      { type: 'button', class: 'demo-btn-text', id: 'demoViewSampleDossierBtn' },
      'See the sample shop instead'
    );
    sample.addEventListener('click', () => {
      showSampleDossier = true;
      trackSafe('demo_started', 'sample_dossier', 'sample');
      renderStage();
      document.getElementById('demoSampleDossier')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    });
    return el('p', { class: 'demo-sample-row' }, 'Want to see a finished example first? ', sample);
  }

  function setText(id, text) {
    const node = document.getElementById(id);
    if (node) node.textContent = text;
    return node;
  }

  function sourceLink(href, text) {
    return el('a', { class: 'demo-source-link', href, target: '_blank', rel: 'noopener noreferrer' }, text);
  }

  // Updates everything that follows from the visitor's choices without rebuilding the inputs.
  function refreshPreview({ offerChanged = false } = {}) {
    if (!preview || !document.getElementById('demoPreviewCard')) return;
    const offer = currentOffer();
    const goal = currentGoal();

    if (offerChanged && !preview.openingEdited) {
      preview.opening = openingFor(offer);
      const box = document.getElementById('demoPreviewOpening');
      if (box) box.value = preview.opening;
    }
    if (offerChanged && offer) showSaveError('');

    const offerSource = setText('demoOfferSource', '');
    if (offerSource && offer) {
      if (offer.fromScan && offer.sourceUrl) {
        offerSource.append(offer.edited ? 'Your name for the offer on ' : 'From ', sourceLink(offer.sourceUrl, displayLink(offer.sourceUrl)));
      } else {
        offerSource.textContent = 'Your words.';
      }
    }

    setText(
      'demoGoalNote',
      preview.goalFrom === 'you'
        ? 'Your pick.'
        : preview.goalWhy
          ? `Our guess from your site: ${preview.goalWhy}. Change it if it's wrong.`
          : 'Our starting pick. Change it if it is wrong.'
    );

    setText(
      'demoChannelNote',
      !preview.channel
        ? 'Pick where you will post this.'
        : preview.channelFrom === 'site'
          ? `Found on your site${preview.channelText ? `: ${preview.channelText}` : ''}.`
          : preview.channelFrom === 'link'
            ? `From your link: ${preview.channelText}.`
            : 'Your pick.'
    );
    setText(
      'demoBuyerNote',
      preview.buyerFrom === 'guess'
        ? 'Our guess from your site. Change it if it is wrong.'
        : preview.buyerFrom === 'site'
          ? 'From your site.'
          : preview.buyerFrom === 'you'
            ? 'Your words.'
            : 'Not set yet. We do not guess this.'
    );

    const empty = document.getElementById('demoPostEmpty');
    const body = document.getElementById('demoPostBody');
    const why = document.getElementById('demoPreviewFacts');
    if (empty) empty.hidden = Boolean(offer);
    if (body) body.hidden = !offer;
    if (why) why.hidden = !offer;
    if (!offer) return;
    fitOpening(document.getElementById('demoPreviewOpening'));

    const hint = document.getElementById('demoOpeningHint');
    if (hint) {
      hint.hidden = Boolean(offer.description) || preview.openingEdited;
      hint.textContent = `Add one line in your own words about ${offer.title}.`;
    }

    const action = currentAction();
    const actionNode = setText('demoPreviewAction', '');
    if (actionNode) {
      actionNode.dataset.kind = action.kind;
      if (action.kind === 'link') {
        actionNode.append(`${action.label}: `, sourceLink(action.url, displayLink(action.url)));
      } else if (action.kind === 'reply') {
        actionNode.textContent = action.label;
      } else {
        actionNode.textContent =
          goal.id === 'subscribers'
            ? 'Add the page where people sign up, or ask for a reply.'
            : 'Add the link buyers should use, or ask for a reply.';
      }
    }
    const linkBox = document.getElementById('demoLinkBox');
    if (linkBox) linkBox.hidden = !(action.kind === 'missing' || preview.showLinkInput);
    const linkError = document.getElementById('demoLinkError');
    if (linkError) {
      linkError.hidden = !preview.linkError;
      linkError.textContent = preview.linkError;
    }
    const changeLink = document.getElementById('demoChangeLinkBtn');
    if (changeLink) changeLink.hidden = action.kind === 'missing' || preview.showLinkInput;

    setText('demoPreviewWhy', reasonFor(offer, goal, action));
    const source = setText('demoPreviewSource', '');
    if (source) {
      if (offer.fromScan && offer.sourceUrl) source.append('Read from ', sourceLink(offer.sourceUrl, displayLink(offer.sourceUrl)));
      else source.textContent = 'Your words. We did not read this from a page.';
    }

    const key = `${flowId}`;
    if (previewShownFor !== key) {
      previewShownFor = key;
      trackPreview('guest_preview_shown', {
        page: 'home',
        kind: activeKind() || 'auto',
        research: researchState(lastScan),
        source: offer.fromScan ? 'scan' : 'typed',
      });
    }
  }

  function showSaveError(message, focusId) {
    const node = document.getElementById('demoSaveError');
    if (node) {
      node.textContent = message;
      node.hidden = !message;
    }
    if (focusId) document.getElementById(focusId)?.focus();
  }

  function saveStarter() {
    const offer = currentOffer();
    if (!offer) {
      showSaveError('Name one thing you sell or offer first.', 'demoOfferTitle');
      return;
    }
    const openingText = String(preview.opening || '').trim().slice(0, OPENING_MAX);
    if (!openingText) {
      showSaveError('Write the opening of your post first.', 'demoPreviewOpening');
      return;
    }
    const action = currentAction();
    if (action.kind === 'missing') {
      preview.showLinkInput = true;
      refreshPreview();
      showSaveError('Add the link buyers should use, or ask for a reply instead.', 'demoPreviewLinkInput');
      return;
    }
    showSaveError('');
    const goal = currentGoal();
    const kind = activeKind() || null;
    const user = currentUser();
    const starter = {
      v: STARTER_VERSION,
      saved_at: Date.now(),
      flow_id: flowId,
      kind,
      research: researchState(lastScan),
      offer: {
        title: offer.title,
        source_url: offer.fromScan ? offer.sourceUrl : '',
        edited: offer.edited,
        from: offer.fromScan ? 'site' : 'you',
      },
      goal: goal.id,
      goal_label: goal.label,
      channel: preview.channel || '',
      buyer: { text: cleanText(preview.buyer, 120), from: preview.buyerFrom || '' },
      action:
        action.kind === 'link'
          ? { kind: 'link', label: action.label, url: action.url, from: action.from }
          : { kind: 'reply', label: action.label },
      opening: openingText,
      reason: reasonFor(offer, goal, action).slice(0, 300),
    };
    const stored = writeHandoff({
      from: 'home_starter',
      website_url: lastScan && !lastScan.manual ? normalizeWebsiteInput(lastScan.website_url) : '',
      creator_kind: kind,
      goal: goal.goal,
      want_research: false,
      owner_id: user?.id ? String(user.id) : null,
      starter,
    });
    if (!stored) {
      showSaveError(
        'This browser would not keep your post. You can still create your account, then add your link again in setup.'
      );
    }
    openSignup('preview_save', kind || 'auto', stored);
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

  // A signed-out visitor who has their own result sees that, not another shop's page under it.
  // The sample comes back the moment they ask for it (demo-run.css reads this attribute).
  function syncSamplePage() {
    const ownResult = Boolean(lastScan) && !scanBusy && !showSampleDossier && !samplePageAsked && !currentUser();
    if (ownResult) document.documentElement.dataset.guestResult = 'own';
    else delete document.documentElement.dataset.guestResult;
    // The sample is the page's <main>. While it is away, their own post is what the page is about,
    // so screen readers can still jump to it.
    const stage = document.getElementById('demoStage');
    if (ownResult) stage?.setAttribute('role', 'main');
    else stage?.removeAttribute('role');
  }

  function renderStage() {
    const stage = document.getElementById('demoStage');
    const inner = document.getElementById('demoStageInner');
    const submitBtn = document.getElementById('demoRunBtn');
    if (!stage || !inner) return;
    if (document.documentElement.dataset.museMode === 'account_own') {
      stage.hidden = true;
      submitBtn?.classList?.remove('is-secondary');
      syncSamplePage();
      return;
    }

    // One filled button per view: once the preview opens with "Save my post",
    // demote "Read my pages" to outlined.
    submitBtn?.classList?.toggle('is-secondary', Boolean(lastScan && !scanBusy));

    inner.textContent = '';
    syncSamplePage();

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
      inner.appendChild(buildPreviewCard());
      if (!lastScan.manual && !lastScan.blocked) inner.appendChild(buildStep1Card(lastScan));
      if (!showSampleDossier) inner.appendChild(buildSampleRow());
      refreshPreview();
    }
    if (showSampleDossier) {
      inner.appendChild(buildSampleDossier());
    }
  }

  // After a refused or failed scan the visitor can still name one offer in their own words.
  function describeButton() {
    let btn = document.getElementById('demoDescribeOfferBtn');
    if (btn) return btn;
    const errEl = document.getElementById('demoEntryError');
    if (!errEl || !errEl.parentNode) return null;
    btn = el(
      'button',
      { type: 'button', class: 'demo-btn-text', id: 'demoDescribeOfferBtn', hidden: true },
      'Describe one offer instead'
    );
    btn.addEventListener('click', () => {
      btn.hidden = true;
      lastScan = { manual: true };
      selectedKind = '';
      initPreview(lastScan);
      renderStage();
      document.getElementById('demoPreviewCard')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
      document.getElementById('demoOfferTitle')?.focus();
    });
    errEl.parentNode.insertBefore(btn, errEl.nextSibling);
    return btn;
  }

  async function runStep1Scan(rawUrl) {
    const errEl = document.getElementById('demoEntryError');
    const submitBtn = document.getElementById('demoRunBtn');
    const describe = describeButton();
    if (errEl) {
      errEl.textContent = '';
      errEl.hidden = true;
    }
    if (describe) describe.hidden = true;

    const url = normalizeWebsiteInput(rawUrl);
    if (!url) {
      if (errEl) {
        errEl.textContent = 'Paste a website or shop link (for example yourshop.com) to read your public pages.';
        errEl.hidden = false;
      }
      return;
    }

    if (scanBusy) return;
    selectedKind = '';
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
        if (describe) describe.hidden = false;
        return;
      }

      lastScan = data;
      showSampleDossier = false;
      samplePageAsked = false;
      initPreview(data);
      saveScanHandoff({
        websiteUrl: data.website_url || url,
        creatorKind: activeKind() || null,
      });
      trackSafe('demo_completed', 'scan', data.creator_kind || 'auto');
    } catch (_) {
      lastScan = null;
      if (errEl) {
        errEl.textContent = 'We could not reach the server to read your pages right now. Please try again.';
        errEl.hidden = false;
      }
      if (describe) describe.hidden = false;
    } finally {
      scanBusy = false;
      if (submitBtn) submitBtn.disabled = false;
      renderStage();
      if (lastScan) {
        document.getElementById('demoPreviewCard')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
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

    // "Explore the free demo" points at the sample shop: bring it back before the jump.
    document.addEventListener('click', (ev) => {
      if (document.documentElement.dataset.guestResult && ev.target.closest?.('a[href="#journey"]')) {
        samplePageAsked = true;
        syncSamplePage();
      }
    });
    window.addEventListener('resize', () => fitOpening(document.getElementById('demoPreviewOpening')));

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
