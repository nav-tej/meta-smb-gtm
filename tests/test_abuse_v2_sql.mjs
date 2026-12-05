/** Real local PostgreSQL WASM; no hosted calls or application/config imports. */
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
const base=process.env.BILLING_PGLITE_DIR;
if(!base) throw new Error('BILLING_PGLITE_DIR required');
const {PGlite}=await import(pathToFileURL(resolve(base,'dist/index.js')));
const {pgcrypto}=await import(pathToFileURL(resolve(base,'dist/contrib/pgcrypto.js')));
const db=new PGlite({extensions:{pgcrypto}});
const sql=async p=>(await readFile(new URL('../supabase/'+p,import.meta.url),'utf8'))
 .replace(/^begin;|^commit;/gm,'');
await db.exec(`create role anon;create role authenticated;create role service_role bypassrls;
 create schema auth;create schema extensions;
 create table auth.users(id uuid primary key,email text,email_confirmed_at timestamptz,
 deleted_at timestamptz,banned_until timestamptz,is_anonymous boolean default false);
 create function auth.uid() returns uuid language sql as 'select null::uuid';`);
for(const p of ['muse_schema.sql','migrations/billing_repair.sql','migrations/run_refunds.sql','migrations/abuse_controls.sql'])
 await db.exec(await sql(p));
const call=async(q,args=[]) => (await db.query(`select ${q} as r`,args)).rows[0].r;
const definitions=async()=> (await db.query(`select proname,pg_get_functiondef(oid) def from pg_proc
 where oid in (to_regprocedure('public.muse_begin_operation(uuid,text,uuid,uuid)'),
 to_regprocedure('public.muse_reserve_provider(uuid,text,bigint,text,uuid)'),
 to_regprocedure('public.muse_save_workspace(uuid,jsonb,bigint)')) order by proname`)).rows;
const original=await definitions();
const U=i=>`00000000-0000-4000-8000-${String(i).padStart(12,'0')}`;
const hash=i=>i.toString(16).padStart(64,'0');
await db.exec(`insert into auth.users(id,email,email_confirmed_at)
 select ('00000000-0000-4000-8000-'||lpad(n::text,12,'0'))::uuid,'test@fixture.invalid',now()
 from generate_series(1,6) n`);
