/** The existing six-day delivery rule on disposable local PGlite; no hosted queries. */
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
const base=process.env.BILLING_PGLITE_DIR;
if(!base) throw new Error('BILLING_PGLITE_DIR required');
const {PGlite}=await import(pathToFileURL(resolve(base,'dist/index.js')));
const {pgcrypto}=await import(pathToFileURL(resolve(base,'dist/contrib/pgcrypto.js')));
const db=new PGlite({extensions:{pgcrypto}});
try{
 await db.exec(`create role anon;create role authenticated;create role service_role bypassrls;
 create schema auth;create schema extensions;create table auth.users(id uuid primary key);
 create function auth.uid() returns uuid language sql as 'select null::uuid';`);
 for(const path of ['../supabase/muse_schema.sql','../supabase/migrations/digest_subscribers.sql'])
  await db.exec(await readFile(new URL(path,import.meta.url),'utf8'));
 await db.exec('set role service_role;begin');
 const r=(await db.query(`select public.muse_digest_subscribe('fixture@example.invalid',ARRAY['https://shop.invalid'],repeat('a',64)) as r`)).rows[0].r;
 await db.query(`select public.muse_digest_set_status($1,'active')`,[r.id]);
 const due=async()=>((await db.query('select public.muse_digest_due(200) as r')).rows[0].r.subscribers).length;
 assert.equal(await due(),1);
 await db.query('select public.muse_digest_mark_sent($1)',[r.id]);
 assert.equal(await due(),0);
 for(const [age,expected] of [['5 days 23 hours 59 minutes 59 seconds',0],['6 days',0],['6 days 1 second',1]]){
  await db.query('update muse_private.digest_subscribers set last_sent_at=now()-$1::interval',[age]);
  assert.equal(await due(),expected,age);
 }
 await db.query(`select public.muse_digest_set_status($1,'unsubscribed')`,[r.id]);
 assert.equal(await due(),0);
 console.log('six-day delivery boundary passed');
}finally{await db.close();}
