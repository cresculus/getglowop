# Master deploy playbook — local app → live SaaS

**One file to replicate GlowOps (or the next product) from zero.**

Covers: local app → GitHub → Railway → GoDaddy DNS → Clerk → Supabase → env vars → Partner sign-in / sign-up → dashboard.  
Filled example = **GlowOps** / **getglowop.com**. Swap every name when you clone for another app.

Related detail docs (same folder):

| Doc | Scope |
|---|---|
| `docs-saas-stack-bootstrap.md` | Clerk + Supabase click-path (overlaps Phase D–E; prefer this playbook) |
| `docs-clerk-glowops-app.md` | Clerk-only GlowOps (create app) |
| `docs-clerk-production-cutover.md` | Dev → Production DNS, live keys, owner bypass, branding |
| `docs-secrets-inventory.md` | Where secrets live + rotate after a paste |
| `docs-setup-log.md` | What was actually done on GlowOps |
| `docs-business-structure.md` | Holdings vs product LLCs |
| `docs-required-costs.md` | Required costs (Railway, Clerk, free Entra, etc.) |

**Rules**

- One product = **one** Clerk app + **one** Supabase project + **one** Railway service + **one** domain.
- Never reuse Cresculus / another product’s Clerk, Supabase, or secrets.
- Never paste `sk_`, `sb_secret_`, DB passwords, `re_`, Stripe `rk_`/`sk_`, or `DATABASE_URL` with password into chat or git.
- Clerk = human login. Supabase = Postgres (+ RLS later). Do **not** turn on Supabase Auth for partners.
- **Clerk key shapes:** `pk_live_…` = publishable (browser). `sk_live_…` = secret (server only). Never put a `pk_` value in `CLERK_SECRET_KEY`. Production must not keep `pk_test_` on the live Railway service.

---

## 0. Name the product (write this first)

| Slot | GlowOps | Next app |
|---|---|---|
| Product name | GlowOps / GLOW Ops | |
| Public domain | `getglowop.com` | |
| Public URL | `https://getglowop.com` | |
| Local URL | `http://127.0.0.1:8787` | |
| Post-login path | `/partner/` | |
| Sign-in / Sign-up | `/partner/sign-in`, `/partner/sign-up` | |
| Fleet / app UI | `/app/` | |
| Source of truth (dev) | `Private AI Residential/GlowOps/dashboard-app/` | |
| Deploy repo (ship) | `Desktop/RSA_App_V2_LOCAL/getglowop` | |
| GitHub | `github.com/cresculus/getglowop` | |
| Railway project / service | Get GlowOps / `getglowop` | |
| Clerk app | GLOW Ops (dedicated) | |
| Supabase org / project | GetGLOWOps / GLOWOpsDB | |
| GoDaddy domain | getglowop.com | |

---

## Architecture (what talks to what)

```
Browser
  ├─ getglowop.com/          → marketing (static in deploy repo root)
  ├─ getglowop.com/app/      → fleet dashboard (Python live/)
  ├─ getglowop.com/partner/  → partner console (auth required when Clerk on)
  ├─ /partner/sign-in|sign-up → Clerk.js mounts → redirect /partner/
  └─ Clerk Account / Frontend API (*.clerk.accounts.dev)

Railway service (getglowop)
  ├─ Dockerfile → python live/server.py
  ├─ env: CLERK_* , SUPABASE_* , DATABASE_URL , GLOWOPS_*
  └─ SQLite on Railway volume at /data (GLOWOPS_DATA=/data). Never /tmp — deploys wipe it.
     Postgres via DATABASE_URL next.

Supabase GLOWOpsDB     → Postgres (keys on Railway; schema/RLS later)
GoDaddy                → domain registration + DNS (or Cloudflare DNS)
GitHub main push       → Railway auto-deploy
```

---

## Phase A — Build locally

1. Develop in `GlowOps/dashboard-app/` (Python stdlib server + `static/`).
2. Run: `python server.py` → `http://127.0.0.1:8787/`
3. Confirm locally:
   - `/app/` fleet UI
   - `/partner/` partner shell
   - `/api/health`
