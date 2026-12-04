# Agent-friendliness audit: Muse Growth Studio (meta-smb-gtm.vercel.app)

Date checked: 2026-12-03
Scope: read-only. No account created, no form submitted, no personal data entered.
Repo checked: `nav-tej/meta-smb-gtm`, HEAD `0c02536` ("Setup v2 review: bump welcome.js to 20261203-sv2 on both pages that load it").
Goal: what must change so an agent can create accounts on behalf of creators / creatives, with their consent.

## What exists today (verified, live site + repo code)

- Homepage, `/today`, `/create`, `/digest`, `/progress`, `/first-ad` load.
- `llms.txt` exists (`src/api/static/llms.txt`), short product summary only. No signup fields, API, auth, or delegated-access rules.
- `robots.txt` allows `/`, disallows `/api/`, `/account`, `/welcome`, `/portal`. Sitemap lists `/`, `/today`, `/create`, `/digest`, and the three legal pages only.
- No `agents.md`, `llms-full.txt`, or `.well-known/agent.json` (all 404 on 2026-12-03).
- Terms: n Plus Alpha LLC, support help@nplusalpha.com. Age 16+ to create an account, 18+ to buy a plan. "Meant for running your own shop or creative business." Verified accounts get 3 free Muse runs. Starter $12/mo or $108/yr, 20 runs/mo.
- Privacy: sign-in is email/password or Google via Supabase Auth. Sessions are HttpOnly cookies `muse_access` / `muse_refresh`, plus short-lived `muse_signup` / `muse_oauth_state` cookies. Stripe for billing, Resend for email, PostHog for analytics.
- Unsigned state is device-local by the site's own wording: "Your business stays on this device unless you sign in or create an account." Signed-in Supabase workspace is capped at 3 MB, up to 12 saved competitor briefs.

## Code-grounded findings (repo HEAD 0c02536)

These are the findings that change the priority order. They come from the code, not just the rendered pages.

1. **A signup API already exists, but it is deliberately browser-only.** `POST /api/v1/account/signup` is in `src/api/accounts.py:116`. It takes `SignupRequest` (email, password) and calls Supabase signup, then emails a confirmation link. Every mutation goes through `trusted_mutation` (`src/services/accounts.py:80`): the request is rejected with 403 ("Open Muse in its own tab to manage your account") unless the `Origin` header is exactly the app URL (or a matching `.vercel.app` host) and the `Content-Type` is `application/json`. A non-browser agent calling it from elsewhere fails by design. Any agent signup path must add an explicit, authenticated exception to this check, not ask agents to spoof an Origin.
2. **The signup password is bound to the signup browser, by design.** `bind_signup` / `settle_signup_binding` (`src/services/accounts.py:172-260`): on signup the server stores the new password with a hash of a random nonce in Supabase `app_metadata`, and gives that nonce to the signing-up browser in the HttpOnly `muse_signup` cookie (2 days, path `/api/v1/account`, SameSite lax). The password survives confirmation only when the emailed link lands in the browser holding the latest nonce. If the creator clicks the link on another device, in another browser, or a mail scanner opens it first, the password is replaced and the owner must set a new one. This is an anti-takeover control, and it is the single biggest blocker for on-behalf-of signup: an agent that signs up in its own browser and a creator who confirms in theirs will, by design, end up with a reset password. A delegated flow must replace this binding with a consent token, not work around it.
3. **Email verification is required, and the reply is intentionally uninformative.** `signup` returns the same "Check your inbox for a link to confirm your email, then sign in" message for new and existing addresses, so signup cannot be used to discover who has an account. Email sends are throttled at 8 per IP and 3 per address per 15 minutes, plus a durable Postgres budget (`authorize_email_send`). An agent flow needs a documented way to complete verification (creator clicks the link in a handoff, or a delegated verification token), plus the throttle numbers published so agents do not trip them.
4. **Password rule in code is 12 characters, not 8.** `src/api/static/account.js:294-296` enforces at least 12 characters on signup/password change, and the dialog copy says "Use at least 12 characters." A live-browser read on Dec 3 reported "at least 8 characters" in the dialog; that disagrees with the code at HEAD and needs verifying against the deployed build before any agent doc quotes a number.
5. **A full OpenAPI schema already exists, but it is unlinked and undiscoverable.** FastAPI serves `/openapi.json` live (907 lines, OpenAPI 3.1.0, title "Meta SMB GTM", version 0.1.0), covering `/api/v1/account/signup`, `/signin`, `/session`, `/workspace`, billing, intel, creative, bids, and more. It is not linked from `llms.txt`, the footer, the sitemap, or `robots.txt`, and `/docs` (Swagger UI) did not return text-readable content to a plain fetch. The work is not "build an OpenAPI spec"; it is "publish, curate, and gate the one that already exists" — mark which endpoints are agent-safe, which are browser-only, and which need a key.
6. **There is no agent credential anywhere in the code.** Grep over `src/` finds no MCP server, no API-key auth, and no `X-API-Key` handling. The only keys are server-side: Meta model API, YouTube, Resend, PostHog, ComfyUI. Sessions are cookie-only. There is nothing for an agent to mint, scope, or revoke.
7. **Onboarding and account are separate APIs with no documented join.** `POST /api/v1/onboarding` (`src/api/onboarding.py`) binds onboarding completion to the verified account workspace server-side and charges exactly one run on successful persistence, idempotent on retry. But there is no documented order (account first vs profile first), no idempotency key surfaced to agents, and no way to attach a profile built before signup to an account created after it, except the in-browser workspace save.
8. **The account dialog is JS-built, not a form.** `src/api/static/account.js` builds the dialog in code (tabs, Google button, email/password fields, terms). The accessibility view exposes no `<form>` element for it. `/welcome` (`welcome.html`) does use real inputs with `name`/`autocomplete` on some fields, but the account flow does not. Password managers and form-filling agents have nothing stable to target.

