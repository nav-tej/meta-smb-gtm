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
 *   keeps both versions and offers retry with the same request_id or keeping server state.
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

  const CHECK_STATUS_LABELS = {
    changed: 'new or updated pages spotted',
    unchanged: 'no changes',
    baseline: 'baseline saved',
  };

  let loadSeq = 0;
  let activeOwner = null;
  let workspaceDoc = null;
  let workspaceVersion = 0;
  let businessName = '';
  let marketData = null;
  let marketUnavailable = false;
  let marketError = '';
  let marketStatusMsg = '';
  let marketStatusIsError = false;
  let pendingCreateRequests = new Map(); // audience_id -> request_id (reused on retry)
  let marketConflict = null; // { audienceId, audienceName, payload, serverVersion, detail }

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

  function shortDate(value) {
    if (!value || typeof value !== 'string') return '';
    const d = new Date(value);
    if (Number.isNaN(d.getTime())) return '';
    return d.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
  }

  function channelLabel(ch) {
    const key = String(ch || '').trim().toLowerCase();
    return CHANNEL_LABELS[key] || (key ? key : 'Instagram');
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

  function publishStageContextFromState() {
    if (!activeOwner || !isSameActiveOwner(activeOwner)) return;
    const campaigns = Array.isArray(workspaceDoc?.campaigns) ? workspaceDoc.campaigns : [];
    const active = campaigns.find((c) => c && c.status === 'active') || campaigns[0] || null;
    window.museShell?.setStageContext?.({
      ownerId: activeOwner,
      businessName: businessName || String(workspaceDoc?.onboarding?.business_name || '').trim(),
      campaignId: active?.id || '',
      campaignName: active?.audience_name || '',
      campaignChannel: active?.channel || '',
    });
  }

  function renderObservedNode(observed, fallbackLabel = 'Observed source and date: unknown') {
    const p = el('p', { class: 'cw-kv' });
    const src = safeHttpUrl(observed?.source_url || '');
    const when = shortDate(observed?.checked_at || '');
    if (src && when) {
      p.appendChild(el('strong', {}, 'Observed: '));
      p.appendChild(
        el(
          'a',
          { class: 'cw-link', href: src, target: '_blank', rel: 'noopener noreferrer' },
          shortHost(src)
        )
      );
      p.appendChild(document.createTextNode(` · ${when}`));
    } else if (src) {
      p.appendChild(el('strong', {}, 'Observed: '));
      p.appendChild(
        el(
          'a',
          { class: 'cw-link', href: src, target: '_blank', rel: 'noopener noreferrer' },
          shortHost(src)
        )
      );
      p.appendChild(document.createTextNode(' · date unknown'));
    } else if (when) {
      p.appendChild(el('strong', {}, 'Observed: '));
      p.appendChild(document.createTextNode(`source unknown · ${when}`));
    } else {
      p.appendChild(el('strong', {}, 'Observed: '));
      p.appendChild(document.createTextNode(fallbackLabel.replace(/^Observed[^:]*:\s*/i, '')));
    }
    return p;
  }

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
        marketStatusMsg = 'Campaigns are not available yet. Your saved profile and market view still work.';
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
        await reloadMarketOnly(ownerAtStart, guard);
        renderMarket();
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
      const createdCampaign = data?.campaign?.campaign || null;
      if (createdCampaign?.id) {
        opp.campaign_id = createdCampaign.id;
        workspaceDoc = workspaceDoc || {};
        const existingList = Array.isArray(workspaceDoc.campaigns) ? workspaceDoc.campaigns : [];
        if (!existingList.some((c) => c && c.id === createdCampaign.id)) {
          workspaceDoc.campaigns = [...existingList, createdCampaign];
        }
        window.museShell?.setStageContext?.({
          ownerId: ownerAtStart,
          businessName: businessName || String(workspaceDoc?.onboarding?.business_name || '').trim(),
          campaignId: createdCampaign.id,
          campaignName: createdCampaign.audience_name || opp.name || '',
          campaignChannel: createdCampaign.channel || opp.proposed?.channel || '',
          postHref:
            data?.campaign?.next_action?.href?.startsWith('/today')
              ? appendCampaignParam(data.campaign.next_action.href, createdCampaign.id)
              : `/today?from=campaign&campaign=${encodeURIComponent(createdCampaign.id)}`,
        });
      }
      marketStatusMsg = data?.created
        ? `Started a campaign for ${opp.name || 'this audience'}.`
        : `Opened your active campaign for ${opp.name || 'this audience'}.`;
      marketStatusIsError = false;
      renderMarket();
      window.dispatchEvent(
        new CustomEvent('muse:campaign-created', {
          detail: { owner: ownerAtStart, campaignView: data?.campaign || null, version: data?.version },
        })
      );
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

  function appendCampaignParam(href, campaignId) {
    if (!href || !campaignId) return href || '';
    try {
      const u = new URL(href, window.location.origin);
      if (!u.searchParams.get('campaign')) u.searchParams.set('campaign', campaignId);
      return `${u.pathname}${u.search}${u.hash}`;
    } catch (_) {
      return href;
    }
  }

  async function reloadMarketOnly(ownerAtStart, guard) {
    try {
      const resp = await fetch('/api/v1/market', {
        credentials: 'same-origin',
        cache: 'no-store',
        headers: { 'X-Muse-Owner': ownerAtStart },
      });
      if (!guard.isCurrent() || !isSameActiveOwner(ownerAtStart)) return;
      if (resp.ok) {
        const data = await resp.json();
        if (!guard.isCurrent() || !isSameActiveOwner(ownerAtStart)) return;
        marketData = data;
        if (typeof data?.version === 'number') publishVersion(data.version);
      }
    } catch (_) {
      /* keep existing view */
    }
  }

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
        el(
          'p',
          { class: 'cw-status', id: 'cwMarketFallback', role: 'status' },
          marketError
        )
      );
      mount.appendChild(root);
      return;
    }

    const offer = marketData?.offer || null;
    const searches = Array.isArray(marketData?.buyer_searches) ? marketData.buyer_searches : [];
    const comparisons = Array.isArray(marketData?.comparisons) ? marketData.comparisons : [];
    const opportunities = Array.isArray(marketData?.opportunities) ? marketData.opportunities : [];
    const researchDate = shortDate(marketData?.research_rev || '');

    if (!offer && !searches.length && !comparisons.length && !opportunities.length) {
      const empty = el('div', { class: 'pf-empty-box', id: 'cwMarketEmpty' });
      empty.appendChild(
        el('p', {}, 'We have not saved market research for your business yet.')
      );
      empty.appendChild(
        el(
          'a',
          { class: 'pf-btn pf-btn-outline', href: '/welcome?edit=1' },
          'Build my market view in setup'
        )
      );
      root.appendChild(empty);
      mount.appendChild(root);
      return;
    }

    // 1. Offer and buyer searches
    if (offer || searches.length) {
      const summaryRow = el('div', { class: 'cw-summary-grid', id: 'cwMarketOfferRow' });
      if (offer && offer.title) {
        const offerCard = el('article', { class: 'cw-panel', id: 'cwMarketOfferCard' });
        offerCard.appendChild(el('p', { class: 'cw-panel-label' }, 'Your offer'));
        offerCard.appendChild(el('h3', { class: 'cw-panel-title' }, offer.title));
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

    // 2. Comparisons (with check date or explicit unknown)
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
        const displayName = String(comp.name || (safeUrl ? shortHost(safeUrl) : '') || 'Similar site').trim();
        if (safeUrl) {
          title.appendChild(
            el(
              'a',
              { href: safeUrl, target: '_blank', rel: 'noopener noreferrer' },
              displayName
            )
          );
        } else {
          title.textContent = displayName;
        }
        top.appendChild(title);

        const chkDate = shortDate(comp.checked_at || '');
        const chkPillText = chkDate ? `Checked ${chkDate}` : 'Check date: unknown';
        top.appendChild(el('span', { class: `cw-pill${chkDate ? '' : ' is-muted'}` }, chkPillText));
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

    // 3. Opportunities with "Use this idea"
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

        // Nested proposal: proposed: { channel, offer_ref }
        const proposedChannel = opp.proposed?.channel || '';
        const proposedOffer = opp.proposed?.offer_ref || offer?.title || '';
        const propStrip = el('div', { class: 'cw-proposal-strip' });
        const chSpan = el('span');
        chSpan.appendChild(el('strong', {}, 'Proposed channel: '));
        chSpan.appendChild(document.createTextNode(channelLabel(proposedChannel)));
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
              window.dispatchEvent(
                new CustomEvent('muse:select-campaign', { detail: { campaignId: opp.campaign_id } })
              );
              target.scrollIntoView({ block: 'start' });
            }
          });
          actions.appendChild(openLink);
        } else {
          const useBtn = el(
            'button',
            {
              type: 'button',
              class: 'pf-btn pf-btn-primary cw-btn-primary',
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

  function clear() {
    loadSeq += 1;
    activeOwner = null;
    workspaceDoc = null;
    workspaceVersion = 0;
    businessName = '';
    marketData = null;
    marketUnavailable = false;
    marketError = '';
    marketStatusMsg = '';
    marketStatusIsError = false;
    pendingCreateRequests = new Map();
    marketConflict = null;
    const mount = document.getElementById('pfMarketMount');
    if (mount) {
      mount.textContent = '';
      mount.hidden = true;
    }
  }

  async function sync({ ownerId, doc, version, bizName } = {}) {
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
    marketUnavailable = false;
    marketError = '';
    publishStageContextFromState();

    try {
      const resp = await fetch('/api/v1/market', {
        credentials: 'same-origin',
        cache: 'no-store',
        headers: { 'X-Muse-Owner': ownerId },
      });
      if (ownSeq !== loadSeq || !guard.isCurrent() || !isSameActiveOwner(ownerId)) return;
      if (resp.status === 404) {
        marketData = null;
        marketUnavailable = true;
        renderMarket();
        return;
      }
      if (!resp.ok) {
        marketData = null;
        marketError = 'We could not load saved market research right now. Your saved profile and watched sites still work below.';
        renderMarket();
        return;
      }
      const data = await resp.json();
      if (ownSeq !== loadSeq || !guard.isCurrent() || !isSameActiveOwner(ownerId)) return;
      marketData = data;
      if (typeof data?.version === 'number') publishVersion(data.version);
      renderMarket();
    } catch (_) {
      if (ownSeq !== loadSeq || !guard.isCurrent() || !isSameActiveOwner(ownerId)) return;
      marketData = null;
      marketError = 'We could not reach the server to load Market right now. Your saved profile and watched sites still work below.';
      renderMarket();
    }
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

  window.museCampaignWorkspace = Object.freeze({
    sync,
    clear,
    renderMarket,
    safeHttpUrl,
    channelLabel,
  });
})();
