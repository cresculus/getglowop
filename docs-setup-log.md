# GlowOps setup log

Written 2026-11-30 from the deploy notes in this repo and the Cursor chats on this machine. This is a record of what was set up and what is still open. It does not contain API secrets, the EIN, the SSN, or bank details.

Related how-to docs, already in the repo:

| Doc | What it is |
| --- | --- |
| `docs-MASTER-deploy-playbook.md` | Domain, GitHub, Railway, Clerk, Supabase, as of 2026-11-24 |
| `docs-saas-stack-bootstrap.md` | Clerk and Supabase click-path and the filled checklist |
| `docs-clerk-glowops-app.md` | Dedicated Clerk app |
| `docs-clerk-sso-google-microsoft.md` | Optional Google and Microsoft sign-in |
| `supabase/README.md` | GLOWOpsDB migrations |
| `docs-business-list-and-deploy.md` | Partner businesses page and device deploy kits |
| `docs-production-architecture.md` | Tenant ids |

---

## 1. What the product is

GLOW Ops scores laptops and desktops a business already owns and recommends keep, repair, redeploy, refresh, recycle, or ghost. Partners sign in and enroll client businesses. Devices check in through an agent or Intune.

| Slot | Value |
| --- | --- |
| Product | GLOW Ops / GLOWOps |
| Legal entity | Augmatic Holdings LLC, a New York single-member LLC |
| Public name | GLOWOps |
| Site | `https://getglowop.com` |
| Holding-company site | `https://augmaticholdings.com/` |
| Local app | `http://127.0.0.1:8787` |
| Partner console | `/partner/` |
| Fleet UI | `/app/` |
| Source tree used while building | `GlowOps/dashboard-app/` |
| Repo that ships | `Desktop/RSA_App_V2_LOCAL/getglowop` |
| GitHub | `github.com/cresculus/getglowop` |
| Runtime | Python, `Dockerfile` runs `python live/server.py` |

Rule used the whole way: one product gets its own Clerk app, its own Supabase project, its own Railway service, and its own domain. Cresculus keys are not reused.

---

## 2. Domain

Recorded in the 2026-11-24 playbook:

- Domain **getglowop.com** is the public host.
- Registration was treated as **GoDaddy**.
- GoDaddy often cannot CNAME the apex (`@`) the way Railway wants. The playbook’s recommended path is Cloudflare DNS in front of GoDaddy, with Cloudflare CNAME flattening for the apex.
- Railway custom domain is attached to the `getglowop` service. Railway shows a CNAME target and a TXT verification record. Those get copied into DNS. Certificate issuance can take minutes to hours.
- Sanity checks in the playbook: `https://getglowop.com/api/health`, `/`, and `/app/`.

Observed on 2026-11-30 during the Stripe domain work:

- A public NS lookup for `getglowop.com` returned Google Cloud DNS: `ns-cloud-a1` through `ns-cloud-a4.googledomains.com`.
- The same night, DNS was being edited in the **Cloudflare** dashboard for `getglowop.com` (orange-cloud proxy toggle, Railway TXT already present as DNS-only).
- Those two facts can both be true if the zone was added to Cloudflare but the registrar nameservers still point at Google. Records created only in Cloudflare do not answer on the public internet until the nameservers are Cloudflare, or the same records are created in the Google zone.

A separate conversation treated the LLC formation cost as **$599** plus the GoDaddy domain (about **$620** together) and a reimbursement of that amount from the Relay business account back to the personal card. This log does not have the bank receipt.

---

## 3. Cloudflare

Used for two jobs.

**Website DNS (playbook).** Point the domain at Railway. Apex needs flattening or an ALIAS. `www` is a normal CNAME to the Railway host. Any CAA record must allow Let’s Encrypt. Proxy can stay off while Railway verifies the certificate.

**Stripe checkout domain (2026-11-30).** Stripe will not accept `getglowop.com` as the checkout host. The name needs three labels. The one chosen is:

`pay.getglowop.com`

Stripe then serves:

| Surface | URL shape |
| --- | --- |
| Checkout | `pay.getglowops.com/c/...` |
| Payment links | `pay.getglowops.com/b/...` |
| Customer portal | `pay.getglowops.com/p/...` |

DNS record Stripe asks for:

| Type | Name | Target | Proxy |
| --- | --- | --- | --- |
| CNAME | `pay` | `hosted-checkout.stripecdn.com` | **DNS only** (grey cloud) |

The record was drafted in Cloudflare with the proxy **on**. That has to be turned off before save. Stripe also issues a unique TXT record after you click Add. That value is not in this log because it is shown only on the Stripe screen. Custom domains are a **$10 per month** Stripe charge, and the setting is edited with Test mode off because it affects the live integration.

**Email.** Stripe support address is `support@getglowops.com`. Cloudflare Email Routing is the plan: enable routing, verify `brandon.sardelli@gmail.com` as the destination, then route `support` to that inbox. That only receives mail if the MX and SPF records exist on the nameservers the world actually uses. As of the 2026-11-30 lookup, those nameservers were still Google Cloud DNS.

---

## 4. GitHub

| Item | Value |
| --- | --- |
| Repo | `cresculus/getglowop` |
| Branch that Railway deploys | `main` |
| What not to connect | The Cresculus app repo |

Ship loop from the playbook:

1. Edit `GlowOps/dashboard-app/`.
2. Copy the changed files into `getglowop/live/`.
3. Commit and `git push origin main`.
4. Railway deploys from that push.

Partner sign-in and sign-up were recorded as shipped on push `7018e95`. Secrets stay in Railway variables, not in git.

Supabase GitHub integration, if used, points at `cresculus/getglowop`, path `supabase/`, branch `main`.

---

## 5. Railway

| Item | Value |
| --- | --- |
| Project | Get GlowOps |
| Service | `getglowop` |
| Builder | Dockerfile (`python:3.11-slim`) |
| Start | `python live/server.py` |
| Port | Railway `PORT` (image exposes 3000; local dev is 8787) |
| Health | `GET /api/health` |
| Volume | Mount `/data`, and set `GLOWOPS_DATA=/data` |

Without the volume, a deploy wipes device renames and joined machines. Health JSON should show `"dataPersistent": true`.

Variables placed on the service (values stay in Railway):

```text
CLERK_PUBLISHABLE_KEY
CLERK_SECRET_KEY
CLERK_AUTHORIZED_PARTIES=https://getglowop.com,http://127.0.0.1:8787
GLOWOPS_PUBLIC_URL=https://getglowop.com
GLOWOPS_DATA=/data
SUPABASE_URL
SUPABASE_ANON_KEY
SUPABASE_SERVICE_ROLE_KEY
DATABASE_URL
```

`GLOWOPS_REQUIRE_AUTH` was still unset / not `1` on 2026-11-24. Intune Graph uses `GLOWOPS_INTUNE_CLIENT_ID` and `GLOWOPS_INTUNE_CLIENT_SECRET` when that channel is turned on. The playbook says the Graph upload had not been run against a real tenant yet.

The app can still run on SQLite in `/data` while `DATABASE_URL` points at Supabase.

---

## 6. Supabase

| Item | Value |
| --- | --- |
| Org | GetGLOWOps |
| Project | GLOWOpsDB |
| Ref | `goxottatihejvzakhdho` |
| URL | `https://goxottatihejvzakhdho.supabase.co` |
| Region | us-east-2 |
| Data API | On |
| Auto-grant API on new tables | Off |
| RLS on new tables | On |
| Human login | Clerk. Supabase Auth stays off for partners. |

Keys live under Supabase **Settings → API Keys**. The Postgres URI is **Connect → Direct** and becomes `DATABASE_URL`. The service-role key is server-only.