## Signup flow as observed (live browser, 2026-12-03 17:19-17:21 PST)

- There is no standalone signup page. Account creation is a modal dialog from any page ("Sign in" / "Sign in or create an account").
- Dialog: tabs "Sign in" (default) and "Create account". Create tab: "Continue with Google", then Email (required) and Password (required), "Create account" button.
- No name, username, phone, or business field in the account dialog. Business details live only in `/welcome`.
- `/welcome` is business onboarding, not account creation. Step 1: shop/social/creator link (required) + Category, or "No link yet? Fill in a few quick details". Step 2 manual form: Business name, Category, What do you offer, Where are you based, What should people know (all required except the last). Later step "Help us fill in the gaps": offer type, price range, buyer type, post voice, one differentiating sentence, one more link. All optional there.
- No CAPTCHA, OTP, or magic-link step visible before submission. No bot wall hit. Email verification after submission is confirmed by code (see finding 3 above).
- `/account` and `/portal` do not 404. They render the homepage with the same title and content, with no distinct account/portal page.
- No API, CLI, developer, or docs link in header, footer, or navigation. Footer links are only Terms, Privacy, Refunds, plus "Turn off analytics". The only API mention found in the UI is YouTube API Services for public channel import, which is content import, not signup.
- Anomalies to re-check: (1) a "CHECKING ACCOUNT / Loading your workspace status…" banner persisted for several minutes on first load; (2) the `/welcome` flow advanced on its own from step 2 to "Help us fill in the gaps" without any click or data entry, with pre-selections (Prints, Under $35, Gift buyers, Warm & story-led). Step order should not be relied on until re-checked.

## Issues to flag in the PR (prioritised)

### P0 — Blockers for agent-created accounts
1. No programmatic account creation path for agents. The existing `POST /api/v1/account/signup` is browser-only by `Origin` check (finding 1). An agent today must drive a JS modal in a browser, which is fragile and unauditable.
2. Signup password is bound to the signup browser (finding 2). If the creator confirms on another device, the password is replaced. This breaks every on-behalf-of flow that splits signup and confirmation across two parties/devices.
3. No delegated / on-behalf-of model. Terms and Privacy describe only a person creating an account for their own shop. No consent record, no agent role, no scoped token, no way for a creator to authorise an agent and revoke it.
4. No machine-readable agent contract. `llms.txt` is a marketing summary. Missing: `agents.md` / `llms-full.txt`, a signup schema (fields, required vs optional, validation, error codes), and a `.well-known/` discovery document.
5. Account and onboarding are split and unlinked (finding 7). No documented order, no idempotency key, no way to attach a completed profile to an account created separately.
6. Unsigned work is device-local. An agent on another device cannot see or continue a creator's onboarding, drafts, or saved outputs until sign-in. No export / handoff / shareable draft state.

