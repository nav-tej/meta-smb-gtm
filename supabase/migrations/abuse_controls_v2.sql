-- Requires abuse_controls.sql. Local review only; NOT applied to hosted Supabase.
-- Apply the updated account_deletion.sql with this migration.
-- Roll back runtime routing first, then abuse_controls_v2_rollback.sql.
begin;

create table if not exists muse_private.account_scan_reservations (
    id bigint generated always as identity primary key,
    user_id uuid not null references auth.users(id) on delete cascade,
    units integer not null check (units between 1 and 30),
    created_at timestamptz not null default now()
);
create index if not exists muse_account_scan_time
    on muse_private.account_scan_reservations(created_at);
create index if not exists muse_account_scan_owner_time
    on muse_private.account_scan_reservations(user_id,created_at);
alter table muse_private.account_scan_reservations enable row level security;
revoke all on muse_private.account_scan_reservations from public,anon,authenticated;
grant select,insert,delete on muse_private.account_scan_reservations to service_role;
revoke all on sequence muse_private.account_scan_reservations_id_seq from public,anon,authenticated;
grant usage,select on sequence muse_private.account_scan_reservations_id_seq to service_role;

create or replace function public.muse_reserve_account_scan(p_user_id uuid,p_count integer)
returns jsonb language plpgsql security definer set search_path = '' as $$
begin
    if p_user_id is null or p_count is null or p_count not between 1 and 30 then
        return jsonb_build_object('allowed',false,'status_code',400,'code','invalid_account_scan');
    end if;
    -- Owner rights are needed only for the Auth verification lookup. Execute is
    -- service_role-only; the server supplies the authenticated user ID, never the browser.
    -- No user-editable metadata is trusted.
    if not exists(select 1 from auth.users where id=p_user_id and email_confirmed_at is not null
        and email is not null and email <> '' and not coalesce(is_anonymous,false)
        and deleted_at is null and banned_until is null) then
        return jsonb_build_object('allowed',false,'status_code',403,'code','account_unverified');
    end if;
    -- Both scan ledgers share ONE 120-site hourly ceiling, with independent owner/network caps.
    -- All admission counts and the insert share the existing allocator transaction lock.
    perform id from muse_private.credit_pool where id='trial' for update;
    if not found then
        return jsonb_build_object('allowed',false,'status_code',503,'code','abuse_store_unavailable');
    end if;
    delete from muse_private.account_scan_reservations where created_at <= now()-interval '1 hour';
    if coalesce((select sum(units) from muse_private.account_scan_reservations
        where created_at > now()-interval '1 hour'),0)
        + coalesce((select sum(units) from muse_private.public_work_reservations
            where kind='scan' and created_at > now()-interval '1 hour'),0)
        + p_count > 120 then
        return jsonb_build_object('allowed',false,'status_code',429,'code','account_scan_limit',
            'retry_after',3600);
    end if;
    if coalesce((select sum(units) from muse_private.account_scan_reservations
        where user_id=p_user_id and created_at > now()-interval '10 minutes'),0)+p_count > 30 then
        return jsonb_build_object('allowed',false,'status_code',429,'code','account_scan_limit',
            'retry_after',600);
    end if;
    insert into muse_private.account_scan_reservations(user_id,units) values(p_user_id,p_count);
    return jsonb_build_object('allowed',true);
end $$;
revoke all on function public.muse_reserve_account_scan(uuid,integer) from public,anon,authenticated;
grant execute on function public.muse_reserve_account_scan(uuid,integer) to service_role;

create or replace function public.muse_reserve_public_work(
    p_kind text, p_ip_hash text, p_count integer, p_address_hash text default null
) returns jsonb language plpgsql security invoker set search_path = '' as $$
declare
    v_window interval;
    v_ip_limit integer;
    v_global_limit integer;
