-- NOT APPLIED. Account-only setup budget; requires muse_schema.sql.
-- Resume checkpoint 2026-12-06: SQL/test worker owns this migration and its tests.
-- Duplicate/stale settlement is an idempotent no-op (allowed=false, settled=false).
-- Expiry frees admission, not provider spending: callers must finish within 120s.
-- Actual successful cost is recorded even above estimate; this is an admission cap,
-- not a guarantee that timed-out or underestimated provider calls cannot overspend.
begin;
create table if not exists muse_private.setup_runs (
    user_id uuid primary key references auth.users(id) on delete cascade,
    calls_used integer not null default 0 check (calls_used >= 0),
    cost_micros bigint not null default 0 check (cost_micros >= 0),
    market_completed_at timestamptz,
    posts_completed_at timestamptz,
    reservation_id uuid,
    reservation_step text check (reservation_step in ('market','posts')),
    reserved_micros bigint check (reserved_micros > 0),
    lease_until timestamptz,
    check ((reservation_id is null and reservation_step is null and reserved_micros is null and lease_until is null)
        or (reservation_id is not null and reservation_step is not null and reserved_micros is not null and lease_until is not null))
);
alter table muse_private.setup_runs enable row level security;
revoke all on muse_private.setup_runs from public, anon, authenticated;
grant select, insert, update, delete on muse_private.setup_runs to service_role;

-- Reruns only observe durable totals: never seed a row or expire a lease here.
create or replace function public.muse_read_setup_budget(p_user_id uuid)
returns jsonb language plpgsql stable security invoker set search_path = '' as $$
declare r muse_private.setup_runs%rowtype;
begin
    if p_user_id is null then
        raise exception 'Setup budget requires an account' using errcode = '22004';
    end if;
    select * into r from muse_private.setup_runs where user_id=p_user_id;
    return jsonb_build_object('calls_used',coalesce(r.calls_used,0),
        'cost_micros',coalesce(r.cost_micros,0));
end $$;
revoke all on function public.muse_read_setup_budget(uuid) from public,anon,authenticated;
grant execute on function public.muse_read_setup_budget(uuid) to service_role;

create or replace function public.muse_reserve_setup_call(
    p_user_id uuid, p_step text, p_legacy_calls integer, p_legacy_cost_micros bigint,
    p_reserved_micros bigint default 125000
) returns jsonb language plpgsql security invoker set search_path = '' as $$
declare r muse_private.setup_runs%rowtype; v_code text;
begin
    if p_user_id is null or p_step is null or p_step not in ('market','posts')
       or p_legacy_calls is null or p_legacy_calls < 0
       or p_legacy_cost_micros is null or p_legacy_cost_micros < 0
       or p_reserved_micros is null or p_reserved_micros <= 0 then
        return jsonb_build_object('allowed',false,'reservation_id',null,'calls_used',0,'cost_micros',0,'code','invalid_request','status_code',400);
    end if;
    insert into muse_private.setup_runs(user_id) values(p_user_id) on conflict do nothing;
    select * into r from muse_private.setup_runs where user_id=p_user_id for update;
    -- Persist the high-water marks even when admission is refused or a lease is busy.
    update muse_private.setup_runs set calls_used=greatest(calls_used,p_legacy_calls),
        cost_micros=greatest(cost_micros,p_legacy_cost_micros)
        where user_id=p_user_id returning * into r;
    if r.reservation_id is not null and r.lease_until <= clock_timestamp() then
        update muse_private.setup_runs set reservation_id=null,reservation_step=null,
            reserved_micros=null,lease_until=null where user_id=p_user_id returning * into r;
    end if;
    if r.reservation_id is not null then v_code:='setup_busy';
    elsif r.calls_used >= 2 then v_code:='setup_call_limit';
    elsif r.cost_micros > 250000 - p_reserved_micros then v_code:='setup_cost_limit';
    end if;
    if v_code is not null then
        return jsonb_build_object('allowed',false,'reservation_id',null,'calls_used',r.calls_used,'cost_micros',r.cost_micros,'code',v_code,'status_code',429);
    end if;
    update muse_private.setup_runs set reservation_id=gen_random_uuid(),reservation_step=p_step,
        reserved_micros=p_reserved_micros,lease_until=clock_timestamp()+interval '120 seconds'
        where user_id=p_user_id returning * into r;
    return jsonb_build_object('allowed',true,'reservation_id',r.reservation_id,'calls_used',r.calls_used,'cost_micros',r.cost_micros);
end $$;

create or replace function public.muse_settle_setup_call(
    p_user_id uuid, p_reservation_id uuid, p_success boolean, p_cost_micros bigint
) returns jsonb language plpgsql security invoker set search_path = '' as $$
declare r muse_private.setup_runs%rowtype;
begin
    if p_user_id is null or p_reservation_id is null or p_success is null
       or p_cost_micros is null or p_cost_micros < 0 then
        return jsonb_build_object('allowed',false,'settled',false,'calls_used',0,'cost_micros',0,'code','invalid_request','status_code',400);
    end if;
    select * into r from muse_private.setup_runs where user_id=p_user_id for update;
    if not found then
        return jsonb_build_object('allowed',false,'settled',false,'calls_used',0,'cost_micros',0,'code','stale_reservation','status_code',409);
    end if;
    if r.reservation_id is distinct from p_reservation_id or r.lease_until <= clock_timestamp() then
        return jsonb_build_object('allowed',false,'settled',false,'calls_used',r.calls_used,'cost_micros',r.cost_micros,'code','stale_reservation','status_code',409);
    end if;
    if p_success then
        update muse_private.setup_runs set calls_used=calls_used+1,cost_micros=cost_micros+p_cost_micros,
            market_completed_at=case when r.reservation_step='market' then clock_timestamp() else market_completed_at end,
            posts_completed_at=case when r.reservation_step='posts' then clock_timestamp() else posts_completed_at end
            where user_id=p_user_id;
    end if;
    update muse_private.setup_runs set reservation_id=null,reservation_step=null,reserved_micros=null,lease_until=null
        where user_id=p_user_id returning * into r;
    return jsonb_build_object('allowed',true,'settled',true,'calls_used',r.calls_used,'cost_micros',r.cost_micros);
end $$;
revoke all on function public.muse_reserve_setup_call(uuid,text,integer,bigint,bigint) from public,anon,authenticated;
revoke all on function public.muse_settle_setup_call(uuid,uuid,boolean,bigint) from public,anon,authenticated;
grant execute on function public.muse_reserve_setup_call(uuid,text,integer,bigint,bigint) to service_role;
grant execute on function public.muse_settle_setup_call(uuid,uuid,boolean,bigint) to service_role;
commit;
