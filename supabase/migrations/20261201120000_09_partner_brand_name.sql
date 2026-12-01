-- Migration 9. Run after 08. Safe to run twice.
-- Console name shown in place of "GLOW Ops" at the top of the sidebar.

alter table public.partners
  add column if not exists brand_name text not null default '';
