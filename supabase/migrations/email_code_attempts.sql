-- Durable cap on 6-digit email code guesses (Claude, Dec 3). NOT APPLIED: needs Nav's OK.
-- A link carries an unguessable token; a 6-digit code has a million values. Someone who signed
-- up with another person's address holds the latest signup cookie and could keep guessing the
-- owner's code in that browser. Every server instance shares this cap, so guessing stays near
-- 1 in 50,000 a day per address. Requires muse_schema.sql. Rollback: email_code_attempts_rollback.sql.
-- account_deletion.sql deletes an owner's rows by address hash (same PR).
begin;

create table if not exists muse_private.email_code_attempts (
    id bigint generated always as identity primary key,
    ip_hash text not null check (ip_hash ~ '^[a-f0-9]{64}$'),
    address_hash text not null check (address_hash ~ '^[a-f0-9]{64}$'),
    created_at timestamptz not null default now()
);
create index if not exists muse_email_code_address
    on muse_private.email_code_attempts(address_hash, created_at);
create index if not exists muse_email_code_ip on muse_private.email_code_attempts(ip_hash, created_at);
create index if not exists muse_email_code_time on muse_private.email_code_attempts(created_at);
alter table muse_private.email_code_attempts enable row level security;
revoke all on muse_private.email_code_attempts from public, anon, authenticated;
grant select, insert, delete on muse_private.email_code_attempts to service_role;
revoke all on sequence muse_private.email_code_attempts_id_seq from public, anon, authenticated;
grant usage, select on sequence muse_private.email_code_attempts_id_seq to service_role;

create or replace function public.muse_reserve_code_attempt(p_ip_hash text, p_address_hash text)
returns jsonb language plpgsql security invoker set search_path = '' as $$
begin
    if p_ip_hash is null or p_ip_hash !~ '^[a-f0-9]{64}$'
       or p_address_hash is null or p_address_hash !~ '^[a-f0-9]{64}$' then
        return jsonb_build_object('allowed', false, 'status_code', 400, 'code', 'invalid_code_attempt');
    end if;
    -- One address at a time, so parallel guesses can't all pass the same count.
    perform pg_advisory_xact_lock(hashtextextended('muse.code.' || p_address_hash, 0));
    delete from muse_private.email_code_attempts where created_at <= now() - interval '1 day';
    if (select count(*) from muse_private.email_code_attempts
        where address_hash = p_address_hash and created_at > now() - interval '15 minutes') >= 5
       or (select count(*) from muse_private.email_code_attempts
        where address_hash = p_address_hash) >= 20
       or (select count(*) from muse_private.email_code_attempts
        where ip_hash = p_ip_hash and created_at > now() - interval '15 minutes') >= 20 then
        return jsonb_build_object('allowed', false, 'status_code', 429,
            'code', 'code_attempt_limit', 'retry_after', 900);
    end if;
    if (select count(*) from muse_private.email_code_attempts
        where created_at > now() - interval '1 hour') >= 2000 then
        return jsonb_build_object('allowed', false, 'status_code', 429,
            'code', 'code_attempt_limit', 'retry_after', 3600);
    end if;
    insert into muse_private.email_code_attempts(ip_hash, address_hash)
        values (p_ip_hash, p_address_hash);
    return jsonb_build_object('allowed', true);
end $$;
revoke all on function public.muse_reserve_code_attempt(text, text) from public, anon, authenticated;
grant execute on function public.muse_reserve_code_attempt(text, text) to service_role;

commit;
