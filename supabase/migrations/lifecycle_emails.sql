-- Local-reviewed migration only. Apply after muse_schema.sql and billing_repair.sql and digest_send_lease.sql.
-- Delivery leases belong to muse_claim_job; this ledger never writes workspace versions.
begin;
create table if not exists muse_private.lifecycle_emails (
    user_id uuid not null references auth.users(id) on delete cascade,
    kind text not null check (kind in ('day3_checkin','week2_pack')),
    sent_at timestamptz,
    delivery_id uuid,
    delivery_created_at timestamptz,
    answer text check (answer in ('posted','edited_and_posted','skipped')),
    why text check (char_length(why) <= 300),
    answered_at timestamptz,
    unsubscribed_at timestamptz,
    primary key (user_id,kind),
    check (answer is null or kind = 'day3_checkin'),
    check (sent_at is null or delivery_id is not null)
);
alter table muse_private.lifecycle_emails enable row level security;
revoke all on muse_private.lifecycle_emails from public,anon,authenticated;
grant select,insert,update,delete on muse_private.lifecycle_emails to service_role;

-- Malformed saved metadata must not prevent delivery to every other eligible owner.
create or replace function muse_private.lifecycle_completed_at(p_value text)
returns timestamptz language plpgsql stable security invoker set search_path='' as $$
declare v_time timestamptz;
begin
    if p_value is null or p_value !~ '^\d{4}-\d{2}-\d{2}[Tt ]\d{2}:\d{2}:\d{2}(\.\d+)?([Zz]|[+-]\d{2}:\d{2})$' then
        return null;
    end if;
    v_time := p_value::timestamptz;
    if not isfinite(v_time) then return null; end if;
    return v_time;
exception when invalid_datetime_format or datetime_field_overflow then return null;
end $$;

