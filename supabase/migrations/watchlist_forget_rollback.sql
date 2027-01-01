-- Rollback for supabase/migrations/watchlist_forget.sql

begin;

drop function if exists public.muse_watchlist_forget(uuid, text[]);

commit;
