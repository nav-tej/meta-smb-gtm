/** Offline PGlite contract for setup_daily_pool_billed_failures.sql (additive over setup_daily_pool.sql).
 * Mutation flags alter only in-memory SQL. */
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';

const base = process.env.BILLING_PGLITE_DIR;
if (!base) throw Error('BILLING_PGLITE_DIR required');
const {PGlite} = await import(pathToFileURL(resolve(base, 'dist/index.js')));
const {pgcrypto} = await import(pathToFileURL(resolve(base, 'dist/contrib/pgcrypto.js')));
const db = new PGlite({extensions: {pgcrypto}});
const sql = p => readFile(new URL('../supabase/migrations/' + p, import.meta.url), 'utf8');

let migration = await sql('setup_daily_pool_billed_failures.sql');
if (process.argv.includes('--mutate-ignore-failure-cost')) {
  migration = migration.replace(
    'if p_cost_micros > 0 then',
    'if p_success and p_cost_micros > 0 then',
  );
}
if (process.argv.includes('--mutate-penalize-seller')) {
  migration = migration.replace('if p_success then', 'if true then');
}

await db.exec(`create role anon; create role authenticated; create role service_role bypassrls;
 create schema auth; create schema extensions; create table auth.users(id uuid primary key);
 create function auth.uid() returns uuid language sql as 'select null::uuid';`);
await db.exec(await readFile(new URL('../supabase/muse_schema.sql', import.meta.url), 'utf8'));
for (const file of [
  'billing_repair.sql',
  'run_refunds.sql',
  'abuse_controls.sql',
  'setup_runs.sql',
  'setup_daily_pool.sql',
]) {
  await db.exec(await sql(file));
}

const settleSnapshot = async () =>
  (
    await db.query(`select proname, pg_get_function_identity_arguments(oid) args,
      pg_get_functiondef(oid) definition, proacl::text acl
      from pg_proc where pronamespace='public'::regnamespace
      and proname='muse_settle_setup_call' order by args`)
  ).rows;
const originalSettle = await settleSnapshot();

// Idempotent apply on top of setup_daily_pool.sql
await db.exec(migration);
await db.exec(migration);

let seq = 0;
async function user() {
  const id = '00000000-0000-4000-8000-' + String(++seq).padStart(12, '0');
  await db.query('insert into auth.users values($1)', [id]);
  return id;
}
async function userAsOwner() {
  await db.exec('reset role');
  const u = await user();
  await db.exec('set role service_role');
  return u;
}
async function rpc(name, args) {
  return (
    await db.query(
      `select public.${name}(${args.map((_, i) => '$' + (i + 1)).join(',')}) r`,
      args,
    )
  ).rows[0].r;
}
const reserve = (u, s = 'posts', n = 0, c = 0, e = 125000, p = 5000000) =>
  rpc('muse_reserve_setup_call', [u, s, n, c, e, p]);
const settle = (u, id, ok = true, c = 10000) =>
  rpc('muse_settle_setup_call', [u, id, ok, c]);
const row = async u =>
  (await db.query('select * from muse_private.setup_runs where user_id=$1', [u])).rows[0];
const today = "(clock_timestamp() at time zone 'UTC')::date";
const daily = async () =>
  Number(
    (
      await db.query(
        `select coalesce(sum(spent_micros),0) n from muse_private.setup_daily_spend where day=${today}`,
      )
    ).rows[0].n,
  );
const expire = u =>
  db.query(
    "update muse_private.setup_runs set lease_until=clock_timestamp()-interval '1 second' where user_id=$1",
    [u],
  );

let checks = 0;
async function test(name, fn) {
  await fn();
  checks++;
  console.log('ok ' + checks + ' ' + name);
}
async function isolated(name, fn) {
  await test(name, async () => {
    await db.exec('begin');
    try {
      await db.exec('delete from muse_private.setup_runs; delete from muse_private.setup_daily_spend');
      await fn();
    } finally {
      await db.exec('rollback');
    }
  });
}

await db.exec('set role service_role');

await isolated('billed failure counts against daily pool without charging seller', async () => {
  const u = await userAsOwner();
  const r = await reserve(u, 'posts');
  assert.equal(r.allowed, true);
  const s = await settle(u, r.reservation_id, false, 45000);
  assert.equal(s.settled, true);
  assert.equal(s.calls_used, 0);
  assert.equal(s.cost_micros, 0);
  const v = await row(u);
  assert.equal(v.calls_used, 0);
  assert.equal(v.cost_micros, 0);
  assert.equal(v.posts_completed_at, null);
  assert.equal(v.reservation_id, null);
  assert.equal(await daily(), 45000);
  // Seller can retry immediately.
  const retry = await reserve(u, 'posts');
  assert.equal(retry.allowed, true);
});

