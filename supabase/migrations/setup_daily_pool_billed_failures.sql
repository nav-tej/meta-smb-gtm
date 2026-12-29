-- NOT APPLIED. Additive migration over setup_daily_pool.sql (migration 20261208210001).
-- Requires muse_schema.sql, billing_repair.sql, run_refunds.sql, abuse_controls.sql,
-- setup_runs.sql, and setup_daily_pool.sql.
-- Hosted SQL needs Nav's explicit OK before applying.
--
-- What this changes:
--   Counts billed failed or timed-out setup calls (p_success = false, p_cost_micros > 0)
--   against the shared $5/day global pool (muse_private.setup_daily_spend.spent_micros),
--   while leaving the seller's personal setup_runs.calls_used, setup_runs.cost_micros,
--   and completion timestamps unchanged so the seller can retry.
--
-- Rollback: apply setup_daily_pool_billed_failures_rollback.sql to restore the exact
--   muse_settle_setup_call definition from setup_daily_pool.sql without losing spend or
--   setup_runs history.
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
    if p_cost_micros > 0 then
        update muse_private.setup_daily_spend set spent_micros=spent_micros+p_cost_micros where day=v_day;
    end if;
    if p_success then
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
