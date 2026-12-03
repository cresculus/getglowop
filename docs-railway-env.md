# Railway Variables — complete list

**Where:** Railway → project **Get GlowOps** → service **`getglowop`** → **Variables**  
**Also:** Volumes → mount path **`/data`** (required for `GLOWOPS_DATA`)  
**Never commit secret values to git.** After any chat paste: rotate at the vendor, then paste the new value only into Railway.

Related: `docs-secrets-inventory.md`, `docs-clerk-production-cutover.md`, `docs-setup-log.md`.

---

## 1. Paste this whole block into Railway (Raw Editor)

Replace every `REPLACE_…` with the real value from the vendor dashboard.  
Do **not** leave `pk_test_` or a `pk_` value in `CLERK_SECRET_KEY`.

```text
CLERK_PUBLISHABLE_KEY=REPLACE_pk_live_from_clerk_production
CLERK_SECRET_KEY=REPLACE_sk_live_from_clerk_production
NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY=REPLACE_same_pk_live_as_CLERK_PUBLISHABLE_KEY
CLERK_AUTHORIZED_PARTIES=https://getglowop.com,http://127.0.0.1:8787

GLOWOPS_PUBLIC_URL=https://getglowop.com
GLOWOPS_DATA=/data
GLOWOPS_REQUIRE_AUTH=0

SUPABASE_URL=https://goxottatihejvzakhdho.supabase.co
SUPABASE_ANON_KEY=REPLACE_sb_publishable_or_anon_jwt
SUPABASE_SERVICE_ROLE_KEY=REPLACE_sb_secret_or_service_role_jwt
DATABASE_URL=REPLACE_postgresql://postgres.goxottatihejvzakhdho:PASSWORD@aws-0-us-east-2.pooler.supabase.com:5432/postgres

STRIPE_SECRET_KEY=REPLACE_rk_live_or_sk_live

SUPPORT_EMAIL=support@getglowop.com
SMTP_HOST=smtp-relay.brevo.com
SMTP_PORT=587
SMTP_USER=REPLACE_brevo_smtp_login_email
SMTP_PASSWORD=REPLACE_brevo_smtp_key
SMTP_FROM=GlowOps <support@getglowop.com>

GLOWOPS_OWNER_EMAILS=brandon.sardelli@gmail.com
GLOWOPS_OWNER_CLERK_IDS=user_3Mw60mnIB0yCjIuZPZrDDYlNG5b
```

When partner smoke is good, change:

```text
GLOWOPS_REQUIRE_AUTH=1
```

---

## 2. What was wrong in the 2026-12-03 paste

| You had | Problem | Put this instead |
| --- | --- | --- |
| `CLERK_PUBLISHABLE_KEY=pk_test_…` | Development key on production | Production **`pk_live_…`** |
| `CLERK_SECRET_KEY=pk_live_…` | That is a **publishable** key | Production **`sk_live_…`** |
| `NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY=pk_live_…` | OK only if it matches the real publishable | Same **`pk_live_…`** as `CLERK_PUBLISHABLE_KEY` |

Rule: **`pk_` = browser. `sk_` = server. Same Clerk Production instance.**

Also rotate (paste leaked): Clerk secret, Supabase DB password + service role, Stripe key. Then use the **new** values in the block above.

---

## 3. Every variable the app reads (full catalog)

### Clerk

| Name | Required? | Exact / example value | What it does |
| --- | --- | --- | --- |
| `CLERK_PUBLISHABLE_KEY` | **Yes** | `pk_live_…` | Browser + `/api/config/public` |
| `CLERK_SECRET_KEY` | **Yes** | `sk_live_…` | Server session verify |
| `NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY` | Recommended | Same `pk_live_…` | Fallback if publishable unset |
| `CLERK_AUTHORIZED_PARTIES` | **Yes** | `https://getglowop.com,http://127.0.0.1:8787` | Allowed JWT `azp` parties |
| `CLERK_SECRET_KEY_LIVE` | No | `sk_live_…` | Fallback if `CLERK_SECRET_KEY` empty |
| `CLERK_ISSUER` | No | (auto from pk) | Override JWT issuer |
| `CLERK_UNSAFE_DECODE` | No | never `1` on prod | Skip signature (lab only) |

