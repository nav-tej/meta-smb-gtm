-- NOT APPLIED. Additive migration over the production setup_runs.sql.
-- Requires muse_schema.sql, billing_repair.sql, run_refunds.sql, abuse_controls.sql.
-- Apply before the daily-pool runtime. Stop setup calls before rollback, then restore
-- the previous runtime: rollback deliberately restores the original five-argument RPC.
-- Existing setup usage/completion/leases and provider attempt history are preserved.
-- Successful cost is an admission estimate; failed/timed-out upstream work can still bill.
begin;
alter table muse_private.setup_runs add column if not exists operation_id uuid;
-- A changed parameter list is a new overload, not CREATE OR REPLACE. Remove the
-- old overload so PostgREST cannot select an allocator that bypasses the daily pool.
drop function if exists public.muse_reserve_setup_call(uuid,text,integer,bigint,bigint);

-- No owner data: retain this global total across account deletion.
create table if not exists muse_private.setup_daily_spend (
    day date primary key,
    spent_micros bigint not null default 0 check (spent_micros >= 0)
);
alter table muse_private.setup_daily_spend enable row level security;
revoke all on muse_private.setup_daily_spend from public, anon, authenticated;
grant select, insert, update, delete on muse_private.setup_daily_spend to service_role;

-- Reruns only observe durable totals: never seed a row or expire a lease here.
create or replace function public.muse_read_setup_budget(p_user_id uuid)
returns jsonb language plpgsql stable security invoker set search_path = '' as $$
declare r muse_private.setup_runs%rowtype;
begin
    if p_user_id is null then
        raise exception 'Setup budget requires an account' using errcode = '22004';
    end if;
    select * into r from muse_private.setup_runs where user_id=p_user_id;
    return jsonb_build_object('allowed',true,'calls_used',coalesce(r.calls_used,0),
        'cost_micros',coalesce(r.cost_micros,0));
end $$;
revoke all on function public.muse_read_setup_budget(uuid) from public,anon,authenticated;
grant execute on function public.muse_read_setup_budget(uuid) to service_role;

create or replace function public.muse_reserve_setup_call(
    p_user_id uuid, p_step text, p_legacy_calls integer, p_legacy_cost_micros bigint,
    p_reserved_micros bigint default 125000, p_daily_pool_micros bigint default 5000000
) returns jsonb language plpgsql security invoker set search_path = '' as $$
declare r muse_private.setup_runs%rowtype; v_code text;
    v_day date; v_spent bigint; v_live numeric;
begin
    if p_user_id is null or p_step is null or p_step not in ('market','posts')
       or p_legacy_calls is null or p_legacy_calls < 0
       or p_legacy_cost_micros is null or p_legacy_cost_micros < 0
       or p_reserved_micros is null or p_reserved_micros <= 0
       or p_daily_pool_micros is null or p_daily_pool_micros < 0 then
        return jsonb_build_object('allowed',false,'reservation_id',null,'calls_used',0,'cost_micros',0,'code','invalid_request','status_code',400);
    end if;
    -- Global day lock precedes every account lock. Include leases from yesterday.
    v_day := (clock_timestamp() at time zone 'UTC')::date;
    insert into muse_private.setup_daily_spend(day) values(v_day) on conflict do nothing;
    select spent_micros into v_spent from muse_private.setup_daily_spend where day=v_day for update;
    select coalesce(sum(reserved_micros),0) into v_live from muse_private.setup_runs
        where lease_until > clock_timestamp();
    insert into muse_private.setup_runs(user_id) values(p_user_id) on conflict do nothing;
    select * into r from muse_private.setup_runs where user_id=p_user_id for update;
    -- Persist the high-water marks even when admission is refused or a lease is busy.
    update muse_private.setup_runs set calls_used=greatest(calls_used,p_legacy_calls),
        cost_micros=greatest(cost_micros,p_legacy_cost_micros)
        where user_id=p_user_id returning * into r;
    if r.reservation_id is not null and r.lease_until <= clock_timestamp() then
        update muse_private.setup_runs set reservation_id=null,operation_id=null,reservation_step=null,
            reserved_micros=null,lease_until=null where user_id=p_user_id returning * into r;
    end if;
    if r.reservation_id is not null then v_code:='setup_busy';
    elsif r.calls_used >= 2 then v_code:='setup_call_limit';
    elsif r.cost_micros > 250000 - p_reserved_micros then v_code:='setup_cost_limit';
    elsif v_spent::numeric + v_live + p_reserved_micros > p_daily_pool_micros then v_code:='setup_daily_pool';
    end if;
    if v_code is not null then
        return jsonb_build_object('allowed',false,'reservation_id',null,'calls_used',r.calls_used,'cost_micros',r.cost_micros,'code',v_code,'status_code',429);
    end if;
    update muse_private.setup_runs set reservation_id=gen_random_uuid(),operation_id=null,reservation_step=p_step,
        reserved_micros=p_reserved_micros,lease_until=clock_timestamp()+interval '120 seconds'
        where user_id=p_user_id returning * into r;
    return jsonb_build_object('allowed',true,'reservation_id',r.reservation_id,'calls_used',r.calls_used,'cost_micros',r.cost_micros);
