/** Local-only lifecycle contract; no hosted connection, credentials or email. */
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
const base=process.env.BILLING_PGLITE_DIR;
if(!base) throw new Error('BILLING_PGLITE_DIR required');
const {PGlite}=await import(pathToFileURL(resolve(base,'dist/index.js')));
const {pgcrypto}=await import(pathToFileURL(resolve(base,'dist/contrib/pgcrypto.js')));
const db=new PGlite({extensions:{pgcrypto}});
const sql=p=>readFile(new URL('../supabase/'+p,import.meta.url),'utf8');
let checks=0;
function check(value,message){assert.ok(value,message);checks++;}
async function rows(q,p=[]){return (await db.query(q,p)).rows;}
async function rpc(name,p=[]){
 await db.exec('set role service_role');
 try{return (await rows(`select public.${name}(${p.map((_,i)=>'$'+(i+1)).join(',')}) as r`,p))[0].r;}
 finally{await db.exec('reset role');}
}
const id=n=>`11111111-1111-4111-8111-${String(n).padStart(12,'0')}`;
const A=id(1),B=id(2),run=id(90),otherRun=id(91);
const documentAt=timestamp=>({onboarding:{business_name:'Fixture author',business_type:'products'},preferences:{profile_meta:{research:{posts_completed_at:timestamp,first_posts:[{id:'post-1',hook:'An original fixture post',caption:'Own caption'}]}}}});
await db.exec(`create role anon;create role authenticated;create role service_role bypassrls;
 create schema auth;create schema extensions;create schema storage;
 create table auth.users(id uuid primary key,email text,email_confirmed_at timestamptz);
 create function auth.uid() returns uuid language sql as 'select null::uuid';
 create table storage.buckets(id text primary key,name text,public boolean,file_size_limit bigint,allowed_mime_types text[]);`);
const migrations=['muse_schema.sql','migrations/billing_repair.sql','migrations/run_refunds.sql',
 'migrations/digest_subscribers.sql','migrations/digest_send_lease.sql','migrations/watchlist_checks.sql',
 'migrations/ad_account_connections.sql','migrations/research_cache.sql','migrations/abuse_controls.sql',
 'migrations/media_storage.sql','migrations/durable_state.sql','migrations/email_code_attempts.sql',
 'migrations/abuse_controls_v2.sql','migrations/setup_runs.sql','migrations/setup_daily_pool.sql','migrations/lifecycle_emails.sql','migrations/account_deletion.sql'];
