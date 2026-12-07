-- Disable setup live calls before rollback. Dropping the ledger loses durable usage;
-- reapplying cannot recover usage from lowered workspace values. Back up before use.
begin;
drop function if exists public.muse_read_setup_budget(uuid);
drop function if exists public.muse_reserve_setup_call(uuid,text,integer,bigint,bigint);
drop function if exists public.muse_settle_setup_call(uuid,uuid,boolean,bigint);
drop table if exists muse_private.setup_runs;
commit;
