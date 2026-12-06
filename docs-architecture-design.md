# GlowOps — Complete Architecture Design

**Product:** GlowOps (public host `https://getglowop.com`)  
**Repo:** `cresculus/getglowop` (workspace: `getglowop/`)  
**Status:** Verified against live `/api/health` and current code on **2026-12-06**  
**Use this file as:** the design source of truth for product, infra, and feature work

Shorter ops notes still live in `docs-production-architecture.md`, `docs-MASTER-deploy-playbook.md`, and Clerk/Supabase docs. When those conflict with this file, **prefer this file** and update the others.

---

## 1. One-line product

GlowOps is an MSP / partner SaaS: enroll customer device fleets, score health, sync from Intune, bill by enrolled devices, and expose fleet data to partner AI tools over MCP — all from one Railway Python service.

---

## 2. Design principles

| Principle | Rule |
|---|---|
| One product stack | One Clerk app, one Supabase project, one Railway service, one domain |
| No key reuse | Never share Clerk / Supabase / Stripe / Intune secrets with another product |
| Humans = Clerk | Partner login is Clerk JWT (not Supabase Auth) |
| Data = Supabase Postgres | Customer rows live in GLOWOpsDB; Railway is compute only |
| Isolation key | Every device / fleet row is scoped by `business_id` (`biz_…`) |
| App enforces tenancy | Python uses a privileged DB login (bypasses RLS); membership checks are mandatory in app code |
| Monolith by choice | Marketing, partner console, fleet UI, agent API, and MCP share one process |
| Schema in SQL files | Migrations under `supabase/migrations/`; app does not invent production DDL on boot |

---

## 3. System context (verified)

Live health (`GET https://getglowop.com/api/health`, 2026-12-06):

```json
{
  "ok": true,
  "service": "glowops",
  "database": "supabase",
  "clerk": true,
  "partnerAuth": "clerk+session+mcp-key",
  "fleetAuth": "none-demo",
  "agentPolicy": "ready",
  "deviceCheckin": "ready",
  "deviceGroups": "ready"
}
```

```text
                         ┌─────────────────────────┐
                         │  Clerk (GLOW Ops app)   │
                         │  JWT / SSO / paths      │
                         └───────────▲─────────────┘
                                     │ verify JWKS
┌──────────────┐   HTTPS             │
│ Browser      │─────────────────────┼──────────────────────┐
│ Marketing    │                     │                      │
│ /partner/    │                     │                      │
│ /app/        │                     │                      │
└──────────────┘                     │                      │
                                     │                      ▼
┌──────────────┐   join/heartbeat    │         ┌────────────────────────────┐
│ Device agent │─────────────────────┼────────►│ Railway: getglowop         │
│ Win / Mac /  │   inventory         │         │ python live/server.py      │
│ Linux        │                     │         │ ThreadingHTTPServer        │
└──────────────┘                     │         └───────┬──────────┬─────────┘
                                     │                 │          │
┌──────────────┐   Bearer gow_mcp_   │                 │          │ DATABASE_URL
│ Partner AI   │─────────────────────┘                 │          │ (session pooler)
│ MCP client   │                                       │          ▼
└──────────────┘                                       │   ┌──────────────────┐
                                                       │   │ Supabase         │
                       Stripe ◄────────────────────────┤   │ GLOWOpsDB        │
                       Graph/Intune ◄──────────────────┤   │ goxottatihejv…   │
                       Resend SMTP ◄───────────────────┘   │ us-east-2        │
                                                           └──────────────────┘
```

---

## 4. Runtime topology

| Piece | Where | Notes |
|---|---|---|
| Marketing site | Same process, repo-root HTML | `/`, `/features/*`, `/pricing`, etc. |
| Fleet UI | `/app/` → `live/static/` | Demo-friendly; business scoped via query / partner |
| Partner console | `/partner/` → `live/static/partner.html` | Clerk sign-in/up, businesses, billing, MCP, Intune |
| JSON API | `/api/*` | Fleet + partner + agent + admin |
| MCP | `POST /mcp` | JSON-RPC; Bearer MCP key |
| Agent downloads | `/download/*` | EXE, zip, Mac/Linux scripts |
| Process | `python live/server.py` | Dockerfile `CMD`; Railway `startCommand` |
| Port | `PORT` (Railway) / local `8787` | Dockerfile defaults `PORT=3000` |
| Workers / queues | **None as separate services** | Background billing loop in-process; agent “jobs” table exists but `/api/agent/jobs` returns **410** |

