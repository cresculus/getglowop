-- Migration 7. Run after 06. Safe to run twice.
--
-- partner_logos          the signed-in account's logo. Server only.
-- alert_*                rules that were created by the app. Lock them the same way.
-- devices (business, call)  the global at-risk list filters on both.

create table if not exists public.partner_logos (
  partner_id text primary key references public.partners (id) on delete cascade,
  mime text not null,
  logo bytea not null,
  updated_at timestamptz not null default now()
);

create table if not exists public.alert_rules (
  id text primary key,
  partner_id text not null,
  business_id text not null default '',
  name text not null,
  metric text not null,
  operator text not null,
  threshold text not null,
  send_alert boolean not null default true,
  send_report boolean not null default false,
  include_members boolean not null default false,
  extra_emails text not null default '',
  channel_ids text not null default '',
  enabled boolean not null default true,
  created_at timestamptz not null default now()
);

create table if not exists public.alert_channels (
  id text primary key,
  partner_id text not null,
  kind text not null,
  name text not null,
  config_json text not null,
  created_at timestamptz not null default now()
);

create table if not exists public.alert_deliveries (
  id text primary key,
  rule_id text not null,
  partner_id text not null,
  business_id text not null default '',
  channel_kind text not null,
  target text not null,
  status text not null,
  detail text not null default '',
  created_at timestamptz not null default now()
);

create index if not exists idx_devices_business_call
  on public.devices (business_id, call_label);

alter table public.partner_logos enable row level security;
alter table public.alert_rules enable row level security;
alter table public.alert_channels enable row level security;
alter table public.alert_deliveries enable row level security;
alter table public.partner_logos force row level security;
alter table public.alert_rules force row level security;
alter table public.alert_channels force row level security;
alter table public.alert_deliveries force row level security;

revoke all on public.partner_logos from anon, authenticated;
revoke all on public.alert_rules from anon, authenticated;
revoke all on public.alert_channels from anon, authenticated;
revoke all on public.alert_deliveries from anon, authenticated;
