-- Migration 13. Run after 12. Safe to run twice.
-- stripe: this partner is billed through Stripe.
-- free: complimentary use. Device and account quantities are not sent to Stripe.

alter table public.partners
  add column if not exists billing_license text not null default 'stripe';
