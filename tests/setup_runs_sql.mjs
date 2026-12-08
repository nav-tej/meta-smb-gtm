/** Offline PGlite contract. Concurrent submissions queue on one connection;
 * admission outcomes are tested, not multi-backend lock contention.
 * Mutation flags change only in-memory SQL. */
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
const base=process.env.BILLING_PGLITE_DIR;
if(!base) throw Error('BILLING_PGLITE_DIR required');
const {PGlite}=await import(pathToFileURL(resolve(base,'dist/index.js')));
const {pgcrypto}=await import(pathToFileURL(resolve(base,'dist/contrib/pgcrypto.js')));
const db=new PGlite({extensions:{pgcrypto}});
const sql=p=>readFile(new URL('../supabase/migrations/'+p,import.meta.url),'utf8');
let migration=await sql('setup_daily_pool.sql');
if(process.argv.includes('--mutate-document-only')) migration=migration.replace('greatest(calls_used,p_legacy_calls)','p_legacy_calls').replace('greatest(cost_micros,p_legacy_cost_micros)','p_legacy_cost_micros');
if(process.argv.includes('--mutate-failure-count')) migration=migration.replace('if p_success then','if true then');
if(process.argv.includes('--mutate-live-leases')) migration=migration.replace('v_spent::numeric + v_live + p_reserved_micros','v_spent::numeric + 0 + p_reserved_micros');
if(process.argv.includes('--mutate-failed-cost')) migration=migration.replace('    if p_success then\n', '    if not p_success then\n        update muse_private.setup_daily_spend set spent_micros=spent_micros+p_cost_micros where day=v_day;\n    end if;\n    if p_success then\n');
await db.exec(`create role anon;create role authenticated;create role service_role bypassrls;
 create schema auth;create schema extensions;create table auth.users(id uuid primary key);
 create function auth.uid() returns uuid language sql as 'select null::uuid';`);
await db.exec(await readFile(new URL('../supabase/muse_schema.sql',import.meta.url),'utf8'));
for(const file of ['billing_repair.sql','run_refunds.sql','abuse_controls.sql']) await db.exec(await sql(file));
await db.exec(await sql('setup_runs.sql'));
const functionSnapshot=async()=> (await db.query(`select proname,pg_get_function_identity_arguments(oid) args,
 pg_get_functiondef(oid) definition,proacl::text acl from pg_proc where pronamespace='public'::regnamespace
 and proname in ('muse_read_setup_budget','muse_reserve_setup_call','muse_settle_setup_call',
 'muse_begin_operation','muse_reserve_provider') order by proname,args`)).rows;
const originalFunctions=await functionSnapshot();
const upgradedUser='00000000-0000-4000-8000-000000900000';
await db.query('insert into auth.users values($1)',[upgradedUser]);
const oldLease=(await db.query("select public.muse_reserve_setup_call($1,'market',0,0) r",[upgradedUser])).rows[0].r;
await db.query('select public.muse_settle_setup_call($1,$2,true,12345)',[upgradedUser,oldLease.reservation_id]);
await db.query("select public.muse_reserve_setup_call($1,'posts',0,0)",[upgradedUser]);
const originalRow=(await db.query('select to_jsonb(r) r from muse_private.setup_runs r where user_id=$1',[upgradedUser])).rows[0].r;

await db.exec(migration);
await db.exec(migration);
let checks=0;
async function test(name,fn){await fn();checks++;console.log('ok '+checks+' '+name);}
assert.deepEqual((await db.query("select to_jsonb(r)-'operation_id' r from muse_private.setup_runs r where user_id=$1",[upgradedUser])).rows[0].r,originalRow);
assert.equal((await db.query("select to_regprocedure('public.muse_reserve_setup_call(uuid,text,integer,bigint,bigint)') r")).rows[0].r,null);
assert.equal((await db.query("select count(*)::int n from pg_proc where proname='muse_reserve_setup_call' and pronamespace='public'::regnamespace")).rows[0].n,1);