### Deploy artifacts

| File | Role |
|---|---|
| `Dockerfile` | Production image: Python 3.11-slim, `pip install -r requirements.txt` |
| `railway.toml` | Builder = DOCKERFILE; healthcheck `/api/health` (60s); restart on failure |
| `nixpacks.toml` | Fallback only — Railway prefers Dockerfile |
| `requirements.txt` | `PyJWT[crypto]`, `psycopg[binary]` |
| `package.json` | Optional static preview via `serve` — **not** production |

---

## 5. Repository map

```text
getglowop/
├── index.html, site-*.js/css, features/, pricing/, …   # Marketing
├── live/
│   ├── server.py              # HTTP entry + routing
│   ├── clerk_auth.py          # JWT verify
│   ├── partners.py            # Partner identity / Clerk mapping
│   ├── rbac.py                # Roles / memberships
│   ├── pgstore.py             # Postgres adapter (DATABASE_URL)
│   ├── db.py                  # SQLite-shaped SQL + adapt layer
│   ├── enrollment.py          # Join keys
│   ├── agent_checkin.py       # Heartbeat / inventory / tokens
│   ├── agent_policy.py        # Policy + job queue helpers
│   ├── agent_release.py       # Auto-update offers
│   ├── device_groups.py
│   ├── score.py               # Device scoring
│   ├── billing.py / billing_sync.py
│   ├── intune_graph.py / graph_map.py
│   ├── mcp_protocol.py
│   ├── alerts.py / support_inbox.py / free_use_requests.py
│   ├── partner_logo.py / deploy_kits.py
│   ├── static/                # Partner + fleet UI assets
│   └── agent/                 # GlowOpsAgent.exe, install scripts, glowops.agent.json
├── supabase/
│   ├── migrations/            # 01…14 (+ free_use)
│   └── tests/rls_cross_tenant.sql
├── scripts/                   # Ops helpers (e.g. Intune app bootstrap)
└── docs-*.md                  # Ops / Clerk / secrets / this design
```

There is **no** Next.js / React app tree and **no** separate API microservice.

---

## 6. Auth & identity

### 6.1 Humans (partners)

```text
Browser → /partner/sign-in|sign-up (Clerk.js)
       → session JWT
       → Authorization: Bearer <jwt> on /api/partner/*
       → clerk_auth.verify_bearer_token (JWKS from issuer)
       → partners.ensure_clerk_partner
            partner.id = clerk_{sub}
            partners.clerk_user_id = Clerk sub
       → rbac / partner_businesses / business_memberships gate business_id
```

| Control | Value |
|---|---|
| IdP | Clerk app **GLOW Ops** |
| Post-login path | `/partner/` |
| Sign-in / sign-up | `/partner/sign-in`, `/partner/sign-up` |
| SSO callback | `/partner/sso-callback` |
| Env | `CLERK_PUBLISHABLE_KEY`, `CLERK_SECRET_KEY`, `CLERK_AUTHORIZED_PARTIES` |
| Public config | `GET /api/config/public` |

Also still supported (legacy / lab):

- Cookie session `glowops_partner` via `/api/partner/login` (password path)
- Platform owners via `GLOWOPS_OWNER_EMAILS` / `GLOWOPS_OWNER_CLERK_IDS` (+ hard-coded owner set in `billing.py`)

**Do not** enable Supabase Auth for partner login.

### 6.2 Devices (agents)

```text
Enrollment key + password → POST /api/agent/join
  → device token (device_tokens)
  → POST /api/agent/heartbeat | /api/agent/inventory
  → GET/POST /api/agent/policy
```

Intervals (from live health): inventory every **6h**, heartbeat every **15m**.

### 6.3 MCP (AI tools)

```text
Partner mints key in /partner/ → gow_mcp_… (hashed at rest)
AI client → POST /mcp  Authorization: Bearer gow_mcp_…
  → partner_from_mcp_key → tools scoped to assigned businesses only
```

### 6.4 Fleet UI auth posture

Health reports `fleetAuth: "none-demo"`. Partner APIs require Clerk/session/MCP. Design new fleet features assuming partner-scoped access; do not treat public `/app/` as the production tenancy boundary.

---

## 7. Data model

### 7.1 Identity & tenancy IDs

