/** Local-only PGlite bridge, using every forward repository migration in dependency order. */
import {readFile} from 'node:fs/promises';
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {createInterface} from 'node:readline';
const base=process.env.BILLING_PGLITE_DIR;
if(!base) throw new Error('BILLING_PGLITE_DIR required');
const {PGlite}=await import(pathToFileURL(resolve(base,'dist/index.js')));
const {pgcrypto}=await import(pathToFileURL(resolve(base,'dist/contrib/pgcrypto.js')));
const db=new PGlite({extensions:{pgcrypto}});
const sql=p=>readFile(new URL('../supabase/'+p,import.meta.url),'utf8');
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
for(const file of migrations)await db.exec(await sql(file));
await db.exec(await sql('migrations/account_deletion.sql'));
const A='11111111-1111-4111-8111-111111111111',B='22222222-2222-4222-8222-222222222222';
async function seed(){
 for(const [id,label] of [[A,'a'],[B,'b']]){
  const mail=label+'@fixture.invalid',customer='cus_'+label,sub='sub_'+label;
  await db.query('insert into auth.users(id,email) values($1,$2)',[id,mail]);
  await db.query(`insert into public.muse_workspaces(user_id,document)values($1,$2)`,[id,{private:'draft '+label}]);
  await db.query(`insert into muse_private.entitlements(user_id,stripe_customer_id)values($1,$2)`,[id,customer]);
  const op=(await db.query(`insert into muse_private.operations(user_id,ip_hash,request_id,status)
   values($1,repeat('a',64),gen_random_uuid(),'completed')returning id`,[id])).rows[0].id;
  await db.query(`insert into muse_private.provider_reservations(operation_id,call_id,kind,model,amount_micros)
   values($1,gen_random_uuid(),'image','muse-image-1.0',10000)`,[op]);
  await db.query('insert into muse_private.billing_customers values($1,$2,null)',[customer,id]);
  await db.query(`insert into muse_private.billing_subscriptions(subscription_id,customer_id,user_id,status)
   values($1,$2,$3,'canceled')`,[sub,customer,id]);
  await db.query(`insert into muse_private.billing_payments(object_id,user_id)values($1,$2)`,['in_'+label,id]);
  await db.query(`insert into muse_private.billing_periods values($1,now()-interval '1 month',now(),'starter')`,[sub]);
  await db.query(`insert into muse_private.billing_events(event_id,kind,object_id)values($1,'invoice.paid',$2)`,['evt_'+label,'in_'+label]);
  await db.query(`insert into muse_private.digest_subscribers(email,competitors,status,ip_hash)
   values($1,array['https://shop.invalid'],'active',repeat('a',64))`,[mail]);
  await db.query(`insert into muse_private.watchlist_checks(user_id,site_url,status)values($1,'https://shop.invalid','first_check')`,[id]);
  await db.query(`insert into muse_private.watchlist_schedule(user_id)values($1)`,[id]);
  await db.query(`insert into muse_private.ad_account_connections(user_id,network,external_account_id,access_token_ciphertext)
   values($1,'meta',$2,'fictional-encrypted-token')`,[id,'ad_'+label]);
  await db.query(`insert into muse_private.research_cache(cache_key,namespace,account_id,response_json)
   values(repeat($1,64),'daily_brief',$2,'{}')`,[label,id]);
  await db.query(`insert into muse_private.public_work_reservations(kind,ip_hash,address_hash,units)
   values('email',repeat('a',64),encode(extensions.digest($1,'sha256'),'hex'),1)`,[mail]);
  await db.query(`insert into muse_private.lifecycle_emails(user_id,kind,delivery_id,sent_at,answer,why,answered_at)
   values($1,'day3_checkin',gen_random_uuid(),now(),'posted','fixture reason',now())`,[id]);
  await db.query('insert into muse_private.setup_runs(user_id,calls_used,cost_micros,market_completed_at) values($1,1,20000,now())',[id]);
  await db.query('insert into muse_private.account_scan_reservations(user_id,units) values($1,1)',[id]);
  await db.query(`insert into muse_private.email_code_attempts(ip_hash,address_hash)
   values(repeat('a',64),encode(extensions.digest($1,'sha256'),'hex'))`,[mail]);
 }
 await db.exec(`update muse_private.credit_pool set reserved_micros=20000`);
}
const lines=createInterface({input:process.stdin});
for await(const line of lines){
 try{
  const m=JSON.parse(line);let result;
  if(m.action==='seed'){await seed();result=true;}
  else if(m.action==='query')result=(await db.query(m.sql,m.params||[])).rows;
  else if(m.action==='exec'){await db.exec(m.sql);result=true;}
  else if(m.action==='rpc'){
   await db.exec('set role service_role');
   try{result=(await db.query(`select public.muse_account_deletion($1,$2,$3,$4) as r`,
    [m.user_id,m.email_hash,m.tables,m.apply])).rows[0].r;}
   finally{await db.exec('reset role');}
  }else if(m.action==='rollback'){
   try{await db.exec(await sql('migrations/account_deletion_rollback.sql'));result=true;}
   catch(error){await db.exec('rollback');throw error;}
  }else if(m.action==='reapply'){await db.exec(await sql('migrations/account_deletion.sql'));result=true;}
  else if(m.action==='snapshot'){
   const tables=(await db.query(`select schemaname,tablename from pg_tables
    where schemaname in ('muse_private','auth') or(schemaname='public' and tablename like 'muse_%')
    order by schemaname,tablename`)).rows;
   result={};for(const {schemaname,tablename} of tables){
    result[schemaname+'.'+tablename]=(await db.query(`select * from ${schemaname}.${tablename} order by to_jsonb(${tablename})::text`)).rows;
   }
  }else throw new Error('Unknown fixture command');
  process.stdout.write(JSON.stringify({ok:true,result})+'\n');
 }catch(error){process.stdout.write(JSON.stringify({ok:false,code:error.code||'fixture_error',message:String(error.message)})+'\n');}
}
await db.close();