4. Auth pages (when wiring Clerk):
   - `/partner/sign-in`
   - `/partner/sign-up`
   - after auth → `/partner/` dashboard

**Direction of truth:** edit **live tree** (`GlowOps/dashboard-app/`), then **copy into** deploy repo `getglowop/live/` before push. Do not hand-edit only Railway / only the kit without syncing back.

---

## Phase B — Deploy repo + GitHub

### B1. Repo shape (GlowOps)

```
getglowop/                 ← git root, connected to Railway
  Dockerfile               ← python:3.11, CMD live/server.py
  railway.toml             ← healthcheck /api/health
  nixpacks.toml            ← fallback start
  requirements.txt         ← PyJWT[crypto], …
  index.html, …            ← marketing site
  live/
    server.py              ← app entry
    static/                ← partner.html, sign-in, sign-up, app UI
    clerk_auth.py
    partners.py
    …
```

### B2. Connect Railway to GitHub

1. [railway.app](https://railway.app) → New project → **Deploy from GitHub**.
2. Select `cresculus/getglowop` (or the new app’s repo).
3. Service name = product slug (`getglowop`).
4. Builder: **Dockerfile** (see `railway.toml`).
5. Start: `python live/server.py` (PORT from Railway).
6. Health: `GET /api/health`.

### B3. Ship loop (every change)

```text
1. Edit GlowOps/dashboard-app/…
2. Copy changed files → RSA_App_V2_LOCAL/getglowop/live/…
3. cd getglowop
4. git add … && git commit && git push origin main
5. Railway deploys from main
```

Do **not** commit secrets. Env vars live only on Railway.

---

## Phase C — GoDaddy domain → Railway

### C1. Buy / own the domain

1. GoDaddy → Domains → register or use existing (GlowOps: **getglowop.com**).
2. Note: GoDaddy often **cannot** CNAME the apex (`@`) the way Railway wants. Prefer one of:

| Option | When |
|---|---|
| **A. Cloudflare DNS** (recommended) | Point GoDaddy **nameservers** to Cloudflare; manage records in Cloudflare (CNAME flattening for apex) |
| **B. www only** | Railway custom domain `www.getglowop.com` + CNAME `www` → Railway host; redirect apex → www |
| **C. Provider that supports ALIAS / ANAME** | Same idea as Cloudflare flattening |

### C2. Attach domain on Railway

1. Railway → getglowop service → **Settings → Networking / Domains**.
2. **Custom domain** → `getglowop.com` (and/or `www.getglowop.com`).
3. Railway shows the target (e.g. `xxxx.up.railway.app`) and any **TXT** verification record.
4. Copy those exactly into DNS (Cloudflare or GoDaddy).

### C3. DNS records (typical)

| Type | Name | Value | Notes |
|---|---|---|---|
| CNAME | `www` | `xxxx.up.railway.app` | Always works on GoDaddy |
| CNAME or flattened | `@` | Railway target | Needs Cloudflare / ALIAS |
| TXT | as Railway shows | verification string | Required for SSL / verify |
| CAA | optional | include `letsencrypt.org` | If you use CAA at all |

Wait for Railway domain = verified + certificate issued (can take minutes to hours).

### C4. Sanity

- `https://getglowop.com/api/health` → JSON `ok`
- `https://getglowop.com/` → marketing
- `https://getglowop.com/app/` → fleet UI

---

## Phase D — Clerk (partner login)

### D1. Create a **dedicated** Clerk application

1. [dashboard.clerk.com](https://dashboard.clerk.com) → **Create application** (not Cresculus).
2. Name: **GLOW Ops** / product name.
3. Enable **Email** (Microsoft/Google optional).
4. Stay on **Development** until cutover; add **Production** instance later.

### D2. Where to click (Clerk left nav)

| Need | Click |
|---|---|
| `pk_` / `sk_` keys | **Developer → API keys** |
| Clerk host `*.clerk.accounts.dev` | **Developer → Domains** (leave default in Dev) |
| Home / sign-in paths | **Developer → Paths** |
| Name / logo | **Application → Settings** (not keys) |
| SSO providers | **Configure** (User & auth / SSO) |

### D3. Paths (Developer → Paths)

| Field | GlowOps value |
|---|---|
| Fallback development host | `http://127.0.0.1:8787` |
| Home URL | `/partner/` |
| Sign-in | prefer host page `/partner/sign-in` (or Account Portal until pages exist) |
| Sign-up | prefer host page `/partner/sign-up` |
| After sign-in / sign-up | `/partner/` |

### D4. App routes we shipped

| URL | Role |
|---|---|
| `/partner/sign-up` | Clerk `<SignUp />` → redirect `/partner/` |
| `/partner/sign-in` | Clerk `<SignIn />` → redirect `/partner/` |
| `/partner/` | Dashboard if session; else redirect to sign-in |
| Log out | → `/partner/sign-in` |

### D5. Copy keys → Railway (never into chat)

| Railway variable | Clerk |
|---|---|
| `CLERK_PUBLISHABLE_KEY` | Production **`pk_live_…`** (not `pk_test_` on live) |
| `CLERK_SECRET_KEY` | Matching Production **`sk_live_…`** (never a `pk_` string) |
| `NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY` | Same `pk_live_…` as publishable |
| `CLERK_AUTHORIZED_PARTIES` | `https://getglowop.com,http://127.0.0.1:8787` |
| `GLOWOPS_PUBLIC_URL` | `https://getglowop.com` |
| `GLOWOPS_REQUIRE_AUTH` | `0` until smoke test passes; then `1` |

Full variable paste block: **Phase F** (this playbook only).

---

## Phase E — Supabase (database)

### E1. Create project

1. [supabase.com/dashboard](https://supabase.com/dashboard) → org for product (**GetGLOWOps**).
2. **New project** → name `{Product}DB` (GlowOps: **GLOWOpsDB**).
3. Generate DB password → store offline.
4. Region near Railway (GlowOps: **us-east-2**).
5. Data API **On**; auto-grant API on new tables **Off**; RLS on new tables **On**.
6. Wait until **Healthy**.

### E2. Where keys are

| Need | Click |
|---|---|
| Publishable / secret (or legacy anon / service_role) | **Settings → API Keys** (not General) |
| Postgres URI | Top **Connect → Direct** |

### E3. Map to Railway

| Supabase | Railway variable |
|---|---|
| Project URL `https://….supabase.co` | `SUPABASE_URL` |
| Publishable `sb_publishable_…` (or legacy anon) | `SUPABASE_ANON_KEY` |
| Secret `sb_secret_…` (or legacy service_role) | `SUPABASE_SERVICE_ROLE_KEY` |
| `postgresql://postgres:PASSWORD@db.….supabase.co:5432/postgres` | `DATABASE_URL` |

- Replace `[YOUR-DATABASE-PASSWORD]` with the **database** password (not the API secret).
- `service_role` / `sb_secret_` = **server only**.
- Do **not** enable Supabase Authentication for partner login.

Schema + RLS = later (SQL Editor / migrations). App may still use SQLite until then; vars can sit on Railway early.

---

## Phase F — Railway variables (canonical — this playbook only)

Service → **Variables** → Raw Editor. Never paste secret values into chat or git.

### F1. Required paste block (production)

```text
# Clerk — Production instance only on live
CLERK_PUBLISHABLE_KEY=pk_live_…
CLERK_SECRET_KEY=sk_live_…
NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY=pk_live_…
CLERK_AUTHORIZED_PARTIES=https://getglowop.com,http://127.0.0.1:8787

# App
GLOWOPS_PUBLIC_URL=https://getglowop.com
GLOWOPS_DATA=/data
GLOWOPS_REQUIRE_AUTH=0
GLOWOPS_OWNER_EMAILS=brandon.sardelli@gmail.com
GLOWOPS_OWNER_CLERK_IDS=user_3Mw60mnIB0yCjIuZPZrDDYlNG5b

# Supabase / Postgres (GlowOps project ref goxottatihejvzakhdho)
SUPABASE_URL=https://goxottatihejvzakhdho.supabase.co
SUPABASE_ANON_KEY=sb_publishable_…   # or legacy anon JWT
SUPABASE_SERVICE_ROLE_KEY=sb_secret_… # or legacy service_role JWT
DATABASE_URL=postgresql://postgres.goxottatihejvzakhdho:PASSWORD@aws-0-us-east-2.pooler.supabase.com:5432/postgres

# Stripe (live billing)
STRIPE_SECRET_KEY=rk_live_…   # or sk_live_…

# Outbound mail — Resend (free-use notify + Help + fleet alerts)
SUPPORT_EMAIL=support@getglowop.com
SMTP_HOST=smtp.resend.com
SMTP_PORT=587
SMTP_USER=resend
SMTP_PASSWORD=re_…
SMTP_FROM=GlowOps Support <support@getglowop.com>
```

After partner smoke passes: set `GLOWOPS_REQUIRE_AUTH=1`.

**Clerk mistakes that break prod:**

| Wrong | Right |
| --- | --- |
| `CLERK_PUBLISHABLE_KEY=pk_test_…` on live | `pk_live_…` |
| `CLERK_SECRET_KEY=pk_live_…` (publishable stuffed into secret) | `sk_live_…` only |

Rule: **`pk_` = browser. `sk_` = server.** Same Clerk Production instance.

**Required volume:** Railway → getglowop → **Volumes** → mount **`/data`** (matches `GLOWOPS_DATA`). Health → `"dataPersistent": true`.

**Deploy** after saving. If secrets hit chat: rotate Clerk `sk_`, Supabase DB password + service role, Stripe key, Resend `re_` → Railway → redeploy.

### F2. Full catalog (every env the app reads)

| Name | Required? | Notes |
| --- | --- | --- |
| `CLERK_PUBLISHABLE_KEY` | Yes | `pk_live_…` |
| `CLERK_SECRET_KEY` | Yes | `sk_live_…` |
| `NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY` | Recommended | Same `pk_live_…` |
| `CLERK_AUTHORIZED_PARTIES` | Yes | `https://getglowop.com,http://127.0.0.1:8787` |
| `CLERK_SECRET_KEY_LIVE` | No | Fallback secret |
| `CLERK_ISSUER` | No | Rare override |
| `CLERK_UNSAFE_DECODE` | No | Never `1` on prod |
| `GLOWOPS_PUBLIC_URL` | Yes | `https://getglowop.com` |
| `GLOWOPS_DATA` | Yes | `/data` + volume |
| `GLOWOPS_REQUIRE_AUTH` | Soon | `0` then `1` |
| `GLOWOPS_OWNER_EMAILS` | Recommended | Extra owners (code already has primary) |
| `GLOWOPS_OWNER_CLERK_IDS` | Recommended | Production `user_…` ids |
| `GLOWOPS_FREE_LICENSE_EMAILS` | No | Extra free-use emails |
| `GLOWOPS_STRIPE_PAYMENT_LINK` | No | Override Payment Link URL |
| `GLOWOPS_SEED_DEMO` | No | `1` lab only |
| `GLOWOPS_AGENT_RELEASE_URL` | No | Agent exe download override |
| `GLOWOPS_HOST` / `GLOWOPS_PORT` | No | Local/bind; Railway sets `PORT` |
| `GLOWOPS_MARKETING_ROOT` | No | Marketing static path override |
| `SUPABASE_URL` | Yes | Project API URL |
| `SUPABASE_ANON_KEY` | Yes | Publishable / anon |
| `SUPABASE_SERVICE_ROLE_KEY` | Yes | Server only |
| `DATABASE_URL` | Yes | Session pooler URI |
| `SUPABASE_DB_URL` | No | Alias if DATABASE_URL unset |
| `SUPABASE_POOLER_HOST` | No | Default us-east-2 pooler |
| `STRIPE_SECRET_KEY` | Yes | Live `rk_` / `sk_` |
| `SUPPORT_EMAIL` | Yes for mail | Default `support@getglowop.com` |
| `SMTP_HOST` / `SMTP_PORT` / `SMTP_USER` / `SMTP_PASSWORD` / `SMTP_FROM` | Yes for mail | Resend defaults above |
| `GLOWOPS_INTUNE_CLIENT_ID` / `GLOWOPS_INTUNE_CLIENT_SECRET` | Intune only | **One GlowOps multi-tenant app** (OAuth doorway — not per customer). Do **not** click through Azure Portal: run `pwsh -File scripts/bootstrap-glowops-intune-app.ps1` once (needs Azure CLI + browser login). It prints the two Railway vars. Customers still create/consent their own access via Deployments → Sign in with Microsoft. |

### F3. Optional paste (only if needed)

```text
GLOWOPS_STRIPE_PAYMENT_LINK=https://buy.stripe.com/28E8wO4HLax133n66X1ZS00
GLOWOPS_FREE_LICENSE_EMAILS=
GLOWOPS_SEED_DEMO=0
GLOWOPS_AGENT_RELEASE_URL=https://github.com/cresculus/getglowop/releases/latest/download/GlowOpsAgent.exe
GLOWOPS_INTUNE_CLIENT_ID=
GLOWOPS_INTUNE_CLIENT_SECRET=
SUPABASE_POOLER_HOST=aws-0-us-east-2.pooler.supabase.com
```

---

## Phase F2 — Email (Resend outbound + Cloudflare inbound)

Free-use survey and Help tickets **save in the DB** even without SMTP. **Mail only sends** when `SMTP_HOST` (and friends) are set.

### Outbound (Resend)

1. Create a [Resend](https://resend.com) account under the business.
2. Add domain **`getglowop.com`** → copy DNS (SPF/DKIM) into **Cloudflare** (DNS-only / grey cloud for those records).
3. Wait until Resend shows domain **verified**.
4. Create an API key → Railway `SMTP_PASSWORD` (user is always `resend`, host `smtp.resend.com`, port `587`).
5. `SMTP_FROM` must use a verified domain address, e.g. `GlowOps Support <support@getglowop.com>`.
6. Redeploy. Submit a free-use request → expect mail to `SUPPORT_EMAIL`.

### Inbound (so you actually read it in Gmail)

1. Cloudflare → **Email Routing** for `getglowop.com`.
2. Destination: `brandon.sardelli@gmail.com` (verify).
3. Route `support@getglowop.com` → that Gmail.
4. MX must be on Cloudflare for routing to work. Prove with a manual test to `support@getglowop.com`.

**Note:** Product domain is **`getglowop.com`**. Do not assume `getglowops.com` unless that domain also has MX + Resend verification.

**Where requests live if mail fails:** Partner console → **Admin → Licensing** → free-use list (`free_use_requests` table).

**SMTP alternatives** (same `SMTP_*` names): Brevo `smtp-relay.brevo.com`, Amazon SES `email-smtp.<region>.amazonaws.com`, Postmark `smtp.postmarkapp.com`, Mailgun `smtp.mailgun.org`.

---

## Phase G — Smoke test (must pass)

1. `https://getglowop.com/api/health` → `ok`, ideally `"clerk": true`, `"dataPersistent": true`.
2. `https://getglowop.com/api/config/public` → publishable starts with **`pk_live_`**.
3. `https://getglowop.com/partner/sign-up` → Clerk widget loads (no Development-only badge on live).
4. Create account → lands on `/partner/` (or paywall if unpaid — expected for new customers).
5. Log out → `/partner/sign-in` → sign in again.
6. Owner account: Admin console / Licensing visible; paywall skipped per owner allowlist.
7. Free-use: submit survey → row in **Admin → Licensing** → email at `SUPPORT_EMAIL` / Gmail.
8. Stripe: unpaid user → **Continue to Stripe** opens Checkout when `STRIPE_SECRET_KEY` is set.
9. `https://getglowop.com/app/` still loads fleet UI.
10. Only then set `GLOWOPS_REQUIRE_AUTH=1` if you want to force auth hard.

---

## Phase H — Ongoing updates

| Change type | Where | Ship |
|---|---|---|
| UI / partner / auth pages | `GlowOps/dashboard-app/static/` | sync → `getglowop/live/static/` → push |
| Server / Clerk verify / partners | `dashboard-app/*.py` | sync → `live/` → push |
| Env / secrets | Railway Variables only (Phase F) | redeploy |
| DNS / email DNS | Cloudflare | wait for SSL / Resend verify |
| Clerk paths / SSO | Clerk Dashboard | no git |
| DB schema | Supabase SQL Editor / migrations | then app code |
| Outbound mail | Resend + Railway `SMTP_*` | redeploy |
| Inbound support mail | Cloudflare Email Routing | test message |

---

## GlowOps filled snapshot (updated 2026-12-03)

| Step | Done |
|---|---|
| Local dashboard-app | Yes |
| GitHub `cresculus/getglowop` | Yes |
| Railway service + Dockerfile | Yes |
| Domain getglowop.com on Railway | Yes (GoDaddy-registered; Cloudflare DNS) |
| Clerk GLOW Ops + Paths | Yes — use **Production** keys on live |
| Supabase GLOWOpsDB `goxottatihejvzakhdho` us-east-2 | Yes |
| Railway Clerk + Supabase + DATABASE_URL | Yes — confirm `sk_live_` not `pk_` |
| Stripe `STRIPE_SECRET_KEY` | Yes when billing live |
| Resend `SMTP_*` + `SUPPORT_EMAIL` | Required for free-use / Help email |
| Cloudflare route `support@getglowop.com` | Required to read mail in Gmail |
| `/partner/sign-in` + `/partner/sign-up` → `/partner/` | Yes |
| Free-use survey + Admin Licensing | Yes (mail needs SMTP) |
| Postgres schema + RLS | Migrations under `supabase/migrations/` |
| Graph / Intune Connect | Not yet |
| Quo SMS inbox | Later (`docs-setup-log.md` Build later) |

**Supabase GitHub:** connect **`cresculus/getglowop`** only — never the Cresculus app repo. See `GlowOps/supabase/README.md`.  
**Many customers / RLS security model:** `docs/multi-tenant-and-supabase-security.md` (shared DB + `business_id`, not DB-per-customer).

---

## Template — next app checklist

```text
Product:
Domain (GoDaddy):
GitHub repo:
Railway project/service:
Local path:
Deploy path (live/):

[ ] Local runs on 127.0.0.1:PORT
[ ] GitHub repo + Railway from GitHub
[ ] Dockerfile / start command / /api/health
[ ] Custom domain on Railway + DNS (Cloudflare recommended for apex)
[ ] https://DOMAIN/api/health OK
[ ] Clerk app (dedicated) + Paths
[ ] Supabase org/project + API keys + DATABASE_URL
[ ] Railway vars: full Phase F block (Clerk pk_live + sk_live, Supabase, Stripe, Resend SMTP)
[ ] Volume /data + GLOWOPS_DATA=/data
[ ] Resend domain verified + Cloudflare Email Routing for support@
[ ] Sign-in / sign-up routes + after-auth → dashboard / paywall
[ ] Smoke test: health, pk_live_, sign-up, free-use row + email, Stripe checkout
[ ] Rotate any secret that hit chat
[ ] GLOWOPS_REQUIRE_AUTH=1 when ready
```

---

## Do not

- Reuse another product’s Clerk or Supabase.
- Put secrets in git, HTML, or chat.
- Put a **`pk_`** value into `CLERK_SECRET_KEY`, or leave **`pk_test_`** on production Railway.
- Use Supabase Auth while Clerk is the IdP.
- Hand-edit only production without updating `dashboard-app/` + `getglowop/live/`.
- Expect GoDaddy apex CNAME without Cloudflare (or www-only / ALIAS).
- Expect free-use email without `SMTP_*` (Admin list still works).

---

*End of master playbook. For key-screen click paths, use `saas-stack-bootstrap.md`.*
