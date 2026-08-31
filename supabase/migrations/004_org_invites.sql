-- Organization invites

create table if not exists public.org_invites (
  id uuid primary key default gen_random_uuid(),
  org_id uuid not null references public.organizations(id) on delete cascade,
  email text not null,
  role text not null default 'member' check (role in ('admin', 'member')),
  invited_by uuid references auth.users(id) on delete set null,
  token text not null unique,
  status text not null default 'pending' check (status in ('pending', 'accepted', 'revoked', 'expired')),
  expires_at timestamptz not null default (now() + interval '7 days'),
  created_at timestamptz not null default now(),
  accepted_at timestamptz
);

create index if not exists org_invites_org_idx on public.org_invites (org_id);
create index if not exists org_invites_email_idx on public.org_invites (lower(email));
create index if not exists org_invites_token_idx on public.org_invites (token);

alter table public.org_invites enable row level security;

create policy "Org admins manage invites"
  on public.org_invites for all
  using (
    org_id in (
      select org_id from public.org_members
      where user_id = auth.uid() and role in ('owner', 'admin')
    )
  );

create policy "Invitee can read own invite by email"
  on public.org_invites for select
  using (lower(email) = lower(coalesce(auth.jwt() ->> 'email', '')));