### P1 — Makes agent signup unreliable
7. No standalone signup URL. `/welcome` is onboarding, `/account` and `/portal` silently render the homepage. Agents, support links, and password managers have no stable deep link to send a creator to.
8. JS-only account dialog, no `<form>` semantics (finding 8). Add real forms with `name`, `autocomplete` (`email`, `new-password`, `organization`, etc.), and server-side validation that returns structured errors.
9. Email verification flow is documented in code but not in any agent-facing doc. Publish whether verification is required, what the email contains, expiry, resend rules, throttle limits (8/IP, 3/address per 15 min), and how a delegated agent completes it without handling the creator's password.
10. Google OAuth is the only third-party option, and it cannot be completed by an agent on behalf of someone else. Document that, and do not present it as the agent path.
11. `robots.txt` disallows `/api/`, `/account`, `/welcome`, `/portal`. If an agent API is added under `/api/`, the disallow must be revisited so legitimate agent traffic is not conflated with crawling. The existing `/openapi.json` is already reachable despite the disallow; decide its status explicitly instead of leaving it as an accident.
12. No rate-limit / abuse story for agents. Privacy mentions a hashed network identifier and run limits, and code throttles email sends, but there is no documented agent rate limit, retry / backoff guidance, or allowlist process. Agents will otherwise trip the same abuse controls as bots.
13. Session is cookie-only (`muse_access` / `muse_refresh`, HttpOnly). No API token, no scoped OAuth scope, no service-account / PAT model. An agent cannot hold a least-privilege credential for one creator.

### P2 — Trust, safety, and correctness
14. Terms need an agent / delegated-access clause: who may act, what consent looks like, what the agent may and may not do (no posting, no ad-account changes, no payment without explicit approval), age 16+ implications for a minor creator's agent, and revocation.
15. Privacy needs the same: what an agent sees, what it must not store (passwords, full card, OAuth tokens), retention, and deletion on revocation.
16. No audit trail for agent actions. Log who created the account, on whose behalf, with what consent reference, and surface it in the account.
17. No structured error / status surface for agents. Publish machine-readable responses for: email already registered, weak password, unverified email, rate-limited, workspace cap (3 MB / 12 briefs) hit.
18. Sitemap and `llms.txt` omit `/welcome`, `/first-ad`, and the signup flow entirely. Keep them in sync with real routes. Publish the existing `/openapi.json` instead of leaving it undiscovered.
19. "Checking account" loading banner and the self-advancing `/welcome` step need fixing or explaining. Non-deterministic step order breaks scripted flows and tests.
20. Password-length copy disagrees between code (12) and the live dialog as observed (8). Verify against the deployed build and quote one number everywhere.

## Suggested shape (not yet implemented)

- `POST /api/v1/agent/accounts` (or equivalent) behind an agent API key + creator consent token: create account, return verification status, never return or accept a creator password in plaintext logs. It must be an explicit exception to `trusted_mutation`, with its own auth, rate limits, and audit log — not an Origin spoof.
- Replace the signup-browser password binding for delegated signups with a consent token: the creator confirms in their own browser, the agent's key is scoped to that account, and the creator can revoke it in Account.
- `GET /api/v1/agent/signup-schema` + curated OpenAPI: fields, validation, errors, rate limits. Publish the existing `/openapi.json` with agent-safe endpoints marked.
- `agents.md` at site root + expanded `llms.txt`: who the agent is, what it may do, consent + revocation, links to schema and Terms.
- A standalone `/signup` (and `/account`) page with real HTML forms, plus a documented handoff: create account, verify, then attach the `/welcome` business profile by account id.
- Consent + revocation UI in Account, and an agent-action audit log.

## Comparison: Explee (explee.com) — what "agent-friendly" looks like there

