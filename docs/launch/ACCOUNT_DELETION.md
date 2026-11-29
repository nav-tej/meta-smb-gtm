# Account deletion runbook

Nav runs this on a verified request, within 30 days. The agent's verification used disposable
local PGlite and fake Auth, Storage and Stripe only. No hosted deletion was performed.

## Before the first real use

1. Review and approve `supabase/migrations/account_deletion.sql`, then apply it through the
   normal approved database process. **It is not applied by this assignment.** It requires the
   base schema and billing repair; other feature tables may be absent. The new service-role-only
   RPC is needed because private tables are not exposed through REST and Auth deletion used to
   cascade into billing. The migration makes billing owner FKs nullable with `ON DELETE SET NULL`.
   The tool keeps billing rows and a SHA-256 owner reference for retry/audit, clearing the Auth
   link. It never refunds the global provider-spend counter.
2. Use the existing Supabase URL/server secret and Stripe read credential already in the process
   environment. The script's `get_operator_settings()` reads only those process variables; it
   never opens `.env` or `.env.local`. Do not paste credentials into command arguments, tickets,
   receipts or logs. The tool never invokes a Stripe write endpoint.
3. Use a private receipt directory on persistent storage. Files are written atomically with mode
   0600 and new directories mode 0700. Receipts contain counts, stages, UTC timestamps and hashed
   identity references, not email addresses, raw account IDs, tokens or draft contents. Hashes
   remain sensitive, especially the guessable email hash: protect receipts and apply a documented
   internal retention policy. Do not commit receipts; the default `outputs/deletion-receipts` is
   ignored. Same-day retries preserve earlier attempt summaries in the updated receipt.
4. Arrange a quiet window for the account: let in-flight requests finish, and do not allow a new
   checkout while fulfilling the request. The script refuses active operations and live digest/
   watchlist leases, and bans Auth before cleaning data. It does not stop schedulers, revoke a
   provider key, change environment settings or promise an atomic transaction across Stripe,
   Auth and object storage. A request already authorized before the ban can finish later;
   inspect the receipt and rerun verification after it finishes. Missing schema, incomplete
   pagination, unknown Stripe status or provider errors stop the tool.

## Verify ownership and inventory

- Require the request/reply from the account email address. If ownership is uncertain, use the
  existing support verification process; never accept a UUID alone as proof of ownership.
- Find and double-check the corresponding UUID in Supabase Auth's administrative UI. The tool
  deliberately does not print an ID discovered by email. Keep the verified identity in the
  private support ticket, not the receipt. Read shell values interactively to avoid embedding
  customer identity in shell history:

```sh
read -r ACCOUNT_ID
read -r ACCOUNT_EMAIL
read -r RECEIPT_DIR
.venv/bin/python scripts/delete_account.py --email "$ACCOUNT_EMAIL" --receipt-dir "$RECEIPT_DIR"
# Or inventory by the verified UUID:
.venv/bin/python scripts/delete_account.py --user-id "$ACCOUNT_ID" --receipt-dir "$RECEIPT_DIR"
```

Dry run is the default. It reads Auth, the inventory RPC, all pages of Stripe subscriptions and
all owner media folders/pages, then writes a local dry-run receipt. It changes no account,
database, Stripe or storage state. Output contains only kinds/counts, retention reason and a
constant status/message. A blocked dry run still reports its inventory.

If Stripe reports `active` or `past_due`, cancel through Stripe first. The tool also refuses
trialing, paused, unpaid, incomplete or unknown states because they can still carry an unsettled
billing relationship. Scheduling cancellation for period-end leaves the subscription active:
wait for actual cancellation and the local billing mirror to update, or resolve through support
before the 30-day deadline. Do not bypass the check or delete billing rows. Stripe read credentials are mandatory. The tool checks all pages of subscription owner metadata
(`user_id`, set by Muse checkout) as well as every linked/previously unlinked customer, so a
pending webhook cannot hide an active subscription. It repeats these checks before Auth deletion.

## Apply and verify

```sh
.venv/bin/python scripts/delete_account.py --user-id "$ACCOUNT_ID" \
  --apply --confirm "$ACCOUNT_ID" --receipt-dir "$RECEIPT_DIR"
```

The exact matching UUID is required, including when the initial lookup uses `--email`.
Supplying `--confirm` alone does not apply anything. The script writes a planned receipt before
any mutation, blocks Auth, atomically removes database data and unlinks retained billing,
removes owner media, verifies it is gone, rechecks Stripe, and deletes Auth last. It then verifies
Auth, the database inventory and the final media inventory are empty. A completed receipt must show all stages complete;
retain that receipt with the private support record and reply to the requester within 30 days.
This script sends no mail or customer reply.

Handled data:

