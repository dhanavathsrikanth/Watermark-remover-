-- Organizations, memberships, API keys for power users & teams

create table if not exists public.organizations (
  id uuid primary key default gen_random_uuid(),
  name text not null,
  slug text unique not null,
  plan text not null default 'team' check (plan in ('team', 'business', 'enterprise')),
  max_seats int not null default 5,
  max_api_calls_per_day int not null default 1000,
  dodo_customer_id text,
  dodo_subscription_id text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.org_members (
  id bigserial primary key,
  org_id uuid not null references public.organizations(id) on delete cascade,
  user_id uuid not null references auth.users(id) on delete cascade,
  email text,
  role text not null default 'member' check (role in ('owner', 'admin', 'member')),
  created_at timestamptz not null default now(),
  unique (org_id, user_id)
);

create index if not exists org_members_user_idx on public.org_members (user_id);
create index if not exists org_members_org_idx on public.org_members (org_id);

-- API keys (hashed; only prefix stored for display)
create table if not exists public.api_keys (
  id uuid primary key default gen_random_uuid(),
  org_id uuid references public.organizations(id) on delete cascade,
  user_id uuid references auth.users(id) on delete cascade,
  name text not null default 'Default',
  key_prefix text not null,          -- e.g. st_live_abcd
  key_hash text not null unique,     -- sha256 of full key
  scopes text[] not null default array['rewrite', 'clean', 'inspect'],
  last_used_at timestamptz,
  expires_at timestamptz,
  revoked_at timestamptz,
  created_at timestamptz not null default now(),
  check (org_id is not null or user_id is not null)
);

create index if not exists api_keys_hash_idx on public.api_keys (key_hash);
create index if not exists api_keys_org_idx on public.api_keys (org_id);

-- API usage log
create table if not exists public.api_usage (
  id bigserial primary key,
  api_key_id uuid references public.api_keys(id) on delete set null,
  org_id uuid references public.organizations(id) on delete set null,
  user_id uuid,
  endpoint text not null,
  word_count int default 0,
  status_code int,
  created_at timestamptz not null default now()
);

create index if not exists api_usage_day_idx on public.api_usage ((created_at::date));
create index if not exists api_usage_org_idx on public.api_usage (org_id, created_at desc);
create index if not exists api_usage_key_idx on public.api_usage (api_key_id, created_at desc);

-- RLS
alter table public.organizations enable row level security;
alter table public.org_members enable row level security;
alter table public.api_keys enable row level security;
alter table public.api_usage enable row level security;

create policy "Members can read own orgs"
  on public.organizations for select
  using (
    id in (select org_id from public.org_members where user_id = auth.uid())
  );

create policy "Members can read membership"
  on public.org_members for select
  using (
    user_id = auth.uid()
    or org_id in (select org_id from public.org_members where user_id = auth.uid() and role in ('owner', 'admin'))
  );

create policy "Users read own or org keys"
  on public.api_keys for select
  using (
    user_id = auth.uid()
    or org_id in (select org_id from public.org_members where user_id = auth.uid())
  );

create policy "Users read own org usage"
  on public.api_usage for select
  using (
    user_id = auth.uid()
    or org_id in (select org_id from public.org_members where user_id = auth.uid() and role in ('owner', 'admin'))
  );

-- updated_at on organizations
drop trigger if exists organizations_set_updated_at on public.organizations;
create trigger organizations_set_updated_at
  before update on public.organizations
  for each row execute function public.set_updated_at();
