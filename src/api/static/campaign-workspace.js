'use strict';
/**
 * Market & Campaign Workspace (/profile#competitors and /profile#campaigns).
 *
 * Contract: docs/launch/CAMPAIGN_CONTRACT_DEC09.md.
 * Rules:
 * - Zero model calls, zero run debits, zero crawls on view or switch.
 * - Text-only rendering (.textContent) for all untrusted fields; link only http(s) URLs.
 * - Observation (page + date) stays separate from inference (our reading); missing = unknown.
 * - Every write sends X-Muse-Owner, expected_owner and expected_version; 409 with server_version
 *   keeps both versions and offers retry (reusing request_id on create) or keeping server state.
 * - DELETE /api/v1/campaigns/{id}/destinations/{dst} sends JSON body with expected_owner & expected_version.
 * - Unknown destination kind renders as "Other"; unknown eligibility renders as "unknown".
 * - 404 from a missing route is treated calmly as "not available yet", never an error.
 * - Strict async sequence + owner guard prevents any stale response rendering after account switch.
 * - Copy says "we", never "Muse"; no em dashes; no invented numbers.
 */
(() => {
  const CHANNEL_LABELS = {
    instagram: 'Instagram',
    facebook: 'Facebook',
    x: 'X',
    tiktok: 'TikTok',
    linkedin: 'LinkedIn',
    email: 'Newsletter',
    pinterest: 'Pinterest',
    google_business: 'Google Business Profile',
  };

  const CHANNEL_ORDER = [
    'instagram',
    'facebook',
    'x',
    'tiktok',
    'linkedin',
    'email',
    'pinterest',
    'google_business',
  ];

  const GOAL_LABELS = {
    sales: 'Sales',
    leads: 'Inquiries and leads',
    audience: 'Grow audience',
    readers: 'More readers',
    subscribers: 'Subscribers',
    sponsors: 'Sponsors',
    local: 'Local visits',
  };

  const DESTINATION_KIND_LABELS = {
    community: 'Community',
    event: 'Event',
    publication: 'Publication',
    marketplace: 'Marketplace',
    other: 'Other',
  };

  const ELIGIBILITY_LABELS = {
    unknown: 'Eligibility: unknown',
    allowed: 'Eligibility: allowed',
    not_allowed: 'Eligibility: not allowed',
  };

  const CHECK_STATUS_LABELS = {
    changed: 'new or updated pages spotted',
    unchanged: 'no changes',
    baseline: 'baseline saved',
  };

  const BLOCK_REASON_MESSAGES = {
    runs_used:
      'Your runs are used for now. You can still edit saved drafts or write your own for free.',
    budget:
      'Today is at its free setup limit. You can still edit saved drafts or write your own for free.',
  };

  const SKIP_REASON_OPTIONS = [
    { key: 'not_my_voice', label: 'Not my voice' },
    { key: 'not_true', label: 'Not true for me' },
    { key: 'wrong_audience', label: 'Wrong audience' },
    { key: 'no_time', label: 'No time right now' },
    { key: 'other', label: 'Other' },
  ];

  const SKIP_REASON_LABELS = Object.fromEntries(SKIP_REASON_OPTIONS.map((o) => [o.key, o.label]));

  const POST_EVIDENCE_LABELS = {
    fact: 'From your page',
    buyer_search: 'Buyer search',
    competitor: 'Similar business',
    audience: 'Our reading',
  };

  const EVIDENCE_KIND_PRIORITY = { fact: 0, buyer_search: 1, competitor: 2, audience: 3 };

  const CMP_ID_RE = /^cmp_[0-9a-f]{12}$/;

  let loadSeq = 0;
  let activeOwner = null;
  let workspaceDoc = null;
  let workspaceVersion = 0;
  let businessName = '';
  let researchLive = false;

  let marketData = null;
  let marketUnavailable = false;
  let marketError = '';
  let marketStatusMsg = '';
  let marketStatusIsError = false;

  let campaignViews = [];
  let campaignsUnavailable = false;
  let campaignsError = '';
  let campaignsStatusMsg = '';
  let campaignsStatusIsError = false;
  let selectedCampaignId = '';

  let pendingCreateRequests = new Map(); // audience_id -> request_id (reused on retry)
  let marketConflict = null;
  let campaignConflict = null; // { campaignId, label, detail, previousVersion, serverVersion, retryFn }
  let openSettingsFor = '';
  let openDestFormFor = '';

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

  function safeHttpUrl(raw) {
    const text = typeof raw === 'string' ? raw.trim() : '';
    if (!text || text.length > 500 || /[\x00-\x20\x7f]/.test(text)) return '';
    try {
      const parsed = new URL(text);
      if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') return '';
      if (parsed.username || parsed.password) return '';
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

  function shortHostPath(url) {
    try {
      const parsed = new URL(url);
      const host = parsed.hostname.replace(/^www\./i, '');
      const path = parsed.pathname && parsed.pathname !== '/' ? parsed.pathname.replace(/\/+$/, '') : '';
      const full = path ? `${host}${path}` : host;
      return full.length > 42 ? `${full.slice(0, 39)}...` : full;
    } catch (_) {
      return shortHost(url);
    }
  }

  function structureFollowsWords(post) {
    if (!post || typeof post !== 'object') return false;
    const sName = String(post.structure_name || '').trim();
    if (!sName || post.cell_match === 'none') return false;
    const asks = Array.isArray(post.structure_asks) ? post.structure_asks.filter(Boolean) : [];
    const steps = asks.length
      ? asks
      : Array.isArray(post.structure_steps)
      ? post.structure_steps.filter(Boolean)
      : [];
    const fillable = steps.length > 1 ? steps.length - 1 : steps.length;
    const lineSources = Array.isArray(post.line_sources) ? post.line_sources.filter(Boolean) : [];
    if (lineSources.length) {
      const realStepSources = lineSources.filter(
        (s) => s === 'suggestion' || s === 'own_words' || s === 'ask'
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

  function renderPostEvidenceItems(items) {
    const valid = (Array.isArray(items) ? items : [])
      .filter((item) => item && typeof item === 'object' && typeof item.text === 'string' && item.text.trim())
      .map((item, idx) => ({ item, idx }))
      .sort((a, b) => {
        const pa = EVIDENCE_KIND_PRIORITY[a.item.kind] ?? 9;
        const pb = EVIDENCE_KIND_PRIORITY[b.item.kind] ?? 9;
        return pa !== pb ? pa - pb : a.idx - b.idx;
      })
      .map((entry) => entry.item);
    if (!valid.length) return null;

    const buildList = (slice, attrs = {}) => {
      const ul = el('ul', { class: 'cw-post-evidence-list', ...attrs });
      slice.forEach((item) => {
        const kind = String(item.kind || '').trim();
        const text = String(item.text || '').trim();
        const li = el('li', {
          class: 'cw-post-evidence-item',
          'data-post-evidence-kind': kind || 'note',
        });
        li.appendChild(
          el('span', { class: 'cw-post-evidence-tag' }, POST_EVIDENCE_LABELS[kind] || 'Saved note')
        );
        li.appendChild(el('span', { class: 'cw-post-evidence-text' }, text));
        const safeUrl = safeHttpUrl(item.source_url || '');
        if (safeUrl) {
          li.appendChild(
            el(
              'a',
              {
                class: 'cw-link cw-post-evidence-link',
                href: safeUrl,
                target: '_blank',
                rel: 'noopener noreferrer',
              },
              shortHostPath(safeUrl)
            )
          );
        }
        ul.appendChild(li);
      });
      return ul;
    };

    const wrap = el('div', { class: 'cw-post-evidence-wrap', 'data-campaign-post-evidence': '' });
    wrap.appendChild(buildList(valid.slice(0, 4)));
    if (valid.length > 4) {
      const more = el('details', { class: 'cw-post-evidence-more' });
      more.appendChild(el('summary', {}, `More evidence (${valid.length - 4})`));
      more.appendChild(buildList(valid.slice(4)));
      wrap.appendChild(more);
    }
    return wrap;
  }

  const EVIDENCE_CHANNEL_LABELS = {
    ...CHANNEL_LABELS,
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
      parts.push(`${result.orders} ${result.orders === 1 ? 'order' : 'orders'}`);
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

  function evidenceChannelLabel(ch) {
    if (typeof ch !== 'string') return '';
    const trimmed = ch.trim();
    if (!trimmed) return '';
    const key = trimmed.toLowerCase();
    if (key === 'other') return '';
    return Object.prototype.hasOwnProperty.call(EVIDENCE_CHANNEL_LABELS, key)
      ? EVIDENCE_CHANNEL_LABELS[key]
      : trimmed;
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
    const full = `${base}${trimmed}`;
    if (full.length <= 500 && !safeHttpUrl(full)) return '';
    try {
      const u = new URL(full);
      if ((u.protocol !== 'http:' && u.protocol !== 'https:') || u.username || u.password) return '';
      if (u.origin !== base || u.pathname !== '/progress') return '';
      return `${u.pathname}${u.search}${u.hash}`;
    } catch (_) {
      return '';
    }
  }

  function renderCampaignLastResult(view) {
    const campaignId = String(view?.campaign?.id || '');
    const box = el('div', {
      class: 'cw-last-result',
      'data-campaign-evidence': campaignId,
    });
    const result =
      view?.last_result && typeof view.last_result === 'object' ? view.last_result : null;
    if (result) {
      const { title, tail } = buildLastResultParts(result);
      const p = el('p', {
        class: 'cw-last-result-line',
        'data-evidence-last-result': '',
      });
      p.appendChild(el('span', {}, 'Last result: '));
      p.appendChild(
        el(
          'span',
          {
            class: 'cw-last-result-title',
            'data-evidence-result-title': '',
            title,
          },
          title
        )
      );
      p.appendChild(el('span', {}, tail));
      box.appendChild(p);
    } else {
      const row = el('div', {
        class: 'cw-last-result-empty',
        'data-evidence-no-result': '',
      });
      row.appendChild(
        el('span', { class: 'cw-last-result-line is-empty' }, 'No result logged yet')
      );
      const logHref = safeLogHref(view?.log_href);
      if (logHref) {
        row.appendChild(
          el(
            'a',
            {
              class: 'cw-link cw-evidence-log-link',
              href: logHref,
              'data-evidence-log-link': '',
            },
            'Log how it did'
          )
        );
      }
      box.appendChild(row);
    }
    return box;
  }

  const NEXT_CHANGE_KINDS = new Set([
    'finish_post',
    'wait',
    'measure_next_time',
    'change_opening',
    'check_path',
    'repeat_with_one_change',
  ]);

  // Attribution can depend on an older draft with the same title. Only the
  // server can say which post is still open or which result is safe to edit.
  function postResultAction(view, pid) {
    const actions = view.result_actions;
    if (!pid || !actions || !Object.hasOwn(actions, pid)) return null;
    const action = actions[pid];
    if (action?.kind === 'recorded') return { logged: true, href: '' };
    if (action?.kind !== 'log' && action?.kind !== 'update') return null;
    const href = safeLogHref(action.href);
    if (!href) return null;
    const query = new URL(href, location.origin).searchParams;
    if (query.getAll('post').length !== 1 || query.get('post') !== pid
        || query.getAll('campaign').length > 1
        || (query.has('campaign') && query.get('campaign') !== view.campaign.id)
        || query.has('result') || query.has('from')) return null;
    return { logged: action.kind === 'update', href };
  }

  function addResultAction(container, action, attr, pid) {
    if (!action?.href) return;
    container.appendChild(el('a', {
      class: 'pf-btn pf-btn-quiet pf-btn-sm',
      href: action.href,
      [attr]: pid,
    }, action.logged ? 'Update result' : 'Log how it did'));
  }

  function renderCampaignNextChange(view) {
    const nc = view?.next_change;
    if (!nc || typeof nc !== 'object' || !NEXT_CHANGE_KINDS.has(nc.kind)) return null;
    const campaignId = String(view?.campaign?.id || '');
    const box = el('div', {
      class: 'cw-next-change',
      'data-campaign-next-change': campaignId,
      'data-next-change-kind': nc.kind,
    });
    box.appendChild(el('p', { class: 'cw-next-change-label' }, 'Next change'));
    if (typeof nc.why === 'string' && nc.why.trim()) {
      box.appendChild(
        el('p', { class: 'cw-next-change-why', 'data-next-change-why': '' }, nc.why.trim())
      );
    }
    const facts = el('div', { class: 'cw-next-change-facts' });
    if (typeof nc.keep === 'string' && nc.keep.trim()) {
      const keepP = el('p', { class: 'cw-kv', 'data-next-change-keep': '' });
      keepP.appendChild(el('strong', {}, 'Keep: '));
      keepP.appendChild(document.createTextNode(nc.keep.trim()));
      facts.appendChild(keepP);
    }
    if (typeof nc.change === 'string' && nc.change.trim()) {
      const changeP = el('p', { class: 'cw-kv', 'data-next-change-change': '' });
      changeP.appendChild(el('strong', {}, 'Change: '));
      changeP.appendChild(document.createTextNode(nc.change.trim()));
      facts.appendChild(changeP);
    }
    // Only `wait` has a review date; never show `check_after` on any other kind.
    const checkDate = nc.kind === 'wait' ? shortDate(nc.check_after) : '';
    if (checkDate) {
      const checkP = el('p', { class: 'cw-kv', 'data-next-change-check-after': '' });
      checkP.appendChild(el('strong', {}, 'Check again: '));
      checkP.appendChild(document.createTextNode(checkDate));
      facts.appendChild(checkP);
    }
    if (facts.children.length) box.appendChild(facts);

    if (nc.kind === 'measure_next_time') {
      const logHref = safeLogHref(view.recheck_href ?? view.log_href);
      if (logHref) {
        box.appendChild(
          el(
            'a',
            {
              class: 'cw-link cw-next-change-log-link',
              href: logHref,
              'data-next-change-log-link': '',
            },
            'Log how it did'
          )
        );
      }
    }
    return box;
  }

  function renderChannelHistory(view) {
    const history = view.channel_history;
    if (view.campaign.status !== 'active' || view.needs_review || !history) return null;
    const { metric, window_days: days, rows } = history;
    // The goal words Results uses (progress.html): an author's orders are copies sold.
    const books = workspaceDoc?.onboarding?.creator_kind === 'books';
    const labels = {
      orders: books ? 'Copies sold' : 'Orders',
      signups: 'New subscribers',
      inquiries: 'Inquiries',
    };
    if (!Object.hasOwn(labels, metric) || !Number.isSafeInteger(days) || days < 1) return null;
    if (!Array.isArray(rows) || !rows.length) return null;

    const box = el('div', {
      class: 'cw-channel-history',
      'data-channel-history': view.campaign.id,
    });
    const table = el('table');
    table.createCaption().textContent = `This offer and audience · Last ${days} days`;
    const header = table.createTHead().insertRow();
    for (const label of ['Channel', labels[metric], 'Posts counted']) {
      header.appendChild(el('th', { scope: 'col' }, label));
    }
    const body = table.createTBody();
    let incomplete = false;
    const followups = [];
    for (const item of rows) {
      if (!item || !CHANNEL_ORDER.includes(item.channel)) return null;
      const { channel, posted, measured, total } = item;
      if (!Number.isSafeInteger(posted) || posted < 1) return null;
      if (!Number.isSafeInteger(measured) || measured < 0 || measured > posted) return null;
      if (measured > 0 && (!Number.isSafeInteger(total) || total < 0)) return null;
      if (measured < posted) {
        incomplete = true;
        const pid = view.channel_followups?.[channel];
        const action = postResultAction(view, pid);
        if (action?.href && new URL(action.href, location.origin).searchParams.get('channel') === channel) {
          const link = el('a', {
            class: 'cw-link cw-next-change-log-link',
            href: action.href,
            'data-channel-followup': channel,
          }, 'Record ' + labels[metric].toLowerCase() + ' for ' + channelLabel(channel));
          const line = el('div');
          line.appendChild(link);
          followups.push(line);
        }
      }
      const row = body.insertRow();
      row.appendChild(el('th', { scope: 'row' }, channelLabel(channel)));
      row.insertCell().textContent = measured ? total.toLocaleString('en-US') : 'Not counted';
      row.insertCell().textContent = `${measured} of ${posted}`;
    }
    box.appendChild(table);
    if (incomplete) {
      box.appendChild(el('p', {}, 'Totals include only the posts you counted.'));
      for (const link of followups) box.appendChild(link);
    } else if (rows.length > 1) {
      box.appendChild(el('p', {}, 'Compare the same number of posts per channel and give each post the same time to reach people.'));
    }
    return box;
  }

  function channelLabel(ch) {
    const key = String(ch || '').trim().toLowerCase();
    return CHANNEL_LABELS[key] || (key ? key : 'Instagram');
  }

  function destinationKindLabel(kind) {
    const key = String(kind || '').trim().toLowerCase();
    return Object.prototype.hasOwnProperty.call(DESTINATION_KIND_LABELS, key)
      ? DESTINATION_KIND_LABELS[key]
      : 'Other';
  }

  function eligibilityLabel(elig) {
    const key = String(elig || '').trim().toLowerCase();
    return Object.prototype.hasOwnProperty.call(ELIGIBILITY_LABELS, key)
      ? ELIGIBILITY_LABELS[key]
      : 'Eligibility: unknown';
  }

  function currentSnapshotOwner() {
    return window.museAccount?.getSnapshot?.()?.user?.id || null;
  }

  function isSameActiveOwner(ownerAtStart) {
    if (!ownerAtStart) return false;
    if (activeOwner !== ownerAtStart) return false;
    const snapOwner = currentSnapshotOwner();
    if (snapOwner && snapOwner !== ownerAtStart) return false;
    if (window.museModes?.isSampleMode?.()) return false;
    return true;
  }

  function readRequestedCampaignId() {
    try {
      const raw = new URLSearchParams(location.search).get('campaign') || '';
      return CMP_ID_RE.test(raw) ? raw : '';
    } catch (_) {
      return '';
    }
  }

  function readCopiedMap(owner) {
    if (!owner) return {};
    try {
      const raw = localStorage.getItem(`muse.postCopied.v1:${encodeURIComponent(owner)}`);
      const parsed = raw ? JSON.parse(raw) : {};
      return parsed && typeof parsed === 'object' ? parsed : {};
    } catch (_) {
      return {};
    }
  }

  function publishVersion(version) {
    const v = Number(version);
    if (!activeOwner || !Number.isFinite(v) || v <= 0) return;
    if (v > workspaceVersion) workspaceVersion = v;
    window.dispatchEvent(
      new CustomEvent('muse:workspace-version', {
        detail: { owner: activeOwner, version: workspaceVersion },
      })
    );
  }

  function makeRequestId(prefix = 'req') {
    let rand = '';
    try {
      const bytes = new Uint8Array(6);
      crypto.getRandomValues(bytes);
      rand = Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('');
    } catch (_) {
      rand = Math.random().toString(16).slice(2, 14).padEnd(12, '0');
    }
    return `${prefix}_${Date.now().toString(36)}_${rand}`.slice(0, 64);
  }

  function requestIdForAudience(audienceId) {
    if (!pendingCreateRequests.has(audienceId)) {
      pendingCreateRequests.set(audienceId, makeRequestId('cmp'));
    }
    return pendingCreateRequests.get(audienceId);
  }

  // Carry the campaign id on every editor handoff link so Create keeps campaign context,
  // Return-to-campaign, and Results continuity intact.
  function buildEditorHandoffHref(rawHref, campaignId) {
    const fallback = campaignId
      ? `/today?from=campaign&campaign=${encodeURIComponent(campaignId)}`
      : '/today';
    const base = typeof rawHref === 'string' && rawHref.startsWith('/today') ? rawHref : fallback;
    if (!campaignId || !CMP_ID_RE.test(campaignId)) return base;
    try {
      const u = new URL(base, window.location.origin);
      u.searchParams.set('campaign', campaignId);
      return `${u.pathname}${u.search}${u.hash}`;
    } catch (_) {
      return base;
    }
  }

  function buildLogResultHref(post, campaign, serverHref = '') {
    if (typeof serverHref === 'string' && serverHref.startsWith('/progress')) {
      try {
        const u = new URL(serverHref, window.location.origin);
        if (campaign?.id && !u.searchParams.get('campaign')) {
          u.searchParams.set('campaign', campaign.id);
        }
        if (post?.id && !u.searchParams.get('post')) {
          u.searchParams.set('post', String(post.id));
        }
        return `${u.pathname}${u.search}${u.hash}`;
      } catch (_) {
        return serverHref;
      }
    }
    const title = String(post?.offer_ref || post?.hook || campaign?.offer_ref || 'Your post')
      .trim()
      .slice(0, 80);
    const ch = String(post?.channel || campaign?.channel || '').trim().toLowerCase();
    const params = new URLSearchParams({ title, channel: ch });
    if (post?.id) params.set('post', String(post.id));
    if (campaign?.id) params.set('campaign', campaign.id);
    return `/progress?${params.toString()}`;
  }

  function allResearchPosts(doc) {
    const research = doc?.preferences?.profile_meta?.research;
    if (!research || typeof research !== 'object') return [];
    const current = Array.isArray(research.first_posts) ? research.first_posts : [];
    const past = Array.isArray(research.past_posts) ? research.past_posts : [];
    const seen = new Set();
    const combined = [];
    for (const p of current) {
      if (p && typeof p === 'object' && p.id && !seen.has(String(p.id))) {
        seen.add(String(p.id));
        combined.push({ ...p, _fromPast: false });
      }
    }
    for (const p of past) {
      if (p && typeof p === 'object' && p.id && !seen.has(String(p.id))) {
        seen.add(String(p.id));
        combined.push({ ...p, _fromPast: true });
      }
    }
    return combined;
  }

  // Matches server `service.campaign_drafts`: stored draft_ids first, then any later first post
  // for this audience (including retained history in research.past_posts), up to 12.
  function draftsForCampaign(campaign, doc) {
    const posts = allResearchPosts(doc);
    const byId = new Map(posts.map((p) => [String(p.id), p]));
    const list = [];
    const seen = new Set();
    const ids = Array.isArray(campaign?.draft_ids) ? campaign.draft_ids : [];
    for (const pid of ids) {
      const key = String(pid || '');
      if (key && byId.has(key) && !seen.has(key)) {
        list.push(byId.get(key));
        seen.add(key);
      }
    }
    for (const post of posts) {
      const key = String(post.id || '');
      if (key && !seen.has(key) && String(post.audience_id || '') === String(campaign?.audience_id || '')) {
        list.push(post);
        seen.add(key);
      }
    }
    return list.slice(0, 12);
  }

  function audienceInfoFor(audienceId) {
    const opps = Array.isArray(marketData?.opportunities) ? marketData.opportunities : [];
    const fromOpp = opps.find((o) => o && o.audience_id === audienceId);
    if (fromOpp) return fromOpp;
    const rawAuds = workspaceDoc?.preferences?.profile_meta?.research?.audiences;
    if (Array.isArray(rawAuds)) {
      return rawAuds.find((a) => a && a.id === audienceId) || null;
    }
    return null;
  }

  function publishStageContextFromState() {
    if (!activeOwner || !isSameActiveOwner(activeOwner)) return;
    let chosenView = null;
    if (selectedCampaignId) {
      chosenView = campaignViews.find((v) => v?.campaign?.id === selectedCampaignId) || null;
    }
    if (!chosenView) {
      chosenView =
        campaignViews.find((v) => v?.campaign?.status === 'active') || campaignViews[0] || null;
    }
    const cmp = chosenView?.campaign || null;
    let postHref = '';
    let resultHref = '';
    if (cmp) {
      const na = chosenView?.next_action;
      if (na && (na.kind === 'finish_draft' || na.kind === 'add_photo' || na.kind === 'prepare_draft' || na.kind === 'next_post')) {
        postHref = buildEditorHandoffHref(na.href, cmp.id);
      } else {
        const drafts = draftsForCampaign(cmp, workspaceDoc);
        postHref = drafts[0]
          ? buildEditorHandoffHref(`/today?from=setup&post=${encodeURIComponent(drafts[0].id)}`, cmp.id)
          : buildEditorHandoffHref('', cmp.id);
      }
      resultHref =
        na?.kind === 'log_result' && na.href
          ? buildLogResultHref(null, cmp, na.href)
          : `/progress?campaign=${encodeURIComponent(cmp.id)}`;
    }
    window.museShell?.setStageContext?.({
      ownerId: activeOwner,
      businessName: businessName || String(workspaceDoc?.onboarding?.business_name || '').trim(),
      campaignId: cmp?.id || '',
      campaignName: cmp?.audience_name || '',
      campaignChannel: cmp?.channel || '',
      postHref,
      resultHref,
    });
  }

  function syncMarketOpportunityCampaignLinks() {
    if (!marketData || !Array.isArray(marketData.opportunities)) return;
    const activeByAudience = new Map();
    for (const v of campaignViews) {
      const c = v?.campaign;
      if (c && c.status === 'active' && !activeByAudience.has(c.audience_id)) {
        activeByAudience.set(c.audience_id, c.id);
      }
    }
    marketData.opportunities.forEach((opp) => {
      if (opp && opp.audience_id) {
        opp.campaign_id = activeByAudience.get(opp.audience_id) || null;
      }
    });
  }

  function replaceOrInsertCampaignView(view) {
    const id = view?.campaign?.id;
    if (!id) return;
    const idx = campaignViews.findIndex((v) => v?.campaign?.id === id);
    if (idx >= 0) campaignViews[idx] = view;
    else campaignViews.push(view);
    if (workspaceDoc && typeof workspaceDoc === 'object') {
      const raw = Array.isArray(workspaceDoc.campaigns) ? [...workspaceDoc.campaigns] : [];
      const rawIdx = raw.findIndex((c) => c && c.id === id);
      if (rawIdx >= 0) raw[rawIdx] = view.campaign;
      else raw.push(view.campaign);
      workspaceDoc.campaigns = raw;
    }
    syncMarketOpportunityCampaignLinks();
  }

  function renderObservedNode(observed, fallbackLabel = 'unknown') {
    const p = el('p', { class: 'cw-kv' });
    const src = safeHttpUrl(observed?.source_url || '');
    const when = shortDate(observed?.checked_at || '');
    p.appendChild(el('strong', {}, 'Observed: '));
    if (src && when) {
      p.appendChild(
        el(
          'a',
          { class: 'cw-link', href: src, target: '_blank', rel: 'noopener noreferrer' },
          shortHost(src)
        )
      );
      p.appendChild(document.createTextNode(` · ${when}`));
    } else if (src) {
      p.appendChild(
        el(
          'a',
          { class: 'cw-link', href: src, target: '_blank', rel: 'noopener noreferrer' },
          shortHost(src)
        )
      );
      p.appendChild(document.createTextNode(' · date unknown'));
    } else if (when) {
      p.appendChild(document.createTextNode(`source unknown · ${when}`));
    } else {
      p.appendChild(document.createTextNode(fallbackLabel));
    }
    return p;
  }

  async function reloadMarketAndCampaigns(ownerAtStart, guard) {
    try {
      const [mResp, cResp] = await Promise.all([
        fetch('/api/v1/market', {
          credentials: 'same-origin',
          cache: 'no-store',
          headers: { 'X-Muse-Owner': ownerAtStart },
        }),
        fetch('/api/v1/campaigns', {
          credentials: 'same-origin',
          cache: 'no-store',
          headers: { 'X-Muse-Owner': ownerAtStart },
        }),
      ]);
      if (!guard.isCurrent() || !isSameActiveOwner(ownerAtStart)) return;
      if (mResp.ok) {
        const mData = await mResp.json();
        if (!guard.isCurrent() || !isSameActiveOwner(ownerAtStart)) return;
        marketData = mData;
        if (typeof mData?.version === 'number') publishVersion(mData.version);
      }
      if (cResp.ok) {
        const cData = await cResp.json();
        if (!guard.isCurrent() || !isSameActiveOwner(ownerAtStart)) return;
        campaignViews = Array.isArray(cData?.campaigns) ? cData.campaigns : [];
        if (typeof cData?.version === 'number') publishVersion(cData.version);
      }
      syncMarketOpportunityCampaignLinks();
      publishStageContextFromState();
    } catch (_) {
      /* keep current state */
    }
  }

  function focusCampaignCard(campaignId, { scroll = true } = {}) {
    if (!campaignId || !CMP_ID_RE.test(campaignId)) return;
    selectedCampaignId = campaignId;
    publishStageContextFromState();
    renderCampaigns();
    if (!scroll) return;
    const card = document.querySelector(`.cw-campaign-card[data-campaign-id="${campaignId}"]`);
    const section = document.getElementById('campaigns');
    if (card) {
      card.scrollIntoView({ block: 'start' });
    } else if (section && !section.hidden) {
      section.scrollIntoView({ block: 'start' });
    }
  }

  // ---------- Mutations (always expected_owner + expected_version; 409 recovery) ----------

  async function useOpportunityIdea(opp, btn, overridePayload = null) {
    const ownerAtStart = activeOwner;
    if (!ownerAtStart || !isSameActiveOwner(ownerAtStart)) return;
    const guard = window.museModes?.bindAsyncGuard?.() || { isCurrent: () => true };
    const reqId = overridePayload?.request_id || requestIdForAudience(opp.audience_id);
    const payload = overridePayload
      ? { ...overridePayload, expected_owner: ownerAtStart, expected_version: workspaceVersion }
      : {
          audience_id: opp.audience_id,
          request_id: reqId,
          channel: opp.proposed?.channel || undefined,
          offer_ref: opp.proposed?.offer_ref || undefined,
          expected_owner: ownerAtStart,
          expected_version: workspaceVersion,
        };

    marketStatusMsg = '';
    marketStatusIsError = false;
    if (btn) {
      btn.disabled = true;
      btn.setAttribute('aria-busy', 'true');
    }
    try {
      const resp = await fetch('/api/v1/campaigns', {
        method: 'POST',
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json', 'X-Muse-Owner': ownerAtStart },
        body: JSON.stringify(payload),
      });
      if (!guard.isCurrent() || !isSameActiveOwner(ownerAtStart)) return;
      if (resp.status === 404) {
        marketStatusMsg =
          'Campaigns are not available yet. Your saved profile and market view still work.';
        marketStatusIsError = false;
        renderMarket();
        return;
      }
      const data = await resp.json().catch(() => ({}));
      if (!guard.isCurrent() || !isSameActiveOwner(ownerAtStart)) return;
      if (resp.status === 409 && typeof data?.server_version === 'number') {
        const prevVersion = workspaceVersion;
        publishVersion(data.server_version);
        marketConflict = {
          audienceId: opp.audience_id,
          audienceName: opp.name || 'this audience',
          payload,
          previousVersion: prevVersion,
          serverVersion: data.server_version,
          detail:
            typeof data?.detail === 'string'
              ? data.detail
              : 'Your workspace changed in another tab. Review the latest version before retrying.',
        };
        await reloadMarketAndCampaigns(ownerAtStart, guard);
        renderMarket();
        renderCampaigns();
        return;
      }
      if (!resp.ok) {
        marketStatusMsg =
          typeof data?.detail === 'string' && data.detail.trim()
            ? data.detail.trim()
            : 'We could not start that campaign right now. Try again.';
        marketStatusIsError = true;
        renderMarket();
        return;
      }
      pendingCreateRequests.delete(opp.audience_id);
      marketConflict = null;
      if (typeof data?.version === 'number') publishVersion(data.version);
      const createdView = data?.campaign || null;
      const createdCampaign = createdView?.campaign || null;
      if (createdView && createdCampaign?.id) {
        replaceOrInsertCampaignView(createdView);
        selectedCampaignId = createdCampaign.id;
        publishStageContextFromState();
      }
      marketStatusMsg = data?.created
        ? `Started a campaign for ${opp.name || 'this audience'}.`
        : `Opened your active campaign for ${opp.name || 'this audience'}.`;
      marketStatusIsError = false;
      renderMarket();
      renderCampaigns();
      if (createdCampaign?.id) {
        try {
          history.replaceState(
            history.state,
            '',
            `/profile?campaign=${encodeURIComponent(createdCampaign.id)}#campaigns`
          );
        } catch (_) {
          location.hash = '#campaigns';
        }
        focusCampaignCard(createdCampaign.id, { scroll: true });
      }
    } catch (_) {
      if (!guard.isCurrent() || !isSameActiveOwner(ownerAtStart)) return;
      marketStatusMsg = 'We could not reach the server to start that campaign. Try again.';
      marketStatusIsError = true;
      renderMarket();
    } finally {
      if (btn) {
        btn.disabled = false;
        btn.removeAttribute('aria-busy');
      }
    }
  }

  async function patchCampaign(campaign, changes, actionLabel, btn) {
    const ownerAtStart = activeOwner;
    if (!ownerAtStart || !isSameActiveOwner(ownerAtStart) || !campaign?.id) return;
    const guard = window.museModes?.bindAsyncGuard?.() || { isCurrent: () => true };
    const body = {
      ...changes,
      expected_owner: ownerAtStart,
      expected_version: workspaceVersion,
    };
    campaignsStatusMsg = '';
    campaignsStatusIsError = false;
    if (btn) {
      btn.disabled = true;
      btn.setAttribute('aria-busy', 'true');
    }
    try {
      const resp = await fetch(`/api/v1/campaigns/${encodeURIComponent(campaign.id)}`, {
        method: 'PATCH',
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json', 'X-Muse-Owner': ownerAtStart },
        body: JSON.stringify(body),
      });
      if (!guard.isCurrent() || !isSameActiveOwner(ownerAtStart)) return;
      if (resp.status === 404) {
        campaignsStatusMsg = 'Campaigns are not available yet. Reload and try again.';
        campaignsStatusIsError = false;
        renderCampaigns();
        return;
      }
      const data = await resp.json().catch(() => ({}));
      if (!guard.isCurrent() || !isSameActiveOwner(ownerAtStart)) return;
      if (resp.status === 409 && typeof data?.server_version === 'number') {
        const prevVersion = workspaceVersion;
        publishVersion(data.server_version);
        campaignConflict = {
          campaignId: campaign.id,
          label: `${actionLabel} on ${campaign.audience_name || 'this campaign'}`,
          previousVersion: prevVersion,
          serverVersion: data.server_version,
          detail:
            typeof data?.detail === 'string'
              ? data.detail
              : 'Your workspace changed in another tab.',
          retryFn: (retryBtn) => patchCampaign(campaign, changes, actionLabel, retryBtn),
        };
        await reloadMarketAndCampaigns(ownerAtStart, guard);
        renderMarket();
        renderCampaigns();
        return;
      }
      if (!resp.ok) {
        campaignsStatusMsg =
          typeof data?.detail === 'string' && data.detail.trim()
            ? data.detail.trim()
            : 'We could not update that campaign right now. Try again.';
        campaignsStatusIsError = true;
        renderCampaigns();
        return;
      }
      campaignConflict = null;
      if (typeof data?.version === 'number') publishVersion(data.version);
      if (data?.campaign) replaceOrInsertCampaignView(data.campaign);
      if (openSettingsFor === campaign.id) openSettingsFor = '';
      campaignsStatusMsg = `${actionLabel} saved for ${campaign.audience_name || 'your campaign'}.`;
      campaignsStatusIsError = false;
      publishStageContextFromState();
      renderMarket();
      renderCampaigns();
    } catch (_) {
      if (!guard.isCurrent() || !isSameActiveOwner(ownerAtStart)) return;
      campaignsStatusMsg = 'We could not reach the server to update that campaign. Try again.';
      campaignsStatusIsError = true;
      renderCampaigns();
    } finally {
      if (btn) {
        btn.disabled = false;
        btn.removeAttribute('aria-busy');
      }
    }
  }

  async function addDestination(campaign, formFields, btn, errNode) {
    const ownerAtStart = activeOwner;
    if (!ownerAtStart || !isSameActiveOwner(ownerAtStart) || !campaign?.id) return false;
    const guard = window.museModes?.bindAsyncGuard?.() || { isCurrent: () => true };
    const body = {
      url: String(formFields.url || '').trim(),
      kind: formFields.kind || 'other',
      name: String(formFields.name || '').trim(),
      fit_reason: String(formFields.fit_reason || '').trim(),
      how_to_take_part: String(formFields.how_to_take_part || '').trim(),
      eligibility: formFields.eligibility || 'unknown',
      expected_owner: ownerAtStart,
      expected_version: workspaceVersion,
    };
    if (errNode) {
      errNode.textContent = '';
      errNode.hidden = true;
    }
    if (btn) {
      btn.disabled = true;
      btn.setAttribute('aria-busy', 'true');
    }
    try {
      const resp = await fetch(`/api/v1/campaigns/${encodeURIComponent(campaign.id)}/destinations`, {
        method: 'POST',
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json', 'X-Muse-Owner': ownerAtStart },
        body: JSON.stringify(body),
      });
      if (!guard.isCurrent() || !isSameActiveOwner(ownerAtStart)) return false;
      const data = await resp.json().catch(() => ({}));
      if (!guard.isCurrent() || !isSameActiveOwner(ownerAtStart)) return false;
      if (resp.status === 409 && typeof data?.server_version === 'number') {
        const prevVersion = workspaceVersion;
        publishVersion(data.server_version);
        campaignConflict = {
          campaignId: campaign.id,
          label: `Add place (${body.name || body.url})`,
          previousVersion: prevVersion,
          serverVersion: data.server_version,
          detail:
            typeof data?.detail === 'string'
              ? data.detail
              : 'Your workspace changed in another tab.',
          retryFn: (retryBtn) => addDestination(campaign, formFields, retryBtn, null),
        };
        await reloadMarketAndCampaigns(ownerAtStart, guard);
        renderCampaigns();
        return false;
      }
      if (!resp.ok) {
        const detail =
          typeof data?.detail === 'string' && data.detail.trim()
            ? data.detail.trim()
            : 'Use a public web address, like example.com/events.';
        if (errNode) {
          errNode.textContent = detail;
          errNode.hidden = false;
        } else {
          campaignsStatusMsg = detail;
          campaignsStatusIsError = true;
          renderCampaigns();
        }
        return false;
      }
      campaignConflict = null;
      if (typeof data?.version === 'number') publishVersion(data.version);
      if (data?.campaign) replaceOrInsertCampaignView(data.campaign);
      openDestFormFor = '';
      campaignsStatusMsg = `Saved place to ${campaign.audience_name || 'your campaign'}.`;
      campaignsStatusIsError = false;
      renderCampaigns();
      return true;
    } catch (_) {
      if (!guard.isCurrent() || !isSameActiveOwner(ownerAtStart)) return false;
      const msg = 'We could not reach the server to save that place. Try again.';
      if (errNode) {
        errNode.textContent = msg;
        errNode.hidden = false;
      } else {
        campaignsStatusMsg = msg;
        campaignsStatusIsError = true;
        renderCampaigns();
      }
      return false;
    } finally {
      if (btn) {
        btn.disabled = false;
        btn.removeAttribute('aria-busy');
      }
    }
  }

  async function removeDestination(campaign, destination, btn) {
    const ownerAtStart = activeOwner;
    if (!ownerAtStart || !isSameActiveOwner(ownerAtStart) || !campaign?.id || !destination?.id) {
      return;
    }
    const guard = window.museModes?.bindAsyncGuard?.() || { isCurrent: () => true };
    campaignsStatusMsg = '';
    campaignsStatusIsError = false;
    if (btn) {
      btn.disabled = true;
      btn.setAttribute('aria-busy', 'true');
    }
    try {
      // Contract: DELETE /api/v1/campaigns/{id}/destinations/{dst} requires JSON body
      // with expected_owner and expected_version.
      const resp = await fetch(
        `/api/v1/campaigns/${encodeURIComponent(campaign.id)}/destinations/${encodeURIComponent(destination.id)}`,
        {
          method: 'DELETE',
          credentials: 'same-origin',
          headers: { 'Content-Type': 'application/json', 'X-Muse-Owner': ownerAtStart },
          body: JSON.stringify({
            expected_owner: ownerAtStart,
            expected_version: workspaceVersion,
          }),
        }
      );
      if (!guard.isCurrent() || !isSameActiveOwner(ownerAtStart)) return;
      const data = await resp.json().catch(() => ({}));
      if (!guard.isCurrent() || !isSameActiveOwner(ownerAtStart)) return;
      if (resp.status === 409 && typeof data?.server_version === 'number') {
        const prevVersion = workspaceVersion;
        publishVersion(data.server_version);
        campaignConflict = {
          campaignId: campaign.id,
          label: `Remove place (${destination.name || destination.url})`,
          previousVersion: prevVersion,
          serverVersion: data.server_version,
          detail:
            typeof data?.detail === 'string'
              ? data.detail
              : 'Your workspace changed in another tab.',
          retryFn: (retryBtn) => removeDestination(campaign, destination, retryBtn),
        };
        await reloadMarketAndCampaigns(ownerAtStart, guard);
        renderCampaigns();
        return;
      }
      if (!resp.ok) {
        campaignsStatusMsg =
          typeof data?.detail === 'string' && data.detail.trim()
            ? data.detail.trim()
            : 'We could not remove that place right now. Reload and try again.';
        campaignsStatusIsError = true;
        renderCampaigns();
        return;
      }
      campaignConflict = null;
      if (typeof data?.version === 'number') publishVersion(data.version);
      if (data?.campaign) replaceOrInsertCampaignView(data.campaign);
      campaignsStatusMsg = 'Removed that place from your campaign.';
      campaignsStatusIsError = false;
      renderCampaigns();
    } catch (_) {
      if (!guard.isCurrent() || !isSameActiveOwner(ownerAtStart)) return;
      campaignsStatusMsg = 'We could not reach the server to remove that place. Try again.';
      campaignsStatusIsError = true;
      renderCampaigns();
    } finally {
      if (btn) {
        btn.disabled = false;
        btn.removeAttribute('aria-busy');
      }
    }
  }

  async function bringBackCampaignPost(campaign, post, btn) {
    const ownerAtStart = activeOwner;
    if (!ownerAtStart || !isSameActiveOwner(ownerAtStart) || !campaign?.id || !post?.id) {
      return;
    }
    const guard = window.museModes?.bindAsyncGuard?.() || { isCurrent: () => true };
    campaignsStatusMsg = '';
    campaignsStatusIsError = false;
    if (btn) {
      btn.disabled = true;
      btn.setAttribute('aria-busy', 'true');
    }
    try {
      const resp = await fetch(
        `/api/v1/campaigns/${encodeURIComponent(campaign.id)}/posts/${encodeURIComponent(post.id)}`,
        {
          method: 'PATCH',
          credentials: 'same-origin',
          headers: { 'Content-Type': 'application/json', 'X-Muse-Owner': ownerAtStart },
          body: JSON.stringify({
            status: 'draft',
            expected_owner: ownerAtStart,
            expected_version: workspaceVersion,
          }),
        }
      );
      if (!guard.isCurrent() || !isSameActiveOwner(ownerAtStart)) return;
      const data = await resp.json().catch(() => ({}));
      if (!guard.isCurrent() || !isSameActiveOwner(ownerAtStart)) return;
      if (resp.status === 409 && typeof data?.server_version === 'number') {
        const prevVersion = workspaceVersion;
        publishVersion(data.server_version);
        campaignConflict = {
          campaignId: campaign.id,
          label: `Bring back post on ${campaign.audience_name || 'this campaign'}`,
          previousVersion: prevVersion,
          serverVersion: data.server_version,
          detail:
            typeof data?.detail === 'string'
              ? data.detail
              : 'Your workspace changed in another tab.',
          retryFn: (retryBtn) => bringBackCampaignPost(campaign, post, retryBtn),
        };
        await reloadMarketAndCampaigns(ownerAtStart, guard);
        renderCampaigns();
        return;
      }
      if (!resp.ok) {
        campaignsStatusMsg =
          typeof data?.detail === 'string' && data.detail.trim()
            ? data.detail.trim()
            : 'We could not bring that post back right now. Try again.';
        campaignsStatusIsError = true;
        renderCampaigns();
        return;
      }
      campaignConflict = null;
      if (typeof data?.version === 'number') publishVersion(data.version);
      await reloadMarketAndCampaigns(ownerAtStart, guard);
      if (!guard.isCurrent() || !isSameActiveOwner(ownerAtStart)) return;
      campaignsStatusMsg = 'Brought that post back to draft.';
      campaignsStatusIsError = false;
      renderCampaigns();
    } catch (_) {
      if (!guard.isCurrent() || !isSameActiveOwner(ownerAtStart)) return;
      campaignsStatusMsg = 'We could not reach the server to bring that post back. Try again.';
      campaignsStatusIsError = true;
      renderCampaigns();
    } finally {
      if (btn) {
        btn.disabled = false;
        btn.removeAttribute('aria-busy');
      }
    }
  }

  async function setCampaignPostSkipReason(campaign, post, reasonKey, btn) {
    const ownerAtStart = activeOwner;
    if (
      !ownerAtStart ||
      !isSameActiveOwner(ownerAtStart) ||
      !campaign?.id ||
      !post?.id ||
      !SKIP_REASON_LABELS[reasonKey]
    ) {
      return;
    }
    if (String(post.skip_reason || '').trim() === reasonKey) return;
    const guard = window.museModes?.bindAsyncGuard?.() || { isCurrent: () => true };
    campaignsStatusMsg = '';
    campaignsStatusIsError = false;
    if (btn) {
      btn.disabled = true;
      btn.setAttribute('aria-busy', 'true');
    }
    try {
      const resp = await fetch(
        `/api/v1/campaigns/${encodeURIComponent(campaign.id)}/posts/${encodeURIComponent(post.id)}`,
        {
          method: 'PATCH',
          credentials: 'same-origin',
          headers: { 'Content-Type': 'application/json', 'X-Muse-Owner': ownerAtStart },
          body: JSON.stringify({
            skip_reason: reasonKey,
            expected_owner: ownerAtStart,
            expected_version: workspaceVersion,
          }),
        }
      );
      if (!guard.isCurrent() || !isSameActiveOwner(ownerAtStart)) return;
      const data = await resp.json().catch(() => ({}));
      if (!guard.isCurrent() || !isSameActiveOwner(ownerAtStart)) return;
      if (resp.status === 409 && typeof data?.server_version === 'number') {
        const prevVersion = workspaceVersion;
        publishVersion(data.server_version);
        campaignConflict = {
          campaignId: campaign.id,
          label: `Save skip reason on ${campaign.audience_name || 'this campaign'}`,
          previousVersion: prevVersion,
          serverVersion: data.server_version,
          detail:
            typeof data?.detail === 'string'
              ? data.detail
              : 'Your workspace changed in another tab.',
          retryFn: (retryBtn) => setCampaignPostSkipReason(campaign, post, reasonKey, retryBtn),
        };
        await reloadMarketAndCampaigns(ownerAtStart, guard);
        renderCampaigns();
        return;
      }
      if (!resp.ok) {
        campaignsStatusMsg =
          typeof data?.detail === 'string' && data.detail.trim()
            ? data.detail.trim()
            : 'We could not save that skip reason right now. Try again.';
        campaignsStatusIsError = true;
        renderCampaigns();
        return;
      }
      campaignConflict = null;
      if (typeof data?.version === 'number') publishVersion(data.version);
      await reloadMarketAndCampaigns(ownerAtStart, guard);
      if (!guard.isCurrent() || !isSameActiveOwner(ownerAtStart)) return;
      campaignsStatusMsg = `Saved skip reason: ${SKIP_REASON_LABELS[reasonKey]}.`;
      campaignsStatusIsError = false;
      renderCampaigns();
    } catch (_) {
      if (!guard.isCurrent() || !isSameActiveOwner(ownerAtStart)) return;
      campaignsStatusMsg = 'We could not reach the server to save that skip reason. Try again.';
      campaignsStatusIsError = true;
      renderCampaigns();
    } finally {
      if (btn) {
        btn.disabled = false;
        btn.removeAttribute('aria-busy');
      }
    }
  }

  // ---------- Market Rendering ----------

  function renderMarket() {
    const mount = document.getElementById('pfMarketMount');
    if (!mount) return;
    mount.textContent = '';

    if (!activeOwner) {
      mount.hidden = true;
      return;
    }
    mount.hidden = false;

    const root = el('div', { class: 'cw-root', id: 'cwMarketRoot' });

    if (marketStatusMsg) {
      root.appendChild(
        el(
          'p',
          {
            class: `cw-status${marketStatusIsError ? ' is-error' : ''}`,
            id: 'cwMarketStatus',
            role: 'status',
            'aria-live': 'polite',
          },
          marketStatusMsg
        )
      );
    }

    if (marketConflict) {
      const cBox = el('div', { class: 'cw-conflict-box', id: 'cwMarketConflict', role: 'alert' });
      cBox.appendChild(el('strong', {}, 'Your workspace changed while you were working.'));
      cBox.appendChild(
        el(
          'p',
          { class: 'cw-kv' },
          `${marketConflict.detail} We loaded version ${marketConflict.serverVersion} (was ${marketConflict.previousVersion}) and kept your idea for ${marketConflict.audienceName}.`
        )
      );
      const cActs = el('div', { class: 'cw-conflict-actions' });
      const retryBtn = el(
        'button',
        { type: 'button', class: 'pf-btn pf-btn-primary pf-btn-sm', id: 'cwMarketConflictRetry' },
        'Retry my change'
      );
      retryBtn.addEventListener('click', () => {
        const opp = (marketData?.opportunities || []).find(
          (o) => o && o.audience_id === marketConflict.audienceId
        ) || { audience_id: marketConflict.audienceId, name: marketConflict.audienceName };
        useOpportunityIdea(opp, retryBtn, marketConflict.payload);
      });
      const keepBtn = el(
        'button',
        { type: 'button', class: 'pf-btn pf-btn-outline pf-btn-sm', id: 'cwMarketConflictKeep' },
        'Keep server version'
      );
      keepBtn.addEventListener('click', () => {
        pendingCreateRequests.delete(marketConflict.audienceId);
        marketConflict = null;
        renderMarket();
      });
      cActs.append(retryBtn, keepBtn);
      cBox.appendChild(cActs);
      root.appendChild(cBox);
    }

    if (marketUnavailable) {
      root.appendChild(
        el(
          'p',
          { class: 'cw-status', id: 'cwMarketUnavailable', role: 'status' },
          'Market view is not available yet. Your saved profile and watched sites still work below.'
        )
      );
      mount.appendChild(root);
      return;
    }

    if (marketError) {
      root.appendChild(
        el('p', { class: 'cw-status', id: 'cwMarketFallback', role: 'status' }, marketError)
      );
      mount.appendChild(root);
      return;
    }

    const offer = marketData?.offer || null;
    const searches = Array.isArray(marketData?.buyer_searches) ? marketData.buyer_searches : [];
    const comparisons = Array.isArray(marketData?.comparisons) ? marketData.comparisons : [];
    const opportunities = Array.isArray(marketData?.opportunities) ? marketData.opportunities : [];
    const researchDate = shortDate(marketData?.research_rev || '');
    const isMarketEmpty = !offer && !searches.length && !comparisons.length && !opportunities.length;
    const marketSub = document.getElementById('pfCompetitorsSub');
    if (marketSub) {
      marketSub.textContent =
        isMarketEmpty && !researchLive
          ? 'Watch similar sites below or open Create to write your next post.'
          : 'Your offer, what buyers search for, similar businesses, and ideas you can turn into a campaign.';
    }

    if (isMarketEmpty) {
      const empty = el('div', { class: 'pf-empty-box', id: 'cwMarketEmpty' });
      if (researchLive) {
        empty.appendChild(el('p', {}, 'We have not saved market research for your business yet.'));
        empty.appendChild(
          el(
            'a',
            { class: 'pf-btn pf-btn-outline', href: '/welcome?edit=1', 'data-empty-action': 'setup' },
            'Build my market view in setup'
          )
        );
      } else {
        empty.appendChild(
          el(
            'p',
            {},
            'Market research in setup is not turned on yet. You can write a post in Create or watch similar sites below.'
          )
        );
        empty.appendChild(
          el(
            'a',
            { class: 'pf-btn pf-btn-outline', href: '/today', 'data-empty-action': 'create' },
            'Open Create'
          )
        );
      }
      root.appendChild(empty);
      mount.appendChild(root);
      return;
    }

    if (offer || searches.length) {
      const summaryRow = el('div', { class: 'cw-summary-grid', id: 'cwMarketOfferRow' });
      if (offer && offer.title) {
        const offerCard = el('article', { class: 'cw-panel', id: 'cwMarketOfferCard' });
        offerCard.appendChild(el('p', { class: 'cw-panel-label' }, 'Your offer'));
        offerCard.appendChild(el('h3', { class: 'cw-panel-title' }, offer.title));
        const offerReading = String(
          offer.reading || workspaceDoc?.preferences?.profile_meta?.research?.offer?.reading || ''
        ).trim();
        if (offerReading && offerReading.toLowerCase() !== String(offer.title).trim().toLowerCase()) {
          const readP = el('p', { class: 'cw-kv cw-offer-reading', 'data-offer-reading': '' });
          readP.appendChild(el('strong', {}, 'Our reading: '));
          readP.appendChild(document.createTextNode(offerReading));
          offerCard.appendChild(readP);
        }
        const offerUrl = safeHttpUrl(offer.source_url || '');
        const obsLine = el('p', { class: 'cw-meta-line' });
        if (offerUrl && researchDate) {
          obsLine.appendChild(document.createTextNode('Observed on '));
          obsLine.appendChild(
            el(
              'a',
              { class: 'cw-link', href: offerUrl, target: '_blank', rel: 'noopener noreferrer' },
              shortHost(offerUrl)
            )
          );
          obsLine.appendChild(document.createTextNode(` · ${researchDate}`));
        } else if (offerUrl) {
          obsLine.appendChild(document.createTextNode('Observed on '));
          obsLine.appendChild(
            el(
              'a',
              { class: 'cw-link', href: offerUrl, target: '_blank', rel: 'noopener noreferrer' },
              shortHost(offerUrl)
            )
          );
          obsLine.appendChild(document.createTextNode(' · date unknown'));
        } else {
          obsLine.textContent = researchDate
            ? `Observed date: ${researchDate} · source unknown`
            : 'Observed source and date: unknown';
        }
        offerCard.appendChild(obsLine);

        const bullets = Array.isArray(offer.bullets) ? offer.bullets : [];
        if (bullets.length) {
          const ul = el('ul', { class: 'cw-list' });
          bullets.forEach((b) => {
            const text = String(b?.text || '').trim();
            if (!text) return;
            const li = el('li');
            li.appendChild(document.createTextNode(text));
            const bUrl = safeHttpUrl(b?.source_url || '');
            if (bUrl) {
              li.appendChild(document.createTextNode(' ('));
              li.appendChild(
                el(
                  'a',
                  { class: 'cw-link', href: bUrl, target: '_blank', rel: 'noopener noreferrer' },
                  shortHost(bUrl)
                )
              );
              li.appendChild(document.createTextNode(')'));
            }
            ul.appendChild(li);
          });
          if (ul.children.length) offerCard.appendChild(ul);
        }
        summaryRow.appendChild(offerCard);
      }

      if (searches.length) {
        const searchCard = el('article', { class: 'cw-panel', id: 'cwMarketSearchesCard' });
        searchCard.appendChild(el('p', { class: 'cw-panel-label' }, 'What buyers search for'));
        const ul = el('ul', { class: 'cw-search-list' });
        searches.forEach((item) => {
          const phrase = String(item?.phrase || '').trim();
          if (!phrase) return;
          const li = el('li', { class: 'cw-search-item' });
          li.appendChild(el('span', { class: 'cw-search-phrase' }, phrase));
          const why = String(item?.why || '').trim();
          if (why) li.appendChild(el('span', { class: 'cw-search-why' }, why));
          ul.appendChild(li);
        });
        if (ul.children.length) {
          searchCard.appendChild(ul);
          summaryRow.appendChild(searchCard);
        }
      }
      if (summaryRow.children.length) root.appendChild(summaryRow);
    }

    if (comparisons.length) {
      const compBlock = el('div', { class: 'cw-subblock', id: 'cwMarketComparisons' });
      const head = el('div', { class: 'cw-subhead' });
      head.appendChild(el('h3', {}, 'Similar businesses'));
      head.appendChild(
        el(
          'p',
          {},
          'Each comparison shows when it was checked, or unknown when no check is saved yet.'
        )
      );
      compBlock.appendChild(head);

      const grid = el('div', { class: 'cw-grid' });
      comparisons.forEach((comp) => {
        const card = el('article', { class: 'cw-comp-card', 'data-comparison-id': comp.id || '' });
        const top = el('div', { class: 'cw-card-top' });
        const title = el('h4', { class: 'cw-card-title' });
        const safeUrl = safeHttpUrl(comp.url || '');
        const displayName = String(
          comp.name || (safeUrl ? shortHost(safeUrl) : '') || 'Similar site'
        ).trim();
        if (safeUrl) {
          title.appendChild(
            el('a', { href: safeUrl, target: '_blank', rel: 'noopener noreferrer' }, displayName)
          );
        } else {
          title.textContent = displayName;
        }
        top.appendChild(title);

        const chkDate = shortDate(comp.checked_at || '');
        top.appendChild(
          el(
            'span',
            { class: `cw-pill${chkDate ? '' : ' is-muted'}` },
            chkDate ? `Checked ${chkDate}` : 'Check date: unknown'
          )
        );
        card.appendChild(top);

        if (comp.why_similar) {
          const whyP = el('p', { class: 'cw-kv' });
          whyP.appendChild(el('strong', {}, 'Why similar (our reading): '));
          whyP.appendChild(document.createTextNode(String(comp.why_similar)));
          card.appendChild(whyP);
        }

        const evBox = el('div', { class: 'cw-evidence-block' });
        evBox.appendChild(renderObservedNode(comp.observed, 'unknown'));
        const chkLine = el('p', { class: 'cw-kv' });
        chkLine.appendChild(el('strong', {}, 'Watchlist check: '));
        if (chkDate) {
          const statusLabel = CHECK_STATUS_LABELS[comp.check_status] || comp.check_status || 'checked';
          chkLine.appendChild(document.createTextNode(`${chkDate} (${statusLabel})`));
        } else {
          chkLine.appendChild(document.createTextNode('unknown'));
        }
        evBox.appendChild(chkLine);
        card.appendChild(evBox);

        grid.appendChild(card);
      });
      compBlock.appendChild(grid);
      root.appendChild(compBlock);
    }

    if (opportunities.length) {
      const oppBlock = el('div', { class: 'cw-subblock', id: 'cwMarketOpportunities' });
      const head = el('div', { class: 'cw-subhead' });
      head.appendChild(el('h3', {}, 'Opportunities'));
      head.appendChild(
        el(
          'p',
          {},
          'Choose an audience to turn into a campaign. We keep what we read on your pages separate from our reading of why it fits.'
        )
      );
      oppBlock.appendChild(head);

      const grid = el('div', { class: 'cw-grid' });
      opportunities.forEach((opp) => {
        const card = el('article', {
          class: 'cw-opp-card',
          'data-opportunity-id': opp.id || '',
          'data-audience-id': opp.audience_id || '',
        });
        const top = el('div', { class: 'cw-card-top' });
        top.appendChild(el('h4', { class: 'cw-card-title' }, String(opp.name || 'Audience')));
        top.appendChild(
          el(
            'span',
            { class: `cw-pill${opp.campaign_id ? '' : ' is-muted'}` },
            opp.campaign_id ? 'Active campaign' : 'Opportunity'
          )
        );
        card.appendChild(top);

        if (opp.what_to_make) {
          const makeP = el('p', { class: 'cw-kv' });
          makeP.appendChild(el('strong', {}, 'What to make: '));
          makeP.appendChild(document.createTextNode(String(opp.what_to_make)));
          card.appendChild(makeP);
        }

        if (opp.where_they_are) {
          const whereP = el('p', { class: 'cw-kv' });
          whereP.appendChild(el('strong', {}, 'Where they are: '));
          whereP.appendChild(document.createTextNode(String(opp.where_they_are)));
          card.appendChild(whereP);
        }

        const evBox = el('div', { class: 'cw-evidence-block' });
        evBox.appendChild(renderObservedNode(opp.observed, 'unknown'));
        const inferredText = String(opp.inferred || opp.why_they_buy || '').trim();
        const infP = el('p', { class: 'cw-kv' });
        infP.appendChild(el('strong', {}, 'Why it fits (our reading): '));
        infP.appendChild(document.createTextNode(inferredText || 'unknown'));
        evBox.appendChild(infP);

        const fitSigns = Array.isArray(opp.fit_signs) ? opp.fit_signs.filter(Boolean) : [];
        if (fitSigns.length) {
          const ul = el('ul', { class: 'cw-list' });
          fitSigns.slice(0, 4).forEach((sign) => {
            ul.appendChild(el('li', {}, String(sign)));
          });
          evBox.appendChild(ul);
        }
        card.appendChild(evBox);

        const proposedChannel = opp.proposed?.channel || '';
        const proposedOffer = opp.proposed?.offer_ref || offer?.title || '';
        const presetMain = workspaceDoc?.preferences?.profile_meta?.research?.presets?.main_channel;
        const proposedChannelGuess =
          typeof opp.proposed?.channel_guess === 'boolean'
            ? opp.proposed.channel_guess
            : Boolean(
                presetMain &&
                  String(presetMain.value || '').toLowerCase() ===
                    String(proposedChannel).toLowerCase() &&
                  (presetMain.guessed === true ||
                    presetMain.guess === true ||
                    !safeHttpUrl(presetMain.source_url || ''))
              );
        const propStrip = el('div', { class: 'cw-proposal-strip' });
        const chSpan = el('span', { class: 'cw-proposal-channel' });
        chSpan.appendChild(el('strong', {}, 'Proposed channel: '));
        chSpan.appendChild(document.createTextNode(channelLabel(proposedChannel)));
        if (proposedChannelGuess) {
          chSpan.appendChild(document.createTextNode(' '));
          chSpan.appendChild(
            el(
              'span',
              { class: 'cw-pill is-muted cw-guess-pill', 'data-channel-guess': 'true' },
              'Our reading'
            )
          );
        }
        propStrip.appendChild(chSpan);
        if (proposedOffer) {
          const offSpan = el('span');
          offSpan.appendChild(el('strong', {}, 'Offer: '));
          offSpan.appendChild(document.createTextNode(String(proposedOffer)));
          propStrip.appendChild(offSpan);
        }
        card.appendChild(propStrip);

        const actions = el('div', { class: 'cw-card-actions' });
        if (opp.campaign_id) {
          const openLink = el(
            'a',
            {
              class: 'pf-btn pf-btn-outline pf-btn-sm',
              href: `/profile?campaign=${encodeURIComponent(opp.campaign_id)}#campaigns`,
              'data-open-campaign': opp.campaign_id,
            },
            'Open campaign'
          );
          openLink.addEventListener('click', (ev) => {
            const target = document.getElementById('campaigns');
            if (target && !target.hidden) {
              ev.preventDefault();
              try {
                history.pushState(
                  history.state,
                  '',
                  `/profile?campaign=${encodeURIComponent(opp.campaign_id)}#campaigns`
                );
              } catch (_) {
                location.hash = '#campaigns';
              }
              focusCampaignCard(opp.campaign_id, { scroll: true });
            }
          });
          actions.appendChild(openLink);
        } else {
          const useBtn = el(
            'button',
            {
              type: 'button',
              class: 'pf-btn pf-btn-outline cw-btn-primary',
              'data-use-idea': opp.audience_id || '',
            },
            'Use this idea'
          );
          useBtn.addEventListener('click', () => useOpportunityIdea(opp, useBtn));
          actions.appendChild(useBtn);
        }
        card.appendChild(actions);
        grid.appendChild(card);
      });
      oppBlock.appendChild(grid);
      root.appendChild(oppBlock);
    }

    mount.appendChild(root);
  }

  // ---------- Campaigns & Destinations Rendering ----------

  function renderCampaignCard(view, copiedMap) {
    const campaign = view?.campaign;
    if (!campaign) return null;
    const na = view.next_action || { kind: 'none', label: '' };
    const blocked = (Array.isArray(view.blocked_by) ? view.blocked_by : []).filter(
      (reason) => reason && reason !== 'research_off'
    );
    const aud = audienceInfoFor(campaign.audience_id);
    const isSelected = selectedCampaignId === campaign.id;
    const isInactive = campaign.status !== 'active';

    const card = el('article', {
      class: `cw-campaign-card${isSelected ? ' is-selected' : ''}${isInactive ? ' is-inactive' : ''}`,
      id: `campaign-${campaign.id}`,
      'data-campaign-id': campaign.id,
      'data-campaign-status': campaign.status,
      'data-campaign-channel': campaign.channel,
    });

    // Header: title + pills
    const top = el('div', { class: 'cw-card-top' });
    top.appendChild(el('h3', { class: 'cw-card-title' }, String(campaign.audience_name || 'Campaign')));
    const pills = el('div', { class: 'cw-card-actions' });
    const statusLabel =
      campaign.status === 'paused' ? 'Paused' : campaign.status === 'archived' ? 'Archived' : 'Active';
    pills.appendChild(
      el(
        'span',
        { class: `cw-pill${campaign.status === 'active' ? '' : ' is-muted'}` },
        statusLabel
      )
    );
    pills.appendChild(el('span', { class: 'cw-pill is-muted' }, channelLabel(campaign.channel)));
    if (view.needs_review) {
      pills.appendChild(el('span', { class: 'cw-pill is-warn' }, 'Needs review'));
    }
    top.appendChild(pills);
    card.appendChild(top);

    // Key facts: offer, channel, weekly minutes, goal, progress
    const facts = el('div', { class: 'cw-campaign-facts' });
    const addFact = (label, value) => {
      if (!value) return;
      const span = el('span');
      span.appendChild(document.createTextNode(`${label}: `));
      span.appendChild(el('strong', {}, String(value)));
      facts.appendChild(span);
    };
    addFact('Offer', campaign.offer_ref || 'Your offer');
    addFact('Channel', channelLabel(campaign.channel));
    addFact('Weekly time', `${Number(campaign.weekly_minutes) || 30} min / week`);
    addFact('Goal', GOAL_LABELS[campaign.goal] || campaign.goal || 'Grow audience');
    addFact(
      'Progress',
      `${Number(view.drafts_posted) || 0} of ${Number(view.drafts_total) || 0} marked posted · ${Number(view.results_logged) || 0} logged`
    );
    card.appendChild(facts);

    // Buyer need & why it fits (from saved audience card)
    if (aud?.what_to_make || aud?.why_they_buy || aud?.inferred) {
      const evBox = el('div', { class: 'cw-evidence-block' });
      if (aud.what_to_make) {
        const needP = el('p', { class: 'cw-kv' });
        needP.appendChild(el('strong', {}, 'Buyer need: '));
        needP.appendChild(document.createTextNode(String(aud.what_to_make)));
        evBox.appendChild(needP);
      }
      const fitText = String(aud.inferred || aud.why_they_buy || '').trim();
      if (fitText) {
        const fitP = el('p', { class: 'cw-kv' });
        fitP.appendChild(el('strong', {}, 'Why it fits: '));
        fitP.appendChild(document.createTextNode(fitText));
        evBox.appendChild(fitP);
      }
      card.appendChild(evBox);
    }

    // Separate blocking reasons (never block free drafting)
    if (blocked.length) {
      blocked.forEach((reason) => {
        const msg =
          BLOCK_REASON_MESSAGES[reason] ||
          'Automatic generation is unavailable right now. You can still write or edit your own draft for free.';
        card.appendChild(el('p', { class: 'cw-warning-note', 'data-blocked-by': reason }, msg));
      });
    }

    // One primary button (contract's next_action) + lifecycle controls
    const primaryRow = el('div', { class: 'cw-campaign-primary-row' });
    const leftActs = el('div', { class: 'cw-card-actions' });

    if (na.kind && na.kind !== 'none') {
      let actionHref = na.href || '/profile#competitors';
      if (
        na.kind === 'finish_draft' ||
        na.kind === 'add_photo' ||
        na.kind === 'prepare_draft' ||
        na.kind === 'next_post'
      ) {
        actionHref = buildEditorHandoffHref(na.href, campaign.id);
      } else if (na.kind === 'log_result') {
        actionHref = buildLogResultHref(null, campaign, na.href);
      }
      const primaryBtn = el(
        'a',
        {
          class: 'pf-btn pf-btn-primary cw-btn-primary',
          href: actionHref,
          'data-next-action': na.kind,
          'data-campaign-primary': campaign.id,
        },
        na.label || 'Continue'
      );
      if (na.kind === 'review') {
        primaryBtn.addEventListener('click', (ev) => {
          const marketSec = document.getElementById('competitors');
          if (marketSec && !marketSec.hidden) {
            ev.preventDefault();
            try {
              history.pushState(history.state, '', '/profile#competitors');
            } catch (_) {
              location.hash = '#competitors';
            }
            marketSec.scrollIntoView({ block: 'start' });
          }
        });
      }
      leftActs.appendChild(primaryBtn);
    } else {
      leftActs.appendChild(
        el(
          'span',
          { class: 'cw-meta-line' },
          campaign.status === 'paused'
            ? 'Paused campaigns do not propose new work.'
            : 'Archived campaign.'
        )
      );
    }

    const rightActs = el('div', { class: 'cw-card-actions' });
    if (campaign.status === 'active') {
      const editBtn = el(
        'button',
        {
          type: 'button',
          class: 'pf-btn pf-btn-outline pf-btn-sm',
          'data-campaign-settings-btn': campaign.id,
        },
        openSettingsFor === campaign.id ? 'Close settings' : 'Edit settings'
      );
      editBtn.addEventListener('click', () => {
        openSettingsFor = openSettingsFor === campaign.id ? '' : campaign.id;
        renderCampaigns();
      });
      const pauseBtn = el(
        'button',
        {
          type: 'button',
          class: 'pf-btn pf-btn-outline pf-btn-sm',
          'data-campaign-action': 'pause',
        },
        'Pause'
      );
      pauseBtn.addEventListener('click', () =>
        patchCampaign(campaign, { status: 'paused' }, 'Paused', pauseBtn)
      );
      const archiveBtn = el(
        'button',
        {
          type: 'button',
          class: 'pf-btn pf-btn-quiet pf-btn-sm',
          'data-campaign-action': 'archive',
        },
        'Archive'
      );
      archiveBtn.addEventListener('click', () =>
        patchCampaign(campaign, { status: 'archived' }, 'Archived', archiveBtn)
      );
      rightActs.append(editBtn, pauseBtn, archiveBtn);
    } else if (campaign.status === 'paused') {
      const resumeBtn = el(
        'button',
        {
          type: 'button',
          class: 'pf-btn pf-btn-outline pf-btn-sm',
          'data-campaign-action': 'resume',
        },
        'Resume'
      );
      resumeBtn.addEventListener('click', () =>
        patchCampaign(campaign, { status: 'active' }, 'Resumed', resumeBtn)
      );
      const archiveBtn = el(
        'button',
        {
          type: 'button',
          class: 'pf-btn pf-btn-quiet pf-btn-sm',
          'data-campaign-action': 'archive',
        },
        'Archive'
      );
      archiveBtn.addEventListener('click', () =>
        patchCampaign(campaign, { status: 'archived' }, 'Archived', archiveBtn)
      );
      rightActs.append(resumeBtn, archiveBtn);
    } else {
      const resumeBtn = el(
        'button',
        {
          type: 'button',
          class: 'pf-btn pf-btn-outline pf-btn-sm',
          'data-campaign-action': 'resume',
        },
        'Resume'
      );
      resumeBtn.addEventListener('click', () =>
        patchCampaign(campaign, { status: 'active' }, 'Resumed', resumeBtn)
      );
      rightActs.appendChild(resumeBtn);
    }
    primaryRow.append(leftActs, rightActs);
    card.appendChild(primaryRow);
    card.appendChild(renderCampaignLastResult(view));
    const nextChangeBox = renderCampaignNextChange(view);
    if (nextChangeBox) card.appendChild(nextChangeBox);
    const historyBox = renderChannelHistory(view);
    if (historyBox) card.appendChild(historyBox);

    // Inline Settings editor (channel, goal, weekly_minutes)
    if (openSettingsFor === campaign.id) {
      const form = el('form', {
        class: 'cw-form-panel',
        'data-campaign-settings-form': campaign.id,
        novalidate: true,
      });
      form.appendChild(
        el(
          'p',
          { class: 'cw-meta-line' },
          'Changing the channel updates this campaign only. Your saved drafts are not rewritten.'
        )
      );
      const fGrid = el('div', { class: 'cw-form-grid' });

      const chField = el('label', { class: 'cw-field' }, 'Channel');
      const chSel = el('select', { name: 'channel', 'aria-label': 'Campaign channel' });
      CHANNEL_ORDER.forEach((ch) => {
        const opt = el('option', { value: ch }, channelLabel(ch));
        if (campaign.channel === ch) opt.selected = true;
        chSel.appendChild(opt);
      });
      chField.appendChild(chSel);

      const goalField = el('label', { class: 'cw-field' }, 'Goal');
      const goalSel = el('select', { name: 'goal', 'aria-label': 'Campaign goal' });
      Object.entries(GOAL_LABELS).forEach(([k, lbl]) => {
        const opt = el('option', { value: k }, lbl);
        if (campaign.goal === k) opt.selected = true;
        goalSel.appendChild(opt);
      });
      goalField.appendChild(goalSel);

      const minField = el('label', { class: 'cw-field' }, 'Minutes per week');
      const minInput = el('input', {
        type: 'number',
        name: 'weekly_minutes',
        min: '10',
        max: '600',
        step: '5',
        value: String(campaign.weekly_minutes || 30),
      });
      minField.appendChild(minInput);

      fGrid.append(chField, goalField, minField);
      form.appendChild(fGrid);

      const fActs = el('div', { class: 'cw-card-actions' });
      const saveBtn = el('button', { type: 'submit', class: 'pf-btn pf-btn-primary pf-btn-sm' }, 'Save settings');
      const cancelBtn = el('button', { type: 'button', class: 'pf-btn pf-btn-quiet pf-btn-sm' }, 'Cancel');
      cancelBtn.addEventListener('click', () => {
        openSettingsFor = '';
        renderCampaigns();
      });
      fActs.append(saveBtn, cancelBtn);
      form.appendChild(fActs);

      form.addEventListener('submit', (ev) => {
        ev.preventDefault();
        const mins = Math.max(10, Math.min(600, parseInt(minInput.value || '30', 10) || 30));
        patchCampaign(
          campaign,
          { channel: chSel.value, goal: goalSel.value, weekly_minutes: mins },
          'Settings',
          saveBtn
        );
      });
      card.appendChild(form);
    }

    // Linked Drafts (current + past_posts history, with 3 distinct states)
    const drafts = draftsForCampaign(campaign, workspaceDoc);
    if (drafts.length) {
      const draftsBlock = el('div', { class: 'cw-subblock' });
      draftsBlock.appendChild(el('h4', { class: 'cw-panel-label' }, 'Linked drafts'));
      const ul = el('ul', { class: 'cw-drafts-list' });
      drafts.forEach((post, idx) => {
        const pid = String(post.id || '');
        const isPosted = Boolean(post.posted || post.posted_at);
        const isCopied = !isPosted && Boolean(copiedMap[pid]);
        const action = postResultAction(view, pid);
        const stateKey = isPosted ? 'posted' : isCopied ? 'copied' : 'ready';
        const stateLabel = isPosted
          ? 'You marked posted'
          : isCopied
          ? 'Copied'
          : 'Ready';

        const li = el('li', {
          class: 'cw-draft-row',
          'data-draft-id': pid,
          'data-draft-state': stateKey,
        });
        const info = el('div', { class: 'cw-draft-info' });
        const heading = String(post.hook || post.offer_ref || `Post ${idx + 1}`).trim();
        info.appendChild(el('strong', { class: 'cw-kv' }, heading));

        const metaBits = [channelLabel(post.channel || campaign.channel)];
        if (post._fromPast) metaBits.push('From earlier run');
        if (action?.logged) metaBits.push('Result logged');
        info.appendChild(el('span', { class: 'cw-meta-line' }, metaBits.join(' · ')));

        const rowActs = el('div', { class: 'cw-draft-actions' });
        rowActs.appendChild(
          el(
            'span',
            {
              class: `cw-pill${stateKey === 'posted' ? '' : stateKey === 'copied' ? ' is-warn' : ' is-muted'}`,
              'data-draft-state-pill': stateKey,
            },
            stateLabel
          )
        );
        const editHref = buildEditorHandoffHref(
          `/today?from=setup&post=${encodeURIComponent(pid)}`,
          campaign.id
        );
        rowActs.appendChild(
          el(
            'a',
            {
              class: 'pf-btn pf-btn-outline pf-btn-sm',
              href: editHref,
              'data-open-draft': pid,
            },
            'Open draft'
          )
        );
        if (isPosted) addResultAction(rowActs, action, 'data-log-draft-result', pid);
        li.append(info, rowActs);
        ul.appendChild(li);
      });
      draftsBlock.appendChild(ul);
      card.appendChild(draftsBlock);
    }

    // Campaign posts (saved in document.campaign_posts, skipped ones included)
    const cposts = Array.isArray(view.posts) ? view.posts : [];
    if (cposts.length) {
      const postsBlock = el('div', {
        class: 'cw-subblock',
        'data-campaign-posts': campaign.id,
      });
      postsBlock.appendChild(el('h4', { class: 'cw-panel-label' }, 'Campaign posts'));
      const ul = el('ul', { class: 'cw-drafts-list' });
      cposts.forEach((post, idx) => {
        if (!post || typeof post !== 'object' || !post.id) return;
        const pid = String(post.id);
        const rawStatus = String(post.status || 'draft').toLowerCase();
        const statusKey =
          rawStatus === 'posted' ? 'posted' : rawStatus === 'skipped' ? 'skipped' : 'draft';
        const postedDate = statusKey === 'posted' ? shortDate(post.posted_at || '') : '';
        const statusLabel =
          statusKey === 'posted'
            ? postedDate
              ? `Posted ${postedDate}`
              : 'Posted'
            : statusKey === 'skipped'
            ? 'Skipped'
            : 'Draft';
        const action = postResultAction(view, pid);

        const li = el('li', {
          class: 'cw-draft-row',
          'data-campaign-post-id': pid,
          'data-campaign-post-status': statusKey,
        });
        const info = el('div', { class: 'cw-draft-info' });
        const rawFirstWords = String(
          post.hook || post.caption || post.offer_ref || `Post ${idx + 1}`
        ).trim();
        const firstWords =
          rawFirstWords.length > 140 ? `${rawFirstWords.slice(0, 137)}...` : rawFirstWords;
        info.appendChild(
          el('strong', { class: 'cw-kv', 'data-campaign-post-words': '' }, firstWords)
        );

        const metaBits = [channelLabel(post.channel || campaign.channel)];
        if (post.structure_name && structureFollowsWords(post)) {
          metaBits.push(String(post.structure_name));
        }
        if (action?.logged) metaBits.push('Result logged');
        info.appendChild(el('span', { class: 'cw-meta-line' }, metaBits.join(' · ')));

        const angleReason = String(post.angle_reason || '').trim();
        if (angleReason) {
          const angleP = el('p', {
            class: 'cw-post-angle-reason',
            'data-campaign-post-angle-reason': '',
          });
          angleP.appendChild(el('strong', {}, 'Why this angle: '));
          angleP.appendChild(document.createTextNode(angleReason));
          info.appendChild(angleP);
        }

        const postEvidenceNode = renderPostEvidenceItems(post.evidence);
        if (postEvidenceNode) info.appendChild(postEvidenceNode);

        if (statusKey === 'skipped') {
          const savedReason = String(post.skip_reason || '').trim();
          if (savedReason && SKIP_REASON_LABELS[savedReason]) {
            info.appendChild(
              el(
                'p',
                {
                  class: 'cw-post-skip-reason',
                  'data-campaign-post-skip-reason': savedReason,
                },
                `Skip reason: ${SKIP_REASON_LABELS[savedReason]}`
              )
            );
          }
          const chipRow = el('div', {
            class: 'cw-skip-reason-row',
            role: 'group',
            'aria-label': 'Why was this post skipped?',
            'data-campaign-post-skip-chips': pid,
          });
          SKIP_REASON_OPTIONS.forEach(({ key, label }) => {
            const chip = el(
              'button',
              {
                type: 'button',
                class: 'pf-btn pf-btn-outline pf-btn-sm cw-skip-chip',
                'data-skip-reason-chip': key,
                'aria-pressed': savedReason === key ? 'true' : 'false',
              },
              label
            );
            chip.addEventListener('click', () =>
              setCampaignPostSkipReason(campaign, post, key, chip)
            );
            chipRow.appendChild(chip);
          });
          info.appendChild(chipRow);
        }

        const rowActs = el('div', { class: 'cw-draft-actions' });
        rowActs.appendChild(
          el(
            'span',
            {
              class: `cw-pill${statusKey === 'posted' ? '' : statusKey === 'skipped' ? ' is-warn' : ' is-muted'}`,
              'data-campaign-post-status-pill': statusKey,
            },
            statusLabel
          )
        );
        const postHref = `/today?from=campaign&campaign=${encodeURIComponent(campaign.id)}&post=${encodeURIComponent(pid)}`;
        if (statusKey === 'skipped') {
          const bringBackBtn = el(
            'button',
            {
              type: 'button',
              class: 'pf-btn pf-btn-outline pf-btn-sm',
              'data-bring-back-post': pid,
            },
            'Bring back'
          );
          bringBackBtn.addEventListener('click', () =>
            bringBackCampaignPost(campaign, post, bringBackBtn)
          );
          rowActs.appendChild(bringBackBtn);
        } else {
          rowActs.appendChild(
            el(
              'a',
              {
                class: 'pf-btn pf-btn-outline pf-btn-sm',
                href: postHref,
                'data-open-campaign-post': pid,
              },
              statusKey === 'posted' ? 'View post' : 'Open post'
            )
          );
        }
        if (statusKey === 'posted') addResultAction(rowActs, action, 'data-log-campaign-post-result', pid);
        li.append(info, rowActs);
        ul.appendChild(li);
      });
      postsBlock.appendChild(ul);
      card.appendChild(postsBlock);
    }

    // Public Destinations (text-only fields, http(s)-only links, unknown kind -> Other, unknown eligibility -> unknown)
    const destBlock = el('div', { class: 'cw-subblock', 'data-campaign-destinations': campaign.id });
    const destHead = el('div', { class: 'cw-card-top' });
    const destTitleWrap = el('div');
    destTitleWrap.appendChild(el('h4', { class: 'cw-panel-label' }, 'Public places to share'));
    destTitleWrap.appendChild(
      el(
        'p',
        { class: 'cw-meta-line' },
        'A link is not permission to promote. Check each place before posting.'
      )
    );
    const addDestToggle = el(
      'button',
      {
        type: 'button',
        class: 'pf-btn pf-btn-outline pf-btn-sm',
        'data-add-dest-toggle': campaign.id,
      },
      openDestFormFor === campaign.id ? 'Close form' : 'Add a place'
    );
    addDestToggle.addEventListener('click', () => {
      openDestFormFor = openDestFormFor === campaign.id ? '' : campaign.id;
      renderCampaigns();
    });
    destHead.append(destTitleWrap, addDestToggle);
    destBlock.appendChild(destHead);

    const destinations = Array.isArray(campaign.destinations) ? campaign.destinations : [];
    if (destinations.length) {
      const ul = el('ul', { class: 'cw-dest-list' });
      destinations.forEach((dst) => {
        const li = el('li', { class: 'cw-dest-row', 'data-destination-id': dst.id || '' });
        const info = el('div', { class: 'cw-dest-info' });

        const topLine = el('div', { class: 'cw-card-actions' });
        const safeUrl = safeHttpUrl(dst.url || '');
        const labelText = String(dst.name || (safeUrl ? shortHost(safeUrl) : '') || 'Saved place').trim();
        if (safeUrl) {
          topLine.appendChild(
            el(
              'a',
              { class: 'cw-link', href: safeUrl, target: '_blank', rel: 'noopener noreferrer' },
              labelText
            )
          );
        } else {
          topLine.appendChild(el('strong', { class: 'cw-kv' }, labelText));
        }
        topLine.appendChild(
          el('span', { class: 'cw-pill is-muted', 'data-dest-kind': '' }, destinationKindLabel(dst.kind))
        );
        topLine.appendChild(
          el(
            'span',
            {
              class: `cw-pill${dst.eligibility === 'allowed' ? '' : dst.eligibility === 'not_allowed' ? ' is-warn' : ' is-muted'}`,
              'data-dest-eligibility': '',
            },
            eligibilityLabel(dst.eligibility)
          )
        );
        info.appendChild(topLine);

        if (dst.fit_reason) {
          const fitLine = el('p', { class: 'cw-kv' });
          fitLine.appendChild(el('strong', {}, 'Why it fits: '));
          fitLine.appendChild(document.createTextNode(String(dst.fit_reason)));
          info.appendChild(fitLine);
        }
        if (dst.how_to_take_part) {
          const howLine = el('p', { class: 'cw-kv' });
          howLine.appendChild(el('strong', {}, 'How to take part: '));
          howLine.appendChild(document.createTextNode(String(dst.how_to_take_part)));
          info.appendChild(howLine);
        }
        const addedDate = shortDate(dst.added_at || '');
        info.appendChild(
          el(
            'span',
            { class: 'cw-meta-line' },
            `Added ${addedDate || 'unknown'}${safeUrl ? ` · ${shortHost(safeUrl)}` : ''}`
          )
        );

        const rmActs = el('div', { class: 'cw-dest-actions' });
        const rmBtn = el(
          'button',
          {
            type: 'button',
            class: 'pf-btn pf-btn-quiet pf-btn-sm',
            'data-remove-dest': dst.id || '',
          },
          'Remove'
        );
        rmBtn.addEventListener('click', () => removeDestination(campaign, dst, rmBtn));
        rmActs.appendChild(rmBtn);

        li.append(info, rmActs);
        ul.appendChild(li);
      });
      destBlock.appendChild(ul);
    } else {
      destBlock.appendChild(
        el(
          'p',
          { class: 'cw-meta-line' },
          'No public places added yet. Add a community, event, publication or marketplace page where this campaign fits.'
        )
      );
    }

    if (openDestFormFor === campaign.id) {
      const dForm = el('form', {
        class: 'cw-form-panel',
        'data-dest-form': campaign.id,
        novalidate: true,
      });
      const dGrid = el('div', { class: 'cw-form-grid' });

      const urlField = el('label', { class: 'cw-field' }, 'Public web address');
      const urlInput = el('input', {
        type: 'url',
        name: 'url',
        required: true,
        maxlength: '500',
        placeholder: 'https://example.com/events',
      });
      urlField.appendChild(urlInput);

      const nameField = el('label', { class: 'cw-field' }, 'Name');
      const nameInput = el('input', {
        type: 'text',
        name: 'name',
        maxlength: '140',
        placeholder: 'e.g. Local Makers Guild',
      });
      nameField.appendChild(nameInput);

      const kindField = el('label', { class: 'cw-field' }, 'Kind');
      const kindSel = el('select', { name: 'kind' });
      Object.entries(DESTINATION_KIND_LABELS).forEach(([k, lbl]) => {
        kindSel.appendChild(el('option', { value: k }, lbl));
      });
      kindField.appendChild(kindSel);

      const eligField = el('label', { class: 'cw-field' }, 'Promotion rules');
      const eligSel = el('select', { name: 'eligibility' });
      eligSel.append(
        el('option', { value: 'unknown' }, 'Unknown (check rules first)'),
        el('option', { value: 'allowed' }, 'Allowed'),
        el('option', { value: 'not_allowed' }, 'Not allowed')
      );
      eligField.appendChild(eligSel);

      const fitField = el('label', { class: 'cw-field' }, 'Why it fits (optional)');
      const fitInput = el('input', {
        type: 'text',
        name: 'fit_reason',
        maxlength: '240',
        placeholder: 'Who visits this place?',
      });
      fitField.appendChild(fitInput);

      const howField = el('label', { class: 'cw-field' }, 'How to take part (optional)');
      const howInput = el('input', {
        type: 'text',
        name: 'how_to_take_part',
        maxlength: '240',
        placeholder: 'e.g. Weekly showcase thread on Fridays',
      });
      howField.appendChild(howInput);

      dGrid.append(urlField, nameField, kindField, eligField, fitField, howField);
      dForm.appendChild(dGrid);

      const dErr = el('p', {
        class: 'cw-status is-error',
        role: 'alert',
        hidden: true,
        'data-dest-error': campaign.id,
      });
      dForm.appendChild(dErr);

      const dActs = el('div', { class: 'cw-card-actions' });
      const dSave = el(
        'button',
        { type: 'submit', class: 'pf-btn pf-btn-primary pf-btn-sm' },
        'Save place'
      );
      const dCancel = el(
        'button',
        { type: 'button', class: 'pf-btn pf-btn-quiet pf-btn-sm' },
        'Cancel'
      );
      dCancel.addEventListener('click', () => {
        openDestFormFor = '';
        renderCampaigns();
      });
      dActs.append(dSave, dCancel);
      dForm.appendChild(dActs);

      dForm.addEventListener('submit', (ev) => {
        ev.preventDefault();
        addDestination(
          campaign,
          {
            url: urlInput.value,
            name: nameInput.value,
            kind: kindSel.value,
            fit_reason: fitInput.value,
            how_to_take_part: howInput.value,
            eligibility: eligSel.value,
          },
          dSave,
          dErr
        );
      });
      destBlock.appendChild(dForm);
    }

    card.appendChild(destBlock);
    return card;
  }

  function renderCampaigns() {
    const mount = document.getElementById('pfCampaignsMount');
    if (!mount) return;
    mount.textContent = '';

    if (!activeOwner) {
      mount.hidden = true;
      return;
    }
    mount.hidden = false;

    const root = el('div', { class: 'cw-root', id: 'cwCampaignsRoot' });

    if (campaignsStatusMsg) {
      root.appendChild(
        el(
          'p',
          {
            class: `cw-status${campaignsStatusIsError ? ' is-error' : ''}`,
            id: 'cwCampaignsStatus',
            role: 'status',
            'aria-live': 'polite',
          },
          campaignsStatusMsg
        )
      );
    }

    if (campaignConflict) {
      const cBox = el('div', { class: 'cw-conflict-box', id: 'cwCampaignConflict', role: 'alert' });
      cBox.appendChild(el('strong', {}, 'Your workspace changed while you were working.'));
      cBox.appendChild(
        el(
          'p',
          { class: 'cw-kv' },
          `${campaignConflict.detail} We loaded version ${campaignConflict.serverVersion} (was ${campaignConflict.previousVersion}) and kept your pending update (${campaignConflict.label}).`
        )
      );
      const cActs = el('div', { class: 'cw-conflict-actions' });
      const retryBtn = el(
        'button',
        { type: 'button', class: 'pf-btn pf-btn-primary pf-btn-sm', id: 'cwCampaignConflictRetry' },
        'Retry my change'
      );
      retryBtn.addEventListener('click', () => {
        const fn = campaignConflict?.retryFn;
        if (typeof fn === 'function') fn(retryBtn);
      });
      const keepBtn = el(
        'button',
        { type: 'button', class: 'pf-btn pf-btn-outline pf-btn-sm', id: 'cwCampaignConflictKeep' },
        'Keep server version'
      );
      keepBtn.addEventListener('click', () => {
        campaignConflict = null;
        renderCampaigns();
      });
      cActs.append(retryBtn, keepBtn);
      cBox.appendChild(cActs);
      root.appendChild(cBox);
    }

    if (campaignsUnavailable) {
      root.appendChild(
        el(
          'p',
          { class: 'cw-status', id: 'cwCampaignsUnavailable', role: 'status' },
          'Campaigns are not available yet. Your saved profile and posts still work.'
        )
      );
      mount.appendChild(root);
      return;
    }

    if (campaignsError) {
      root.appendChild(
        el('p', { class: 'cw-status', id: 'cwCampaignsFallback', role: 'status' }, campaignsError)
      );
      mount.appendChild(root);
      return;
    }

    if (!campaignViews.length) {
      const empty = el('div', { class: 'pf-empty-box', id: 'cwCampaignsEmpty' });
      const hasOpportunities =
        Array.isArray(marketData?.opportunities) && marketData.opportunities.length > 0;
      if (hasOpportunities) {
        empty.appendChild(
          el(
            'p',
            {},
            'You have not started a campaign yet. Pick an opportunity in Market above to turn it into a campaign.'
          )
        );
        empty.appendChild(
          el(
            'a',
            { class: 'pf-btn pf-btn-outline', href: '/profile#competitors', 'data-empty-action': 'market' },
            'See Market opportunities'
          )
        );
      } else if (researchLive) {
        empty.appendChild(
          el(
            'p',
            {},
            'You have not started a campaign yet. Finish setup research to pick an audience and start a campaign.'
          )
        );
        empty.appendChild(
          el(
            'a',
            { class: 'pf-btn pf-btn-outline', href: '/welcome?edit=1', 'data-empty-action': 'setup' },
            'Build my market view in setup'
          )
        );
      } else {
        empty.appendChild(
          el('p', {}, 'No campaigns yet. You can write and edit posts for free in Create.')
        );
        empty.appendChild(
          el(
            'a',
            { class: 'pf-btn pf-btn-outline', href: '/today', 'data-empty-action': 'create' },
            'Open Create'
          )
        );
      }
      root.appendChild(empty);
      mount.appendChild(root);
      return;
    }

    const copiedMap = readCopiedMap(activeOwner);
    const openViews = campaignViews.filter((v) => v?.campaign?.status !== 'archived');
    const archivedViews = campaignViews.filter((v) => v?.campaign?.status === 'archived');

    if (openViews.length) {
      const list = el('div', { class: 'cw-campaigns-list', id: 'cwOpenCampaignsList' });
      openViews.forEach((v) => {
        const node = renderCampaignCard(v, copiedMap);
        if (node) list.appendChild(node);
      });
      root.appendChild(list);
    }

    if (archivedViews.length) {
      const details = el('details', { class: 'cw-archived-wrap', id: 'cwArchivedCampaigns' });
      details.appendChild(
        el(
          'summary',
          {},
          `Archived campaigns (${archivedViews.length})`
        )
      );
      const list = el('div', { class: 'cw-campaigns-list' });
      archivedViews.forEach((v) => {
        const node = renderCampaignCard(v, copiedMap);
        if (node) list.appendChild(node);
      });
      details.appendChild(list);
      root.appendChild(details);
    }

    mount.appendChild(root);
  }

  // ---------- Lifecycle & Isolation ----------

  function clear() {
    loadSeq += 1;
    activeOwner = null;
    workspaceDoc = null;
    workspaceVersion = 0;
    businessName = '';
    researchLive = false;
    marketData = null;
    marketUnavailable = false;
    marketError = '';
    marketStatusMsg = '';
    marketStatusIsError = false;
    campaignViews = [];
    campaignsUnavailable = false;
    campaignsError = '';
    campaignsStatusMsg = '';
    campaignsStatusIsError = false;
    selectedCampaignId = '';
    pendingCreateRequests = new Map();
    marketConflict = null;
    campaignConflict = null;
    openSettingsFor = '';
    openDestFormFor = '';

    const marketMount = document.getElementById('pfMarketMount');
    if (marketMount) {
      marketMount.textContent = '';
      marketMount.hidden = true;
    }
    const cmpMount = document.getElementById('pfCampaignsMount');
    if (cmpMount) {
      cmpMount.textContent = '';
      cmpMount.hidden = true;
    }
  }

  async function sync({ ownerId, doc, version, bizName, researchLive: isResearchLive } = {}) {
    loadSeq += 1;
    const guard = window.museModes?.bindAsyncGuard?.() || { isCurrent: () => true };
    if (!ownerId || window.museModes?.isSampleMode?.()) {
      clear();
      return;
    }
    if (activeOwner && activeOwner !== ownerId) {
      clear();
      loadSeq += 1;
    }
    const ownSeq = loadSeq;
    activeOwner = ownerId;
    workspaceDoc = doc && typeof doc === 'object' ? doc : {};
    if (Number.isFinite(Number(version)) && Number(version) > workspaceVersion) {
      workspaceVersion = Number(version);
    }
    businessName = String(bizName || workspaceDoc?.onboarding?.business_name || '').trim();
    researchLive = Boolean(isResearchLive);
    selectedCampaignId = readRequestedCampaignId() || selectedCampaignId;
    marketUnavailable = false;
    marketError = '';
    campaignsUnavailable = false;
    campaignsError = '';

    const fetchJson = async (url) => {
      try {
        const resp = await fetch(url, {
          credentials: 'same-origin',
          cache: 'no-store',
          headers: { 'X-Muse-Owner': ownerId },
        });
        if (resp.status === 404) return { status: 404, data: null };
        if (!resp.ok) return { status: resp.status, data: null };
        return { status: 200, data: await resp.json() };
      } catch (_) {
        return { status: 0, data: null };
      }
    };

    const [mRes, cRes] = await Promise.all([
      fetchJson('/api/v1/market'),
      fetchJson('/api/v1/campaigns'),
    ]);
    if (ownSeq !== loadSeq || !guard.isCurrent() || !isSameActiveOwner(ownerId)) return;

    if (mRes.status === 404) {
      marketData = null;
      marketUnavailable = true;
    } else if (mRes.status === 200 && mRes.data) {
      marketData = mRes.data;
      if (typeof mRes.data.version === 'number') publishVersion(mRes.data.version);
    } else {
      marketData = null;
      marketError =
        'We could not load saved market research right now. Your saved profile and watched sites still work below.';
    }

    if (cRes.status === 404) {
      campaignViews = [];
      campaignsUnavailable = true;
    } else if (cRes.status === 200 && cRes.data) {
      campaignViews = Array.isArray(cRes.data.campaigns) ? cRes.data.campaigns : [];
      if (typeof cRes.data.version === 'number') publishVersion(cRes.data.version);
    } else {
      campaignViews = [];
      campaignsError =
        'We could not load your campaigns right now. Your saved profile and posts still work.';
    }

    if (selectedCampaignId && !campaignViews.some((v) => v?.campaign?.id === selectedCampaignId)) {
      selectedCampaignId = '';
    }
    syncMarketOpportunityCampaignLinks();
    publishStageContextFromState();
    renderMarket();
    renderCampaigns();
  }

  window.addEventListener('muse:workspace-version', (ev) => {
    const owner = ev?.detail?.owner;
    const v = Number(ev?.detail?.version);
    if (activeOwner && owner === activeOwner && Number.isFinite(v) && v > workspaceVersion) {
      workspaceVersion = v;
    }
  });

  window.addEventListener('muse:account-change', (ev) => {
    const nextId = ev?.detail?.user?.id || null;
    if (!nextId || (activeOwner && nextId !== activeOwner)) {
      clear();
    }
  });

  window.addEventListener('muse:workspace-reset', () => {
    clear();
  });

  window.addEventListener('muse:select-campaign', (ev) => {
    const id = ev?.detail?.campaignId;
    if (id) focusCampaignCard(id, { scroll: true });
  });

  window.museCampaignWorkspace = Object.freeze({
    sync,
    clear,
    renderMarket,
    renderCampaigns,
    safeHttpUrl,
    channelLabel,
    destinationKindLabel,
    eligibilityLabel,
    buildEditorHandoffHref,
  });
})();