| Data | Action |
|---|---|
| Auth account, workspace document and owner entitlements | Delete; Auth last |
| Operations and associated provider reservations | Delete child reservations first; keep global spend total |
| Digest subscription and its claim/pause fields | Delete by verified normalized email hash |
| Watchlist checks/schedule, ad account encrypted connections, owner research cache | Delete if the feature tables exist |
| Email-address rate-limit reservations | Delete matching address hash; keep unrelated/shared IP-only limits |
| `muse-media/<UUID>/` objects, including legacy names and nested paths | Delete recursively; inventory includes object count/bytes |
| Billing customers, subscriptions, payments, periods and global billing events | Keep financial history; clear Auth FK, keep pseudonymous retry reference |
| Global workspace-byte counter | Keep; existing trigger reclaims deleted workspace bytes |
| Global monitor lease and `muse-state` public-shop snapshots/digest cache | Keep shared public-site state; no account prefix |

## Interrupted or repeated runs

A handled failure leaves an `incomplete` receipt and stops before later stages. A hard process
interruption can leave the last `planned` receipt instead; only `completed` with every stage
verified is success. Keep the account blocked
until cleanup is complete; the script does not automatically unban it. Fix the cause and rerun
the same apply command with the same receipt directory. Already-removed items count as zero.
The receipt's digest hash allows cleanup to resume even if Auth was deleted but its response
was lost. Retained billing's owner hash keeps Stripe checks possible after unlinking.

If an earlier/manual partial deletion removed Auth without a receipt, provide both the verified
UUID and email (`--user-id "$ACCOUNT_ID" --email "$ACCOUNT_EMAIL"`) along with apply/confirm.
For an existing account these identities must match. When Auth is absent, Nav must verify both
from the support record; the tool cannot recover or verify a deleted Auth identity. Missing
identity proof is a stop, not permission to guess. If a deleted account's email has since been
registered by a different current Auth owner, the tool refuses the stale receipt/request to
protect that new account's digest. Email-only lookup cannot recover a missing
Auth UUID. Do not edit a receipt to invent an identity or bypass subscription checks.

Rolling back this migration after real deletion can reintroduce billing data loss. The rollback
refuses if retained billing has null owners; keep the retention migration rather than deleting
billing rows or inventing Auth users to satisfy a rollback.

Digest-only requests that never had an Auth account still use the existing
`muse_digest_forget` support procedure after verifying the requester's email. Use an approved
parameterized operator call; do not invent an account UUID to make this script accept the case.

The retained `billing_events` count is the global financial event count, since that table has
no owner column. Other billing counts are for the matching live or pseudonymous owner.

## Outside the automated deletion

- **Vercel request/security logs and per-instance caches:** this tool has no Vercel access or
  selective-log deletion API. Nav must review provider retention and any applicable support
  deletion process separately. Shared public-shop snapshots contain public content and can be
  used by other sellers; they are retained rather than deleted for one account.
- **PostHog:** no PostHog API or deletion is invoked. Nav must handle identifiable person/event
  deletion through the provider's supported process and verify completion. Deleting a person
  must not be assumed to erase every event, billing analytic event or cookieless event. The
  project is shared with another site, so avoid broad project deletion.
- **Device drafts:** the requester must clear the site's local storage/site data on each device.
- **Stripe's payment/tax records and provider backups:** retain/manage under the respective
  retention policies; this tool neither cancels subscriptions nor deletes Stripe customers.

Privacy-page review (unchanged): Section 3 explicitly promises account/workspace/usage/image/
digest deletion and retains financial records (generally up to 7 years). Sections 1/2 describe
analytics, security logs and providers; Section 5 broadly offers personal-information deletion.
The page gives no clear Vercel/PostHog log retention period or automated-deletion exception.
**Gap for Claude/Nav/Antigravity:** complete/document provider handling and reconcile that broad
promise; this script alone must not be represented as deletion of all provider-held data.
No legal page was edited by this assignment.

## Regression coverage

`tests/test_account_deletion.py` inventories all application tables in the base schema and
forward migrations, both storage buckets and declared owner layouts, and checks explicit
inventory/delete handlers. A new table or owner prefix fails until the script policy and actual
cleanup are reviewed together. The RPC also refuses unknown deployed application tables at run
time. Tests apply repository migrations to local PGlite and fake all provider operations.


## Imported YouTube channel data

Channel metadata is inside the workspace document, so account deletion removes it with that
document; no new table or storage prefix is introduced. YouTube API data removal requests have
a shorter deadline: as soon as possible and within7days. Use the channel panel's Remove for a
YouTube-only request (it does not require cancelling billing), or the approved operator workspace
procedure if the requester cannot sign in. Do not wait for the full account's30day deadline
to remove YouTube API data.
