-- Migration 10. Run after 09. Safe to run twice.
-- A device joins once. Later check-ins update one row. Heartbeats are not kept.

alter table public.devices
  add column if not exists last_seen_at timestamptz;

create index if not exists idx_devices_business_seen
  on public.devices (business_id, last_seen_at desc);

create table if not exists public.device_tokens (
  device_id text primary key references public.devices (id) on delete cascade,
  business_id text not null references public.businesses (id) on delete cascade,
  enrollment_id text not null references public.enrollment_keys (id) on delete cascade,
  token_hash text not null unique,
  created_at timestamptz not null default now()
);

create index if not exists idx_device_tokens_hash on public.device_tokens (token_hash);

create table if not exists public.report_days (
  business_id text not null references public.businesses (id) on delete cascade,
  day date not null,
  reported integer not null default 0,
  primary key (business_id, day)
);

create table if not exists public.billing_device_counts (
  partner_id text primary key references public.partners (id) on delete cascade,
  device_count integer not null,
  updated_at timestamptz not null default now()
);

alter table public.device_tokens enable row level security;
alter table public.device_tokens force row level security;
revoke all on public.device_tokens from anon, authenticated;

alter table public.report_days enable row level security;
alter table public.report_days force row level security;
revoke all on public.report_days from anon, authenticated;

alter table public.billing_device_counts enable row level security;
alter table public.billing_device_counts force row level security;
revoke all on public.billing_device_counts from anon, authenticated;
