-- Stop the purge worker first. This restores monitor-only leases, not deleted API data.
begin;
drop function if exists public.muse_purge_youtube_channels(timestamptz,integer);
drop function if exists muse_private.youtube_channel_expired(text,timestamptz);
delete from muse_private.job_leases where name='youtube_purge';
alter table muse_private.job_leases drop constraint if exists job_leases_name_check;
alter table muse_private.job_leases add constraint job_leases_name_check check(name='monitor');
create or replace function public.muse_claim_job(
    p_name text,p_run_id uuid,p_lease_seconds integer default 300
) returns jsonb language plpgsql security invoker set search_path='' as $$
declare v_owner uuid;
begin
    if p_name is distinct from 'monitor' or p_run_id is null or p_lease_seconds is null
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
commit;
