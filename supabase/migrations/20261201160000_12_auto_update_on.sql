-- Migration 12. Auto updates stay on.
-- Run after 11. Safe to run twice.
-- The column default and every existing partner and business are turned on.
-- An agent built before the updater still has to be installed once by hand.
-- After that, the heartbeat replaces it when a newer program is published.

alter table public.partners
  add column if not exists agent_auto_update boolean not null default true;

alter table public.agent_policies
  add column if not exists auto_update boolean not null default true;

alter table public.partners alter column agent_auto_update set default true;
alter table public.agent_policies alter column auto_update set default true;

update public.partners set agent_auto_update = true;
update public.agent_policies set auto_update = true;

insert into public.agent_policies (
  business_id, version, collectors, accept_scripts, auto_update, updated_at
)
select b.id, 1, '{}'::jsonb, false, true, now()
from public.businesses b
where b.id <> 'demo'
  and not exists (
    select 1 from public.agent_policies p where p.business_id = b.id
  );
