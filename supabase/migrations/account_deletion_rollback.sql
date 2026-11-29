-- Refuse to erase retained billing or invent owners after an actual deletion.
begin;
do $$ declare t text; n bigint; begin
    foreach t in array array['billing_customers','billing_subscriptions','billing_payments'] loop
        execute format('select count(*) from muse_private.%I where user_id is null',t) into n;
        if n>0 then raise exception 'Retained billing has unlinked owners; keep the retention migration'; end if;
    end loop;
    foreach t in array array['billing_customers','billing_subscriptions','billing_payments'] loop
        execute format('alter table muse_private.%I drop constraint %I',t,t||'_user_id_fkey');
        execute format('alter table muse_private.%I alter column user_id set not null',t);
        execute format('alter table muse_private.%I drop column deleted_owner_hash',t);
        execute format('alter table muse_private.%I add constraint %I foreign key(user_id) references auth.users(id) on delete cascade',t,t||'_user_id_fkey');
    end loop;
end $$;
drop function if exists public.muse_account_deletion(uuid,text,text[],boolean);
revoke delete on muse_private.operations,muse_private.provider_reservations,muse_private.entitlements from service_role;
commit;
