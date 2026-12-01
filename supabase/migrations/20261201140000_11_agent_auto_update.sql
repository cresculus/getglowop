-- Migration 11. Run after 10. Safe to run twice.
-- Global switch lives on the partner. Each business keeps its own copy,
-- so one customer can be changed after the global switch is set.

alter table public.partners
  add column if not exists agent_auto_update boolean not null default false;

alter table public.agent_policies
  add column if not exists auto_update boolean not null default false;
