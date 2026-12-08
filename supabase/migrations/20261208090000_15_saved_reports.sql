-- Saved GLOW reports. Empty business_id = partner portfolio. A business_id never leaves that account.
create table if not exists public.saved_reports (
  id text primary key,
  partner_id text not null,
  business_id text not null default '',
  name text not null,
  template text not null,
  description text not null default '',
  calls_json text not null default '[]',
  sections_json text not null default '[]',
  status text not null default 'saved',
  created_at text not null,
  updated_at text not null
);

create index if not exists saved_reports_scope_idx
  on public.saved_reports (partner_id, business_id, updated_at desc);

alter table public.saved_reports enable row level security;