-- Narrow definer access avoids granting service_role general access to auth.users.
create or replace function muse_private.lifecycle_candidate(p_user_id uuid,p_kind text)
returns jsonb language sql stable security definer set search_path='' as $$
    select jsonb_build_object('user_id',u.id,'email',u.email,'document',w.document,
        'posts_completed_at',completed.at,'is_paid',coalesce(s.is_paid,false))
    from auth.users u join public.muse_workspaces w on w.user_id=u.id
    cross join lateral (select muse_private.lifecycle_completed_at(
        w.document #>> '{preferences,profile_meta,research,posts_completed_at}') as at) completed
    left join lateral (
        select bool_or(status in ('active','trialing','past_due')) as is_paid
        from muse_private.billing_subscriptions where user_id=u.id
    ) s on true
    where u.id=p_user_id and u.email_confirmed_at is not null
      and nullif(btrim(u.email),'') is not null
      and coalesce(w.document->>'mode','own') not in ('sample','demo')
      and coalesce(w.document->>'workspace_mode','own') not in ('sample','demo')
      and coalesce(w.document->>'is_sample','false') <> 'true'
      and p_kind in ('day3_checkin','week2_pack')
      and completed.at <= now() - case p_kind when 'day3_checkin' then interval '3 days'
                                               else interval '7 days' end
      and not exists(select 1 from muse_private.lifecycle_emails e
                     where e.user_id=u.id and e.unsubscribed_at is not null)
      and not exists(select 1 from muse_private.lifecycle_emails e
                     where e.user_id=u.id and e.kind=p_kind and e.sent_at is not null);
$$;

create or replace function public.muse_lifecycle_candidates(p_kind text,p_limit integer default 50)
returns jsonb language sql stable security definer set search_path='' as $$
    select jsonb_build_object('candidates',coalesce(jsonb_agg(c.item order by c.user_id),'[]'::jsonb))
    from (
        select w.user_id,muse_private.lifecycle_candidate(w.user_id,p_kind) as item
        from public.muse_workspaces w
        where muse_private.lifecycle_candidate(w.user_id,p_kind) is not null
        order by w.user_id limit greatest(1,least(coalesce(p_limit,50),100))
    ) c;
$$;

-- Caller must own and renew its job lease before preparing/sending. Preparation is NOT a claim.
create or replace function public.muse_lifecycle_prepare(p_user_id uuid,p_kind text)
returns jsonb language plpgsql security definer set search_path='' as $$
declare v_candidate jsonb; r muse_private.lifecycle_emails%rowtype;
begin
    -- Serializes both-kind unsubscribe with prepare, and prevents deleted-owner recreation.
    perform id from auth.users where id=p_user_id for update;
    if not found then return jsonb_build_object('allowed',false,'code','not_eligible'); end if;
    v_candidate := muse_private.lifecycle_candidate(p_user_id,p_kind);
    if v_candidate is null then return jsonb_build_object('allowed',false,'code','not_eligible'); end if;
    insert into muse_private.lifecycle_emails(user_id,kind,delivery_id,delivery_created_at)
    values(p_user_id,p_kind,gen_random_uuid(),clock_timestamp())
    on conflict(user_id,kind) do update
        set delivery_id=coalesce(muse_private.lifecycle_emails.delivery_id,excluded.delivery_id),
            delivery_created_at=coalesce(muse_private.lifecycle_emails.delivery_created_at,excluded.delivery_created_at)
    returning * into r;
    return v_candidate || jsonb_build_object('allowed',true,'verified',true,
        'free_account',not (v_candidate->>'is_paid')::boolean,
        'delivery_id',r.delivery_id,'delivery_created_at',r.delivery_created_at,'sent_at',r.sent_at,'unsubscribed_at',r.unsubscribed_at);
end $$;

create or replace function public.muse_lifecycle_mark_sent(
    p_user_id uuid,p_kind text,p_delivery_id uuid
) returns jsonb language plpgsql security invoker set search_path='' as $$
begin
    update muse_private.lifecycle_emails set sent_at=coalesce(sent_at,now())
    where user_id=p_user_id and kind=p_kind and delivery_id=p_delivery_id
      and unsubscribed_at is null;
    return jsonb_build_object('allowed',found);
end $$;

create or replace function public.muse_lifecycle_answer(
    p_user_id uuid,p_kind text,p_answer text,p_why text default ''
) returns jsonb language plpgsql security invoker set search_path='' as $$
begin
    if p_user_id is null or p_kind is distinct from 'day3_checkin'
       or p_answer is null or p_answer not in ('posted','edited_and_posted','skipped')
       or p_why is null or char_length(p_why)>300 then
        return jsonb_build_object('allowed',false);
    end if;
    insert into muse_private.lifecycle_emails(user_id,kind,answer,why,answered_at)
    values(p_user_id,p_kind,p_answer,p_why,now())
    on conflict(user_id,kind) do update
        set answer=excluded.answer,why=excluded.why,answered_at=excluded.answered_at;
    return jsonb_build_object('allowed',true);
exception when foreign_key_violation then return jsonb_build_object('allowed',false);
end $$;

create or replace function public.muse_lifecycle_unsubscribe(p_user_id uuid)
returns jsonb language plpgsql security definer set search_path='' as $$
begin
    perform id from auth.users where id=p_user_id for update;
    if not found then return jsonb_build_object('allowed',false); end if;
    insert into muse_private.lifecycle_emails(user_id,kind,unsubscribed_at)
    values(p_user_id,'day3_checkin',now()),(p_user_id,'week2_pack',now())
    on conflict(user_id,kind) do update
        set unsubscribed_at=coalesce(muse_private.lifecycle_emails.unsubscribed_at,excluded.unsubscribed_at);
    return jsonb_build_object('allowed',true);
end $$;

revoke all on function muse_private.lifecycle_completed_at(text),
    muse_private.lifecycle_candidate(uuid,text),public.muse_lifecycle_candidates(text,integer),
    public.muse_lifecycle_prepare(uuid,text),public.muse_lifecycle_mark_sent(uuid,text,uuid),
    public.muse_lifecycle_answer(uuid,text,text,text),public.muse_lifecycle_unsubscribe(uuid)
    from public,anon,authenticated;
grant execute on function muse_private.lifecycle_completed_at(text),
    muse_private.lifecycle_candidate(uuid,text),public.muse_lifecycle_candidates(text,integer),
    public.muse_lifecycle_prepare(uuid,text),public.muse_lifecycle_mark_sent(uuid,text,uuid),
    public.muse_lifecycle_answer(uuid,text,text,text),public.muse_lifecycle_unsubscribe(uuid)
    to service_role;
-- Keep monitor/purge admission unchanged; lifecycle workers can renew their own lease.
alter table muse_private.job_leases drop constraint if exists job_leases_name_check;
alter table muse_private.job_leases add constraint job_leases_name_check
    check(name in ('monitor','youtube_purge') or name ~ '^lifecycle:(day3_checkin|week2_pack):[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$');
create or replace function public.muse_claim_job(
    p_name text,p_run_id uuid,p_lease_seconds integer default 300
) returns jsonb language plpgsql security invoker set search_path='' as $$
declare v_owner uuid;
begin
    if (p_name is null or (p_name not in ('monitor','youtube_purge') and p_name !~ '^lifecycle:(day3_checkin|week2_pack):[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$')) or p_run_id is null or p_lease_seconds is null
       or p_lease_seconds not between 30 and 600 then
        return jsonb_build_object('allowed',false,'code','invalid_job');
    end if;
    insert into muse_private.job_leases(name,run_id,claimed_until)
    values(p_name,p_run_id,clock_timestamp()+make_interval(secs=>p_lease_seconds))
    on conflict(name) do update set run_id=excluded.run_id,claimed_until=excluded.claimed_until
    where muse_private.job_leases.claimed_until<=clock_timestamp()
       or (p_name like 'lifecycle:%' and muse_private.job_leases.run_id=p_run_id)
    returning run_id into v_owner;
    return jsonb_build_object('allowed',true,'claimed',v_owner is not null);
end $$;
revoke all on function public.muse_claim_job(text,uuid,integer) from public,anon,authenticated;
grant execute on function public.muse_claim_job(text,uuid,integer) to service_role;

commit;
