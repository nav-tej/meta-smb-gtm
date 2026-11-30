/** Disposable local PostgreSQL WASM. No credentials, network, or hosted database. */
const assert = require('node:assert/strict');
const {readFileSync, existsSync} = require('node:fs');
const {resolve} = require('node:path');
const {pathToFileURL} = require('node:url');

(async () => {
  const base = process.env.BILLING_PGLITE_DIR;
  assert.ok(base, 'BILLING_PGLITE_DIR required');
  const pkg = existsSync(resolve(base, 'dist/index.js')) ? base : resolve(base, 'node_modules/@electric-sql/pglite');
  const {PGlite} = await import(pathToFileURL(resolve(pkg, 'dist/index.js')));
  const {pgcrypto} = await import(pathToFileURL(resolve(pkg, 'dist/contrib/pgcrypto.js')));
  const db = new PGlite({extensions: {pgcrypto}});
  const sql = p => readFileSync(resolve(__dirname, '../supabase', p), 'utf8');
  const A = 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa', B = 'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb';
  const cutoff = '2026-11-01T12:00:00Z'; // Nov 30 minus 29 days.
  const call = async (name, args) => (await db.query(`select public.${name}(${args.map((_, i) => '$' + (i + 1)).join(',')}) as r`, args)).rows[0].r;
  const purge = async (limit = 200, date = cutoff) => {
    const result = await call('muse_purge_youtube_channels', [date, limit]);
    assert.deepEqual(Object.keys(result).sort(), ['allowed', 'deleted']);
    assert.equal(result.allowed, true);
    assert.equal(Number.isInteger(result.deleted), true);
    return result.deleted;
  };
  const claim = (name = 'youtube_purge', run = A, seconds = 300) => call('muse_claim_job', [name, run, seconds]);
  let serial = 0;
  async function seed(channel, absent = false) {
    const id = `00000000-0000-4000-8000-${String(++serial).padStart(12, '0')}`;
    const document = {preferences: {tone: 'warm', content_sources: {youtube: [{id: 'pasted'}], youtube_channel_refresh: {at: 'marker', token: 'keep'}, other: {keep: true}}}, drafts: ['keep'], onboarding: {name: 'seller'}};
    if (!absent) document.preferences.content_sources.youtube_channel = channel;
    await db.exec('reset role');
    await db.query('insert into auth.users(id) values($1)', [id]);
    await db.query('insert into public.muse_workspaces(user_id,document,version,updated_at) values($1,$2,7,\'2026-01-01Z\')', [id, document]);
    await db.exec('set role service_role');
    return {id, document};
  }
  const row = async id => (await db.query('select document,version,updated_at::text as updated_at from public.muse_workspaces where user_id=$1', [id])).rows[0];
  async function denied(query, role) {
    await db.exec(`savepoint denied; set local role ${role}`);
    await assert.rejects(db.query(query), /permission denied/);
    await db.exec('rollback to savepoint denied');
  }
  try {
    await db.exec(`create role anon; create role authenticated; create role service_role bypassrls; create schema auth; create schema extensions; create table auth.users(id uuid primary key); create function auth.uid() returns uuid language sql as 'select null::uuid';`);
    for (const p of ['muse_schema.sql', 'migrations/digest_subscribers.sql', 'migrations/digest_send_lease.sql']) await db.exec(sql(p));
    const original = (await db.query("select pg_get_functiondef('public.muse_claim_job(text,uuid,integer)'::regprocedure) as d")).rows[0].d;
    let migration = sql('migrations/youtube_channel_purge.sql');
    const mutation = process.env.YOUTUBE_PURGE_SQL_MUTATION;
    if (mutation === 'whole_sources') migration = migration.replace("w.document #- '{preferences,content_sources,youtube_channel}'", "w.document #- '{preferences,content_sources}'");
    if (mutation === 'authenticated') migration = migration.replace('commit;', 'grant execute on function public.muse_purge_youtube_channels(timestamptz,integer) to authenticated; commit;');
    if (mutation === 'late_cutoff') migration = migration.replace('v_fetched <= p_cutoff', "v_fetched <= p_cutoff - interval '2 days'");
    await db.exec(migration);
    await db.exec(migration); // Apply twice: no accidental reset or duplicate constraint.
    await db.exec('set role service_role');
    const cases = {
      async deletion() {
        for (const date of ['2026-10-01T12:00:00Z', '2026-10-31T12:00:00Z', cutoff, '2026-11-01T04:00:00-08:00']) {
          const item = await seed({fetched_at: date, title: 'private metadata'});
          assert.equal(await purge(), 1);
          assert.equal((await row(item.id)).document.preferences.content_sources.youtube_channel, undefined);
        }
        for (const date of ['2026-11-02T12:00:00Z', '2026-11-01T12:00:00.000001Z']) {
          const item = await seed({fetched_at: date});
          const before = await row(item.id);
          assert.equal(await purge(), 0);
          assert.deepEqual(await row(item.id), before);
        }
        assert.equal(await purge(200, '2026-11-03T12:00:00Z'), 2, 'uses supplied cutoff');
      },
      async malformed() {
        for (const channel of [null, {}, [], 'broken', {fetched_at: null}, {fetched_at: ''}, {fetched_at: 'garbage'}, {fetched_at: '2026-02-30T00:00:00Z'}, {fetched_at: 'infinity'}, {fetched_at: '-infinity'}, {fetched_at: 'now'}, {fetched_at: {}}, {fetched_at: 123}, {fetched_at: '2026-11-20'}, {fetched_at: '2026-11-20T12:00:00'}, {fetched_at: '9999-12-31T00:00:00Z'}]) {
          const item = await seed(channel);
          assert.equal(await purge(), 1, JSON.stringify(channel));
          assert.equal((await row(item.id)).document.preferences.content_sources.youtube_channel, undefined);
        }
        const item = await seed(null, true);
        const before = await row(item.id);
        assert.equal(await purge(), 0);
        assert.deepEqual(await row(item.id), before);
      },
      async isolation() {
        const item = await seed({fetched_at: '2026-10-01T00:00:00Z', title: 'remove'});
        const before = await row(item.id);
        delete before.document.preferences.content_sources.youtube_channel;
        assert.equal(await purge(), 1);
        assert.deepEqual(await row(item.id), before, 'only channel changes; version, updated_at, hourly marker stay');
        assert.equal(await purge(), 0);
      },
      async bounds() {
        for (let i = 0; i < 5; i++) await seed({fetched_at: '2026-10-01T00:00:00Z'});
        for (const args of [[0, cutoff], [-1, cutoff], [1001, cutoff], [null, cutoff], [1, null], [1, 'infinity']]) {
          await db.exec('savepoint invalid');
          await assert.rejects(purge(...args), /Invalid purge bounds/);
          await db.exec('rollback to savepoint invalid');
        }
        assert.equal(await purge(2), 2);
        assert.equal(await purge(2), 2);
        assert.equal(await purge(2), 1);
        assert.equal(await purge(2), 0);
      },
      async permissions() {
        for (const role of ['anon', 'authenticated']) {
          await denied(`select public.muse_purge_youtube_channels('${cutoff}',200)`, role);
          await denied(`select public.muse_claim_job('youtube_purge','${A}',300)`, role);
          await denied(`select muse_private.youtube_channel_expired('bad','${cutoff}')`, role);
        }
        for (const role of ['anon', 'authenticated', 'service_role']) {
          const result = (await db.query("select has_function_privilege($1,'public.muse_purge_youtube_channels(timestamptz,integer)','execute') as allowed", [role])).rows[0];
          assert.equal(result.allowed, role === 'service_role');
        }
      },
      async concurrency() {
        const definition = (await db.query("select pg_get_functiondef('public.muse_purge_youtube_channels(timestamptz,integer)'::regprocedure) as d")).rows[0].d;
        assert.match(definition, /for update skip locked/i);
        const query = definition.match(/with candidates as materialized[\s\S]*?from purged;/i)[0].replace('into v_count', '').replaceAll('p_limit', '2').replaceAll('p_cutoff', `'${cutoff}'::timestamptz`);
        const plan = (await db.query('explain (format json) ' + query)).rows[0]['QUERY PLAN'][0].Plan;
        const locks = n => n['Node Type'] === 'LockRows' || (n.Plans || []).some(locks);
        assert.ok(locks(plan), 'actual planner acquires row locks');
        for (let i = 0; i < 5; i++) await seed({fetched_at: '2026-10-01T00:00:00Z'});
        const results = await Promise.all([purge(3), purge(3), purge(3)]);
        assert.equal(results.reduce((a, b) => a + b, 0), 5);
        assert.equal(await purge(), 0);
        // PGlite queues one session: this is not a multi-session SKIP LOCKED stress test.
      },
      async leases() {
        const results = await Promise.all([claim(), claim('youtube_purge', B)]);
        assert.equal(results.filter(r => r.claimed).length, 1);
        assert.equal((await claim('monitor')).claimed, true);
        for (const name of [null, '', 'other']) assert.equal((await claim(name)).allowed, false);
        assert.equal((await claim('youtube_purge', null)).allowed, false);
        for (const seconds of [null, 29, 601]) assert.equal((await claim('youtube_purge', A, seconds)).allowed, false);
        await db.query("update muse_private.job_leases set claimed_until=clock_timestamp()-interval '1 second' where name='youtube_purge'");
        assert.equal((await claim('youtube_purge', B)).claimed, true);
        await call('muse_release_job', ['youtube_purge', A]);
        assert.equal((await claim()).claimed, false);
        await call('muse_release_job', ['youtube_purge', B]);
        assert.equal((await claim()).claimed, true);
      },
      async rollback() {
        await claim(); await claim('monitor');
        const before = (await db.query("select * from muse_private.job_leases where name='monitor'")).rows;
        await db.exec('reset role');
        await db.exec(sql('migrations/youtube_channel_purge_rollback.sql'));
        await db.exec(sql('migrations/youtube_channel_purge_rollback.sql'));
        assert.equal((await db.query("select pg_get_functiondef('public.muse_claim_job(text,uuid,integer)'::regprocedure) as d")).rows[0].d, original);
        assert.deepEqual((await db.query('select * from muse_private.job_leases')).rows, before);
        await db.exec('set role service_role');
        assert.equal((await claim()).allowed, false);
        assert.equal((await claim('monitor', B)).claimed, false);
        await assert.rejects(purge(), /does not exist/);
        await assert.rejects(db.query("insert into muse_private.job_leases values('youtube_purge',$1,now())", [B]), /check constraint/);
      },
    };
    const selected = process.argv[2];
    assert.ok(cases[selected], 'known case required');
    if (selected !== 'rollback') await db.exec('begin');
    await cases[selected]();
    if (selected !== 'rollback') await db.exec('rollback');
    console.log('PASS ' + selected);
  } finally { await db.close(); }
})().catch(err => {console.error(err); process.exitCode = 1;});
