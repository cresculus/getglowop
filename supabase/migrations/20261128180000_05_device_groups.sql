-- Migration 5 — logical device groups for one business.
-- Run after 04. Safe to run twice.
--
-- device_groups          a name in one business. Not an Intune group.
-- device_group_members   which devices are in that group. A device may be in
--                        more than one group.
--
-- Server-side only. No Data API policy and no grant for anon or authenticated.

create table if not exists public.device_groups (
  id text primary key,
  business_id text not null references public.businesses (id) on delete cascade,
  name text not null,
  created_at timestamptz not null default now(),
  unique (business_id, name)
);

create index if not exists idx_device_groups_business on public.device_groups (business_id);

create unique index if not exists idx_device_groups_name_ci
  on public.device_groups (business_id, lower(name));

create table if not exists public.device_group_members (
  group_id text not null references public.device_groups (id) on delete cascade,
  device_id text not null references public.devices (id) on delete cascade,
  business_id text not null references public.businesses (id) on delete cascade,
  primary key (group_id, device_id)
);

create index if not exists idx_device_group_members_business on public.device_group_members (business_id);

alter table public.device_groups enable row level security;
alter table public.device_group_members enable row level security;

alter table public.device_groups force row level security;
alter table public.device_group_members force row level security;

revoke all on public.device_groups from anon, authenticated;
revoke all on public.device_group_members from anon, authenticated;
