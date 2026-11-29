-- Stop digest delivery before rollback: old read/send/mark behavior has no overlap protection.
-- Existing due/mark/status functions and delivery history are deliberately preserved.
begin;
drop function if exists public.muse_digest_claim(uuid,integer,integer);
drop function if exists public.muse_digest_renew(uuid,uuid,integer);
drop function if exists public.muse_digest_settle(uuid,uuid,text);
drop function if exists public.muse_claim_job(text,uuid,integer);
drop function if exists public.muse_release_job(text,uuid);
drop table if exists muse_private.job_leases;
drop index if exists muse_private.digest_subscribers_claim_due;
alter table muse_private.digest_subscribers
    drop column if exists claim_run_id,
    drop column if exists claimed_until,
    drop column if exists delivery_id,
    drop column if exists pause_notified;
commit;