Checked 2026-12-03 via `explee.com/llms.txt`, `api.explee.com/public/api/llms.txt`, `/integrations/mcp`, `/integrations/claude`, `/integrations/chatgpt`, `/pricing`, `robots.txt`, `sitemap.xml`, plus a live-browser signup audit 17:26-17:30 PST. Explee is a useful benchmark, and also a useful caution: it is agent-friendly *after* an account exists, not for creating one. Note: the repo already has a separate Explee note, `docs/launch/COMPETITOR_EXPLEE_DEC03.md`, about `paid.explee.com` (done-for-you ads, $89/mo + 10% of spend). This section is about `explee.com` / `api.explee.com` (the AutoGTM API). The repo's `docs/launch/EXPLEE_PARITY_DEC03.md` already plans a Phase 3 "Public API and MCP server, so a seller's own agent (Claude, ChatGPT) can run the studio" — this audit aligns with that plan and adds the missing account-creation piece.

What Explee has that Muse does not:

1. **A dedicated agent entry point in `llms.txt`.** Section "Use Explee from an AI assistant" links the MCP connector, the Claude setup, and the ChatGPT setup. A separate "API for agents and developers" section links an API quick guide, the OpenAPI schema, and interactive docs. Muse's `llms.txt` has no such section at all.
2. **A full agent API guide, not just a schema.** `api.explee.com/public/api/llms.txt` (500 lines) states the auth header (`X-API-Key`), base URL, and rate limit (10,000 requests/hour, 150 concurrent per organisation) up front, then gives ordered workflows: get bearings, audit/correct a campaign, turn it off/on, answer hot leads, control budget, launch a campaign, import a lead list, suppress-list handling. It documents idempotency (`Idempotency-Key`, 24-hour repeat returns the first object), error semantics (unknown field = `422`, never a silent no-op; `409` while auto-manage is on; `503` + `Retry-After` when moderation cannot check in time), and what a change costs (re-aiming drops uncontacted leads, search restarts after ~5 minutes, a running campaign pauses for review until approved). Its interactive docs add per-endpoint limits (project creation max 20/hour, 429 `creation_in_progress` at 5 creating; attachment uploads max 200/hour per key) and a 90-second timeout.
3. **An always-current OpenAPI schema + interactive docs.** Links: `https://api.explee.com/public/api/openapi.json` and `https://api.explee.com/public/api/docs` (OpenAPI 3.1.0, version 1.0.0). Its docs say: "This documentation is designed for humans. To integrate with AI agents, provide them with the OpenAPI schema at [openapi.json] instead." Muse already has `/openapi.json` live; it just does not publish it.
4. **A real MCP server with copy-paste setup, documented on integration pages.** `https://api.explee.com/public/api/mcp`, Streamable HTTP. Setup is one command for Claude Code (`claude mcp add --transport http explee https://api.explee.com/public/api/mcp`), a JSON snippet for Cursor, and a custom-connector URL for Claude/ChatGPT. Sign-in happens in-chat ("type /mcp in Claude Code, select explee, then Authenticate"). Caveat from the live audit: the API docs themselves contain no "MCP" or "OAuth" mention — the MCP surface lives only on the `/integrations/*` pages, and the API docs are key-based. Muse has no MCP endpoint at all.
5. **API keys the user can mint, scoped by role, with revocation named on the integration pages.** Campaign/contact tools work for Owners and Admins only, and only after creating a key named e.g. `Claude/ChatGPT connector` at `explee.com/app-auto-gtm/api-keys`. The integration pages say "To turn these tools off, revoke the key." Caveat: the API docs contain no "revoke" mention and no create/revoke-key endpoint; key minting/revocation is login-gated in the app and was not observable without an account. Muse has only cookie sessions; there is no key to mint, scope, or revoke.
6. **Unauthenticated read surface.** Search and a few company analyses a day work without an Explee account; names, emails, phones, and campaign management need sign-in. The live audit confirmed a partial version: the Segments Explorer (`/tools/explorer`) returns segment counts without sign-in (e.g. "Dental Clinic — 562.3k"), but drilling into company results opens the homepage instead. That tiering lets an agent demonstrate value before asking for credentials. Muse's demo is the opposite shape: saved sample outputs need no account, but every live action needs a signed-in account, with no read-only agent tier.
7. **A feedback endpoint for agents.** `POST /public/api/v1/feedback` with `{"message": "..."}` — free, goes straight to the team. Muse has no agent feedback channel; the only contact is `help@nplusalpha.com` by email. The repo's Explee parity doc already lists "Send feedback" in-app as a Phase 1 build.
8. **Sitemap lists the integration pages.** `/integrations/claude`, `/integrations/chatgpt`, `/integrations/mcp`, `/pricing`, `/b2b-database` are all in `sitemap.xml`. Muse's sitemap omits `/welcome`, `/first-ad`, and any signup/agent page.

