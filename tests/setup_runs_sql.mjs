/** Local PostgreSQL contract. PGlite queues concurrent submissions on one connection;
 * Promise.all checks last-slot admission, not multi-backend lock contention.
 * Mutation flags change only the in-memory migration text, never repository files.
 * 2026-12-06 resume: preserved interrupted reserve/settle and deletion changes.
 * Handoff checkpoint 2026-12-06: SQL slice complete; ownership released to parent.
 * Changed setup_runs.sql + rollback + this contract + test_setup_runs_sql.py;
 * preserved/reviewed account_deletion.sql, delete_account.py and deletion bridge.
 * Verified: node tests/setup_runs_sql.mjs => 23/23.
 * Same command with --mutate-document-only => exit 1 at check 2 (1 != 2);
 * with --mutate-failure-count => exit 1 at check 5 (1 != 0): 2/2 caught.
 * python -m pytest -q -p no:cacheprovider tests/test_setup_runs_sql.py
 * tests/test_account_deletion.py => 29 passed (1 wrapper + 28 deletion), 19.78s.
 * Env: DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= PYTHONDONTWRITEBYTECODE=1
 * BILLING_PGLITE_DIR=/Users/nav/muse-tools/pglite/node_modules/@electric-sql/pglite.
 * Python/ruff: /Users/nav/meta-smb-gtm/.venv/bin/{python,ruff}.
 * ruff check --no-cache and ruff format --check --no-cache on
 * scripts/delete_account.py tests/test_setup_runs_sql.py passed; git diff --check passed.
 * No blockers/running processes. Parent next: runtime integration test and full gate.
 * No hosted SQL, dotenv, deployment, or commit performed.
 */
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
const base=process.env.BILLING_PGLITE_DIR;
if(!base) throw Error('BILLING_PGLITE_DIR required');
const {PGlite}=await import(pathToFileURL(resolve(base,'dist/index.js')));
const db=new PGlite();
const sql=p=>readFile(new URL('../supabase/migrations/'+p,import.meta.url),'utf8');
let migration=await sql('setup_runs.sql');
if(process.argv.includes('--mutate-document-only')) migration=migration.replace('greatest(calls_used,p_legacy_calls)','p_legacy_calls').replace('greatest(cost_micros,p_legacy_cost_micros)','p_legacy_cost_micros');
if(process.argv.includes('--mutate-failure-count')) migration=migration.replace('if p_success then','if true then');
await db.exec(`create role anon;create role authenticated;create role service_role bypassrls;
 create schema auth;create schema muse_private;grant usage on schema muse_private to service_role;
 create table auth.users(id uuid primary key);`);