| Id | Meaning |
|---|---|
| Clerk `sub` | Human identity; stored on `partners.clerk_user_id` |
| `clerk_{sub}` | App partner primary key |
| `biz_…` | One customer fleet — **isolation key** on devices and related rows |
| `ins_…` | Quote / install org (`installs`) — commercial timeline; not the device partition |
| `gow_mcp_…` | Partner MCP API key (plaintext shown once; hash stored) |

### 7.2 Core tables (migrations 01+)

| Area | Tables |
|---|---|
| Identity | `partners`, `partner_businesses`, `business_memberships`, `business_invitations`, `partner_sessions` |
| Tenancy | `businesses`, `installs` |
| Fleet | `devices`, `device_snapshots`, `device_groups`, `device_group_members`, `device_tokens` |
| Enrollment | `enrollment_keys`, `mcp_keys` |
| Agent | `agent_policies`, `agent_jobs`, `agent_job_runs` |
| Intune | `connections_intune`, `intune_app_credentials`, `intune_setup_tokens` |
| Branding | `partner_logos`, `business_logos`, `partners.brand_name` |
| Alerts | `alert_rules`, `alert_channels`, `alert_deliveries` |
| Billing ops | `billing_device_counts`, `partners.billing_license`, `partners.platform_admin`, `free_use_requests` |
| Audit / ingest | heartbeats, ingest, audit tables from init |

### 7.3 Migration order (apply on empty DB only in order)

1. `01_init` — partners, businesses, devices, keys, RLS skeleton  
2. `02_memberships` — memberships + invitations  
3. `03_rls` — `installs`, Clerk-oriented RLS, force RLS  
4. `04_agent_policy_jobs`  
5. `05_device_groups`  
6. `06_intune_app`  
7. `07_partner_logo` (+ alerts)  
8. `08_business_logos`  
9. `09_partner_brand_name`  
10. `10_device_checkin`  
11. `11_agent_auto_update`  
12. `12_auto_update_on`  
13. `13_billing_license`  
14. `14_platform_admin`  
15. `20261203010000_12_free_use_requests` — **filename suffix `_12_` collides with auto_update_on; use timestamp order**

Test: `supabase/tests/rls_cross_tenant.sql` (must keep cross-tenant device reads at 0).

### 7.4 DB access pattern

- App connects with **session pooler** URI (`aws-0-us-east-2.pooler.supabase.com:5432`, user `postgres.<project-ref>`).
- **Never** use Direct (`db.<ref>.supabase.co`) from Railway (IPv6-only vs Railway IPv4).
- `live/pgstore.py` rewrites a mistaken direct host to the pooler.
- SQL in app code is often SQLite-shaped (`?`, legacy `tenant_id`); `adapt_sql` maps to Postgres / `business_id`.
- RLS protects Data API / anon misuse; **the app must still check membership** before reading a `business_id`.

---

## 8. Application modules (design contracts)

| Module | File(s) | Responsibility |
|---|---|---|
| HTTP router | `server.py` | All routes; static marketing + APIs |
| Auth | `clerk_auth.py` | JWT / JWKS / authorized parties |
| Partners | `partners.py` | Ensure Clerk partner, sessions, logos/brand hooks |
| RBAC | `rbac.py` | Roles, invites, member revoke |
| Store | `pgstore.py`, `db.py` | Connection, adapt, queries |
| Enrollment | `enrollment.py` | Join keys for agents |
| Check-in | `agent_checkin.py` | Join, heartbeat, inventory, tokens |
| Policy | `agent_policy.py` | Device policy; job helpers (HTTP jobs disabled) |
| Release | `agent_release.py` | Version / auto-update offer |
| Groups | `device_groups.py` | Named device sets per business |
| Score | `score.py` | Device health scoring |
| Billing | `billing.py`, `billing_sync.py` | Stripe subscription + device qty sync |
| Intune | `intune_graph.py`, `graph_map.py` | OAuth, sync, deploy |
| MCP | `mcp_protocol.py` | JSON-RPC tools |
| Alerts | `alerts.py` | Rules / channels / delivery |
| Support | `support_inbox.py` | Partner help → email |
| Free use | `free_use_requests.py` | License request / admin decide |
| Deploy kits | `deploy_kits.py` | Partner deploy artifacts |
| Branding | `partner_logo.py` | Partner / business logos |

---

## 9. HTTP surface (design catalog)

### 9.1 Surfaces

