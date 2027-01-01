/** Watchlist forget SQL on local PostgreSQL WASM, never a remote database.
 * BILLING_PGLITE_DIR=/Users/nav/muse-tools/pglite/node_modules/@electric-sql/pglite node tests/watchlist_forget_sql.mjs
 */
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const base = process.env.BILLING_PGLITE_DIR;
if (!base) throw new Error('Set BILLING_PGLITE_DIR to a local @electric-sql/pglite installation');
const { PGlite } = await import(pathToFileURL(resolve(base, 'dist/index.js')));
const { pgcrypto } = await import(pathToFileURL(resolve(base, 'dist/contrib/pgcrypto.js')));
const db = new PGlite({ extensions: { pgcrypto } });
const sql = (path) => readFile(new URL(path, import.meta.url), 'utf8');

await db.exec(`create role anon; create role authenticated; create role service_role bypassrls;
create schema auth; create schema extensions; create table auth.users(id uuid primary key);
create function auth.uid() returns uuid language sql as 'select null::uuid';`);
await db.exec(await sql('../supabase/muse_schema.sql'));
await db.exec(await sql('../supabase/migrations/watchlist_checks.sql'));
await db.exec(await sql('../supabase/migrations/watchlist_forget.sql'));
await db.exec('set role service_role');

const call = async (q, args = []) => (await db.query(`select ${q} as r`, args)).rows[0].r;

const U1 = '11111111-1111-4111-8111-111111111111';
const U2 = '22222222-2222-4222-8222-222222222222';

async function seedUser(id) {
  await db.exec('reset role');
  await db.query('insert into auth.users (id) values ($1)', [id]);
  await db.exec('set role service_role');
}

async function seedChecks(userId, urls) {
  const checks = urls.map((siteUrl) => ({
    site_url: siteUrl,
    status: 'first_check',
    checked_at: '2026-12-20T10:00:00Z',
    summary: `Baseline for ${siteUrl}`,
    error: '',
    partial: false,
    result: { url: siteUrl, status: 'first_check' },
    snapshot: { pages: [{ loc: `${siteUrl}/home`, title: 'Home' }] },
  }));
  await call('public.muse_watchlist_save($1, $2, $3::jsonb, $4)', [
    userId,
    'manual',
    JSON.stringify(checks),
    urls,
  ]);
}

let passed = 0;
async function test(name, fn) {
  await db.exec('begin');
  try {
    await fn();
    passed++;
    console.log(`PASS ${name}`);
  } finally {
    await db.exec('rollback');
  }
}