Migrations in `supabase/migrations/`, in order:

1. `20261124120000_01_init.sql` — partners, businesses, devices, keys
2. `20261124230000_02_memberships.sql` — memberships and invitations
3. `20261126140000_03_rls.sql` — installs, Clerk membership policies
4. `20261128150000_04_agent_policy_jobs.sql` — agent policy
5. `20261128180000_05_device_groups.sql` — device groups

The 2026-11-24 checklist said schema and RLS were not applied yet. The README now says to run these in the SQL editor, top to bottom, on an empty database. Confirm in the Supabase dashboard before assuming production is migrated.

Tenant key is `business_id` (`biz_`). `installs.id` (`ins_`) is the organization that gets quoted. A member can read their install. They cannot edit price or term.

---

## 7. Clerk

| Item | Value |
| --- | --- |
| App | GLOW Ops, its own application, Development |
| Frontend API | `merry-locust-9551.clerk.accounts.dev` |
| Fallback dev host | `http://127.0.0.1:8787` |
| Home | `/partner/` |
| Sign-in | `/partner/sign-in` |
| Sign-up | `/partner/sign-up` |
| After auth | `/partner/` |

Sign-in method at setup: email. Google and Microsoft are optional and documented in `docs-clerk-sso-google-microsoft.md`. Production Clerk instance was not cut over on 2026-11-24.

`CLERK_PUBLISHABLE_KEY` and `CLERK_SECRET_KEY` go on Railway. The browser only ever sees the publishable key. `/api/config/public` should report Clerk enabled without returning the secret.

---

## 8. Cursor

This repo is opened in Cursor at `c:\Users\brand\OneDrive\Desktop\RSA_App_V2_LOCAL\getglowop`.

On 2026-11-30 the Stripe agent connector was added to the user MCP file:

`C:\Users\brand\.cursor\mcp.json`

```json
{
  "mcpServers": {
    "stripe": {
      "url": "https://mcp.stripe.com"
    }
  }
}
```

Authorization is OAuth. No secret key was pasted into chat. The session was granted **Write** on three environments of Augmatic Holdings LLC:

| Environment | Account | Mode |
| --- | --- | --- |
| Live | `acct_1UhhsbA1T7sDjMfA` | live |
| Test mode (same account) | `acct_1UhhsbA1T7sDjMfA` | test |
| Sandbox | `acct_1UhHfRPHRkqqMU0l` | test |

OAuth sessions expire 14 days after the first authorization. Reconnect from the Stripe access page when calls start failing.

The connector can create products, prices, payment links, portal settings, and tax settings. It cannot rename the legal entity, upload a logo file, or change the statement descriptor. Those stay in the Stripe Dashboard.

---

## 9. Stripe

Worked on 2026-11-30 in **Test mode** of `acct_1UhhsbA1T7sDjMfA`. Live catalog was not copied. The account was already **Verified**, with card payments and payouts enabled, statement descriptor prefix historically `AUGMATIC HOLDINGS`, payout bank on file, MCC `5734`.

### 9.1 Business profile (Dashboard, live)

Set by hand in the Dashboard after the connector could not write the account:

| Field | Value |
| --- | --- |
| Legal name | The IRS EIN name. It includes the sole-member line. Stripe writes that string back if a shorter name is saved. |
| Public name / DBA | GLOWOps |
| Website | `https://getglowop.com/` |
| Industry | Software |
| Support email | `support@getglowops.com` |
| Support phone | the business number already on the account |
| Support address | the Babylon, NY operating address |
| Statement descriptor | `GLOWOPS` |
| Terms URL | `https://getglowops.com/terms` |
| Privacy URL | `https://getglowops.com/privacy` |
| Support URL | `https://getglowops.com/support` |

Product description written for the Stripe field:

> GLOWOps is subscription software that scores the laptops and desktops a business already owns and recommends whether to keep, repair, or replace each one. Customers enter a card at checkout, pay nothing during a 30-day trial, and are charged when the trial ends, then monthly.