| Path | Audience | Auth |
|---|---|---|
| `/` + marketing trees | Public | None |
| `/app/` | Fleet UI | Demo / open (not partner JWT gate) |
| `/partner/` | MSP console | Clerk (UI) + Bearer on APIs |
| `/partner/sign-in`, `/sign-up`, `/sso-callback`, `/accept-invite` | Auth | Clerk |
| `/mcp` | AI agents | Bearer `gow_mcp_…` |
| `/download/*` | Devices / IT | Public artifacts |
| `/api/health` | Ops | Public |

### 9.2 Partner API (representative)

- Identity: `/api/partner/me`, login/logout  
- Businesses: `/api/partner/businesses`, portfolio  
- Billing: `/api/partner/billing`, checkout, portal, seats, license, keep-offer  
- Keys: `/api/partner/mcp-keys`, `/api/partner/enrollment-keys`  
- Members: `/api/partner/members`, invitations, RBAC catalog  
- Intune: `/api/partner/intune/*`, OAuth callbacks under `/partner/intune/*`  
- Brand: logo(s), brand name, agent-updates  
- Alerts, support, free-use, admin billing / free-use decide  

### 9.3 Fleet API

- `/api/summary`, `/api/devices`, `/api/devices/{id}`, `/api/business`  
- `/api/device-groups`, `/api/export.csv`, `/api/trend`, `/api/logs`  
- `/api/ingest`, `/api/score`  

### 9.4 Agent API

| Endpoint | Status |
|---|---|
| `POST /api/agent/join` | Active |
| `POST /api/agent/heartbeat` | Active |
| `POST /api/agent/inventory` | Active |
| `GET/POST /api/agent/policy` | Active |
| `/api/agent/jobs` | **410 — Scripts are not available** |

Design note: schema for `agent_jobs` exists; product decision currently disables remote script execution over HTTP. Do not build UI that assumes job queue works until this is re-enabled deliberately.

### 9.5 MCP tools

| Tool | Purpose |
|---|---|
| `glowops_list_businesses` | Partner’s assigned businesses |
| `glowops_fleet_summary` | Rollup for one business |
| `glowops_list_groups` | Device groups |
| `glowops_list_devices` | Device list |
| `glowops_get_device` | Single device |
| `glowops_score_device` | Score a device |

---

## 10. Integrations

| System | Purpose | Config |
|---|---|---|
| **Clerk** | Human auth | `CLERK_*` |
| **Supabase** | Postgres | `DATABASE_URL` (pooler), `SUPABASE_URL`, anon + service_role |
| **Stripe** | $50/mo platform + device overage | `STRIPE_SECRET_KEY` |
| **Microsoft Graph / Intune** | MDM sync + deploy | `GLOWOPS_INTUNE_CLIENT_ID/SECRET` + per-business credentials |
| **Resend (SMTP)** | Support / free-use / alerts mail | `SMTP_*`, `SUPPORT_EMAIL` |
| **Cloudflare** | DNS (+ email routing to support) | Domain at registrar / CF |
| **GoDaddy** | Domain registration (historical) | DNS should point via Cloudflare → Railway |

### Billing model (locked)

- One subscription: **$50/mo** platform fee (qty 1) including first **5** enrolled devices  
- Graduated **device overage** after that  
- Client businesses = unlimited org folders (not seats)  
- **14-day trial**, card on file, watermarked reports, trial device cap 5  
- Stripe device qty = `max(0, enrolled_across_partner - 5)` after trial  
- Optional one-time 50% first-month keep offer  
- Free / admin licenses via env + admin APIs  

Do **not** redesign toward per-business seat pools without an explicit product decision.

---

## 11. Device agent architecture

```text
IT / Intune / RMM
    │ enroll with join key + password
    ▼
GlowOpsAgent (Win EXE) / Mac.sh / Linux.sh
    │ POST /api/agent/join → token
    │ heartbeat (15m) + inventory (6h)
    │ policy pull; optional auto-update offer
    ▼
devices + device_tokens + snapshots  (scoped by business_id)
```

Artifacts: `live/agent/` (`GlowOpsAgent.exe`, Install/Uninstall, shell agents, `glowops.agent.json`).  
Packaging notes: `device-join-keys.md`. Some older package script paths in docs may be missing from this tree — verify before citing in runbooks.

---

## 12. Environment catalog (design)