Get keys: [Clerk Dashboard](https://dashboard.clerk.com) → **GLOW Ops** → **Production** → API keys.

### App / host

| Name | Required? | Exact / example value | What it does |
| --- | --- | --- | --- |
| `GLOWOPS_PUBLIC_URL` | **Yes** | `https://getglowop.com` | Public base URL, redirects, links |
| `GLOWOPS_DATA` | **Yes** | `/data` | Persistent data dir (needs volume) |
| `GLOWOPS_REQUIRE_AUTH` | Soon | `0` then `1` | Force auth hard when ready |
| `PORT` | Auto | set by Railway | Listen port |
| `GLOWOPS_HOST` | No | `0.0.0.0` (default) | Bind address |
| `GLOWOPS_PORT` | No | `8787` local default | Only if `PORT` unset |
| `GLOWOPS_MARKETING_ROOT` | No | path | Override marketing static root |
| `GLOWOPS_SEED_DEMO` | No | `1` lab only | Seed demo partner |
| `GLOWOPS_AGENT_RELEASE_URL` | No | GitHub latest `GlowOpsAgent.exe` URL | Agent download override |
| `GLOWOPS_STRIPE_PAYMENT_LINK` | No | `https://buy.stripe.com/…` | Override payment link |
| `GLOWOPS_FREE_LICENSE_EMAILS` | No | `a@x.com,b@y.com` | Extra free-use holder emails |
| `GLOWOPS_OWNER_EMAILS` | Recommended | `brandon.sardelli@gmail.com` | Extra owner emails (code already has this one) |
| `GLOWOPS_OWNER_CLERK_IDS` | Recommended | `user_3Mw60mnIB0yCjIuZPZrDDYlNG5b` | Extra owner Clerk user ids (same id already in code) |
| `GLOWOPS_URL` | Agent only | `https://getglowop.com` | Agent client target |
| `GLOWOPS_TOKEN_FILE` | Agent only | path | Agent token file path |

### Supabase / Postgres

| Name | Required? | Exact / example value | What it does |
| --- | --- | --- | --- |
| `SUPABASE_URL` | **Yes** | `https://goxottatihejvzakhdho.supabase.co` | Project API URL |
| `SUPABASE_ANON_KEY` | **Yes** | `sb_publishable_…` or anon JWT | Anon / publishable key |
| `SUPABASE_SERVICE_ROLE_KEY` | **Yes** | `sb_secret_…` or service_role JWT | Server role (bypasses RLS) |
| `DATABASE_URL` | **Yes** | `postgresql://postgres.goxottatihejvzakhdho:…@aws-0-us-east-2.pooler.supabase.com:5432/postgres` | Postgres (pooler) |
| `SUPABASE_DB_URL` | No | same as DATABASE_URL | Alternate name if DATABASE_URL unset |
| `SUPABASE_POOLER_HOST` | No | `aws-0-us-east-2.pooler.supabase.com` | Pooler host override |

Get: Supabase → **GLOWOpsDB** → Settings → API / Database.

### Stripe

| Name | Required? | Exact / example value | What it does |
| --- | --- | --- | --- |
| `STRIPE_SECRET_KEY` | **Yes** | `rk_live_…` or `sk_live_…` | Billing API (Checkout, subs, portal) |

Get: Stripe → Developers → API keys (live). Prefer rotate after chat paste.

### Email (free-use notify + Help + fleet alerts)

Without SMTP, requests still save in **Admin → Licensing** but **no email is sent**.

**Default provider: Brevo** (free tier is enough for support notifies). Not Resend.

| Name | Required for mail? | Brevo value | What it does |
| --- | --- | --- | --- |
| `SUPPORT_EMAIL` | **Yes** | `support@getglowop.com` | Inbox that receives free-use + help tickets |
| `SMTP_HOST` | **Yes** | `smtp-relay.brevo.com` | SMTP server |
| `SMTP_PORT` | **Yes** | `587` | SMTP port (STARTTLS) |
| `SMTP_USER` | **Yes** | Brevo SMTP login (usually your Brevo account email) | SMTP username |
| `SMTP_PASSWORD` | **Yes** | Brevo **SMTP key** (not the account password) | SMTP password |
| `SMTP_FROM` | **Yes** | `GlowOps <support@getglowop.com>` | From header (domain must be verified in Brevo) |

**Inbound:** Cloudflare Email Routing → `support@getglowop.com` → `brandon.sardelli@gmail.com` (prove with a test).  
**Domain:** `getglowop.com` (not `getglowops.com` unless that domain has MX too).

**Brevo setup**

1. Sign up at [brevo.com](https://www.brevo.com) → **Transactional** / SMTP & API.
2. Verify sender domain `getglowop.com` (DNS TXT/DKIM they show you — add in Cloudflare).
3. **SMTP & API → SMTP** → generate **SMTP key**.
4. Put host/user/key into Railway as above → redeploy.
5. Submit a free-use request → mail should hit `SUPPORT_EMAIL` (and Gmail if routed).

**Other good SMTP options (same env names, different host/user/pass)**

| Provider | `SMTP_HOST` | Notes |
| --- | --- | --- |
| **Amazon SES** | `email-smtp.us-east-2.amazonaws.com` (match your SES region) | Best cheap production; needs AWS verify domain + SMTP credentials |
| **Postmark** | `smtp.postmarkapp.com` | Excellent transactional deliverability; paid |
| **Mailgun** | `smtp.mailgun.org` | Fine; verify domain |
| **Google Workspace** | `smtp.gmail.com` | Only if you have Workspace on the domain; use an app password; flaky for volume |

Any of those work with this app — it only needs plain SMTP (`SMTP_*`). Pick one, verify `getglowop.com`, fill the six vars.

### Intune (optional)

| Name | Required? | Value | What it does |
| --- | --- | --- | --- |
| `GLOWOPS_INTUNE_CLIENT_ID` | Only for Intune | Entra app client id | Graph upload |
| `GLOWOPS_INTUNE_CLIENT_SECRET` | Only for Intune | Entra client secret | Graph upload |

---

## 4. Volume (not a variable, but required)

Railway → `getglowop` → **Settings → Volumes**

| Mount path | Matches |
| --- | --- |
| `/data` | `GLOWOPS_DATA=/data` |

Without this, deploys wipe local SQLite / device state. Health should show `"dataPersistent": true`.

---

## 5. Optional block (do not set unless you need them)

```text
GLOWOPS_STRIPE_PAYMENT_LINK=https://buy.stripe.com/28E8wO4HLax133n66X1ZS00
GLOWOPS_FREE_LICENSE_EMAILS=
GLOWOPS_SEED_DEMO=0
GLOWOPS_AGENT_RELEASE_URL=https://github.com/cresculus/getglowop/releases/latest/download/GlowOpsAgent.exe
GLOWOPS_INTUNE_CLIENT_ID=
GLOWOPS_INTUNE_CLIENT_SECRET=
CLERK_SECRET_KEY_LIVE=
CLERK_ISSUER=
CLERK_UNSAFE_DECODE=0
SUPABASE_POOLER_HOST=aws-0-us-east-2.pooler.supabase.com
```

---

## 6. After you save Variables

1. Redeploy the `getglowop` service.
2. Check `https://getglowop.com/api/config/public` → publishable starts with `pk_live_`.
3. Check `https://getglowop.com/api/health`.
4. Submit a free-use request → row in **Admin → Licensing** + email to `SUPPORT_EMAIL`.
5. Do not paste secret values back into Cursor.
