-- Requires muse_schema.sql and digest_send_lease.sql. Not applied to hosted databases.
-- Stop the purge worker before rollback. Deleted snapshots cannot be restored by rollback.
begin;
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

-- Treat missing, malformed and non-finite timestamps as expired. Reject PostgreSQL's
-- relative date words (e.g. 'now') so corrupt data cannot perpetually renew itself.
create or replace function muse_private.youtube_channel_expired(p_value text,p_cutoff timestamptz)
returns boolean language plpgsql stable security invoker set search_path='' set timezone='UTC' as $$
declare v_fetched timestamptz;
begin
    if p_value is null or p_value !~ '^\d{4}-\d{2}-\d{2}[Tt ]\d{2}:\d{2}:\d{2}(\.\d+)?([Zz]|[+-]\d{2}:\d{2})$' then
        return true;
    end if;
    begin
        v_fetched := p_value::timestamptz;
    exception when invalid_datetime_format or datetime_field_overflow then
        return true;
    end;
    return not isfinite(v_fetched) or v_fetched > now() or v_fetched <= p_cutoff;
end $$;

create or replace function public.muse_purge_youtube_channels(
    p_cutoff timestamptz,p_limit integer default 200
) returns jsonb language plpgsql security invoker set search_path='' as $$
declare v_count integer;
begin
    if p_cutoff is null or not isfinite(p_cutoff) or p_limit is null
       or p_limit not between 1 and 1000 then
        raise exception using errcode='22023',message='Invalid purge bounds';
    end if;
    with candidates as materialized (
        select user_id from public.muse_workspaces
        where document #> '{preferences,content_sources,youtube_channel}' is not null
          and muse_private.youtube_channel_expired(
              document #>> '{preferences,content_sources,youtube_channel,fetched_at}',p_cutoff)
        order by user_id limit p_limit for update skip locked
    ), purged as (
        update public.muse_workspaces w
        set document=w.document #- '{preferences,content_sources,youtube_channel}'
        from candidates c where w.user_id=c.user_id
        returning 1
    ) select count(*)::integer into v_count from purged;
    -- Maintenance leaves version, updated_at and youtube_channel_refresh unchanged.
    -- Server saves must preserve/prune channel state to prevent stale-client restoration.
    return jsonb_build_object('allowed',true,'deleted',v_count);
end $$;
revoke all on function muse_private.youtube_channel_expired(text,timestamptz) from public,anon,authenticated;
revoke all on function public.muse_purge_youtube_channels(timestamptz,integer) from public,anon,authenticated;
grant execute on function muse_private.youtube_channel_expired(text,timestamptz) to service_role;
grant execute on function public.muse_purge_youtube_channels(timestamptz,integer) to service_role;
commit;