| Category | Variables |
|---|---|
| Public / app | `GLOWOPS_PUBLIC_URL`, `GLOWOPS_REQUIRE_AUTH`, `PORT` / `GLOWOPS_PORT` |
| Clerk | `CLERK_PUBLISHABLE_KEY`, `CLERK_SECRET_KEY`, `CLERK_AUTHORIZED_PARTIES`, optional issuer / live secret / `NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY` |
| Database | `DATABASE_URL` (**session pooler**), `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY` |
| Stripe | `STRIPE_SECRET_KEY` |
| Email | `SUPPORT_EMAIL`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` |
| Intune | `GLOWOPS_INTUNE_CLIENT_ID`, `GLOWOPS_INTUNE_CLIENT_SECRET` |
| Operators | `GLOWOPS_OWNER_EMAILS`, `GLOWOPS_OWNER_CLERK_IDS`, `GLOWOPS_FREE_LICENSE_EMAILS` |
| Lab only | `GLOWOPS_SEED_DEMO`, optional `GLOWOPS_DATA` (legacy SQLite import path) |

Canonical paste order for a new env: `docs-MASTER-deploy-playbook.md` Phase F.  
Never commit real secrets; treat `.env.railway-snapshot` as historical/compromised if present.

---

## 13. Security & tenancy design

1. **Partition:** all fleet data by `business_id`.  
2. **Allowlist:** partners only see businesses via `partner_businesses` / memberships.  
3. **MCP:** same allowlist; tools refuse foreign `business_id`.  
4. **RLS:** on for Data API defense-in-depth; app uses privileged connection → **must** re-check access in Python.  
5. **Secrets:** Railway variables only; rotate map in `docs-secrets-inventory.md`.  
6. **Agent remote scripts:** intentionally off (`410`) until a reviewed execution model ships.  
7. **Compliance narrative:** SOC 2-oriented SaaS access controls (see `partner-mcp.md`); not SOC 1.

---

## 14. Business / legal context (non-software)

| Slot | Today |
|---|---|
| Legal entity operating product | Augmatic Holdings LLC (NY) |
| Product brand | GlowOps / GLOW Ops |
| Separate GLOWOps LLC | Planned under Holdings — not required for this software design |
| Stripe | Under Holdings today |
| Detail | `docs-business-structure.md` |

Software architecture does not depend on the LLC split; billing entity can move later with Stripe account migration.

---

## 15. Request flows (design)

### Partner opens console

```text
GET /partner/ → Clerk session → GET /api/partner/me + businesses
  → optional Stripe status → render partner.js UI
```

### Device enrolls

```text
Agent + join key → /api/agent/join → token stored
  → periodic heartbeat/inventory → devices.last_seen_at / snapshots
  → billing_sync may adjust Stripe device qty
```

### Intune connect

```text
Partner starts Intune setup → Graph OAuth callbacks
  → connections_intune / credentials stored
  → sync maps Graph devices → business devices
