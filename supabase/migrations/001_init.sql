-- SansTrace initial schema (Supabase / PostgreSQL)
-- Run in Supabase SQL Editor or: supabase db push

-- Profiles (extends auth.users)
create table if not exists public.profiles (
  id uuid primary key references auth.users(id) on delete cascade,
  email text unique,
  full_name text,
  plan text not null default 'free' check (plan in ('free', 'pro')),
  dodo_customer_id text,
  dodo_subscription_id text,
  plan_updated_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index if not exists profiles_email_idx on public.profiles (lower(email));
create index if not exists profiles_dodo_customer_idx on public.profiles (dodo_customer_id);

-- Daily usage counters
create table if not exists public.usage_daily (
  id bigserial primary key,
  user_id uuid references public.profiles(id) on delete set null,
  email text,
  day date not null default (timezone('utc', now()))::date,
  rewrite_count int not null default 0,
  clean_count int not null default 0,
  inspect_count int not null default 0,
  upload_count int not null default 0,
  unique (email, day)
);

create index if not exists usage_daily_day_idx on public.usage_daily (day);
create index if not exists usage_daily_user_idx on public.usage_daily (user_id);

-- Event log for analytics (optional detail)
create table if not exists public.usage_events (
  id bigserial primary key,
  user_id uuid references public.profiles(id) on delete set null,
  email text,
  event_type text not null, -- rewrite | clean | inspect | upload | webhook
  plan text,
  word_count int,
  metadata jsonb default '{}',
  created_at timestamptz not null default now()
);

create index if not exists usage_events_created_idx on public.usage_events (created_at desc);
create index if not exists usage_events_type_idx on public.usage_events (event_type);

-- Webhook audit
create table if not exists public.webhook_events (
  id bigserial primary key,
  provider text not null default 'dodo',
  event_type text,
  webhook_id text,
  payload jsonb,
  processed boolean default false,
  created_at timestamptz not null default now()
);

-- Auto-create profile on signup
create or replace function public.handle_new_user()
returns trigger
language plpgsql
security definer set search_path = public
as $$
begin
  insert into public.profiles (id, email, full_name)
  values (
    new.id,
    new.email,
    coalesce(new.raw_user_meta_data->>'full_name', split_part(new.email, '@', 1))
  )
  on conflict (id) do nothing;
  return new;
end;
$$;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created
  after insert on auth.users
  for each row execute function public.handle_new_user();

-- RLS
alter table public.profiles enable row level security;
alter table public.usage_daily enable row level security;
alter table public.usage_events enable row level security;

create policy "Users can read own profile"
  on public.profiles for select
  using (auth.uid() = id);

create policy "Users can update own profile (non-plan fields)"
  on public.profiles for update
  using (auth.uid() = id);

-- Service role bypasses RLS for webhooks / backend

-- Analytics view (service role / backend)
create or replace view public.analytics_daily as
select
  day,
  sum(rewrite_count) as rewrites,
  sum(clean_count) as cleans,
  sum(inspect_count) as inspects,
  sum(upload_count) as uploads,
  count(distinct coalesce(user_id::text, email)) as active_users
from public.usage_daily
group by day
order by day desc;
