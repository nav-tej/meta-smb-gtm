/** Real PostgreSQL semantics in disposable local PGlite; optional JSON-line test bridge. */
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {createInterface} from 'node:readline';
const base=process.env.BILLING_PGLITE_DIR;
if(!base) throw new Error('BILLING_PGLITE_DIR required');
const {PGlite}=await import(pathToFileURL(resolve(base,'dist/index.js')));
const {pgcrypto}=await import(pathToFileURL(resolve(base,'dist/contrib/pgcrypto.js')));
const db=new PGlite({extensions:{pgcrypto}});
const sql=p=>readFile(new URL(p,import.meta.url),'utf8');
await db.exec(`create role anon;create role authenticated;create role service_role bypassrls;
 create schema auth;create schema extensions;create table auth.users(id uuid primary key);
 create function auth.uid() returns uuid language sql as 'select null::uuid';`);
for(const p of ['../supabase/muse_schema.sql','../supabase/migrations/digest_subscribers.sql'])
 await db.exec(await sql(p));
const oldDefinitions=(await db.query(`select proname,pg_get_functiondef(oid) as definition from pg_proc
 where proname in ('muse_digest_due','muse_digest_mark_sent') order by proname`)).rows;
if(!process.argv.includes('--without-migration')){
 await db.exec(await sql('../supabase/migrations/digest_send_lease.sql'));
 await db.exec(await sql('../supabase/migrations/digest_send_lease.sql'));
}
await db.exec('set role service_role');
const names={
 muse_digest_claim:['p_run_id','p_limit','p_lease_seconds'],
 muse_digest_renew:['p_id','p_run_id','p_lease_seconds'],
 muse_digest_settle:['p_id','p_run_id','p_outcome'],
 muse_claim_job:['p_name','p_run_id','p_lease_seconds'],
 muse_release_job:['p_name','p_run_id'],
};
const call=async(name,args)=> (await db.query(`select public.${name}(${args.map((_,i)=>'$'+(i+1)).join(',')}) as r`,args)).rows[0].r;
const seed=async(email='fixture@example.invalid')=>{
 const r=await call('muse_digest_subscribe',[email,['https://shop.invalid'],'a'.repeat(64)]);
 await call('muse_digest_set_status',[r.id,'active',null]);return r.id;
};
const A='aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa', B='bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb';
const claim=(run=A)=>call('muse_digest_claim',[run,200,600]);
const backdate=()=>db.query(`update muse_private.digest_subscribers set claimed_until=clock_timestamp()-interval '1 second'`);
const containsLock=node=>node['Node Type']==='LockRows'||(node.Plans||[]).some(containsLock);
async function verifyLockPlan(){
 const def=(await db.query(`select pg_get_functiondef('public.muse_digest_claim(uuid,integer,integer)'::regprocedure) as d`)).rows[0].d;
 const query=def.match(/with candidates as materialized[\s\S]*?from claimed;/i)?.[0];
 assert.ok(query,'claim query must be explainable');
 const bound=query.replace(/into v_rows/i,'').replaceAll('p_limit','200')
  .replaceAll('p_lease_seconds','600').replaceAll('p_run_id',`'${A}'::uuid`);
 const plan=(await db.query('explain (format json) '+bound)).rows[0]['QUERY PLAN'][0].Plan;
 assert.ok(containsLock(plan),'atomic claim must acquire subscriber row locks');
}
if(process.argv.includes('--bridge')){
 const lines=createInterface({input:process.stdin});
 for await(const line of lines){
  try{
   const message=JSON.parse(line);let result;
   if(message.action==='seed') result=await seed(message.email);
   else if(message.action==='expire') result=(await backdate()).rows;
   else if(message.action==='age_sent') result=(await db.query(`update muse_private.digest_subscribers set last_sent_at=now()-$1::interval`,[message.age])).rows;
   else if(message.action==='lock_plan'){await verifyLockPlan();result=true;}
   else if(message.action==='rpc'){
    assert.ok(names[message.name]);const params=names[message.name].map(k=>message.params[k]);
    result=await call(message.name,params);
   }else throw new Error('unknown fixture action');
   process.stdout.write(JSON.stringify({ok:true,result})+'\n');
  }catch(err){process.stdout.write(JSON.stringify({ok:false,code:err.code||'fixture_error',message:String(err.message)})+'\n');}
 }
 await db.close();
}else{
 let passed=0;
 async function test(name,fn){
  if(process.env.JOB_SQL_MATCH&&!name.includes(process.env.JOB_SQL_MATCH))return;
  await db.exec('begin');try{await fn();passed++;console.log('PASS '+name);}finally{await db.exec('rollback');}
 }
 try{
  await test('claim locking plan and concurrent admissions exclude live claims',async()=>{
   await verifyLockPlan();await seed();
   const replies=await Promise.all([claim(A),claim(B)]);
   assert.equal(replies.reduce((n,r)=>n+r.subscribers.length,0),1);
  });
  await test('expired claim keeps delivery key but fences the previous owner',async()=>{
   const id=await seed();const first=(await claim()).subscribers[0];await backdate();
   const second=(await claim(B)).subscribers[0];assert.equal(first.delivery_id,second.delivery_id);
   assert.equal((await call('muse_digest_renew',[id,A,600])).claimed,false);
   assert.equal((await call('muse_digest_settle',[id,A,'sent'])).settled,false);
   assert.equal((await call('muse_digest_settle',[id,B,'failed'])).settled,true);
  });
  await test('failed delivery retries, successful delivery blocks six days',async()=>{
   const id=await seed();const first=(await claim()).subscribers[0];
   await call('muse_digest_settle',[id,A,'failed']);const second=(await claim(B)).subscribers[0];
   assert.equal(second.delivery_id,first.delivery_id);
   await call('muse_digest_settle',[id,B,'sent']);assert.equal((await claim()).subscribers.length,0);
   await db.query(`update muse_private.digest_subscribers set last_sent_at=now()-interval '6 days'`);
   assert.equal((await claim()).subscribers.length,0);
   await db.query(`update muse_private.digest_subscribers set last_sent_at=now()-interval '6 days 1 second'`);
   assert.equal((await claim()).subscribers.length,1);
  });
  await test('pause notice persisted and unsubscribe prevents a renewed send',async()=>{
   const id=await seed();await claim();await call('muse_digest_settle',[id,A,'paused']);
   assert.equal((await claim(B)).subscribers.length,0);
   await db.query(`update muse_private.digest_subscribers set last_sent_at=now()-interval '6 days 1 second'`);
   const next=(await claim(B)).subscribers[0];assert.equal(next.pause_notified,true);
   await call('muse_digest_set_status',[id,'unsubscribed',null]);
   assert.equal((await call('muse_digest_renew',[id,B,600])).claimed,false);
  });
  await test('monitor lease admits once, expires, and stale release cannot clear replacement',async()=>{
   const a=await call('muse_claim_job',['monitor',A,300]);assert.equal(a.claimed,true);
   assert.equal((await call('muse_claim_job',['monitor',B,300])).claimed,false);
   await db.query(`update muse_private.job_leases set claimed_until=clock_timestamp()-interval '1 second'`);
   assert.equal((await call('muse_claim_job',['monitor',B,300])).claimed,true);
   await call('muse_release_job',['monitor',A]);
   assert.equal((await call('muse_claim_job',['monitor',A,300])).claimed,false);
   await call('muse_release_job',['monitor',B]);
   assert.equal((await call('muse_claim_job',['monitor',A,300])).claimed,true);
  });
  await test('browser roles cannot execute claims or access private leases',async()=>{
   for(const role of ['anon','authenticated']){
    for(const q of [`select public.muse_digest_claim('${A}',200,600)`,
      `select public.muse_digest_renew(gen_random_uuid(),'${A}',600)`,
      `select public.muse_digest_settle(gen_random_uuid(),'${A}','sent')`,
      `select public.muse_claim_job('monitor','${A}',300)`,
      `select public.muse_release_job('monitor','${A}')`,'select * from muse_private.job_leases']){
     await db.exec(`savepoint denied;set local role ${role}`);
     await assert.rejects(db.query(q),/permission denied/);await db.exec('rollback to savepoint denied');
    }
   }
  });
  await test('rollback restores original due and mark functions and preserves history',async()=>{
   const id=await seed();await claim();await call('muse_digest_settle',[id,A,'sent']);
   await db.exec('reset role');await db.exec(await sql('../supabase/migrations/digest_send_lease_rollback.sql'));
   await db.exec(await sql('../supabase/migrations/digest_send_lease_rollback.sql'));
   const restored=(await db.query(`select proname,pg_get_functiondef(oid) as definition from pg_proc
    where proname in ('muse_digest_due','muse_digest_mark_sent') order by proname`)).rows;
   assert.deepEqual(restored,oldDefinitions);
   assert.equal((await db.query(`select last_sent_at is not null as sent from muse_private.digest_subscribers where id=$1`,[id])).rows[0].sent,true);
  });
  console.log(passed+' job lease SQL checks passed');
 }finally{await db.close();}
}
