# GlowOps setup log

Written 2026-11-30 from the deploy notes and the Cursor chats, then extended through 2026-12-02. Sections 13–19 are the later work. This record does not contain API secrets, the EIN, the SSN, or bank details.

Related how-to docs, already in the repo:

| Doc | What it is |
| --- | --- |
| `docs-MASTER-deploy-playbook.md` | Domain, GitHub, Railway, Clerk, Supabase, as of 2026-11-24 |
| `docs-saas-stack-bootstrap.md` | Clerk and Supabase click-path and the filled checklist |
| `docs-clerk-glowops-app.md` | Dedicated Clerk app |
| `docs-clerk-production-cutover.md` | **Repeatable** Dev → Production cutover + owner paywall bypass |
| `docs-secrets-inventory.md` | Secret locations + rotate after a paste (no values in git) |
| `docs-clerk-sso-google-microsoft.md` | Optional Google and Microsoft sign-in |
| `supabase/README.md` | GLOWOpsDB migrations |
| `docs-business-list-and-deploy.md` | Partner businesses page and device deploy kits |
| `docs-production-architecture.md` | Tenant ids |
| `docs-business-structure.md` | Holdings vs product LLCs — current, future, spin-out steps |
| `docs-MASTER-deploy-playbook.md` | **Rebuild from zero** — Phase F env + Phase F2 Resend/Cloudflare mail |
| `docs-required-costs.md` | Required vendor costs + free Entra for Intune |
| `docs-ui-styling-prompt.md` | QA prompt for bordered, friendly console UI |

---

## 1. What the product is

GLOW Ops scores laptops and desktops a business already owns and recommends keep, repair, redeploy, refresh, recycle, or ghost. Partners sign in and enroll client businesses. Devices check in through an agent or Intune.

**Entity shape (2026-12-02):** one NY LLC — **Augmatic Holdings LLC** — runs GLOWOps as a brand. No GLOWOps LLC and no assumed-name filing yet. Target later: Holdings owns separate product LLCs. Full plan: `docs-business-structure.md`.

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

Variables on the service (values stay in Railway). **Canonical checklist:** `docs-MASTER-deploy-playbook.md` Phase F (Clerk + Supabase + Stripe + `GLOWOPS_DATA` + Resend SMTP / `SUPPORT_EMAIL`).

```text
CLERK_PUBLISHABLE_KEY          # pk_live_ on production (not pk_test_)
CLERK_SECRET_KEY               # sk_live_ only — never a pk_ key
NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY
CLERK_AUTHORIZED_PARTIES=https://getglowop.com,http://127.0.0.1:8787
GLOWOPS_PUBLIC_URL=https://getglowop.com
GLOWOPS_DATA=/data
SUPABASE_URL
SUPABASE_ANON_KEY
SUPABASE_SERVICE_ROLE_KEY
DATABASE_URL
STRIPE_SECRET_KEY
SUPPORT_EMAIL=support@getglowop.com
SMTP_HOST / SMTP_PORT / SMTP_USER / SMTP_PASSWORD / SMTP_FROM
```

**Recover / rotate map (no secret values):** `docs-secrets-inventory.md`. After any chat or screenshot leak, rotate every secret listed there before trusting production.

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

Sign-in method at setup: email. Google and Microsoft are optional and documented in `docs-clerk-sso-google-microsoft.md`.

**Production cutover (2026-12-02) — closed.** Full repeatable steps: `docs-clerk-production-cutover.md`.

| Item | Result |
| --- | --- |
| Production domain | `getglowop.com` via `clerk.getglowop.com` / `accounts.getglowop.com` |
| Cloudflare Clerk CNAMEs + DMARC | Added (DNS only); Domains Complete |
| Railway keys | `pk_live_` on site (`/api/config/public`); `sk_live_` must match same instance |
| Session token claim | `email: {{user.primary_email_address}}` on Production |
| Owner email | `brandon.sardelli@gmail.com` in `OWNER_EMAILS` |
| Owner Clerk user id | `user_3Mw60mnIB0yCjIuZPZrDDYlNG5b` in `OWNER_CLERK_USER_IDS` |
| Paywall bug | JWT often omitted email → synthetic partner email → unpaid; fixed by user-id bypass + session claim |

Clerk Production DNS (Cloudflare, DNS only / grey cloud for CNAMEs):

