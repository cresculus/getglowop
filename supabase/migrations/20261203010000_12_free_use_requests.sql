-- Free-use license survey applications (paywall → Admin Licensing).
create table if not exists public.free_use_requests (
  id text primary key,
  partner_id text not null,
  email text not null,
  contact_name text not null default '',
  company text not null default '',
  website text not null default '',
  title_role text not null default '',
  company_size text not null default '',
  device_count text not null default '',
  industry text not null default '',
  use_case text not null default '',
  phone text not null default '',
  status text not null default 'pending',
  admin_note text not null default '',
  decided_by text not null default '',
  decided_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index if not exists free_use_requests_partner_idx
  on public.free_use_requests (partner_id);

create index if not exists free_use_requests_status_idx
  on public.free_use_requests (status, created_at desc);

alter table public.free_use_requests enable row level security;
