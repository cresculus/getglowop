-- Migration 16. Run after 15. Safe to run twice.
-- Once-only stamps for the day-10 and final-day trial reminder emails.

alter table public.partners
  add column if not exists trial_reminder_day10_sent_at timestamptz;

alter table public.partners
  add column if not exists trial_reminder_final_sent_at timestamptz;