let seq=0;
async function user(){const id='00000000-0000-4000-8000-'+String(++seq).padStart(12,'0');await db.query('insert into auth.users values($1)',[id]);return id;}
async function rpc(name,args){return (await db.query(`select public.${name}(${args.map((_,i)=>'$'+(i+1)).join(',')}) r`,args)).rows[0].r;}
const reserve=(u,s='market',n=0,c=0,e=125000,p=5000000)=>rpc('muse_reserve_setup_call',[u,s,n,c,e,p]);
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
 try {assert.deepEqual(await read(u),{allowed:true,calls_used:0,cost_micros:0});}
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
   assert.deepEqual(await read(u),{allowed:true,calls_used:1,cost_micros:54321});
   assert.deepEqual(await read(other),{allowed:true,calls_used:0,cost_micros:0});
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
await test('RLS fixed search path invoker and no browser privileges',async()=>{assert.equal((await db.query("select relrowsecurity from pg_class where oid='muse_private.setup_runs'::regclass")).rows[0].relrowsecurity,true);for(const role of ['anon','authenticated']){for(const fn of ['muse_read_setup_budget(uuid)','muse_reserve_setup_call(uuid,text,integer,bigint,bigint,bigint)','muse_settle_setup_call(uuid,uuid,boolean,bigint)'])assert.equal((await db.query('select has_function_privilege($1,$2,\'execute\') ok',[role,'public.'+fn])).rows[0].ok,false);assert.equal((await db.query("select has_table_privilege($1,'muse_private.setup_runs','select,insert,update,delete') ok",[role])).rows[0].ok,false);await db.exec('set role '+role);await assert.rejects(()=>read('00000000-0000-4000-8000-000000000001'),e=>e.code==='42501');await assert.rejects(()=>reserve('00000000-0000-4000-8000-000000000001'),e=>e.code==='42501');await db.exec('reset role');}const f=(await db.query("select prosecdef,proconfig from pg_proc where proname in ('muse_read_setup_budget','muse_reserve_setup_call','muse_settle_setup_call')")).rows;assert.equal(f.length,3);for(const r of f){assert.equal(r.prosecdef,false);assert.deepEqual(r.proconfig,['search_path=""']);}});
await test('Auth deletion cascades owner only',async()=>{const a=await user(),b=await user();await reserve(a);await reserve(b);await db.query('delete from auth.users where id=$1',[a]);assert.equal(await row(a),undefined);assert(await row(b));});
async function isolated(name,fn){await test(name,async()=>{await db.exec('begin');try{await db.exec('delete from muse_private.setup_runs; delete from muse_private.setup_daily_spend; delete from muse_private.provider_reservations; delete from muse_private.operations');await fn();}finally{await db.exec('rollback');}});}
const today="(clock_timestamp() at time zone 'UTC')::date";
const daily=async()=>Number((await db.query(`select coalesce(sum(spent_micros),0) n from muse_private.setup_daily_spend where day=${today}`)).rows[0].n);
const beginSetup=(u,id,ip='a'.repeat(64))=>rpc('muse_begin_setup_operation',[u,ip,crypto.randomUUID(),null,id]);
const provider=(op,lease,call=crypto.randomUUID(),kind='spark',model='muse-spark-1.3')=>rpc('muse_reserve_setup_provider',[op,kind,10000,model,call,lease]);
const pool=async()=>(await db.query("select * from muse_private.credit_pool where id='trial'")).rows[0];
await isolated('daily live leases fence last slot across accounts',async()=>{
 const a=await user(),b=await user();
 const results=await Promise.all([reserve(a,'market',0,0,125000,125000),reserve(b,'market',0,0,125000,125000)]);
 assert.equal(results.filter(r=>r.allowed).length,1);
 const denied=results.find(r=>!r.allowed);assert.equal(denied.code,'setup_daily_pool');assert.equal(denied.status_code,429);
});
await isolated('daily spent inclusive edge and zero pool',async()=>{
 const a=await user(),b=await user();const first=await reserve(a);await settle(a,first.reservation_id,true,125000);
 assert.equal((await reserve(b,'market',0,0,125000,249999)).code,'setup_daily_pool');
 assert.equal((await reserve(b,'market',0,0,125000,250000)).allowed,true);
 assert.equal((await reserve(await user(),'market',0,0,1,0)).code,'setup_daily_pool');
});
await isolated('daily failed cost stays zero; actual success only and idempotence',async()=>{
 const a=await user();let r=await reserve(a);await settle(a,r.reservation_id,false,99999);assert.equal(await daily(),0);
 r=await reserve(a);await settle(a,r.reservation_id,true,12001);assert.equal(await daily(),12001);
 await settle(a,r.reservation_id,true,99999);assert.equal(await daily(),12001);
});
await isolated('daily expired leases release capacity; stale settlement adds nothing',async()=>{
 const a=await user(),b=await user();const r=await reserve(a,'market',0,0,125000,125000);await expire(a);
 assert.equal((await reserve(b,'market',0,0,125000,125000)).allowed,true);
 assert.equal((await settle(a,r.reservation_id,true,50000)).settled,false);assert.equal(await daily(),0);
});
await isolated('UTC rollover ignores yesterday spend but carries live leases',async()=>{
 await db.exec("set local timezone='Pacific/Honolulu'");
 const a=await user(),b=await user();const r=await reserve(a,'market',0,0,125000,125000);
 await db.exec(`update muse_private.setup_daily_spend set day=${today}-1,spent_micros=5000000`);
 assert.equal((await reserve(b,'market',0,0,125000,125000)).code,'setup_daily_pool');
 await settle(a,r.reservation_id,true,10000);assert.equal(await daily(),10000);
 assert.equal((await reserve(b,'market',0,0,125000,135000)).allowed,true);
 assert.equal(Number((await db.query(`select spent_micros n from muse_private.setup_daily_spend where day=${today}-1`)).rows[0].n),5000000);
});
await isolated('free provider works with exhausted paid pool and records attempts only',async()=>{
 const u=await user();await db.exec("update muse_private.credit_pool set reserved_micros=cap_micros");const before=await pool();
 const r=await reserve(u);const op=await beginSetup(u,r.reservation_id);assert.equal(op.allowed,true);
 assert.equal((await provider(op.operation_id,r.reservation_id)).allowed,true);assert.deepEqual(await pool(),before);
 assert.equal((await db.query('select provider_attempts from muse_private.operations where id=$1',[op.operation_id])).rows[0].provider_attempts,1);
 await settle(u,r.reservation_id,true,12345);assert.equal(await daily(),12345);assert.deepEqual(await pool(),before);
 await rpc('muse_finish_operation',[op.operation_id,'refunded']);
});
await isolated('provider rejects foreign lease, other operation, expiry, completion and unsupported model',async()=>{
 const a=await user(),b=await user();const ra=await reserve(a),rb=await reserve(b);
 const oa=await beginSetup(a,ra.reservation_id),ob=await beginSetup(b,rb.reservation_id);
 assert.equal((await provider(oa.operation_id,rb.reservation_id)).allowed,false);
 assert.equal((await provider(ob.operation_id,ra.reservation_id)).allowed,false);
 assert.equal((await beginSetup(a,ra.reservation_id)).allowed,false);
 assert.equal((await provider(oa.operation_id,ra.reservation_id,crypto.randomUUID(),'image','muse-image-1.0')).status_code,400);
 await expire(b);assert.equal((await provider(ob.operation_id,rb.reservation_id)).allowed,false);
 await rpc('muse_finish_operation',[oa.operation_id,'failed']);assert.equal((await provider(oa.operation_id,ra.reservation_id)).code,'inactive_operation');
});
await isolated('provider duplicate id and 12-attempt ceiling survive free isolation',async()=>{
 const u=await user(),r=await reserve(u),op=await beginSetup(u,r.reservation_id),call=crypto.randomUUID();
 assert.equal((await provider(op.operation_id,r.reservation_id,call)).allowed,true);
 assert.equal((await provider(op.operation_id,r.reservation_id,call)).code,'provider_call_already_reserved');
 for(let i=1;i<12;i++)assert.equal((await provider(op.operation_id,r.reservation_id)).allowed,true);
 assert.equal((await provider(op.operation_id,r.reservation_id)).code,'operation_call_limit');assert.equal((await pool()).reserved_micros,0);
});
await isolated('global provider cap includes free and paid attempts',async()=>{
 const u=await user(),r=await reserve(u),op=await beginSetup(u,r.reservation_id);
 await db.query(`insert into muse_private.provider_reservations(operation_id,call_id,kind,model,amount_micros)
 select $1,gen_random_uuid(),'spark','muse-spark-1.3',100 from generate_series(1,1199)`,[op.operation_id]);
 assert.equal((await provider(op.operation_id,r.reservation_id)).allowed,true);
 assert.equal((await provider(op.operation_id,r.reservation_id)).code,'global_attempt_limit');
 assert.equal((await rpc('muse_reserve_provider',[op.operation_id,'spark',10000,'muse-spark-1.3',crypto.randomUUID()])).code,'global_attempt_limit');
});
await isolated('free starts preserve global/account/network throttles',async()=>{
 const u=await user(),r=await reserve(u);
 await db.query(`insert into muse_private.operations(user_id,ip_hash,request_id,status)
 select $1,repeat('b',64),gen_random_uuid(),'refunded' from generate_series(1,10)`,[u]);
 assert.equal((await beginSetup(u,r.reservation_id)).code,'account_attempt_limit');
 await db.exec('delete from muse_private.operations');
 await db.exec(`insert into muse_private.operations(user_id,ip_hash,request_id,status)
 select gen_random_uuid(),repeat('b',64),gen_random_uuid(),'failed' from generate_series(1,120)`);
 assert.equal((await beginSetup(u,r.reservation_id)).code,'global_attempt_limit');
 await db.exec('delete from muse_private.operations');
 await db.exec(`insert into muse_private.operations(user_id,ip_hash,request_id,status)
 select gen_random_uuid(),repeat('a',64),gen_random_uuid(),'failed' from generate_series(1,3)`);
 assert.equal((await beginSetup(u,r.reservation_id)).code,'network_rate_limit');
});
await isolated('paid provider still debits its own pool',async()=>{
 const u=await user();const op=await rpc('muse_begin_operation',[u,'c'.repeat(64),crypto.randomUUID(),null]);assert.equal(op.allowed,true);
 assert.equal((await rpc('muse_reserve_provider',[op.operation_id,'spark',10000,'muse-spark-1.3',crypto.randomUUID()])).allowed,true);
 assert.equal((await pool()).reserved_micros,10000);assert.equal(await daily(),0);
});
await test('daily table and free RPCs inaccessible to browser roles',async()=>{
 assert.equal((await db.query("select relrowsecurity from pg_class where oid='muse_private.setup_daily_spend'::regclass")).rows[0].relrowsecurity,true);
 for(const role of ['anon','authenticated']){
  assert.equal((await db.query("select has_table_privilege($1,'muse_private.setup_daily_spend','select,insert,update,delete') ok",[role])).rows[0].ok,false);
  for(const fn of ['muse_begin_setup_operation(uuid,text,uuid,uuid,uuid)','muse_reserve_setup_provider(uuid,text,bigint,text,uuid,uuid)'])
   assert.equal((await db.query("select has_function_privilege($1,$2,'execute') ok",[role,'public.'+fn])).rows[0].ok,false);
 }
});
await test('daily rollback restores exact base functions grants and row history; reapply',async()=>{
 const before=(await db.query("select to_jsonb(r)-'operation_id' r from muse_private.setup_runs r order by user_id")).rows;
 const providers=(await db.query('select * from muse_private.provider_reservations order by id')).rows;
 const operations=(await db.query('select * from muse_private.operations order by id')).rows;
 const rollback=await sql('setup_daily_pool_rollback.sql');await db.exec(rollback);await db.exec(rollback);
 assert.deepEqual(await functionSnapshot(),originalFunctions);
 assert.deepEqual((await db.query('select to_jsonb(r) r from muse_private.setup_runs r order by user_id')).rows,before);
 assert.deepEqual((await db.query('select * from muse_private.provider_reservations order by id')).rows,providers);
 assert.deepEqual((await db.query('select * from muse_private.operations order by id')).rows,operations);
 assert.equal((await db.query("select to_regclass('muse_private.setup_daily_spend') r")).rows[0].r,null);
 for(const fn of ['public.muse_begin_setup_operation(uuid,text,uuid,uuid,uuid)','public.muse_reserve_setup_provider(uuid,text,bigint,text,uuid,uuid)','public.muse_reserve_setup_call(uuid,text,integer,bigint,bigint,bigint)'])
  assert.equal((await db.query('select to_regprocedure($1) r',[fn])).rows[0].r,null);
 await db.exec(migration);
 assert.deepEqual((await db.query("select to_jsonb(r)-'operation_id' r from muse_private.setup_runs r order by user_id")).rows,before);
 assert.equal((await db.query("select to_regprocedure('public.muse_reserve_setup_call(uuid,text,integer,bigint,bigint)') r")).rows[0].r,null);
 const r=await read(upgradedUser);assert.equal(r.allowed,true);assert.equal(r.calls_used,1);assert.equal(r.cost_micros,12345);
});
await db.close();
console.log(`setup runs SQL: ${checks} checks passed`);