try {
  await test('anon and authenticated cannot execute muse_watchlist_forget, service_role can', async () => {
    await seedUser(U1);
    for (const role of ['anon', 'authenticated']) {
      await db.exec(`savepoint deny_${role}; reset role; set role ${role}`);
      await assert.rejects(
        call('public.muse_watchlist_forget($1, $2::text[])', [U1, ['https://alpha.example']]),
      );
      await db.exec(`rollback to savepoint deny_${role}; reset role; set role service_role`);
    }
    const ok = await call('public.muse_watchlist_forget($1, $2::text[])', [
      U1,
      ['https://alpha.example'],
    ]);
    assert.deepEqual(ok, { deleted: 0 });
  });

  await test('deletes only named sites for that account and leaves other sites and accounts intact', async () => {
    await seedUser(U1);
    await seedUser(U2);
    await seedChecks(U1, ['https://alpha.example', 'https://beta.example', 'https://gamma.example']);
    await seedChecks(U2, ['https://alpha.example', 'https://delta.example']);

    const res = await call('public.muse_watchlist_forget($1, $2::text[])', [
      U1,
      ['https://alpha.example', 'https://gamma.example', 'https://missing.example'],
    ]);
    assert.deepEqual(res, { deleted: 2 });

    const u1After = await call('public.muse_watchlist_get($1, false)', [U1]);
    assert.deepEqual(
      u1After.checks.map((c) => c.site_url),
      ['https://beta.example'],
    );

    const u2After = await call('public.muse_watchlist_get($1, false)', [U2]);
    assert.deepEqual(
      u2After.checks.map((c) => c.site_url),
      ['https://alpha.example', 'https://delta.example'],
    );
  });

  await test('schedule row is unchanged when forgetting sites', async () => {
    await seedUser(U1);
    await seedChecks(U1, ['https://alpha.example', 'https://beta.example']);

    await db.query(
      `update muse_private.watchlist_schedule
       set next_check_at = '2027-01-05T13:00:00Z'::timestamptz,
           last_auto_check_at = '2026-12-29T13:00:00Z'::timestamptz,
           claimed_until = '2026-12-30T13:10:00Z'::timestamptz,
           paused = true,
           updated_at = '2026-12-30T13:00:00Z'::timestamptz
       where user_id = $1`,
      [U1],
    );
    const before = (
      await db.query(
        `select next_check_at, last_auto_check_at, claimed_until, paused, updated_at
         from muse_private.watchlist_schedule where user_id = $1`,
        [U1],
      )
    ).rows[0];

    const res = await call('public.muse_watchlist_forget($1, $2::text[])', [
      U1,
      ['https://alpha.example', 'https://beta.example'],
    ]);
    assert.deepEqual(res, { deleted: 2 });

    const after = (
      await db.query(
        `select next_check_at, last_auto_check_at, claimed_until, paused, updated_at
         from muse_private.watchlist_schedule where user_id = $1`,
        [U1],
      )
    ).rows[0];
    assert.deepEqual(after, before);
  });

  await test('null or empty list deletes nothing, 50 URLs succeed, and 51 URLs are refused', async () => {
    await seedUser(U1);
    await seedChecks(U1, ['https://alpha.example']);

    const emptyRes = await call('public.muse_watchlist_forget($1, $2::text[])', [U1, []]);
    assert.deepEqual(emptyRes, { deleted: 0 });

    const nullRes = await call('public.muse_watchlist_forget($1, $2::text[])', [U1, null]);
    assert.deepEqual(nullRes, { deleted: 0 });

    const nullUserRes = await call('public.muse_watchlist_forget($1, $2::text[])', [
      null,
      ['https://alpha.example'],
    ]);
    assert.deepEqual(nullUserRes, { deleted: 0 });

    const stillThere = await call('public.muse_watchlist_get($1, false)', [U1]);
    assert.equal(stillThere.checks.length, 1);

    const fifty = Array.from({ length: 50 }, (_, i) => `https://site-${i}.example`);
    const fiftyRes = await call('public.muse_watchlist_forget($1, $2::text[])', [U1, fifty]);
    assert.deepEqual(fiftyRes, { deleted: 0 });

    const fiftyOne = Array.from({ length: 51 }, (_, i) => `https://site-${i}.example`);
    await db.exec('savepoint too_many');
    await assert.rejects(
      call('public.muse_watchlist_forget($1, $2::text[])', [U1, fiftyOne]),
      /Too many site URLs/,
    );
    await db.exec('rollback to savepoint too_many');
  });

  await test('rollback drops muse_watchlist_forget without touching watchlist_checks or other functions', async () => {
    await db.exec('reset role');
    await db.exec(await sql('../supabase/migrations/watchlist_forget_rollback.sql'));
    const forgetFn = await db.query(
      `select count(*)::int n from pg_proc where proname = 'muse_watchlist_forget'`,
    );
    assert.equal(forgetFn.rows[0].n, 0);
    const otherFns = await db.query(
      `select count(*)::int n from pg_proc where proname like 'muse_watchlist_%'`,
    );
    assert.equal(otherFns.rows[0].n, 4);
    const tables = await db.query(
      `select count(*)::int n from pg_tables
       where schemaname = 'muse_private'
         and tablename in ('watchlist_checks', 'watchlist_schedule')`,
    );
    assert.equal(tables.rows[0].n, 2);
  });

  console.log(`${passed} watchlist forget SQL checks passed`);
} catch (err) {
  console.error(err);
  await db.close();
  process.exit(1);
}
await db.close();