end $$;

create or replace function public.muse_settle_setup_call(
    p_user_id uuid, p_reservation_id uuid, p_success boolean, p_cost_micros bigint
) returns jsonb language plpgsql security invoker set search_path = '' as $$
declare r muse_private.setup_runs%rowtype; v_day date;
begin
    if p_user_id is null or p_reservation_id is null or p_success is null
       or p_cost_micros is null or p_cost_micros < 0 then
        return jsonb_build_object('allowed',false,'settled',false,'calls_used',0,'cost_micros',0,'code','invalid_request','status_code',400);
    end if;
    v_day := (clock_timestamp() at time zone 'UTC')::date;
    insert into muse_private.setup_daily_spend(day) values(v_day) on conflict do nothing;
    perform day from muse_private.setup_daily_spend where day=v_day for update;
    select * into r from muse_private.setup_runs where user_id=p_user_id for update;
    if not found then
        return jsonb_build_object('allowed',false,'settled',false,'calls_used',0,'cost_micros',0,'code','stale_reservation','status_code',409);
    end if;
    if r.reservation_id is distinct from p_reservation_id or r.lease_until <= clock_timestamp() then
        return jsonb_build_object('allowed',false,'settled',false,'calls_used',r.calls_used,'cost_micros',r.cost_micros,'code','stale_reservation','status_code',409);
    end if;
    if p_success then
        update muse_private.setup_daily_spend set spent_micros=spent_micros+p_cost_micros where day=v_day;
        update muse_private.setup_runs set calls_used=calls_used+1,cost_micros=cost_micros+p_cost_micros,
            market_completed_at=case when r.reservation_step='market' then clock_timestamp() else market_completed_at end,
            posts_completed_at=case when r.reservation_step='posts' then clock_timestamp() else posts_completed_at end
            where user_id=p_user_id;
    end if;
    update muse_private.setup_runs set reservation_id=null,operation_id=null,reservation_step=null,reserved_micros=null,lease_until=null
        where user_id=p_user_id returning * into r;
    return jsonb_build_object('allowed',true,'settled',true,'calls_used',r.calls_used,'cost_micros',r.cost_micros);
end $$;
revoke all on function public.muse_reserve_setup_call(uuid,text,integer,bigint,bigint,bigint) from public,anon,authenticated;
revoke all on function public.muse_settle_setup_call(uuid,uuid,boolean,bigint) from public,anon,authenticated;
grant execute on function public.muse_reserve_setup_call(uuid,text,integer,bigint,bigint,bigint) to service_role;
grant execute on function public.muse_settle_setup_call(uuid,uuid,boolean,bigint) to service_role;

-- Free operations retain the same global/account/network attempt caps as paid starts,
-- but neither their admission nor their provider attempts consume paying sellers' pool.
-- Lock order: UTC day -> shared attempt mutex (credit_pool) -> setup account -> operation.
create or replace function public.muse_begin_setup_operation(
    p_user_id uuid, p_ip_hash text, p_request_id uuid, p_session_id uuid,
    p_reservation_id uuid
) returns jsonb language plpgsql security invoker set search_path = '' as $$
declare r muse_private.setup_runs%rowtype; v_day date; v_operation uuid; v_enabled boolean;
begin
    if p_user_id is null or p_request_id is null or p_reservation_id is null
       or p_ip_hash is null or p_ip_hash !~ '^[a-f0-9]{64}$' then
        return jsonb_build_object('allowed',false,'status_code',400,'code','invalid_operation');
    end if;
    v_day := (clock_timestamp() at time zone 'UTC')::date;
    insert into muse_private.setup_daily_spend(day) values(v_day) on conflict do nothing;
    perform day from muse_private.setup_daily_spend where day=v_day for update;
    select enabled into v_enabled from muse_private.credit_pool where id='trial' for update;
    if not found or not v_enabled then
        return jsonb_build_object('allowed',false,'status_code',503,'code','abuse_store_unavailable');
    end if;
    select * into r from muse_private.setup_runs where user_id=p_user_id for update;
    if not found or r.reservation_id is distinct from p_reservation_id
       or r.lease_until <= clock_timestamp() or r.operation_id is not null then
        return jsonb_build_object('allowed',false,'status_code',409,'code','stale_reservation');
    end if;
    if (select count(*) from muse_private.operations
        where created_at > now() - interval '1 hour') >= 120 then
        return jsonb_build_object('allowed',false,'status_code',429,'code','global_attempt_limit');
    end if;
    if (select count(*) from muse_private.operations where user_id=p_user_id
        and created_at > now() - interval '1 hour') >= 10 then
        return jsonb_build_object('allowed',false,'status_code',429,'code','account_attempt_limit');
    end if;
    if exists(select 1 from muse_private.operations where user_id=p_user_id and request_id=p_request_id) then
        return jsonb_build_object('allowed',false,'status_code',409,'code','request_already_started');
    end if;
    if (select count(*) from muse_private.operations where ip_hash=p_ip_hash
        and created_at >= date_trunc('day',now() at time zone 'UTC') at time zone 'UTC') >= 10
       or (select count(*) from muse_private.operations where ip_hash=p_ip_hash
        and created_at >= now()-interval '1 minute') >= 3 then
        return jsonb_build_object('allowed',false,'status_code',429,'code','network_rate_limit',
            'message','Too many requests from this network. Try later.');
    end if;
    if exists(select 1 from muse_private.operations where user_id=p_user_id
        and status='active' and created_at >= now()-interval '20 minutes') then
        return jsonb_build_object('allowed',false,'status_code',429,'code','operation_in_progress',
            'message','Your earlier Muse request is still running.');
    end if;
    insert into muse_private.operations(user_id,ip_hash,request_id,session_id,billing_plan)
        values(p_user_id,p_ip_hash,p_request_id,p_session_id,'trial') returning id into v_operation;
    update muse_private.setup_runs set operation_id=v_operation where user_id=p_user_id;
    return jsonb_build_object('allowed',true,'operation_id',v_operation);