await isolated('unbilled failure adds zero to daily pool and releases lease', async () => {
  const u = await userAsOwner();
  const r = await reserve(u, 'market');
  const s = await settle(u, r.reservation_id, false, 0);
  assert.equal(s.settled, true);
  assert.equal(await daily(), 0);
  assert.equal((await row(u)).calls_used, 0);
  assert.equal((await reserve(u, 'market')).allowed, true);
});

await isolated('repeated billed failures exhaust daily pool across accounts', async () => {
  const a = await userAsOwner();
  const b = await userAsOwner();
  const r1 = await reserve(a, 'posts', 0, 0, 125000, 200000);
  assert.equal(r1.allowed, true);
  await settle(a, r1.reservation_id, false, 90000);
  assert.equal(await daily(), 90000);
  // Remaining pool is 110000 < 125000 reservation -> blocked for every account.
  const blocked = await reserve(b, 'market', 0, 0, 125000, 200000);
  assert.equal(blocked.allowed, false);
  assert.equal(blocked.code, 'setup_daily_pool');
  assert.equal(blocked.status_code, 429);
});

await isolated('duplicate or expired failure settlement is fenced and never double-counts', async () => {
  const u = await userAsOwner();
  const r = await reserve(u, 'posts');
  assert.equal((await settle(u, r.reservation_id, false, 40000)).settled, true);
  assert.equal(await daily(), 40000);
  const dup = await settle(u, r.reservation_id, false, 40000);
  assert.equal(dup.settled, false);
  assert.equal(dup.status_code, 409);
  assert.equal(await daily(), 40000);

  const r2 = await reserve(u, 'posts');
  await expire(u);
  const stale = await settle(u, r2.reservation_id, false, 50000);
  assert.equal(stale.settled, false);
  assert.equal(stale.status_code, 409);
  assert.equal(await daily(), 40000);
});

await isolated('success settlement still updates daily spend and seller totals once', async () => {
  const u = await userAsOwner();
  const r = await reserve(u, 'market');
  const s = await settle(u, r.reservation_id, true, 32000);
  assert.equal(s.settled, true);
  assert.equal(s.calls_used, 1);
  assert.equal(s.cost_micros, 32000);
  assert.equal(await daily(), 32000);
  assert.ok((await row(u)).market_completed_at);
});

await isolated('negative failure cost is rejected without releasing lease or altering spend', async () => {
  const u = await userAsOwner();
  const r = await reserve(u, 'posts');
  const bad = await settle(u, r.reservation_id, false, -1);
  assert.equal(bad.settled, false);
  assert.equal(bad.status_code, 400);
  assert.equal(await daily(), 0);
  assert.equal((await row(u)).reservation_id, r.reservation_id);
});

await db.exec('reset role');

await test('security invoker, fixed search path, and service_role-only execute preserved', async () => {
  const f = (
    await db.query(
      "select prosecdef, proconfig from pg_proc where oid='public.muse_settle_setup_call(uuid,uuid,boolean,bigint)'::regprocedure",
    )
  ).rows[0];
  assert.equal(f.prosecdef, false);
  assert.deepEqual(f.proconfig, ['search_path=""']);
  assert.equal(
    (
      await db.query(
        "select has_function_privilege('service_role','public.muse_settle_setup_call(uuid,uuid,boolean,bigint)','execute') ok",
      )
    ).rows[0].ok,
    true,
  );
  for (const role of ['anon', 'authenticated']) {
    assert.equal(
      (
        await db.query(
          "select has_function_privilege($1,'public.muse_settle_setup_call(uuid,uuid,boolean,bigint)','execute') ok",
          [role],
        )
      ).rows[0].ok,
      false,
    );
  }
});

await test('rollback restores exact setup_daily_pool definition and preserves history; reapply works', async () => {
  const u = await user();
  await db.exec('set role service_role');
  const r = await reserve(u, 'posts');
  await settle(u, r.reservation_id, false, 33333);
  assert.equal(await daily(), 33333);
  await db.exec('reset role');

  const rollback = await sql('setup_daily_pool_billed_failures_rollback.sql');
  await db.exec(rollback);
  await db.exec(rollback);
  assert.deepEqual(await settleSnapshot(), originalSettle);
  assert.equal(await daily(), 33333);

  await db.exec('set role service_role');
  const r2 = await reserve(u, 'posts');
  await settle(u, r2.reservation_id, false, 22222);
  assert.equal(await daily(), 33333);
  await db.exec('reset role');

  await db.exec(migration);
  await db.exec('set role service_role');
  const r3 = await reserve(u, 'posts');
  await settle(u, r3.reservation_id, false, 11111);
  assert.equal(await daily(), 44444);
  await db.exec('reset role');
});

await db.close();
console.log(`setup billed failures SQL: ${checks} checks passed`);