| Type | Name | Target |
| --- | --- | --- |
| CNAME | `clerk` | `frontend-api.clerk.services` |
| CNAME | `accounts` | `accounts.clerk.services` |
| CNAME | `clkmail` | `mail.os9iag5fp1c6.clerk.services` |
| CNAME | `clk._domainkey` | `dkim1.os9iag5fp1c6.clerk.services` |
| CNAME | `clk2._domainkey` | `dkim2.os9iag5fp1c6.clerk.services` |
| TXT | `_dmarc` | already present (`p=quarantine`); Clerk also accepts `p=none` |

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

### 9.3 Catalog

**Live (`acct_1UhhsbA1T7sDjMfA`, updated 2026-12-03):**

| Object | Id | What it is |
| --- | --- | --- |
| Product | `prod_VjBbehnSm1eWer` | **GlowOps platform**. Unit label `platform`. $50 monthly. |
| Price | `price_1UhjEDA1T7sDjMfAPPG0x1L4` | Platform fee. Lookup `glowops_client_account_monthly` (legacy key). Qty always 1. Tax exclusive. |
| Product | `prod_VjBbk4IPx0Owcn` | **GlowOps devices**. Unit label `device`. |
| Price | `price_1UhjEEA1T7sDjMfAO6tnBLxh` | Device overage. Lookup `glowops_device_monthly`. Graduated on billable devices (`enrolled − 5`). |
| Coupon | `glowops_first_month_50` | Keep offer: 50% off once (first paid month). |
| Payment link | `plink_1UhjEJA1T7sDjMfATkUCgO4i` | Live signup. Platform qty 1, **14-day** trial. URL `https://buy.stripe.com/28E8wO4HLax133n66X1ZS00`. |

Older test-mode ids (may still exist when Test mode is on):

| Object | Id | What it is |
| --- | --- | --- |
| Product | `prod_VjB2zHvk3TGLEP` | GlowOps platform (test). |
| Price | `price_1UhigGA1T7sDjMfAOV39vEQ4` | Platform lookup `glowops_client_account_monthly`. |
| Product | `prod_VjB2fjlGRZ20mT` | GlowOps devices (test). |
| Price | `price_1UhigHA1T7sDjMfAD1wGHJJx` | Device lookup `glowops_device_monthly`. |

**Product model:** $50/mo platform includes 5 devices and unlimited client businesses. Device line quantity = `max(0, enrolled - 5)`.

Device tiers, graduated on billable overage:

| Billable devices | Per device / month |
| --- | --- |
| 1-100 | $0.25 |
| 101-1,000 | $0.15 |
| 1,001+ | $0.10 |

Examples with the $50 platform: 40 devices ~ $58.75; 250 ~ $96.75; 2,000 ~ $309.50. Heartbeats are every 15 minutes. $0.10 clears the server cost of a check-in. The tiers exist so a 2,000-PC fleet is not the same price as a 12-PC office.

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

Portal behavior, as first created:

- Customers may change **account** quantity, minimum 1, no maximum.
- Proration created invoice items and waited for the next invoice. A quantity change during the trial did not end the trial.
- Cancel at period end, no proration on cancel.
- Device quantity is not editable in the portal.
- Customers can update name, email, address, and tax ID, and can see invoices and replace the card.

Changed later the same night, on both the test config `bpc_1UhigQA1T7sDjMfAzFrE1cMM` and the live config `bpc_1UhjEIA1T7sDjMfAKliaoJXs`:

- `proration_behavior` is `always_invoice`. Raising the account count charges the rest of the month immediately.
- `trial_update_behavior` is `end_trial`. Changing the count during the trial ends the trial and starts billing.
- The only price the customer can edit is still the client-account price. Device quantity stays off that page.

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

### 9.6 Live catalog (created 2026-12-01 00:03 UTC, after the test catalog)

Same two products and the same prices, on the live account. A real card is charged. `4242` is rejected.

| Object | Id |
| --- | --- |
| Product GlowOps | `prod_VjBbehnSm1eWer` |
| Price Client account $50 | `price_1UhjEDA1T7sDjMfAPPG0x1L4` |
| Product GlowOps devices | `prod_VjBbk4IPx0Owcn` |
| Price Device, graduated | `price_1UhjEEA1T7sDjMfAO6tnBLxh` |
| Portal | `bpc_1UhjEIA1T7sDjMfAKliaoJXs` |
| Portal login | `https://billing.stripe.com/p/login/28E8wO4HLax133n66X1ZS00` |
| Payment link | `plink_1UhjEJA1T7sDjMfATkUCgO4i` |
| Signup URL | `https://buy.stripe.com/28E8wO4HLax133n66X1ZS00` |

Confirmed in a browser: header **GLOWOps**, “30 days free”, then $50.00 on December 31, 2026, and the page text “Payment mode: Live mode. Test data not accepted.”

