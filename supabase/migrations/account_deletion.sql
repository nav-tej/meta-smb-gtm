-- Operator-only inventory/cleanup. NOT APPLIED. Requires muse_schema and billing_repair.
-- The Auth admin API cannot preserve billing under the old cascading foreign keys.
begin;
grant usage on schema extensions to service_role;
do $$ declare t text; begin
    foreach t in array array['billing_customers','billing_subscriptions','billing_payments'] loop
        execute format('alter table muse_private.%I add column if not exists deleted_owner_hash text check(deleted_owner_hash ~ ''^[a-f0-9]{64}$'')',t);
        execute format('alter table muse_private.%I alter column user_id drop not null',t);
        execute format('alter table muse_private.%I drop constraint if exists %I',t,t||'_user_id_fkey');
        execute format('alter table muse_private.%I add constraint %I foreign key(user_id) references auth.users(id) on delete set null',t,t||'_user_id_fkey');
    end loop;
end $$;
grant delete on muse_private.operations,muse_private.provider_reservations,muse_private.entitlements to service_role;

create or replace function public.muse_account_deletion(
    p_user_id uuid,p_email_hash text,p_expected_tables text[],p_apply boolean default false
) returns jsonb language plpgsql security invoker set search_path='' as $$
declare
    r record; n bigint; v_counts jsonb:='{}'; v_kept jsonb:='{}'; v_customers jsonb;
    v_tables text[]; v_blocked text:=null; v_filter text;