await db.exec(await sql('migrations/abuse_controls_v2.sql'));
await db.exec(await sql('migrations/account_deletion.sql'));
const account=(id,n)=>call('public.muse_reserve_account_scan($1,$2)',[id,n]);
const pub=(ip,n=1,kind='scan',address=null)=>call('public.muse_reserve_public_work($1,$2,$3,$4)',[kind,hash(ip),n,address]);
const total=table=>call(`coalesce((select sum(units) from muse_private.${table}),0)::integer`);
const save=(id,doc='{}',version=0)=>call('public.muse_save_workspace($1,$2::jsonb,$3)',[id,doc,version]);
const admin=async q=>{await db.exec('reset role');await db.exec(q);await db.exec('set role service_role');};
const denied=async q=>{
 await db.exec('savepoint denied');
 try{await assert.rejects(db.query(q),/permission denied/);}finally{await db.exec('rollback to denied');}
};
let passed=0;
async function test(name,fn){
 if(process.argv[2] && process.argv[2]!==name)return;
 await db.exec('begin; set local role service_role');
 try{await fn();passed++;console.log(`PASS ${name}`);}finally{await db.exec('rollback; reset role');}
}
try{
 await test('public_bounds',async()=>{
  assert.equal((await pub(1,6)).allowed,true);
  assert.equal((await pub(1,14)).allowed,true);
  assert.equal(await total('public_work_reservations'),20);
  assert.equal((await pub(1)).retry_after,600);
  assert.equal(await total('public_work_reservations'),20);
 });
 await test('public_global',async()=>{
  for(let i=1;i<=6;i++)assert.equal((await pub(i,20)).allowed,true);
  assert.equal((await pub(7)).retry_after,3600);
  assert.equal(await total('public_work_reservations'),120);
 });
 await test('account_bounds',async()=>{
  assert.equal((await account(U(1),6)).allowed,true);
  assert.equal((await account(U(1),25)).retry_after,600);
  assert.equal(await total('account_scan_reservations'),6);
  assert.equal((await account(U(1),24)).allowed,true);
  assert.equal((await account(U(1),1)).retry_after,600);
  assert.equal((await account(U(2),30)).allowed,true);
  assert.equal(await total('account_scan_reservations'),60);
 });
 await test('account_global',async()=>{
  for(let i=1;i<=4;i++)assert.equal((await account(U(i),30)).allowed,true);
  assert.equal((await account(U(5),1)).retry_after,3600);
  assert.equal(await total('account_scan_reservations'),120);
 });
 await test('verification',async()=>{
  for(const changes of ['email_confirmed_at=null','deleted_at=now()',"banned_until=now()+interval '1 hour'",
    "banned_until=now()-interval '1 hour'",'is_anonymous=true',"email=''",'email=null']){
   await db.exec('savepoint verify');
   await admin(`update auth.users set ${changes} where id='${U(1)}'`);
   assert.equal((await account(U(1),1)).status_code,403,changes);
   assert.equal(await total('account_scan_reservations'),0);
   await db.exec('rollback to verify');
  }
  assert.equal((await account(U(99),1)).status_code,403);
 });
 await test('invalid_inputs',async()=>{
  for(const [id,n] of [[null,1],[U(1),null],[U(1),0],[U(1),-1],[U(1),31],[U(1),2147483647]])
   assert.equal((await account(id,n)).status_code,400);
  assert.equal(await total('account_scan_reservations'),0);
 });
 await test('windows',async()=>{
  assert.equal((await account(U(1),30)).allowed,true);
  await admin("update muse_private.account_scan_reservations set created_at=now()-interval '10 minutes'");
  assert.equal((await account(U(1),30)).allowed,true);
  assert.equal(await total('account_scan_reservations'),60);
  await admin("update muse_private.account_scan_reservations set created_at=now()-interval '1 hour'");
  assert.equal((await account(U(1),30)).allowed,true);
  assert.equal(await total('account_scan_reservations'),30);
  assert.equal((await pub(1,20)).allowed,true);
  await admin("update muse_private.public_work_reservations set created_at=now()-interval '10 minutes'");
  assert.equal((await pub(1,20)).allowed,true);
 });
 await test('separate_ledgers',async()=>{
  assert.equal((await account(U(1),6)).allowed,true);
  assert.equal(await total('public_work_reservations'),0);
  assert.equal((await pub(1,20)).allowed,true);
  assert.equal((await account(U(1),24)).allowed,true);
  assert.equal(await total('account_scan_reservations'),30);
  assert.equal(await total('public_work_reservations'),20);
  assert.equal(await call(`exists(select 1 from muse_private.public_work_reservations r
    where to_jsonb(r)::text like '%${U(1)}%')`),false);
  assert.equal(await call(`exists(select 1 from information_schema.columns where
    table_schema='muse_private' and table_name='public_work_reservations' and column_name='user_id')`),false);
 });
 await test('mixed_global',async()=>{
  // Email remains outside scan capacity, and neither scan ledger consumes email capacity.
  assert.equal((await pub(99,1,'email',hash(99))).allowed,true);
  assert.equal((await account(U(1),30)).allowed,true);
  for(let i=1;i<=4;i++)assert.equal((await pub(i,20)).allowed,true);
  assert.equal((await account(U(2),11)).retry_after,3600);
  assert.equal((await pub(5,11)).retry_after,3600);
  assert.equal((await account(U(2),5)).allowed,true);
  assert.equal((await pub(5,5)).allowed,true);
  assert.equal((await account(U(3),1)).retry_after,3600);
  assert.equal((await pub(6,1)).retry_after,3600);
  assert.equal(await total('account_scan_reservations'),35);
  assert.equal(await total('public_work_reservations'),86);
  assert.equal((await pub(99,1,'email',hash(98))).allowed,true);
  await admin("update muse_private.account_scan_reservations set created_at=now()-interval '1 hour'");
  assert.equal((await pub(6,20)).allowed,true);
  assert.equal((await account(U(3),15)).allowed,true);
  assert.equal((await pub(7,1)).retry_after,3600);
 });
 await test('permissions',async()=>{
  for(const role of ['anon','authenticated']){
   await db.exec(`set local role ${role}`);
   for(const q of [`select public.muse_reserve_account_scan('${U(1)}',1)`,
    'select * from muse_private.account_scan_reservations',
    `insert into muse_private.account_scan_reservations(user_id,units) values('${U(1)}',1)`,
    "select nextval('muse_private.account_scan_reservations_id_seq')"])
    await denied(q);
   await db.exec('set local role service_role');
   assert.equal(await call(`has_function_privilege('${role}','public.muse_reserve_account_scan(uuid,integer)','EXECUTE')`),false);
  }
  assert.equal((await account(U(1),1)).allowed,true);
  assert.equal(await call("has_table_privilege('authenticated','public.muse_workspaces','INSERT')"),false);
  assert.equal(await call("has_table_privilege('authenticated','public.muse_workspaces','UPDATE')"),false);
  assert.equal(await call(`(select relrowsecurity from pg_class where oid='muse_private.account_scan_reservations'::regclass)`),true);
 });
 await test('atomic_admission',async()=>{
  const results=await Promise.all(Array.from({length:40},()=>account(U(1),1)));
  assert.equal(results.filter(r=>r.allowed).length,30);
  assert.equal(await total('account_scan_reservations'),30);
  const body=await call("pg_get_functiondef('public.muse_reserve_account_scan(uuid,integer)'::regprocedure)");
  // PGlite queues one connection: also check the lock precedes all shared ledger changes.
  assert.match(body,/perform id from muse_private.credit_pool where id='trial' for update/i);
  assert.ok(body.indexOf('for update')<body.indexOf('delete from muse_private.account_scan_reservations'));
  await admin("delete from muse_private.credit_pool where id='trial'");
  assert.equal((await account(U(2),1)).status_code,503);
  assert.equal(await total('account_scan_reservations'),30);
 });
 await test('workspace_bounds',async()=>{
  await admin('update muse_private.workspace_storage_budget set workspace_count=1000');
  assert.equal((await save(U(1))).allowed,true);
  await admin('update muse_private.workspace_storage_budget set workspace_count=9999');
  assert.equal((await save(U(2))).allowed,true);
  assert.equal((await save(U(3))).code,'workspace_storage_limit');
  assert.equal(await call('(select workspace_count::integer from muse_private.workspace_storage_budget)'),10000);
  assert.equal(await call('(select count(*)::integer from public.muse_workspaces)'),2);
 });
 await test('workspace_bytes',async()=>{
  assert.equal((await save(U(1),'{"a":"xx"}')).allowed,true);
  await admin('update muse_private.workspace_storage_budget set payload_bytes=104857600');
  assert.equal((await save(U(1),'{"a":"xxx"}',1)).code,'workspace_storage_limit');
  assert.equal((await save(U(1),'{"a":"yy"}',1)).allowed,true);
  assert.equal((await save(U(1),'{}',1)).code,'workspace_conflict');
  assert.equal((await save(U(1),'{}',2)).allowed,true);
  assert.ok(await call('(select payload_bytes<104857600 from muse_private.workspace_storage_budget)'));
 });
 await test('email_unchanged',async()=>{
  for(let i=1;i<=3;i++)assert.equal((await pub(i,1,'email',hash(100))).allowed,true);
  assert.equal((await pub(4,1,'email',hash(100))).retry_after,900);
  for(let i=1;i<=8;i++)assert.equal((await pub(20,1,'email',hash(i))).allowed,true);
  assert.equal((await pub(20,1,'email',hash(99))).retry_after,900);
  for(let i=11;i<60;i++)assert.equal((await pub(i+100,1,'email',hash(i+100))).allowed,true);
  assert.equal((await pub(999,1,'email',hash(999))).retry_after,3600);
  assert.equal(await total('public_work_reservations'),60);
 });
 await test('deletion',async()=>{
  await account(U(1),6);await account(U(2),6);
  const tables=(await db.query(`select schemaname||'.'||tablename name from pg_tables
   where schemaname in ('public','muse_private')`)).rows.map(r=>r.name);
  const remove=apply=>call('public.muse_account_deletion($1,null,$2,$3)',[U(1),tables,apply]);
  const dry=await remove(false);
  assert.equal(dry.counts['muse_private.account_scan_reservations'],1);
  assert.equal(await total('account_scan_reservations'),12);
  assert.equal((await remove(true)).applied,true);
  assert.equal(await total('account_scan_reservations'),6);
  assert.equal(await call(`(select user_id::text from muse_private.account_scan_reservations)`),U(2));
  assert.equal((await remove(true)).counts['muse_private.account_scan_reservations'],0);
 });
 await test('auth_cascade',async()=>{
  await account(U(1),6);await account(U(2),6);
  await admin(`create role fixture_auth_delete; grant usage on schema auth to fixture_auth_delete;
   grant select,delete on auth.users to fixture_auth_delete;`);
  await db.exec('set local role fixture_auth_delete');
  await db.query('delete from auth.users where id=$1',[U(1)]);
  await db.exec('set local role service_role');
  assert.equal(await total('account_scan_reservations'),6);
 });
 await test('preservation',async()=>{
  assert.deepEqual(await definitions(),original);
  await account(U(1),30);await pub(1,20);
  await db.exec('reset role');await db.exec(await sql('migrations/abuse_controls_v2.sql'));
  await db.exec('set role service_role');
  assert.equal(await total('account_scan_reservations'),30);
  assert.equal(await total('public_work_reservations'),20);
  assert.equal((await account(U(1),1)).retry_after,600);
  assert.deepEqual(await definitions(),original);
 });
 await test('rollback',async()=>{
  await account(U(1),30);
  await db.exec('reset role');
  await db.exec(await sql('migrations/abuse_controls_v2_rollback.sql'));
  await db.exec(await sql('migrations/abuse_controls_v2_rollback.sql'));
  await db.exec('set role service_role');
  assert.equal(await call("to_regprocedure('public.muse_reserve_account_scan(uuid,integer)')"),null);
  assert.equal(await total('account_scan_reservations'),30);
  assert.equal((await pub(1,6)).allowed,true);
  assert.equal((await pub(1,1)).retry_after,600);
  await admin('update muse_private.workspace_storage_budget set workspace_count=1000');
  assert.equal((await save(U(1))).code,'workspace_storage_limit');
  assert.deepEqual(await definitions(),original);
  await db.exec('reset role');await db.exec(await sql('migrations/abuse_controls_v2.sql'));
  await db.exec('set role service_role');
  assert.equal((await account(U(1),1)).retry_after,600);
  assert.equal((await pub(1,14)).allowed,true);
  assert.equal((await save(U(1))).allowed,true);
 });
 console.log(`abuse v2 SQL: ${passed} checks passed`);
}finally{await db.close();}
