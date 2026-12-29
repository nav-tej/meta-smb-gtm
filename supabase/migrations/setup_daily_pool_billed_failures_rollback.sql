-- Rollback for setup_daily_pool_billed_failures.sql.
-- Restores the exact muse_settle_setup_call definition and grants from setup_daily_pool.sql.
-- Preserves all setup_daily_spend and setup_runs rows.
begin;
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
revoke all on function public.muse_settle_setup_call(uuid,uuid,boolean,bigint) from public,anon,authenticated;
grant execute on function public.muse_settle_setup_call(uuid,uuid,boolean,bigint) to service_role;
commit;
