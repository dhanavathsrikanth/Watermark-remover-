create table if not exists public.email_events (
  id bigserial primary key,
  event_type text not null,
  to_email text,
  provider text,
  email_id text,
  template text,
  metadata jsonb default '{}',
  created_at timestamptz not null default now()
);
create index if not exists email_events_type_idx on public.email_events (event_type);
create index if not exists email_events_created_idx on public.email_events (created_at desc);