### 9.7 Still open on Stripe

- New York Certificate of Authority, then a Stripe tax registration. Until then `taxability_reason` stays `not_collecting`.
- Logo file on **Settings → Branding**. `glowops-mark.png` exists in the repo and was not uploaded.
- `pay.getglowops.com` was still on Stripe’s “Adding” step when last checked. DNS for it was already correct. See section 13.
- `support@getglowops.com` MX records exist in Cloudflare. Delivery was not proven with a test message.
- `STRIPE_SECRET_KEY` was created in the Stripe Dashboard as an integration key with “Full access—except sensitive operations.” Putting that value on the Railway service was requested and was not confirmed from this machine. Do not store the key in git.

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

## 12. What was still open at the first writing of this log

Kept so the night’s sequence stays readable. Later sections say which of these closed.

1. Deploy privacy, terms, and support. **Closed** in commit `6af364f`. Confirmed `https://getglowop.com/pricing/` returned the new page.
2. One DNS host. **Closed** as of the second lookup: nameservers are `wilson.ns.cloudflare.com` and `venus.ns.cloudflare.com`.
3. `pay` CNAME and ACME TXT. **Records are public.** Stripe had not yet emailed that the domain was enabled.
4. Support mailbox. MX records are in Cloudflare. A received test message was not recorded.
5. Assumed-name filing and IRS 147C. **Still open.** The IRS does not take this by email. Call 800-829-4933.
6. New York sales-tax registration. **Still open.**
7. Supabase migrations applied in the hosted database. **Not confirmed from here.** Files through migration 11 exist in the repo. 09–11 were not all committed at the time of this update.
8. Clerk Production. **Closed** 2026-12-02 — see §7 and `docs-clerk-production-cutover.md`.
9. In-app billing. **Code shipped** in `9bba906`. It does nothing useful until `STRIPE_SECRET_KEY` is on Railway.
10. Live catalog. **Closed.** See section 9.6.
11. `GLOWOPS_REQUIRE_AUTH=1`. **Still unset** unless changed in Railway outside this log.
12. Intune push against a real tenant. **Still open.**
13. Checkout logo upload. **Still open.**

---

## 13. DNS and email, checked 2026-12-01 about 00:00 America/New_York

Public lookup after the nameserver change:

| Record | Value | Proxy |
| --- | --- | --- |
| NS | `wilson.ns.cloudflare.com`, `venus.ns.cloudflare.com` | |
| `getglowop.com` CNAME | `hoyadpnw.up.railway.app` | Proxied |
| `www.getglowop.com` CNAME | `9rq8775s.up.railway.app` | Proxied |
| `pay.getglowop.com` CNAME | `hosted-checkout.stripecdn.com` | DNS only |
| `_acme-challenge.pay.getglowop.com` TXT | `jp6iodkXHUBXo9a7DwNh1Qd4MqO-j3BoO0LKTDWUHOQ` | DNS only |
| `_railway-verify.getglowop.com` TXT | `railway-verify=c08408ef196be3503f37455c126749662cd06ad1b7cac35b0061d80ba1ec22b2` | DNS only |
| `_railway-verify.www` TXT | `railway-verify=d409f0cb0735cf7dd8c458291d0ddbc587728eee93b80749d70c570a605a108c` | DNS only |
| MX | `route1.mx.cloudflare.net` priority 26, `route2` priority 88, `route3` priority 12 | DNS only |
| SPF TXT on apex | `v=spf1 include:_spf.mx.cloudflare.net ~all` | DNS only |
| DMARC | `v=DMARC1; p=quarantine; adkim=r; aspf=r; rua=mailto:dmarc_rua@onsecureserver.net;` | DNS only |
| DKIM | `cf2024-1._domainkey.getglowop.com` | DNS only |

Stripe’s custom-domain screen said it was verifying those `pay` records and that the stable check can take at least 3 hours. It also said checkout, payment links, and the portal keep using `stripe.com` until that finishes. The first public lookup, earlier that night, still showed Google Cloud DNS (`ns-cloud-a1` through `ns-cloud-a4.googledomains.com`). The Cloudflare records did not count until the nameservers moved.

---

## 14. Site pages shipped 2026-12-01 00:06

Commit `6af364f` on `main`, pushed to `github.com/cresculus/getglowop`. Railway picked it up. A GET of `https://getglowop.com/pricing/` returned 200 and the new copy.