begin
    if p_user_id is null or p_apply is null or p_expected_tables is null
       or (p_email_hash is not null and p_email_hash !~ '^[a-f0-9]{64}$') then
        return jsonb_build_object('allowed',false,'code','invalid_request');
    end if;
    select array_agg(n.nspname||'.'||c.relname order by n.nspname,c.relname) into v_tables
    from pg_catalog.pg_class c join pg_catalog.pg_namespace n on n.oid=c.relnamespace
    where c.relkind in ('r','p') and n.nspname in ('muse_private','public');
    if not coalesce(v_tables <@ p_expected_tables,false) then
        return jsonb_build_object('allowed',false,'code','unhandled_schema');
    end if;
    -- Same allocation lock as billing events. Dry run takes no locks/writes.
    if p_apply then
        perform id from muse_private.credit_pool where id='trial' for update;
        perform user_id from public.muse_workspaces where user_id=p_user_id for update;
        if to_regclass('muse_private.digest_subscribers') is not null then
            execute 'select id from muse_private.digest_subscribers where encode(extensions.digest(email,''sha256''),''hex'')=$1 for update' using p_email_hash;
        end if;
    end if;
    if exists(select 1 from muse_private.billing_subscriptions where user_id=p_user_id
              and status in ('active','past_due')) then v_blocked:='subscription_active'; end if;
    if exists(select 1 from muse_private.operations where user_id=p_user_id and status='active'
              and created_at>now()-interval '20 minutes') then v_blocked:='work_in_progress'; end if;
    if to_regclass('muse_private.watchlist_schedule') is not null then
        execute 'select exists(select 1 from muse_private.watchlist_schedule where user_id=$1 and claimed_until>clock_timestamp())' into r using p_user_id;
        if r.exists then v_blocked:='work_in_progress'; end if;
    end if;
    if exists(select 1 from information_schema.columns where table_schema='muse_private'
              and table_name='digest_subscribers' and column_name='claimed_until') then
        execute 'select exists(select 1 from muse_private.digest_subscribers where encode(extensions.digest(email,''sha256''),''hex'')=$1 and claimed_until>clock_timestamp())' into r using p_email_hash;
        if r.exists then v_blocked:='work_in_progress'; end if;
    end if;
    if to_regclass('muse_private.job_leases') is not null then
        execute 'select exists(select 1 from muse_private.job_leases where name in (''lifecycle:day3_checkin:''||$1::text,''lifecycle:week2_pack:''||$1::text) and claimed_until>clock_timestamp())' into r using p_user_id;
        if r.exists then v_blocked:='work_in_progress'; end if;
    end if;
    select coalesce(jsonb_agg(customer_id),'[]') into v_customers from (
        select customer_id from muse_private.billing_customers where user_id=p_user_id or deleted_owner_hash=encode(extensions.digest(p_user_id::text,'sha256'),'hex')
        union select customer_id from muse_private.billing_subscriptions where user_id=p_user_id or deleted_owner_hash=encode(extensions.digest(p_user_id::text,'sha256'),'hex')
        union select stripe_customer_id from muse_private.entitlements where user_id=p_user_id and stripe_customer_id is not null
    ) customers;
    -- Counts precede changes; linked child rows are deleted before their parent operations.
    for r in select * from (values
        ('muse_private.provider_reservations','operation_id in (select id from muse_private.operations where user_id=$1)'),
        ('muse_private.operations','user_id=$1'),
        ('public.muse_workspaces','user_id=$1'),
        ('muse_private.entitlements','user_id=$1'),
        ('muse_private.watchlist_checks','user_id=$1'),
        ('muse_private.watchlist_schedule','user_id=$1'),
        ('muse_private.ad_account_connections','user_id=$1'),
        ('muse_private.research_cache','account_id=$1'),
        ('muse_private.account_scan_reservations','user_id=$1'),
        ('muse_private.setup_runs','user_id=$1'),
        ('muse_private.lifecycle_emails','user_id=$1'),
        ('muse_private.job_leases','name in (''lifecycle:day3_checkin:''||$1::text,''lifecycle:week2_pack:''||$1::text)'),
        ('muse_private.digest_subscribers','encode(extensions.digest(email,''sha256''),''hex'')=$2'),
        ('muse_private.public_work_reservations','address_hash=$2'),
        ('muse_private.email_code_attempts','address_hash=$2')
    ) as handlers(tab,predicate) loop
        n:=0;
        if to_regclass(r.tab) is not null then
            execute 'select count(*) from '||r.tab||' where '||r.predicate into n using p_user_id,p_email_hash;
        end if;
        v_counts:=v_counts||jsonb_build_object(r.tab,n);
    end loop;
    for r in select * from (values
        ('billing_customers','user_id=$1 or deleted_owner_hash=encode(extensions.digest($1::text,''sha256''),''hex'')'),
        ('billing_subscriptions','user_id=$1 or deleted_owner_hash=encode(extensions.digest($1::text,''sha256''),''hex'')'),
        ('billing_payments','user_id=$1 or deleted_owner_hash=encode(extensions.digest($1::text,''sha256''),''hex'')'),
        ('billing_periods','subscription_id in (select subscription_id from muse_private.billing_subscriptions where user_id=$1 or deleted_owner_hash=encode(extensions.digest($1::text,''sha256''),''hex''))'),
        ('billing_events','true')
    ) as retained(tab,predicate) loop
        execute 'select count(*) from muse_private.'||r.tab||' where '||r.predicate into n using p_user_id;
        v_kept:=v_kept||jsonb_build_object('muse_private.'||r.tab,n);
    end loop;
    if p_apply and v_blocked is null then
        for r in select * from (values
            ('muse_private.provider_reservations','operation_id in (select id from muse_private.operations where user_id=$1)'),
            ('muse_private.operations','user_id=$1'),('public.muse_workspaces','user_id=$1'),
            ('muse_private.entitlements','user_id=$1'),('muse_private.watchlist_checks','user_id=$1'),
            ('muse_private.watchlist_schedule','user_id=$1'),('muse_private.ad_account_connections','user_id=$1'),
            ('muse_private.research_cache','account_id=$1'),
            ('muse_private.account_scan_reservations','user_id=$1'),
            ('muse_private.setup_runs','user_id=$1'),
            ('muse_private.lifecycle_emails','user_id=$1'),
            ('muse_private.job_leases','name in (''lifecycle:day3_checkin:''||$1::text,''lifecycle:week2_pack:''||$1::text)'),
            ('muse_private.digest_subscribers','encode(extensions.digest(email,''sha256''),''hex'')=$2'),
            ('muse_private.public_work_reservations','address_hash=$2'),
            ('muse_private.email_code_attempts','address_hash=$2')
        ) as handlers(tab,predicate) loop
            if to_regclass(r.tab) is not null then
                execute 'delete from '||r.tab||' where '||r.predicate using p_user_id,p_email_hash;
            end if;
        end loop;
        foreach v_filter in array array['billing_customers','billing_subscriptions','billing_payments'] loop
            execute format('update muse_private.%I set deleted_owner_hash=encode(extensions.digest($1::text,''sha256''),''hex''),user_id=null where user_id=$1',v_filter) using p_user_id;
        end loop;
    end if;
    return jsonb_build_object('allowed',true,'counts',v_counts,'kept',v_kept,
        'customers',v_customers,'blocked',v_blocked,'applied',p_apply and v_blocked is null);
end $$;
revoke all on function public.muse_account_deletion(uuid,text,text[],boolean) from public,anon,authenticated;
grant execute on function public.muse_account_deletion(uuid,text,text[],boolean) to service_role;
commit;
