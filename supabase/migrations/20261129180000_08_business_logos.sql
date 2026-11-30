-- Migration 8. Run after 07. Safe to run twice.
-- A logo for one customer account. Shown next to that account name.

create table if not exists public.business_logos (
  business_id text primary key references public.businesses (id) on delete cascade,
  mime text not null,
  logo bytea not null,
  updated_at timestamptz not null default now()
);

alter table public.business_logos enable row level security;
alter table public.business_logos force row level security;
revoke all on public.business_logos from anon, authenticated;