The old description “Cloud infrastructure deployment marketplace” was the previous text and does not describe this product.

The legal name resets because it is the EIN name, not the brand. Fixing it means a corrected IRS Letter 147C, then pasting that letter into Stripe exactly. There is no IRS email inbox for this. Call **800-829-4933**, weekdays 7 a.m.–7 p.m. local time, or mail a signed letter to the office where the return is filed. Form 8822-B changes address or responsible party only.

A New York LLC that sells under a name other than its legal name is expected to file an assumed-name certificate with the Department of State. That filing is separate from Stripe.

### 9.2 Tax

Single-member LLC, head office in Babylon, New York, so New York is physical presence, not a remote-seller threshold.

Saved on **both** live and test tax settings:

| Setting | Value |
| --- | --- |
| Status | active |
| Head office | the business address already on the Stripe account |
| Default tax behavior | exclusive (tax on top of the price) |
| Default tax code | `txcd_10103101` — Software as a service (SaaS), electronic download, business use |

No tax registration was added. A calculation for a New York customer returned `taxability_reason = not_collecting`. Stripe calculates nothing in a state until that state is added as a registration, and a registration should be added only after a New York Certificate of Authority exists. Other states wait for Stripe’s threshold monitor. Stripe Tax does not file the LLC’s income tax.

### 9.3 Catalog (test mode only)

| Object | Id | What it is |
| --- | --- | --- |
| Product | `prod_VjB2zHvk3TGLEP` | GlowOps. Unit label `account`. $50 monthly. |
| Price | `price_1UhigGA1T7sDjMfAOV39vEQ4` | Client account. `lookup_key` `glowops_client_account_monthly`. $50.00 USD / month. Licensed. Tax exclusive. |
| Product | `prod_VjB2fjlGRZ20mT` | GlowOps devices. Unit label `device`. |
| Price | `price_1UhigHA1T7sDjMfAD1wGHJJx` | Device. `lookup_key` `glowops_device_monthly`. Graduated tiers. |

Device tiers, graduated, so each machine keeps its own rate and the bill only goes up:

| Devices | Per device / month |
| --- | --- |
| 1–100 | $0.25 |
| 101–1,000 | $0.15 |
| 1,001+ | $0.10 |

Examples, plus the $50 account: 40 devices = $60; 250 devices = $97.50; 2,000 devices = $310. Heartbeats are every 15 minutes. $0.10 clears the server cost of a check-in. The tiers exist so a 2,000-PC fleet is not the same price as a 12-PC fleet.

### 9.4 Signup link and portal (test mode)

| Object | Id / URL |
| --- | --- |
| Payment link | `plink_1UhigSA1T7sDjMfAwmp6xmZd` |
| URL | `https://buy.stripe.com/test_28E8wO4HLax133n66X1ZS00` |
| Dashboard | `https://dashboard.stripe.com/test/payment-links` |
| Portal config | `bpc_1UhigQA1T7sDjMfAzFrE1cMM` (default) |
| Portal login | `https://billing.stripe.com/p/login/test_28E8wO4HLax133n66X1ZS00` |

Signup behavior:

- One line: the $50 account price, quantity fixed at 1. The customer cannot type a higher quantity on that page, so the free month cannot cover a pile of client businesses.
- Trial 30 days. Card required. $0 due today.
- Billing address required. Business name collected. Tax ID optional.
- Automatic tax on.
- Trial end if there is no card: cancel.

Portal behavior:

- Customers may change **account** quantity, minimum 1, no maximum.
- Proration creates invoice items. A quantity change during the trial does not end the trial.
- Cancel at period end, no proration on cancel.
- Device quantity is not in the portal. The app is supposed to set it when a machine is enrolled or removed. That app wiring is not built.
- Customers can update name, email, address, and tax ID, and can see invoices and replace the card.

Checkout branding, test and live:

| Setting | Value |
| --- | --- |
| Background | `#edf1e8` (site paper) |
| Button | `#0d130b` (ink), square corners |
| Accent | `#bff747` (lime) |
| Logo | not uploaded. `glowops-mark.png` in the repo root is a 512×512 eye drawn from `eye.svg`. Stripe’s connector cannot upload the file. |

### 9.5 Test payment

Customer **Harbor Test MSP**, email `glowops-trial@example.com`, card `4242`, New York billing address. Subscription `sub_1UhihVA1T7sDjMfANV0lQXXi`, status `trialing`, trial end **2026-12-30**.

| Change | Next invoice |
| --- | --- |
| 3 accounts and 40 devices | **$160.00** (3 × $50 + 40 × $0.25) |
| Back to 1 account and 12 devices | **$53.00** (1 × $50 + 12 × $0.25) |

Tax on those invoices: `not_collecting`. The subscription was left at 1 account and 12 devices.

### 9.6 Not done in Stripe

- Copy the two prices and the payment link into **live** mode.
- New York sales-tax registration.
- Logo on checkout.
- `pay.getglowops.com` verified and active.
- `support@getglowops.com` actually receiving mail.
- App code that opens the billing portal, sets device quantity from the fleet, and blocks enrollment when the subscription is inactive or the account quantity is too small.
- Privacy, terms, and support pages are in the repo (`privacy/`, `terms/`, `support/`) and are not confirmed on the live site.

---

## 10. App surface already in the repo

From the deploy notes and the code, separate from the 2026-11-30 Stripe night:

- Marketing site at the repo root. Trial copy: 30 days, the partner’s own business, not a resale license. Checkout was still described as “the next build” on the trial page.
- Partner console: business cards, deploy kits (Intune zip, RMM script, per-PC zip), enrollment keys, Clerk sign-in.
- Agent heartbeat every 15 minutes, inventory every 6 hours.
- Scoring ported from the device-lifecycle scorer. A later chat adjusted battery, RAM, CO₂, and water so a healthy laptop is not stuck at a misleading mid score.
- Books screen (`live/static/books.js`) was added so formation costs, the domain, and Relay reimbursements can be recorded. It is a ledger inside the app, not Frappe.

---

## 11. Side work in the same folders

Not part of the hosting stack, recorded so it is not confused with it:

- **Callfold**, a local call-recording and summary extension, was built and placed under the Augmatic Holdings folder on D:. A copy of that extension also sits in `local-gong/` in this repo.
- A credit-card application chat (Blue Business Plus, no-fee cards) happened in Cursor and is not a GlowOps integration.

---

## 12. Open list

1. Deploy `privacy/`, `terms/`, and `support/` so Stripe’s URL check succeeds.
2. Point `getglowop.com` nameservers at one DNS host. Today the public NS is Google Cloud DNS while records are being typed in Cloudflare.
3. CNAME `pay` → `hosted-checkout.stripecdn.com`, proxy off, plus Stripe’s TXT. Then enable the domain.
4. Cloudflare Email Routing for `support@getglowops.com`, on the DNS host that is actually authoritative.
5. Assumed-name filing for GLOWOps, and an IRS 147C if the legal name should drop the sole-member line.
6. New York Certificate of Authority, then add that registration in Stripe. Until then tax stays `not_collecting`.
7. Apply Supabase migrations if the SQL editor has not been run, then confirm RLS.
8. Clerk Production instance when cutting over.
9. Wire the app: Billing button, device quantity on enroll and remove, license check (trial = one business; paid = account quantity; failed payment = short grace, then enrollment stops).
10. Recreate the test catalog in live mode only after the test link and a real deploy of the legal pages look right.
11. `GLOWOPS_REQUIRE_AUTH=1` only after partner sign-in is the path you want to force.
12. Intune Graph push against a real tenant.
13. Upload `glowops-mark.png` in Stripe **Settings → Branding**.