for(const file of migrations){
 let source=await sql(file);
 if(file.endsWith('/account_deletion.sql')&&process.argv.includes('--mutation-delete'))
  source=source.slice(0,source.lastIndexOf("('muse_private.lifecycle_emails','user_id=$1'),"))+source.slice(source.lastIndexOf("('muse_private.lifecycle_emails','user_id=$1'),")+"('muse_private.lifecycle_emails','user_id=$1'),".length);
 await db.exec(source);
}
await db.exec(await sql('migrations/lifecycle_emails.sql'));
const past=days=>new Date(Date.now()-days*86400000).toISOString();
async function seed(n,doc=documentAt(past(8)),verified=true,email=`fixture${n}@example.invalid`){
 await db.query('insert into auth.users values($1,$2,$3)',[id(n),email,verified?past(10):null]);
 if(doc!==null) await db.query('insert into public.muse_workspaces(user_id,document) values($1,$2)',[id(n),doc]);
}
await seed(1);await seed(2);await seed(3,documentAt(past(8)),false);
await seed(4,documentAt(past(2)));await seed(5,documentAt('garbage'));await seed(6,null);
await seed(7,documentAt(past(8)),true,'');await seed(8,documentAt(past(-3)));
await seed(9,{profile_meta:{research:{posts_completed_at:past(8)}}});
await seed(10,documentAt('infinity'));await seed(11,{...documentAt(past(8)),mode:'sample'});
await seed(12,documentAt(past(4)));await seed(13,documentAt('yesterday'));
await db.query("insert into muse_private.billing_customers values('fixture_customer',$1)",[B]);
await db.query("insert into muse_private.billing_subscriptions(subscription_id,customer_id,user_id,status) values('fixture_sub','fixture_customer',$1,'active')",[B]);
const before=(await rows('select * from public.muse_workspaces order by user_id'));
const day3=await rpc('muse_lifecycle_candidates',['day3_checkin',50]);
assert.deepEqual(day3.candidates.map(x=>x.user_id),[A,B,id(12)]);checks++;
const week2=await rpc('muse_lifecycle_candidates',['week2_pack',50]);
assert.deepEqual(week2.candidates.map(x=>x.user_id),[A,B]);checks++;
check(week2.candidates.find(x=>x.user_id===B).is_paid,'paid subscription join');
check(!week2.candidates.find(x=>x.user_id===A).is_paid,'free without subscription');
check((await rpc('muse_lifecycle_candidates',['week2_pack',1])).candidates.length===1,'bounded batch');
check((await rpc('muse_lifecycle_candidates',['invalid',50])).candidates.length===0,'invalid kind');
for(const n of [3,4,5,6,7,8,9,10,11,13]) check(!(await rpc('muse_lifecycle_prepare',[id(n),'day3_checkin'])).allowed,`prepare rechecks ${n}`);
const prepared=await rpc('muse_lifecycle_prepare',[A,'day3_checkin']);
check(prepared.allowed&&prepared.verified&&prepared.free_account&&prepared.delivery_id&&prepared.delivery_created_at,'prepared payload');
check(prepared.document.preferences.profile_meta.research.first_posts[0].id==='post-1','real saved shape');
const retry=await rpc('muse_lifecycle_prepare',[A,'day3_checkin']);
check(retry.delivery_id===prepared.delivery_id&&retry.delivery_created_at===prepared.delivery_created_at,'stable retry id/time');
check(!(await rpc('muse_lifecycle_mark_sent',[A,'day3_checkin',run])).allowed,'wrong id cannot mark sent');
check((await rpc('muse_lifecycle_answer',[A,'day3_checkin','posted','first'])).allowed,'answer saves');
check((await rpc('muse_lifecycle_answer',[A,'day3_checkin','edited_and_posted','second'])).allowed,'answer overwrites');
let ledger=(await rows('select * from muse_private.lifecycle_emails where user_id=$1',[A]))[0];
check(ledger.answer==='edited_and_posted'&&ledger.why==='second'&&ledger.answered_at&&ledger.delivery_id===prepared.delivery_id,'overwrite preserves delivery');
for(const args of [[A,'week2_pack','posted',''],[A,'day3_checkin','invalid',''],[A,'day3_checkin','posted','x'.repeat(301)],[id(999),'day3_checkin','posted','']])
 check(!(await rpc('muse_lifecycle_answer',args)).allowed,'invalid answer');