| URL | File | Role |
| --- | --- | --- |
| `/pricing/` | `pricing/index.html` | $50 platform (5 devices included), unlimited businesses, three device overage bands, 14-day trial CTAs |
| `/privacy/` | `privacy/index.html` | What is collected, why, who receives it, how it is stored |
| `/terms/` | `terms/index.html` | Trial, prices, cancel, New York law |
| `/support/` | `support/index.html` | `support@getglowops.com` and the business phone |

`index.html` ghost button now says Pricing and goes to `/pricing`. `start/trial/index.html` no longer says card checkout is the next build. Its button goes to `/pricing`. `site-nav.js` has a Pricing item.

The signup buttons use the **live** link `https://buy.stripe.com/28E8wO4HLax133n66X1ZS00`. The test link remains `https://buy.stripe.com/test_28E8wO4HLax133n66X1ZS00`.

---

## 15. Partner billing, shipped 2026-12-01 00:16

Commit `9bba906`. Files: `live/billing.py`, `live/test_billing.py`, `live/server.py`, `live/static/partner.html`, `live/static/partner.js`.

Confirmed on `https://getglowop.com/partner/`: a **Billing** nav button, a `#pviewBilling` panel, and **Open billing page**.

Behavior in code:

| Action | What the server does |
| --- | --- |
| `GET /api/partner/billing` | Finds a Stripe customer by the partner’s email, reads the GlowOps subscription, counts businesses and devices, previews the next invoice. |
| First business during trial | Allowed. Quantity stays 1. Trial continues. |
| Second business during trial | Raises account quantity, sets `trial_end=now`, `proration_behavior=always_invoice`. The trial ends and the card is charged before the business row is created. |
| Add business while paid quantity remains | Allowed. No new charge. |
| Add business when the paid count is full | Raises quantity by 1 and invoices immediately. The business is created only if that charge succeeds. |
| Enroll or Intune sync | After devices are written, sets the device subscription item to the fleet count. During a trial the proration waits. After the trial it invoices immediately. |
| `POST /api/partner/billing/portal` | Creates a Stripe billing-portal session and returns the URL. |
| Second trial on a card already stored | When Billing is opened, the new trialing subscription is canceled and the screen says the card already started a trial. |

`live/test_billing.py` ran 9 tests, all passing: the four add-business cases, a canceled subscription, same-card refusal, the immediate-invoice Stripe payload, a missing price, and remembering a card fingerprint once.

The code reads `STRIPE_SECRET_KEY`. Without it, Billing answers `configured: false` and adding a business is not gated. The key was created in Stripe and was not confirmed on Railway from this session.

---

## 16. Other commits on 2026-11-30 and 2026-12-01

These landed on `main` from the app work around this setup. They are not the Stripe catalog.

| Commit | When | What |
| --- | --- | --- |
| `77a480f` | 2026-11-30 01:35 | Stop a signed-in dashboard load from dying as HTTP 502 |
| `c817a09` | 2026-11-30 01:42 | Name the savings GLOW OP |
| `fed7b30` | 2026-11-30 01:47 | Show saved accounts again and the global logo in the rail |
| `91d628a` | 2026-11-30 01:50 | Stop a slow fleet read from stalling every signed-in call |
| `ec3d642` | 2026-11-30 01:55 | Let the accounts list answer without the heavy fleet read |
| `141e824` | 2026-11-30 02:06 | Stop partner pages from crashing on a shadowed import |
| `205cfaf` | 2026-11-30 02:06 | Answer the accounts call even if the database connection is stuck |
| `6b1d9d4` | 2026-11-30 08:27 | Give GLOW Score and GLOW OP separate explanations |
| `dad5ff1` | 2026-11-30 20:31 | Score devices from the facts they reported and keep the fleet score on screen |
| `5e3765e` | 2026-12-01 00:45 | Put the partner logo and name in the sidebar brand slot |
| `ecf49d7` | 2026-12-01 00:54 | Give saved water its own overview box and let partners turn agent updates on for every customer |
| `08b94cf` | 2026-12-01 00:58 | Send the GLOW Ops mark on a customer screen back to Global Level |
| `168c6ba` | 2026-12-01 00:58 | Show Go Back when hovering the GLOW Ops mark on a customer screen |

---

## 17. Database files added after the first migration set

Not confirmed as applied in the hosted Supabase project. Safe to run twice, in order.

