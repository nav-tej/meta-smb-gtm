'use strict';
// PostHog product analytics. Off unless the server returns a project key (/api/v1/analytics/config).
// Privacy: no session recordings, Do Not Track honoured, cookieless mode in Europe time zones,
// device opt-out switch in every footer, profiles only for signed-in users outside cookieless mode
// (by account ID, never email), and URL fragments/queries are stripped because Supabase email links
// carry sign-in tokens there. Typed text is never sent; autocapture records clicks, not inputs.
(() => {
  if (window.museTrack) return;
  const OPTOUT_KEY = 'muse.analytics.optout.v1';
  const switchOnly = Boolean(
    document.currentScript?.getAttribute('data-analytics') === 'switch-only' ||
    document.querySelector?.('script[data-analytics="switch-only"]')
  );
  const EUROPE_EXTRA_ZONES = new Set([
    'Atlantic/Canary',
    'Atlantic/Madeira',
    'Atlantic/Azores',
    'Atlantic/Reykjavik',
    'Africa/Ceuta',
    'Asia/Nicosia',
    'Arctic/Longyearbyen',
  ]);
  const queue = [];
  let ready = false;
  let enabled = null;
  let started = false;
  let cookieless = false;
  // Read the Stripe return now: account.js removes ?billing= from the address once the account
  // check answers, which can be before /analytics/config does (the event was then lost).
  const billingAtLoad = (() => {
    try { return new URLSearchParams(location.search).get('billing'); } catch { return null; }
  })();
  let checkoutReturnSent = false;

  function isOptedOut() {
    try { return localStorage.getItem(OPTOUT_KEY) === '1'; } catch { return false; }
  }
  function setOptOut(value) {
    try {
      if (value) localStorage.setItem(OPTOUT_KEY, '1');
      else localStorage.removeItem(OPTOUT_KEY);
    } catch { /* private mode or blocked storage */ }
  }
  function isDoNotTrack() {
    try {
      const dnt = navigator.doNotTrack ?? window.doNotTrack ?? navigator.msDoNotTrack;
      return dnt === '1' || dnt === 'yes' || dnt === 1;
    } catch { return false; }
  }
  function isEuropeTimeZone() {
    try {
      const tz = Intl.DateTimeFormat().resolvedOptions().timeZone || '';
      return tz.startsWith('Europe/') || EUROPE_EXTRA_ZONES.has(tz);
    } catch { return false; }
  }

  const cleanUrl = (value) => {
    if (typeof value !== 'string' || !value) return value;
    try {
      const url = new URL(value, location.origin);
      const billing = url.searchParams.get('billing');
      url.hash = '';
      url.search = billing ? `?billing=${encodeURIComponent(billing)}` : '';
      return url.toString();
    } catch { return value.split(/[?#]/)[0]; }
  };
  const URL_PROPS = ['$current_url', '$referrer', '$initial_current_url', '$initial_referrer', '$pathname'];
  function scrub(event) {
    if (!event?.properties) return event;
    for (const key of URL_PROPS) if (key in event.properties) event.properties[key] = cleanUrl(event.properties[key]);
    if (event.$set) for (const key of URL_PROPS) if (key in event.$set) event.$set[key] = cleanUrl(event.$set[key]);
    if (event.$set_once) for (const key of URL_PROPS) if (key in event.$set_once) event.$set_once[key] = cleanUrl(event.$set_once[key]);
    return event;
  }

  function send(name, props) {
    if (enabled === false || isOptedOut() || isDoNotTrack()) return;
    if (!ready) { if (queue.length < 50) queue.push([name, props]); return; }
    try { window.posthog.capture(name, props || {}); } catch { /* analytics never breaks the app */ }
  }
  window.museTrack = (name, props = {}) => send(String(name).slice(0, 80), props);

  function loadPostHog(key, host) {
    // Official PostHog loader stub: queues calls until /static/array.js arrives.
    /* eslint-disable */
    !function(t,e){var o,n,p,r;e.__SV||(window.posthog=e,e._i=[],e.init=function(i,s,a){function g(t,e){var o=e.split(".");2==o.length&&(t=t[o[0]],e=o[1]),t[e]=function(){t.push([e].concat(Array.prototype.slice.call(arguments,0)))}}(p=t.createElement("script")).type="text/javascript",p.crossOrigin="anonymous",p.async=!0,p.src=s.api_host.replace(".i.posthog.com","-assets.i.posthog.com")+"/static/array.js",(r=t.getElementsByTagName("script")[0]).parentNode.insertBefore(p,r);var u=e;for(void 0!==a?u=e[a]=[]:a="posthog",u.people=u.people||[],u.toString=function(t){var e="posthog";return"posthog"!==a&&(e+="."+a),t||(e+=" (stub)"),e},u.people.toString=function(){return u.toString(1)+".people (stub)"},o="init capture register register_once unregister identify setPersonProperties group reset get_distinct_id alias set_config opt_in_capturing opt_out_capturing has_opted_out_capturing debug".split(" "),n=0;n<o.length;n++)g(u,o[n]);e._i.push([i,s,a])},e.__SV=1)}(document,window.posthog||[]);
    /* eslint-enable */
    cookieless = isEuropeTimeZone();
    const initOptions = {
      api_host: host,
      person_profiles: 'identified_only',
      capture_pageview: true,
      capture_pageleave: true,
      autocapture: { dom_event_allowlist: ['click', 'submit'] },
      disable_session_recording: true,
      respect_dnt: true,
      // Drop every event (pageviews, autocapture, page leaves) once the visitor opts out.
      // PostHog ignores opt_out_capturing() in cookieless mode, so this is the real switch.
      before_send: (event) => (isOptedOut() || isDoNotTrack() ? null : scrub(event)),
      sanitize_properties: (props) => scrub({ properties: props }).properties,
    };
    if (cookieless) {
      initOptions.cookieless_mode = 'always';
      initOptions.persistence = 'memory';
      initOptions.person_profiles = 'never';
    }
    window.posthog.init(key, initOptions);
    window.posthog.register({ app: 'muse-growth-studio', page: location.pathname });
    ready = true;
    queue.splice(0).forEach(([name, props]) => send(name, props));
  }

  function startAnalytics() {
    if (switchOnly || started || isOptedOut() || isDoNotTrack()) {
      enabled = false;
      queue.length = 0;
      return;
    }
    started = true;
    fetch('/api/v1/analytics/config', { credentials: 'same-origin' })
      .then((response) => (response.ok ? response.json() : { enabled: false }))
      .then((config) => {
        if (isOptedOut() || isDoNotTrack()) { enabled = false; queue.length = 0; return; }
        enabled = config?.enabled === true && typeof config.key === 'string' && typeof config.host === 'string';
        if (!enabled) { queue.length = 0; return; }
        loadPostHog(config.key, config.host);
        if (!checkoutReturnSent && (billingAtLoad === 'success' || billingAtLoad === 'cancelled')) {
          checkoutReturnSent = true;
          send('checkout_returned', { result: billingAtLoad });
        }
      })
      .catch(() => { enabled = false; queue.length = 0; });
  }

  function mountFooterToggle() {
    const footers = document.querySelectorAll('footer.site-footer');
    footers.forEach((footer) => {
      if (footer.querySelector('[data-analytics-toggle], [data-analytics-dnt]')) return;
      const sep = document.createTextNode(' · ');
      if (isDoNotTrack()) {
        const note = document.createElement('span');
        note.setAttribute('data-analytics-dnt', '1');
        note.textContent = 'Analytics off (Do Not Track)';
        footer.append(sep, note);
        return;
      }
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.setAttribute('data-analytics-toggle', '1');
      btn.style.cssText = 'background:none;border:0;padding:10px 6px;margin:0;min-height:44px;display:inline-flex;align-items:center;font:inherit;color:inherit;text-decoration:underline;cursor:pointer;';
      const syncLabel = () => {
        btn.textContent = isOptedOut() ? 'Turn on analytics' : 'Turn off analytics';
      };
      syncLabel();
      btn.addEventListener('click', () => {
        if (isOptedOut()) {
          setOptOut(false);
          syncLabel();
          if (switchOnly) return;
          if (window.posthog && typeof window.posthog.opt_in_capturing === 'function') {
            try { window.posthog.opt_in_capturing(); } catch {}
            enabled = true;
            ready = true;
          } else {
            started = false;
            enabled = null;
            startAnalytics();
          }
        } else {
          setOptOut(true);
          enabled = false;
          ready = false;
          queue.length = 0;
          try { window.posthog?.opt_out_capturing?.(); } catch {}
          syncLabel();
        }
      });
      footer.append(sep, btn);
    });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', mountFooterToggle, { once: true });
  } else {
    mountFooterToggle();
  }

  // Identify by account ID only (outside cookieless mode); forget the person on sign-out.
  let identified = null;
  window.addEventListener('account-change', (event) => {
    if (!ready || cookieless || isOptedOut() || isDoNotTrack()) return;
    const user = event.detail?.user;
    try {
      if (user?.id && user.id !== identified) { window.posthog.identify(user.id, { email_verified: !!user.email_verified }); identified = user.id; }
      else if (!user && identified) { window.posthog.reset(); identified = null; }
    } catch { /* ignore */ }
  });

  // Any element with data-track="name" reports a named click (CTAs, plan buttons).
  document.addEventListener('click', (event) => {
    const target = event.target.closest?.('[data-track]');
    if (target) send('cta_clicked', { cta: target.getAttribute('data-track'), page: location.pathname });
  }, true);

  startAnalytics();
})();
