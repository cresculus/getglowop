-- Migration 6 — per-business app registration created by the signed-in admin.
-- Run after 05. Safe to run twice.
--
-- intune_app_credentials  client id and secret. Server only. No Data API access.
-- intune_setup_tokens     one-time token the admin's script uses to hand the secret back.

create table if not exists public.intune_app_credentials (
  business_id text primary key references public.businesses (id) on delete cascade,
  client_id text not null,
  client_secret text not null,
  created_at timestamptz not null default now()
);

create table if not exists public.intune_setup_tokens (
  token_hash text primary key,
  business_id text not null references public.businesses (id) on delete cascade,
  partner_id text not null,
  expires_at timestamptz not null,
  used_at timestamptz
);

alter table public.intune_app_credentials enable row level security;
alter table public.intune_setup_tokens enable row level security;
alter table public.intune_app_credentials force row level security;
alter table public.intune_setup_tokens force row level security;

revoke all on public.intune_app_credentials from anon, authenticated;
revoke all on public.intune_setup_tokens from anon, authenticated;
