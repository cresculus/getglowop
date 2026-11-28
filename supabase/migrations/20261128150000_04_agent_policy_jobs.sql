-- Migration 4 — per-business agent policy and script jobs.
-- Run after 03_rls. Safe to run twice.
--
-- agent_policies   one row per business: which collectors are on, and whether
--                  the business accepts scripts. version goes up on every save.
-- agent_jobs       a named script queued by an owner or admin.
-- agent_job_runs   one row per target device. The agent fills in the result.
--
-- These tables are server-side only. Script text and script output never go
-- through the Supabase Data API, so there is no authenticated policy or grant.

create table if not exists public.agent_policies (
  business_id text primary key references public.businesses (id) on delete cascade,
  version integer not null default 1,
  collectors jsonb not null default '{}'::jsonb,
  accept_scripts boolean not null default false,
  updated_by text,
  updated_at timestamptz not null default now()
);

create table if not exists public.agent_jobs (
  id text primary key,
  business_id text not null references public.businesses (id) on delete cascade,
  name text not null,
  script text not null,
  target_device_id text,
  queued_by text,
  queued_at timestamptz not null default now()
);

create index if not exists idx_agent_jobs_business on public.agent_jobs (business_id, queued_at desc);

create table if not exists public.agent_job_runs (
  job_id text not null references public.agent_jobs (id) on delete cascade,
  device_id text not null,
  agent_id text,
  picked_up_at timestamptz,
  finished_at timestamptz,
  exit_code bigint,
  stdout text,
  stderr text,
  primary key (job_id, device_id)
);

create index if not exists idx_agent_job_runs_device on public.agent_job_runs (device_id) where picked_up_at is null;

-- The policy page counts agents per business over the last week.
create index if not exists idx_agent_hb_business on public.agent_heartbeats (business_id, created_at desc);

alter table public.agent_policies enable row level security;
alter table public.agent_jobs enable row level security;
alter table public.agent_job_runs enable row level security;

alter table public.agent_policies force row level security;
alter table public.agent_jobs force row level security;
alter table public.agent_job_runs force row level security;

revoke all on public.agent_policies from anon, authenticated;
revoke all on public.agent_jobs from anon, authenticated;
revoke all on public.agent_job_runs from anon, authenticated;