await db.exec(migration);
await db.exec(migration);
let checks=0;
async function test(name,fn){await fn();checks++;console.log('ok '+checks+' '+name);}
let seq=0;
async function user(){const id='00000000-0000-4000-8000-'+String(++seq).padStart(12,'0');await db.query('insert into auth.users values($1)',[id]);return id;}
async function rpc(name,args){return (await db.query(`select public.${name}(${args.map((_,i)=>'$'+(i+1)).join(',')}) r`,args)).rows[0].r;}
const reserve=(u,s='market',n=0,c=0,e=125000)=>rpc('muse_reserve_setup_call',[u,s,n,c,e]);
const read=u=>rpc('muse_read_setup_budget',[u]);
const settle=(u,id,ok=true,c=10000)=>rpc('muse_settle_setup_call',[u,id,ok,c]);
const row=async u=>(await db.query('select * from muse_private.setup_runs where user_id=$1',[u])).rows[0];
const expire=u=>db.query("update muse_private.setup_runs set lease_until=clock_timestamp()-interval '1 second' where user_id=$1",[u]);
await db.exec('set role service_role');
await test('default estimate and 120s lease',async()=>{const u=await userAsOwner();const r=await rpc('muse_reserve_setup_call',[u,'market',0,0]);assert.equal(r.allowed,true);assert.match(r.reservation_id,/^[a-f0-9-]{36}$/);const v=await row(u);assert.equal(v.reserved_micros,125000);const seconds=(await db.query('select extract(epoch from lease_until-clock_timestamp())::float8 s from muse_private.setup_runs where user_id=$1',[u])).rows[0].s;assert(seconds>115&&seconds<=120);});
async function userAsOwner(){await db.exec('reset role');const u=await user();await db.exec('set role service_role');return u;}
await test('two successful calls and completion independent of workspace',async()=>{const u=await userAsOwner();for(const step of ['market','posts']){const r=await reserve(u,step);assert.equal(r.allowed,true);assert.equal((await settle(u,r.reservation_id)).settled,true);}const v=await row(u);assert.equal(v.calls_used,2);assert.equal(v.cost_micros,20000);assert(v.market_completed_at&&v.posts_completed_at);assert.equal((await reserve(u)).allowed,false);});
await test('concurrent submissions for last slot admit exactly one',async()=>{const u=await userAsOwner();const results=await Promise.all([reserve(u,'market',1),reserve(u,'posts',1)]);assert.equal(results.filter(r=>r.allowed).length,1);const winner=results.find(r=>r.allowed);assert.equal((await settle(u,winner.reservation_id)).calls_used,2);assert.equal((await reserve(u)).allowed,false);});
await test('inclusive estimate boundary',async()=>{const u=await userAsOwner();assert.equal((await reserve(u,'market',0,125001)).allowed,false);assert.equal((await reserve(u,'market',0,125001,124999)).allowed,true);});
await test('failure releases slot without count cost or completion',async()=>{const u=await userAsOwner();const r=await reserve(u);const s=await settle(u,r.reservation_id,false,99999);assert.equal(s.settled,true);assert.equal(s.calls_used,0);assert.equal(s.cost_micros,0);assert.equal((await row(u)).market_completed_at,null);assert.equal((await reserve(u)).allowed,true);});
await test('expiry allows new UUID and fences old settlement',async()=>{const u=await userAsOwner();const a=await reserve(u);await expire(u);const b=await reserve(u,'posts');assert.equal(b.allowed,true);assert.notEqual(a.reservation_id,b.reservation_id);assert.equal((await settle(u,a.reservation_id)).settled,false);assert.equal((await row(u)).reservation_id,b.reservation_id);assert.equal((await settle(u,b.reservation_id)).calls_used,1);});
await test('expired settlement without replacement is refused',async()=>{const u=await userAsOwner();const r=await reserve(u);await expire(u);assert.equal((await settle(u,r.reservation_id)).settled,false);assert.equal((await row(u)).calls_used,0);});
await test('duplicate success and contradictory failure are no-ops',async()=>{const u=await userAsOwner();const r=await reserve(u);await settle(u,r.reservation_id,true,50000);for(const ok of [true,false]){const s=await settle(u,r.reservation_id,ok,100000);assert.equal(s.settled,false);assert.equal(s.allowed,false);assert.equal(s.calls_used,1);assert.equal(s.cost_micros,50000);}});
await test('failure cannot later be converted into success',async()=>{const u=await userAsOwner();const r=await reserve(u);await settle(u,r.reservation_id,false);assert.equal((await settle(u,r.reservation_id)).settled,false);assert.equal((await row(u)).calls_used,0);});
await test('legacy high-water marks survive lower values after refusal',async()=>{const u=await userAsOwner();assert.equal((await reserve(u,'market',2,210000)).allowed,false);const r=await reserve(u,'market',0,0);assert.equal(r.allowed,false);assert.equal(r.calls_used,2);assert.equal(r.cost_micros,210000);});
await test('busy reserve persists higher legacy values',async()=>{const u=await userAsOwner();const a=await reserve(u);assert.equal((await reserve(u,'market',1,200000)).allowed,false);await settle(u,a.reservation_id,false);const r=await reserve(u);assert.equal(r.allowed,false);assert.equal(r.calls_used,1);assert.equal(r.cost_micros,200000);});
await test('cost max is independent from call max',async()=>{const u=await userAsOwner();await reserve(u,'market',0,250000);const r=await reserve(u,'market',0,0,1);assert.equal(r.allowed,false);assert.equal(r.cost_micros,250000);});
await test('account isolation and wrong UUID',async()=>{const a=await userAsOwner(),b=await userAsOwner();const r=await reserve(a);assert.equal((await settle(b,r.reservation_id)).settled,false);assert.equal((await reserve(b)).allowed,true);assert.equal((await row(a)).calls_used,0);});
await test('refusal status codes match runtime RPC handling',async()=>{
 const busy=await userAsOwner();const pending=await reserve(busy);
 const capped=await userAsOwner(),cost=await userAsOwner();
 for(const [result,code] of [[await reserve(busy),'setup_busy'],[await reserve(capped,'market',2),'setup_call_limit'],[await reserve(cost,'market',0,250000),'setup_cost_limit']]){
  assert.equal(result.allowed,false);assert.equal(result.code,code);assert.equal(result.status_code,429);
 }
 assert.equal((await reserve(busy,'bad')).status_code,400);
 assert.equal((await settle(busy,pending.reservation_id,null)).status_code,400);
 await expire(busy);assert.equal((await settle(busy,pending.reservation_id)).status_code,409);
 assert.equal((await settle(await userAsOwner(),pending.reservation_id)).status_code,409);
});
await test('invalid inputs do not create reservations',async()=>{const u=await userAsOwner();for(const args of [[u,'bad',0,0,1],[u,null,0,0,1],[u,'market',-1,0,1],[u,'market',0,-1,1],[u,'market',0,0,0],[u,'market',0,0,null],[null,'market',0,0,1]])assert.equal((await rpc('muse_reserve_setup_call',args)).allowed,false);assert.equal(await row(u),undefined);const r=await reserve(u);for(const args of [[u,r.reservation_id,null,0],[u,r.reservation_id,true,-1],[u,null,true,0]])assert.equal((await rpc('muse_settle_setup_call',args)).settled,false);assert.equal((await row(u)).reservation_id,r.reservation_id);});
await test('actual over-estimate cost is retained and prevents admission',async()=>{const u=await userAsOwner();const r=await reserve(u);assert.equal((await settle(u,r.reservation_id,true,260000)).cost_micros,260000);assert.equal((await reserve(u)).allowed,false);});
await test('read missing account returns zero without creating a row',async()=>{
 const u=await userAsOwner();
 await db.exec('begin read only');
 try {assert.deepEqual(await read(u),{calls_used:0,cost_micros:0});}
 finally {await db.exec('rollback');}
 assert.equal(await row(u),undefined);
});
await test('read preserves totals completion and active or expired reservations',async()=>{
 const u=await userAsOwner(),other=await userAsOwner();
 const first=await reserve(u);await settle(u,first.reservation_id,true,54321);
 await reserve(u,'posts');await reserve(other);
 for(const expired of [false,true]){
  if(expired)await expire(u);
  const before=(await db.query('select * from muse_private.setup_runs order by user_id')).rows;
  await db.exec('begin read only');
  try {
   assert.deepEqual(await read(u),{calls_used:1,cost_micros:54321});
   assert.deepEqual(await read(other),{calls_used:0,cost_micros:0});
  } finally {await db.exec('rollback');}
  assert.deepEqual((await db.query('select * from muse_private.setup_runs order by user_id')).rows,before);
 }
});
await test('read rejects null identity without changing the ledger',async()=>{
 const before=(await db.query('select * from muse_private.setup_runs order by user_id')).rows;
 await assert.rejects(()=>read(null),e=>e.code==='22004');
 assert.deepEqual((await db.query('select * from muse_private.setup_runs order by user_id')).rows,before);
});
await db.exec('reset role');
await test('read is stable and execute is limited to service role',async()=>{
 const f=(await db.query("select provolatile,proacl::text from pg_proc where oid='public.muse_read_setup_budget(uuid)'::regprocedure")).rows[0];
 assert.equal(f.provolatile,'s');
 assert.equal((await db.query("select has_function_privilege('service_role','public.muse_read_setup_budget(uuid)','execute') ok")).rows[0].ok,true);
 const grants=(await db.query("select grantee from pg_proc, lateral aclexplode(proacl) where oid='public.muse_read_setup_budget(uuid)'::regprocedure and privilege_type='EXECUTE'")).rows;
 const roles=(await db.query("select oid from pg_roles where rolname in (current_user,'service_role')")).rows.map(r=>r.oid);
 assert(grants.every(g=>roles.includes(g.grantee)));
});
await test('RLS fixed search path invoker and no browser privileges',async()=>{assert.equal((await db.query("select relrowsecurity from pg_class where oid='muse_private.setup_runs'::regclass")).rows[0].relrowsecurity,true);for(const role of ['anon','authenticated']){for(const fn of ['muse_read_setup_budget(uuid)','muse_reserve_setup_call(uuid,text,integer,bigint,bigint)','muse_settle_setup_call(uuid,uuid,boolean,bigint)'])assert.equal((await db.query('select has_function_privilege($1,$2,\'execute\') ok',[role,'public.'+fn])).rows[0].ok,false);assert.equal((await db.query("select has_table_privilege($1,'muse_private.setup_runs','select,insert,update,delete') ok",[role])).rows[0].ok,false);await db.exec('set role '+role);await assert.rejects(()=>read('00000000-0000-4000-8000-000000000001'),e=>e.code==='42501');await assert.rejects(()=>reserve('00000000-0000-4000-8000-000000000001'),e=>e.code==='42501');await db.exec('reset role');}const f=(await db.query("select prosecdef,proconfig from pg_proc where proname in ('muse_read_setup_budget','muse_reserve_setup_call','muse_settle_setup_call')")).rows;assert.equal(f.length,3);for(const r of f){assert.equal(r.prosecdef,false);assert.deepEqual(r.proconfig,['search_path=""']);}});
await test('Auth deletion cascades owner only',async()=>{const a=await user(),b=await user();await reserve(a);await reserve(b);await db.query('delete from auth.users where id=$1',[a]);assert.equal(await row(a),undefined);assert(await row(b));});
await test('rollback repeat and reapply',async()=>{const rollback=await sql('setup_runs_rollback.sql');await db.exec(rollback);await db.exec(rollback);assert.equal((await db.query("select to_regclass('muse_private.setup_runs') r")).rows[0].r,null);assert.equal((await db.query("select count(*)::int n from pg_proc where proname in ('muse_read_setup_budget','muse_reserve_setup_call','muse_settle_setup_call')")).rows[0].n,0);await db.exec(migration);});
await db.close();
assert.equal(checks,23);
console.log('setup runs SQL: 23 checks passed');
