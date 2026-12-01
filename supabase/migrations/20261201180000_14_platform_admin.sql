-- Migration 14. Run after 13. Safe to run twice.
-- Extra admins, chosen from the admin dashboard. The oldest real account
-- stays an admin without this flag.

alter table public.partners
  add column if not exists platform_admin boolean not null default false;
