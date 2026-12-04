-- Rollback for email_code_attempts.sql. Turn EMAIL_CODE_ENABLED off first: with the function
-- gone, /api/v1/account/verify-code refuses every code (fails closed) and the email link still works.
begin;
drop function if exists public.muse_reserve_code_attempt(text, text);
drop table if exists muse_private.email_code_attempts;
commit;