```

### MCP fleet read

```text
AI tool call → /mcp tools/call → membership check → score/list → JSON-RPC result
```

---

## 16. Non-goals (current design)

- Separate frontend SPA framework (React/Next) — not in stack  
- Supabase Auth for partners  
- Railway volume as system of record  
- Shared Clerk/Supabase across Augmatic products  
- Remote arbitrary script execution to agents (disabled)  
- Selling per-business device seat pools  

---

## 17. Doc drift / verification checklist

Verified **true** as of 2026-12-06:

- [x] Live DB = Supabase (`database: "supabase"`)  
- [x] Clerk partner auth live  
- [x] Dockerfile + Railway healthcheck path  
- [x] Migrations beyond 03 exist (through free_use / platform_admin)  
- [x] MCP tools include groups  

Treat as **stale** unless updated:

| Doc | Issue |
|---|---|
| `live/README.md` | Still “SQLite / no login” |
| `supabase/README.md` | Stops at migration 05; mentions SQLite volume |
| `docs-saas-stack-bootstrap.md` | Checklist “schema not yet”; sometimes suggests Direct DB URI |
| `docs-MASTER-deploy-playbook.md` | May still diagram Railway volume as DB |
| `docs-production-architecture.md` | Short; “next is file 04” is outdated |
| `partner-mcp.md` | Primary auth still described as email+PBKDF2; target was Entra — production is Clerk |

When changing architecture, update **this file first**, then trim the shorter docs to match.

---

## 18. How to use this as a design doc

1. **New feature** — Name the surface (`/partner`, `/app`, agent, MCP), the `business_id` boundary, and which module owns the change.  
2. **New table** — Add a numbered migration; never edit applied `01–03` in place on production.  
3. **New integration** — Add a row in §10 and env vars in §12; keep secrets out of git.  
4. **Replicate for next product** — Clone the pattern in §2 (one Clerk + one Supabase + one Railway + one domain); do not copy GlowOps keys.  
5. **Before large refactors** — Re-hit `/api/health` and confirm §3 still matches production.

---

## 19. Product strategy, leverage operating model, and future build plan

Public marketing chapters (same narrative for GTM and internal planning):

| Chapter | URL | Use |
|---|---|---|
| Leverage / campaign | `/why/leverage` | Positioning, Core vs Enterprise, five email pitches |
| Market potential | `/why/market` | Job-to-be-done, tailwinds, competition, caveats |
| Team architecture | `/why/team` | Small-team 5× model, near-term operating moves |
| Problem / builders | `/why/calendar-refresh` | Evidence + team credibility |

### 19.1 Positioning (locked)

GlowOps = **device lifecycle intelligence**: Intune/RMM/agent/SCCM data → keep / repair / recycle (plus redeploy / refresh / ghost) with **quantified water, carbon, e-waste, and financial upside** (avoided CapEx, OpEx/tax framing, ESG).

**Tiers:** Core (MSP/SMB, multi-tenant, simple) · Enterprise (deeper integrations, compliance/ESG exports, volume pricing). Same scoring engine.

**Primary ICP now:** MSPs already on Intune/RMM. **Secondary:** SMBs that care about ESG/cost and run M365/Intune.

### 19.2 Operating model (architecture implication)

| Principle | Build consequence |
|---|---|
| Product does heavy lifting | Prioritize zero-touch onboarding, continuous re-score, scheduled reports, exception flags — no human in the loop for standard fleets |
| Self-serve partner path | Connect client → deploy → score → export board-ready report without support |
| Productized outputs | QBR packs, CapEx/OpEx comparisons, carbon certificates, tax-angle summaries as first-class exports |
| Partner channel growth | One MSP → many `business_id` tenants; packaging and enablement beat large outbound sales |
| Stay thin | Scoring + decision layer on top of existing tools — not a full ITAM/RMM suite |
| Leverage test | Ship only work that reduces future human time more than it costs to build |
| Metrics | Revenue / employee and devices-under-management / employee; headcount lags revenue |

### 19.3 Near-term development backlog (from leverage plan)

1. **Production connectors** — Finish and harden Intune + major RMM one-click / scripted deploy paths.  
2. **Self-serve reporting** — Partner dashboards + scheduled/exportable reports so first 50–100 MSP tenants need almost no human intervention after setup.  
3. **Partner enablement kit** — Demo env, sample reports, ROI calculator (site already has screening calculator), carbon methodology one-pager.  
4. **Instrumentation** — Usage, scoring confidence, report opens, devices per tenant; drive roadmap from telemetry.  
5. **Campaign loop** — Use `/why/leverage` pitches; measure reply rate; refine ICP messaging.  
6. **Do not** expand into remote arbitrary agent scripts, broad RMM feature parity, or calendar-only refresh tools.

### 19.4 Market slice (planning assumption)

Treat addressable market as a **slice** of managed device lifecycle / MSP tooling spend (broader category cited ~$12B→~$25B directional), not the whole category. Win on MSP-native multi-tenant ingest + keep/repair-first scoring + cited carbon/water. Risks to design around: connector reliability, source data quality, MSP sales cycles, carbon credibility, scope creep from larger platforms.

---

## 20. Related documents

| Doc | Use |
|---|---|
| `docs-MASTER-deploy-playbook.md` | End-to-end deploy / env paste |
| `docs-production-architecture.md` | Short production reminder |
| `docs-saas-stack-bootstrap.md` | Reusable Clerk→Supabase→Railway order |
| `docs-clerk-*.md` | Clerk app, production cutover, SSO |
| `docs-secrets-inventory.md` | Rotate after exposure |
| `docs-required-costs.md` | Vendor cost stack |
| `partner-mcp.md` | MCP partner integration |
| `device-join-keys.md` | Agent enrollment |
| `docs-business-structure.md` | Legal entity tree |
| `/why/leverage`, `/why/market`, `/why/team` | Public GTM + operating narrative |