| File | What it adds |
| --- | --- |
| `20261201120000_09_partner_brand_name.sql` | `partners.brand_name`, default empty. Shown in place of “GLOW Ops” in the sidebar when set. |
| `20261201133000_10_device_checkin.sql` | `devices.last_seen_at`. `device_tokens` stores a hash of the device token, not the token. `report_days` stores a daily reported count. `billing_device_counts` stores one device count per partner. RLS is forced on the new tables and `anon` / `authenticated` have no grants. |
| `20261201140000_11_agent_auto_update.sql` | `partners.agent_auto_update` and `agent_policies.auto_update`, both default false. The partner flag is the global switch. Each business keeps its own copy. |

---

## 18. Decisions that were answered and not built as a transfer

- A future GLOWOps LLC cannot take over this Stripe account. Augmatic Holdings LLC stays the legal entity on `acct_1UhhsbA1T7sDjMfA`. A new LLC needs a new Stripe account. Customers and saved cards can be copied. Subscriptions, invoices, products, and payout history are not copied. Recreate the catalog from this log. Cancel the old subscriptions only after the new ones exist, at period end, so a customer is not charged twice. Spin-out phases and holdco benefits: `docs-business-structure.md`.
- One trial per card is only enforced when the partner opens Billing and `STRIPE_SECRET_KEY` is set. Stripe Checkout itself will still accept a second trial. Radar blocks risky cards. It does not block a second honest trial.

---

## 19. Clerk Production + owner access (2026-12-02)

Repeatable playbook: **`docs-clerk-production-cutover.md`**.

What landed:

1. Cloudflare DNS for Clerk Frontend API, Account Portal, and mail (grey cloud).
2. Railway serving `pk_live_` (code prefers live if a leftover `pk_test_` remains).
3. Session token customized with primary email claim on Production.
4. Owner allowlists: email + Production Clerk user id (`live/billing.py`).
5. Partner `/api/partner/me` treats that owner as operator so the Stripe trial paywall is skipped.
6. Account Portal colors documented (teal/lime from `tokens.css`); logo goes in Account Portal Customization + Application Branding.

Commits: `b38d7d0`, `a52ec0c`, `dc53ae7`.

**Still do next (ops):**

1. Confirm owner can open the dashboard after the latest Railway deploy (sign out → sign in → Refresh if needed).
2. Rotate any secrets that were pasted into chat (`docs-secrets-inventory.md`), then confirm `pk_live_` and `sk_live_` still match.
3. Incognito smoke: new trial customer hits paywall; owner does not.
4. Set `GLOWOPS_REQUIRE_AUTH=1` only after that smoke passes.
5. Relay billing on cloud resources; Dev E5 Intune lab; map which GlowOps business uses that tenant.

**Build later (ops / support):**

1. **Quo (formerly OpenPhone)** — business phone number + SMS inbox on Windows (desktop/web). Use when free options (Google Voice / Phone Link) are not enough for support chats. Roughly ~$15/user/mo after trial. Entity on the account: Augmatic Holdings LLC until a product LLC spin-out. Put the number on `/support/` and paywall “Email support” alternatives when live.

---

## 20. Platform fee + marketing copy (2026-12-03)

Billing product model: **$50/mo platform** (Stripe qty 1), **5 devices included**, unlimited client businesses, graduated device overage on `enrolled − 5`. Marketing and legal pages updated to match: `/pricing/`, `/terms/`, `/support/`, `/start/trial/`, `/start/demo/`, `trial.html`, `site-nav.js`, partner paywall/sign-in copy.

### Locked decision (2026-12-03): partner-level devices, no seat pool

Do **not** sell a prepaid device-seat pool or assign seats when adding a business.

| Rule | Behavior |
| --- | --- |
| Who pays | Partner subscription only |
| Platform | Stripe qty always `1` (`glowops_client_account_monthly`) |
| Businesses | Unlimited folders under the platform fee — not seats |
| Devices | Stripe device qty = `max(0, enrolled_across_partner − 5)` |
| Sync | App sets quantity from fleet enrollment (`live/billing_sync.py`); partners do not buy or allocate device seats |
| Per-client packaging | Partner’s PSA/invoice, not GlowOps prepaid inventory |

Optional later (not built): per-business enrollment **caps** as partner settings only — they must not change Stripe quantity. Revisit a purchasable pool only if a paying MSP asks for prepaid capacity and you are ready to leave pure usage billing for that segment.

Code: `live/billing.py`, `live/billing_sync.py`. Live Stripe catalog notes in §9.3.

## 21. Deploy mint scope (2026-12-03)

Join keys mint only from the **account Deploy dialog** (Accounts → Deploy account). Sidebar **Global Deployments** is the partner-level join-key ledger only. Account deploy always stays on Accounts and never switches the main view to Global Deployments. Header shows Partner level vs Account level.
