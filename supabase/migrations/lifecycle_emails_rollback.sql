-- Disable lifecycle delivery before rollback; drops lifecycle delivery/answer/opt-out history.
begin;
-- Remove only lifecycle leases, then restore the pre-lifecycle job contract.
delete from muse_private.job_leases where name like 'lifecycle:%';
alter table muse_private.job_leases drop constraint if exists job_leases_name_check;
alter table muse_private.job_leases add constraint job_leases_name_check
    check(name in ('monitor','youtube_purge'));
create or replace function public.muse_claim_job(
    p_name text,p_run_id uuid,p_lease_seconds integer default 300
) returns jsonb language plpgsql security invoker set search_path='' as $$
declare v_owner uuid;
begin
    if (p_name is null or p_name not in ('monitor','youtube_purge')) or p_run_id is null or p_lease_seconds is null
       or p_lease_seconds not between 30 and 600 then
        return jsonb_build_object('allowed',false,'code','invalid_job');
    end if;
    insert into muse_private.job_leases(name,run_id,claimed_until)
    values(p_name,p_run_id,clock_timestamp()+make_interval(secs=>p_lease_seconds))
    on conflict(name) do update set run_id=excluded.run_id,claimed_until=excluded.claimed_until
    where muse_private.job_leases.claimed_until<=clock_timestamp()
    returning run_id into v_owner;
    return jsonb_build_object('allowed',true,'claimed',v_owner is not null);
end $$;
revoke all on function public.muse_claim_job(text,uuid,integer) from public,anon,authenticated;
grant execute on function public.muse_claim_job(text,uuid,integer) to service_role;


drop function if exists public.muse_lifecycle_unsubscribe(uuid);
drop function if exists public.muse_lifecycle_answer(uuid,text,text,text);
drop function if exists public.muse_lifecycle_mark_sent(uuid,text,uuid);
drop function if exists public.muse_lifecycle_prepare(uuid,text);
drop function if exists public.muse_lifecycle_candidates(text,integer);
drop function if exists muse_private.lifecycle_candidate(uuid,text);
drop function if exists muse_private.lifecycle_completed_at(text);
drop table if exists muse_private.lifecycle_emails;
commit;