check((await rpc('muse_lifecycle_answer',[id(12),'day3_checkin','skipped','😀'.repeat(300)])).allowed,'answer upsert unicode max');
check((await rpc('muse_lifecycle_mark_sent',[A,'day3_checkin',prepared.delivery_id])).allowed,'mark sent');
const sent=(await rows('select sent_at from muse_private.lifecycle_emails where user_id=$1 and kind=$2',[A,'day3_checkin']))[0].sent_at;
check((await rpc('muse_lifecycle_mark_sent',[A,'day3_checkin',prepared.delivery_id])).allowed,'sent acknowledgement idempotent');
assert.deepEqual((await rows('select sent_at from muse_private.lifecycle_emails where user_id=$1 and kind=$2',[A,'day3_checkin']))[0].sent_at,sent);checks++;
check(!(await rpc('muse_lifecycle_prepare',[A,'day3_checkin'])).allowed,'sent cannot prepare');
check(!(await rpc('muse_lifecycle_candidates',['day3_checkin',50])).candidates.some(x=>x.user_id===A),'sent filtered');
const pack=await rpc('muse_lifecycle_prepare',[A,'week2_pack']);
check(pack.allowed&&pack.delivery_id!==prepared.delivery_id,'composite key independent kind');
check((await rpc('muse_lifecycle_unsubscribe',[A])).allowed,'unsubscribe');
let unsub=await rows('select * from muse_private.lifecycle_emails where user_id=$1 order by kind',[A]);
check(unsub.length===2&&unsub.every(x=>x.unsubscribed_at),'both kinds suppressed');
check(unsub[0].answer==='edited_and_posted'&&unsub[0].sent_at,'unsubscribe preserves state');
await rpc('muse_lifecycle_unsubscribe',[A]);
assert.deepEqual(await rows('select * from muse_private.lifecycle_emails where user_id=$1 order by kind',[A]),unsub);checks++;
check(!(await rpc('muse_lifecycle_prepare',[A,'week2_pack'])).allowed,'unsubscribed cannot prepare');
check(!(await rpc('muse_lifecycle_mark_sent',[A,'week2_pack',pack.delivery_id])).allowed,'unsubscribed cannot mark sent');
check(!(await rpc('muse_lifecycle_candidates',['week2_pack',50])).candidates.some(x=>x.user_id===A),'unsubscribed filtered');
await rpc('muse_lifecycle_unsubscribe',[id(4)]);
check((await rows('select * from muse_private.lifecycle_emails where user_id=$1',[id(4)])).length===2,'unsubscribe before send seeds both');
check(!(await rpc('muse_lifecycle_unsubscribe',[id(999)])).allowed,'deleted user unsubscribe refused');
const funcs=(await rows("select p.oid::regprocedure::text as sig from pg_proc p join pg_namespace n on n.oid=p.pronamespace where (n.nspname='public' and p.proname like 'muse_lifecycle_%') or (n.nspname='muse_private' and p.proname like 'lifecycle_%')")).map(r=>r.sig);
for(const role of ['anon','authenticated']){
 for(const sig of funcs) check(!(await rows('select has_function_privilege($1,$2,$3) as ok',[role,sig,'EXECUTE']))[0].ok,`${role} denied ${sig}`);
 for(const privilege of ['SELECT','INSERT','UPDATE','DELETE','TRUNCATE','REFERENCES','TRIGGER'])
  check(!(await rows("select has_table_privilege($1,'muse_private.lifecycle_emails',$2) as ok",[role,privilege]))[0].ok,`${role} denied table ${privilege}`);
 await db.exec(`set role ${role}`);
 await assert.rejects(()=>db.query("select public.muse_lifecycle_candidates('day3_checkin',1)"),/permission denied/);checks++;
 await db.exec('reset role');
}
check((await rows("select relrowsecurity from pg_class where oid='muse_private.lifecycle_emails'::regclass"))[0].relrowsecurity,'RLS enabled');
await db.exec('grant usage on schema muse_private to authenticated;grant select on muse_private.lifecycle_emails to authenticated;set role authenticated');
check((await rows('select * from muse_private.lifecycle_emails')).length===0,'RLS defense even accidental select grant');
await db.exec('reset role;revoke select on muse_private.lifecycle_emails from authenticated;revoke usage on schema muse_private from authenticated');
const job=`lifecycle:day3_checkin:${A}`;
check((await rpc('muse_claim_job',[job,run,60])).claimed,'lifecycle claim');
check(!(await rpc('muse_claim_job',[job,otherRun,60])).claimed,'second run excluded');
check((await rpc('muse_claim_job',[job,run,60])).claimed,'same owner renew');
check(!(await rpc('muse_claim_job',['lifecycle:garbage:'+A,run,60])).allowed,'bad lifecycle kind');
check(!(await rpc('muse_claim_job',['lifecycle:day3_checkin:not-a-uuid',run,60])).allowed,'bad lifecycle owner');
check((await rpc('muse_claim_job',['monitor',run,60])).claimed,'monitor unchanged');
check(!(await rpc('muse_claim_job',['monitor',run,60])).claimed,'monitor cannot same-owner renew');
await db.query("update muse_private.job_leases set claimed_until=now()-interval '1 second' where name=$1",[job]);
check((await rpc('muse_claim_job',[job,otherRun,60])).claimed,'expired lease reclaim');
check(!(await rpc('muse_claim_job',[job,run,60])).claimed,'stale owner fenced');
await rpc('muse_release_job',[job,run]);
check((await rows('select run_id from muse_private.job_leases where name=$1',[job]))[0].run_id===otherRun,'stale release fenced');
assert.deepEqual(await rows('select * from public.muse_workspaces order by user_id'),before);checks++;
// Deletion verifies both inventory and actual removal, including both lifecycle kinds.
const tables=(await rows("select schemaname||'.'||tablename as t from pg_tables where schemaname in ('public','muse_private')")).map(x=>x.t);
let deletion=await rpc('muse_account_deletion',[A,null,tables,false]);
check(deletion.blocked==='work_in_progress','deletion blocked on live lifecycle lease');
await db.query("update muse_private.job_leases set claimed_until=now()-interval '1 second' where name=$1",[job]);
await db.exec("insert into muse_private.setup_daily_spend(day,spent_micros) values(current_date,777) on conflict(day) do update set spent_micros=777");
const globalBefore=await rows('select * from muse_private.setup_daily_spend');
await rpc('muse_lifecycle_answer',[B,'day3_checkin','posted','other owner']);
const otherBefore=await rows('select * from muse_private.lifecycle_emails where user_id=$1',[B]);
deletion=await rpc('muse_account_deletion',[A,null,tables,false]);
check(deletion.counts['muse_private.lifecycle_emails']===2,'lifecycle deletion inventory');
check((await rows('select * from muse_private.lifecycle_emails where user_id=$1',[A])).length===2,'dry run preserves lifecycle');
check((await rpc('muse_account_deletion',[A,null,tables,true])).applied,'deletion applied');
check((await rows('select * from muse_private.lifecycle_emails where user_id=$1',[A])).length===0,'lifecycle deletion removes both kinds');
check((await rows('select * from muse_private.job_leases where name=$1',[job])).length===0,'owner job deleted');
check((await rows("select * from muse_private.job_leases where name='monitor'")).length===1,'global job retained');
assert.deepEqual(await rows('select * from muse_private.lifecycle_emails where user_id=$1',[B]),otherBefore);checks++;
assert.deepEqual(await rows('select * from muse_private.setup_daily_spend'),globalBefore);checks++;
await db.query('delete from auth.users where id=$1',[id(4)]);
check((await rows('select * from muse_private.lifecycle_emails where user_id=$1',[id(4)])).length===0,'auth FK cascades');
for(let n=100;n<205;n++) await seed(n);
check((await rpc('muse_lifecycle_candidates',['week2_pack',9999])).candidates.length===100,'hard batch ceiling');
await db.exec(await sql('migrations/lifecycle_emails_rollback.sql'));
check((await rows("select to_regclass('muse_private.lifecycle_emails') as t"))[0].t===null,'rollback drops ledger');
check(!(await rpc('muse_claim_job',[job,run,60])).allowed,'rollback removes lifecycle admission');
check((await rpc('muse_claim_job',['youtube_purge',run,60])).claimed,'rollback preserves purge admission');
await db.exec(await sql('migrations/lifecycle_emails.sql'));
check((await rpc('muse_lifecycle_candidates',['week2_pack',1])).candidates.length===1,'reapply works');
await db.close();
console.log(`lifecycle emails SQL: ${checks} checks passed`);
