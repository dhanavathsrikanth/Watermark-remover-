-- SansTrace: additional triggers, plan audit, secure defaults
-- Run after 001_init.sql

-- updated_at helper
create or replace function public.set_updated_at()
returns trigger
language plpgsql
as $$
begin
  new.updated_at = timezone('utc', now());
  return new;
end;
$$;

drop trigger if exists profiles_set_updated_at on public.profiles;
create trigger profiles_set_updated_at
  before update on public.profiles
  for each row execute function public.set_updated_at();

-- Plan change audit log
create table if not exists public.plan_audit (
  id bigserial primary key,
  profile_id uuid references public.profiles(id) on delete set null,
  email text,
  old_plan text,
  new_plan text,
  source text, -- webhook | admin | trigger
  metadata jsonb default '{}',
  created_at timestamptz not null default now()
);

create index if not exists plan_audit_email_idx on public.plan_audit (email);
create index if not exists plan_audit_created_idx on public.plan_audit (created_at desc);

create or replace function public.log_plan_change()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
begin
  if tg_op = 'UPDATE' and old.plan is distinct from new.plan then
    insert into public.plan_audit (profile_id, email, old_plan, new_plan, source)
    values (new.id, new.email, old.plan, new.plan, 'trigger');
  end if;
  return new;
end;
$$;

drop trigger if exists profiles_log_plan_change on public.profiles;
create trigger profiles_log_plan_change
  after update of plan on public.profiles
  for each row execute function public.log_plan_change();

-- Prevent clients from self-upgrading plan via RLS (only service role / edge should set plan)
create or replace function public.protect_plan_column()
returns trigger
language plpgsql
as $$
begin
  -- Allow service role (bypass) and when plan unchanged
  if current_setting('request.jwt.claim.role', true) = 'authenticated' then
    if new.plan is distinct from old.plan then
      raise exception 'Plan changes must go through billing webhooks';
    end if;
  end if;
  return new;
end;
$$;

drop trigger if exists profiles_protect_plan on public.profiles;
create trigger profiles_protect_plan
  before update on public.profiles
  for each row execute function public.protect_plan_column();

-- Ensure email on profile stays lowercase
create or replace function public.normalize_profile_email()
returns trigger
language plpgsql
as $$
begin
  if new.email is not null then
    new.email = lower(trim(new.email));
  end if;
  return new;
end;
$$;

drop trigger if exists profiles_normalize_email on public.profiles;
create trigger profiles_normalize_email
  before insert or update of email on public.profiles
  for each row execute function public.normalize_profile_email();

-- RLS for plan_audit: users read own rows only
alter table public.plan_audit enable row level security;

drop policy if exists "Users read own plan audit" on public.plan_audit;
create policy "Users read own plan audit"
  on public.plan_audit for select
  using (
    profile_id = auth.uid()
    or lower(email) = lower(coalesce(auth.jwt() ->> 'email', ''))
  );

-- usage_events: users read own
drop policy if exists "Users read own usage events" on public.usage_events;
create policy "Users read own usage events"
  on public.usage_events for select
  using (
    user_id = auth.uid()
    or lower(email) = lower(coalesce(auth.jwt() ->> 'email', ''))
  );

drop policy if exists "Users read own usage daily" on public.usage_daily;
create policy "Users read own usage daily"
  on public.usage_daily for select
  using (
    user_id = auth.uid()
    or lower(email) = lower(coalesce(auth.jwt() ->> 'email', ''))
  );

-- No insert/update/delete for authenticated on usage_* (backend service role only)
-- service_role bypasses RLS

-- Helper: get my plan (callable with user JWT)
create or replace function public.get_my_plan()
returns table (
  plan text,
  email text,
  dodo_customer_id text,
  plan_updated_at timestamptz
)
language sql
stable
security invoker
set search_path = public
as $$
  select p.plan, p.email, p.dodo_customer_id, p.plan_updated_at
  from public.profiles p
  where p.id = auth.uid()
  limit 1;
$$;

grant execute on function public.get_my_plan() to authenticated;