end $$;
revoke all on function public.muse_begin_setup_operation(uuid,text,uuid,uuid,uuid) from public,anon,authenticated;
grant execute on function public.muse_begin_setup_operation(uuid,text,uuid,uuid,uuid) to service_role;

create or replace function public.muse_reserve_setup_provider(
    p_operation_id uuid, p_kind text, p_amount_micros bigint, p_model text, p_call_id uuid,
    p_reservation_id uuid
) returns jsonb language plpgsql security invoker set search_path = '' as $$
declare r muse_private.setup_runs%rowtype; o muse_private.operations%rowtype;
    v_day date; v_enabled boolean; v_reservation uuid; v_user uuid;
begin
    if p_operation_id is null or p_call_id is null or p_reservation_id is null
       or p_amount_micros is null or p_amount_micros <= 0 or p_amount_micros > 20000000
       or p_kind is null or p_kind not in ('spark','text','chat')
       or p_model is null or p_model <> 'muse-spark-1.3' then
        return jsonb_build_object('allowed',false,'status_code',400,'code','invalid_provider_reservation');
    end if;
    v_day := (clock_timestamp() at time zone 'UTC')::date;
    insert into muse_private.setup_daily_spend(day) values(v_day) on conflict do nothing;
    perform day from muse_private.setup_daily_spend where day=v_day for update;
    -- Mutex shared with paid reservations: global 1200/hour counts both paths.
    select enabled into v_enabled from muse_private.credit_pool where id='trial' for update;
    if not found or not v_enabled then
        return jsonb_build_object('allowed',false,'status_code',503,'code','abuse_store_unavailable');
    end if;
    select user_id into v_user from muse_private.operations where id=p_operation_id;
    select * into r from muse_private.setup_runs where user_id=v_user for update;
    if not found or r.reservation_id is distinct from p_reservation_id
       or r.operation_id is distinct from p_operation_id or r.lease_until <= clock_timestamp() then
        return jsonb_build_object('allowed',false,'status_code',409,'code','stale_reservation');
    end if;
    select * into o from muse_private.operations where id=p_operation_id for update;
    if not found or o.status <> 'active' or o.created_at < now()-interval '20 minutes' then
        return jsonb_build_object('allowed',false,'status_code',409,'code','inactive_operation');
    end if;
    if (select count(*) from muse_private.provider_reservations
        where created_at > now()-interval '1 hour') >= 1200 then
        return jsonb_build_object('allowed',false,'status_code',429,'code','global_attempt_limit');
    end if;
    if exists(select 1 from muse_private.provider_reservations where call_id=p_call_id) then
        return jsonb_build_object('allowed',false,'status_code',409,'code','provider_call_already_reserved');
    end if;
    if o.provider_attempts >= 12 then
        return jsonb_build_object('allowed',false,'status_code',429,'code','operation_call_limit');
    end if;
    -- Retain attempted provider cost for audit/throttling, including failures/retries.
    -- Financial admission is the setup lease; only successful settlement adds daily spend.
    insert into muse_private.provider_reservations(operation_id,call_id,kind,model,amount_micros)
        values(p_operation_id,p_call_id,p_kind,p_model,p_amount_micros) returning id into v_reservation;
    update muse_private.operations set provider_attempts=provider_attempts+1 where id=p_operation_id;
    return jsonb_build_object('allowed',true,'reservation_id',v_reservation);
end $$;
revoke all on function public.muse_reserve_setup_provider(uuid,text,bigint,text,uuid,uuid) from public,anon,authenticated;
grant execute on function public.muse_reserve_setup_provider(uuid,text,bigint,text,uuid,uuid) to service_role;
commit;
