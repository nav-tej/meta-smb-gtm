-- NOT applied. Additive migration over watchlist_checks.sql (migration 20261231210417).
-- Requires muse_schema.sql and watchlist_checks.sql.
-- Hosted SQL needs Nav's explicit OK before applying.
--
-- What this does:
--   Adds public.muse_watchlist_forget(uuid, text[]) so removing a competitor site deletes
--   that account's stored watchlist checks right away without touching
--   muse_private.watchlist_schedule. Creates no tables, so account_deletion.sql and
--   scripts/delete_account.py need no change.
--
-- Rollback: supabase/migrations/watchlist_forget_rollback.sql

begin;

-- Delete one seller's stored checks for removed sites without moving next_check_at.
create or replace function public.muse_watchlist_forget(
    p_user_id uuid,
    p_site_urls text[]
) returns jsonb language plpgsql security invoker set search_path = '' as $$
declare
    v_urls text[] := coalesce(p_site_urls, '{}'::text[]);
    v_deleted integer := 0;
begin
    if cardinality(v_urls) > 50 then
        raise exception 'Too many site URLs to forget (max 50)';
    end if;
    if p_user_id is null or cardinality(v_urls) = 0 then
        return jsonb_build_object('deleted', 0);
    end if;

    delete from muse_private.watchlist_checks
    where user_id = p_user_id
      and site_url = any(v_urls);
    get diagnostics v_deleted = row_count;

    return jsonb_build_object('deleted', v_deleted);
end;
$$;

revoke all on function public.muse_watchlist_forget(uuid, text[]) from public, anon, authenticated;
grant execute on function public.muse_watchlist_forget(uuid, text[]) to service_role;

commit;
