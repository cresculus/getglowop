# Required costs — GlowOps / Augmatic Holdings

What you must pay (or keep free-tier) to run GlowOps. Prices change; treat amounts as order-of-magnitude.  
**Updated:** 2026-12-03

Related: `docs-MASTER-deploy-playbook.md`, `docs-setup-log.md`, `docs-business-structure.md`.

---

## One-time / formation

| Item | Approx | Notes |
| --- | --- | --- |
| NY LLC formation (Augmatic Holdings) | ~$599 (as logged) | Plus domain ~$620 together in setup-log narrative |
| Domain `getglowop.com` | ~$10–20/yr | GoDaddy register; DNS often Cloudflare |
| Holding site domain (if separate) | Optional | `augmaticholdings.com` already referenced |

---

## Always-on stack (production)

| Item | Cost posture | Required? | Notes |
| --- | --- | --- | --- |
| **Railway** (`getglowop` + volume `/data`) | Paid usage | **Yes** | Host + persistent volume |
| **Supabase** GLOWOpsDB | Free tier → paid if limits hit | **Yes** | Postgres |
| **Clerk** (GLOW Ops app, Production) | Free tier → paid by MAUs | **Yes** | Partner auth |
| **Stripe** | Transaction fees only until you charge | **Yes** for billing | Live keys; customers pay GlowOps |
| **Cloudflare** | Free tier enough for DNS + Email Routing | **Yes** (recommended) | Apex DNS, `support@` inbound |
| **Resend** (SMTP outbound) | Free tier → paid by volume | **Yes** for free-use / Help email | Domain must be verified |
| **Microsoft Entra ID** (GlowOps tenant) | **Free** | **Yes** for Intune | See below |
| **GitHub** (`cresculus/getglowop`) | Free for private/public as used | **Yes** | Source + Railway deploy |

---

## Microsoft Entra (Intune doorway) — free

GlowOps needs **one Entra tenant** you control so the multi-tenant **GlowOps Intune** app registration can live there. Customers do **not** replace this; they consent / get their own app in *their* tenants later.

| Step | Cost |
| --- | --- |
| Azure free account → default Entra tenant (`*.onmicrosoft.com`) | **$0** (card verify may hold $1; Entra Free does not expire with the Azure trial) |
| App registration via `scripts/bootstrap-glowops-intune-app.ps1` | **$0** |
| Railway vars `GLOWOPS_INTUNE_CLIENT_ID` / `GLOWOPS_INTUNE_CLIENT_SECRET` | **$0** (secrets only) |

**Get the free tenant**

1. https://azure.microsoft.com/free → Start free → Microsoft account  
2. Verify phone + card  
3. https://entra.microsoft.com → confirm you are admin  
4. `pwsh -File scripts/bootstrap-glowops-intune-app.ps1` → paste printed vars into Railway → redeploy  

Optional later: Microsoft 365 Developer Program (E5 sandbox) if you qualify — not required for the Intune doorway.

**Not free forever if you grow:** Entra P1/P2, Conditional Access, etc. are paid. GlowOps Intune OAuth + app registrations work on **Entra ID Free**.

---

## Product pricing (revenue, not vendor cost)

| Item | Amount | Notes |
| --- | --- | --- |
| GlowOps platform | **$50/mo** | Stripe qty 1; 5 devices included |
| Device overage | Graduated | `enrolled − 5`; see setup-log |

---

## Later / optional (not required to ship)

| Item | Cost posture | Notes |
| --- | --- | --- |
| **Quo** (OpenPhone) SMS inbox | ~$15/user/mo after trial | Build later — setup-log |
| Assumed-name / DBA (NY) | State filing fee | If marketing as GLOWOps under Holdings |
| USPTO trademarks | ~$350/class + optional attorney | `docs-trademark-plan.md` |
| Intune Advanced Analytics (customer side) | Customer’s M365/Intune license | Not your bill; needed for rich analytics rows |
| Amazon SES / Postmark / etc. | Alt to Resend | Same `SMTP_*` vars |

---

## Minimal “can we run?” checklist

- [ ] Railway service + volume  
- [ ] Supabase project + `DATABASE_URL`  
- [ ] Clerk Production keys  
- [ ] Domain + Cloudflare DNS  
- [ ] Stripe live key (when charging)  
- [ ] Resend + `SUPPORT_EMAIL` (when you want mail)  
- [ ] **Free Entra tenant + bootstrap Intune app** (when Deployments → Sign in with Microsoft)  
