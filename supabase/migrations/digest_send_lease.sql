-- Atomic digest admission and short monitor lease. Apply only with Nav's approval.
-- Requires muse_schema.sql and digest_subscribers.sql. Rollback: digest_send_lease_rollback.sql.
begin;
alter table muse_private.digest_subscribers
    add column if not exists claim_run_id uuid,
    add column if not exists claimed_until timestamptz,
    add column if not exists delivery_id uuid,
    add column if not exists pause_notified boolean not null default false;
create index if not exists digest_subscribers_claim_due
    on muse_private.digest_subscribers(last_sent_at,claimed_until,confirmed_at) where status='active';

create or replace function public.muse_digest_claim(
    p_run_id uuid,p_limit integer default 200,p_lease_seconds integer default 600
) returns jsonb language plpgsql security invoker set search_path='' as $$
declare v_rows jsonb;
begin
    if p_run_id is null or p_limit is null or p_lease_seconds is null
       or p_limit not between 1 and 200 or p_lease_seconds not between 30 and 900 then
        return jsonb_build_object('allowed',false,'code','invalid_claim');
    end if;
    with candidates as materialized (
        select id from muse_private.digest_subscribers
        where status='active'
          and (last_sent_at is null or last_sent_at < now()-interval '6 days')
          and (claimed_until is null or claimed_until <= clock_timestamp())
        order by confirmed_at,id limit p_limit for update skip locked
    ), claimed as (
        update muse_private.digest_subscribers s
        set claim_run_id=p_run_id,
            claimed_until=clock_timestamp()+make_interval(secs=>p_lease_seconds),
            delivery_id=coalesce(s.delivery_id,gen_random_uuid())
        from candidates c where s.id=c.id
        returning s.id,s.email,s.competitors,s.claim_run_id,s.claimed_until,s.delivery_id,s.pause_notified
    ) select coalesce(jsonb_agg(to_jsonb(claimed)),'[]'::jsonb) into v_rows from claimed;
    return jsonb_build_object('allowed',true,'subscribers',v_rows);
end $$;

create or replace function public.muse_digest_renew(
    p_id uuid,p_run_id uuid,p_lease_seconds integer default 600
) returns jsonb language plpgsql security invoker set search_path='' as $$
declare v_count integer;
begin
    if p_lease_seconds is null or p_lease_seconds not between 30 and 900 then
        return jsonb_build_object('allowed',false,'code','invalid_claim');
    end if;
    update muse_private.digest_subscribers
    set claimed_until=clock_timestamp()+make_interval(secs=>p_lease_seconds)
    where id=p_id and claim_run_id=p_run_id and status='active'
      and claimed_until>clock_timestamp();
    get diagnostics v_count=row_count;
    return jsonb_build_object('allowed',true,'claimed',v_count=1);
end $$;

create or replace function public.muse_digest_settle(p_id uuid,p_run_id uuid,p_outcome text)
returns jsonb language plpgsql security invoker set search_path='' as $$
declare v_count integer;
begin
    if p_outcome is null or p_outcome not in ('sent','failed','skipped','paused') then
        return jsonb_build_object('allowed',false,'code','invalid_outcome');
    end if;
    update muse_private.digest_subscribers set
        last_sent_at=case when p_outcome in ('sent','paused') then now() else last_sent_at end,
        pause_notified=case when p_outcome='paused' then true
                            when p_outcome='sent' then false else pause_notified end,
        delivery_id=case when p_outcome='sent' then null else delivery_id end,
        claim_run_id=null,claimed_until=null
    where id=p_id and claim_run_id=p_run_id and claimed_until>clock_timestamp();
    get diagnostics v_count=row_count;
    return jsonb_build_object('allowed',true,'settled',v_count=1);
end $$;

create table if not exists muse_private.job_leases (
    name text primary key check(name='monitor'),
    run_id uuid not null,
    claimed_until timestamptz not null
);
alter table muse_private.job_leases enable row level security;
revoke all on muse_private.job_leases from public,anon,authenticated;
grant select,insert,update,delete on muse_private.job_leases to service_role;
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
create or replace function public.muse_release_job(p_name text,p_run_id uuid)
returns jsonb language plpgsql security invoker set search_path='' as $$
begin
    delete from muse_private.job_leases where name=p_name and run_id=p_run_id;
    return jsonb_build_object('allowed',true);
end $$;

revoke all on function public.muse_digest_claim(uuid,integer,integer) from public,anon,authenticated;
revoke all on function public.muse_digest_renew(uuid,uuid,integer) from public,anon,authenticated;
revoke all on function public.muse_digest_settle(uuid,uuid,text) from public,anon,authenticated;
revoke all on function public.muse_claim_job(text,uuid,integer) from public,anon,authenticated;
revoke all on function public.muse_release_job(text,uuid) from public,anon,authenticated;
grant execute on function public.muse_digest_claim(uuid,integer,integer) to service_role;
grant execute on function public.muse_digest_renew(uuid,uuid,integer) to service_role;
grant execute on function public.muse_digest_settle(uuid,uuid,text) to service_role;
grant execute on function public.muse_claim_job(text,uuid,integer) to service_role;
grant execute on function public.muse_release_job(text,uuid) to service_role;
commit;