What Explee does *not* solve — do not copy this gap by accident:

9. **Explee also has no documented agent account-creation endpoint.** Its API guide assumes a key already exists ("get one at https://explee.com/app-auto-gtm/api-keys"). Account creation is browser-only via Logto-hosted auth (`auth.explee.com/sign-in` / `/register`): work email only, one Email textbox, "Continue with LinkedIn", no password and no Google option shown. Whether Logto sends a code/link after the email step was not observable without submitting an email. Muse should aim past Explee here, not just match it: a consent-gated instant-signup endpoint (email + explicit terms consent, returning a scoped key, with `409 account_exists` handling) is the missing piece in both products.
10. **Explee's free tier still needs a card, and paid access gates the API.** FAQ: "$30 in free credits when you set up billing. We only ask for a card to verify it… a temporary $1 hold." The API reinforces it: creating a project returns 402 `payment_required` / `no_card` for an organisation that has never paid, and project creation is "available to organizations that have paid at least once." Muse's trial is 3 free runs with no card mentioned. If Muse adds an agent signup path, keep the no-card trial; do not copy Explee's card-for-verification step for agents acting on a creator's behalf.
11. **Explee's own docs have a dead link to watch for.** `https://explee.com/api-documentation` returns "We couldn't find what you were looking for." The footer link points to the working `api.explee.com/public/api/docs` instead. A small reminder to keep Muse's agent links live and in one place.

Implication for the PR: use Explee as the template for items 1–7 (agent `llms.txt` section, API guide + OpenAPI, MCP server, mint/revoke keys, unauthenticated reads, feedback endpoint, sitemap coverage), and add item 9 as a deliberate differentiator — a documented, consent-gated agent signup endpoint that Explee itself lacks. This aligns with the repo's existing Phase 3 plan in `docs/launch/EXPLEE_PARITY_DEC03.md` ("Public API and MCP server, so a seller's own agent can run the studio").

## Sources

- https://meta-smb-gtm.vercel.app/ (homepage)
- https://meta-smb-gtm.vercel.app/llms.txt (`src/api/static/llms.txt`)
- https://meta-smb-gtm.vercel.app/robots.txt (`src/api/static/robots.txt`)
- https://meta-smb-gtm.vercel.app/sitemap.xml (`src/api/static/sitemap.xml`)
- https://meta-smb-gtm.vercel.app/openapi.json (live FastAPI schema, unlinked)
- https://meta-smb-gtm.vercel.app/welcome
- https://meta-smb-gtm.vercel.app/today
- https://meta-smb-gtm.vercel.app/create
- https://meta-smb-gtm.vercel.app/digest
- https://meta-smb-gtm.vercel.app/progress
- https://meta-smb-gtm.vercel.app/first-ad
- https://meta-smb-gtm.vercel.app/static/legal/terms.html
- https://meta-smb-gtm.vercel.app/static/legal/privacy.html
- https://meta-smb-gtm.vercel.app/static/legal/refunds.html
- Repo code: `src/api/accounts.py` (`POST /api/v1/account/signup`), `src/services/accounts.py` (`trusted_mutation`, `bind_signup`, `settle_signup_binding`, email throttling), `src/api/onboarding.py`, `src/api/main.py` (FastAPI app, routers), `src/api/static/account.js` (12-char password rule, JS-built dialog)
- https://github.com/nav-tej/meta-smb-gtm (public as of 2026-12-03; was 404 signed out earlier the same day)
- https://explee.com/llms.txt
- https://api.explee.com/public/api/llms.txt
- https://api.explee.com/public/api/openapi.json
- https://api.explee.com/public/api/docs
- https://explee.com/integrations/mcp
- https://explee.com/integrations/claude
- https://explee.com/integrations/chatgpt
- https://explee.com/pricing
- Repo docs: `docs/launch/EXPLEE_PARITY_DEC03.md`, `docs/launch/COMPETITOR_EXPLEE_DEC03.md`
