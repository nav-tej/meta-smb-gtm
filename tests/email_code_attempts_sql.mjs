/** Disposable local PostgreSQL WASM only; no service credentials or network. */
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
const base=process.env.BILLING_PGLITE_DIR;
if (!base) throw new Error('BILLING_PGLITE_DIR must point to local PGlite');
const {PGlite}=await import(pathToFileURL(resolve(base,'dist/index.js')));
const {pgcrypto}=await import(pathToFileURL(resolve(base,'dist/contrib/pgcrypto.js')));
const db=new PGlite({extensions:{pgcrypto}});
const sql=path=>readFile(new URL(path,import.meta.url),'utf8');
await db.exec(`create role anon; create role authenticated; create role service_role bypassrls;
create schema auth; create schema extensions; create table auth.users(id uuid primary key);
create function auth.uid() returns uuid language sql as 'select null::uuid';`);
await db.exec(await sql('../supabase/muse_schema.sql'));
await db.exec(await sql('../supabase/migrations/email_code_attempts.sql'));
await db.exec(await sql('../supabase/migrations/email_code_attempts.sql')); // re-apply is safe
let checks=0;
const ok=msg=>{checks+=1;console.log('PASS '+msg);};
const hash=i=>i.toString(16).padStart(64,'0');
await db.exec('set role service_role');
const attempt=async(ip,address)=>(await db.query(
  'select public.muse_reserve_code_attempt($1,$2) as r',[ip,address])).rows[0].r;
// Only the owner may move timestamps; the server role can select, insert and delete.
const age=async(q)=>{await db.exec('reset role');await db.exec(q);await db.exec('set role service_role');};
const rows=async()=>Number((await db.query(
  'select count(*) as n from muse_private.email_code_attempts')).rows[0].n);

assert.deepEqual(await attempt('nope',hash(1)),
  {allowed:false,status_code:400,code:'invalid_code_attempt'});
assert.equal(await rows(),0);
ok('malformed hashes are refused and record nothing');

for(let i=0;i<5;i+=1) assert.equal((await attempt(hash(100+i),hash(1))).allowed,true);
const sixth=await attempt(hash(200),hash(1));
assert.equal(sixth.allowed,false); assert.equal(sixth.status_code,429); assert.equal(sixth.retry_after,900);
ok('an address gets 5 tries per 15 minutes, from any network');

assert.equal((await attempt(hash(201),hash(2))).allowed,true);
ok('another address is unaffected');

await age("update muse_private.email_code_attempts set created_at=now()-interval '20 minutes'");
for(let i=0;i<5;i+=1) assert.equal((await attempt(hash(300+i),hash(1))).allowed,true);
await age("update muse_private.email_code_attempts set created_at=now()-interval '2 hours' where created_at>now()-interval '1 minute'");
for(let i=0;i<5;i+=1) assert.equal((await attempt(hash(400+i),hash(1))).allowed,true);
await age("update muse_private.email_code_attempts set created_at=now()-interval '3 hours' where created_at>now()-interval '1 minute'");
for(let i=0;i<5;i+=1) assert.equal((await attempt(hash(500+i),hash(1))).allowed,true);
await age("update muse_private.email_code_attempts set created_at=now()-interval '4 hours' where created_at>now()-interval '1 minute'");
const daily=await attempt(hash(600),hash(1));
assert.equal(daily.allowed,false); assert.equal(daily.status_code,429);
ok('an address gets at most 20 tries a day');

await age("update muse_private.email_code_attempts set created_at=now()-interval '25 hours'");
assert.equal((await attempt(hash(601),hash(1))).allowed,true);
assert.equal(await rows(),1);
ok('rows older than a day are removed and the address can try again');

for(let i=0;i<20;i+=1) assert.equal((await attempt(hash(7),hash(1000+i))).allowed,true);
const network=await attempt(hash(7),hash(2000));
assert.equal(network.allowed,false); assert.equal(network.status_code,429);
ok('one network gets 20 tries per 15 minutes across addresses');

await db.exec('reset role');
for(const role of ['anon','authenticated']){
  await db.exec(`set role ${role}`);
  await assert.rejects(attempt(hash(1),hash(1)),/permission denied/);
  await assert.rejects(db.query('select * from muse_private.email_code_attempts'),/permission denied/);
  await db.exec('reset role');
}
ok('browsers can neither call the function nor read the table');

await db.exec(await sql('../supabase/migrations/email_code_attempts_rollback.sql'));
const gone=(await db.query(`select to_regprocedure('public.muse_reserve_code_attempt(text,text)') as f,
  to_regclass('muse_private.email_code_attempts') as t`)).rows[0];
assert.equal(gone.f,null); assert.equal(gone.t,null);
ok('the rollback removes the function and the table');
console.log(`email code SQL: ${checks} checks passed`);
await db.close();