begin
    if p_kind is null or p_kind not in ('scan','email') or p_ip_hash is null
       or p_ip_hash !~ '^[a-f0-9]{64}$' or p_count is null or p_count not between 1 and 21
       or (p_kind = 'scan' and p_address_hash is not null)
       or (p_kind = 'email' and (p_count <> 1 or p_address_hash is null
           or p_address_hash !~ '^[a-f0-9]{64}$')) then
        return jsonb_build_object('allowed',false,'status_code',400,'code','invalid_public_work');
    end if;
    -- Reuse the existing shared allocator row; even zero-Muse work needs a durable budget.
    perform id from muse_private.credit_pool where id = 'trial' for update;
    if not found then
        return jsonb_build_object('allowed',false,'status_code',503,'code','abuse_store_unavailable');
    end if;
    delete from muse_private.public_work_reservations where created_at <= now() - interval '1 hour';
    if p_kind = 'scan' then
        v_window := interval '10 minutes'; v_ip_limit := 20; v_global_limit := 120;
    else
        v_window := interval '15 minutes'; v_ip_limit := 8; v_global_limit := 60;
    end if;
    if coalesce((select sum(units) from muse_private.public_work_reservations
        where kind = p_kind and created_at > now() - interval '1 hour'),0)
        + (case when p_kind='scan' then coalesce((select sum(units)
            from muse_private.account_scan_reservations
            where created_at > now()-interval '1 hour'),0) else 0 end)
        + p_count > v_global_limit then
        return jsonb_build_object('allowed',false,'status_code',429,'code','public_work_limit',
            'retry_after',3600);
    end if;
    if coalesce((select sum(units) from muse_private.public_work_reservations
        where kind = p_kind and ip_hash = p_ip_hash and created_at > now() - v_window),0)
        + p_count > v_ip_limit
       or (p_kind = 'email' and (select count(*) from muse_private.public_work_reservations
        where kind = 'email' and address_hash = p_address_hash
          and created_at > now() - interval '15 minutes') >= 3) then
        return jsonb_build_object('allowed',false,'status_code',429,'code','public_work_limit',
            'retry_after',case when p_kind = 'scan' then 600 else 900 end);
    end if;
    insert into muse_private.public_work_reservations(kind,ip_hash,address_hash,units)
        values(p_kind,p_ip_hash,p_address_hash,p_count);
    return jsonb_build_object('allowed',true);
end $$;
revoke all on function public.muse_reserve_public_work(text,text,integer,text) from public,anon,authenticated;
grant execute on function public.muse_reserve_public_work(text,text,integer,text) to service_role;

create or replace function muse_private.bound_workspace_storage()
-- Auth deletion cascades run under an Auth role without private-table grants.
-- Only this fixed row trigger needs owner rights; callers cannot invoke trigger functions.
returns trigger language plpgsql security definer set search_path = '' as $$
declare
    v_old muse_private.workspace_storage_budget%rowtype;
    v_bytes bigint;
    v_count bigint;
begin
    select * into v_old from muse_private.workspace_storage_budget where id for update;
    if not found then
        raise exception using errcode='P5400',message='workspace budget unavailable';
    end if;
    if tg_op = 'INSERT' then
        v_bytes := v_old.payload_bytes + octet_length(new.document::text);
        v_count := v_old.workspace_count + 1;
    elsif tg_op = 'UPDATE' then
        v_bytes := v_old.payload_bytes - octet_length(old.document::text) + octet_length(new.document::text);
        v_count := v_old.workspace_count;
    else
        v_bytes := v_old.payload_bytes - octet_length(old.document::text);
        v_count := v_old.workspace_count - 1;
    end if;
    -- Existing over-budget data is retained; shrink/delete/re-saving identical data works.
    if (v_bytes > 104857600 and v_bytes > v_old.payload_bytes)
       or (v_count > 10000 and v_count > v_old.workspace_count) then
        raise exception using errcode='P5400',message='workspace budget reached';
    end if;
    update muse_private.workspace_storage_budget set payload_bytes=v_bytes,workspace_count=v_count where id;
    return null;
end $$;
revoke all on function muse_private.bound_workspace_storage() from public,anon,authenticated;
grant execute on function muse_private.bound_workspace_storage() to service_role;

commit;
