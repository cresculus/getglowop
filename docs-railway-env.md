# Railway env — Get GlowOps / `getglowop`

**Never commit secret values.** Set these only in Railway → project **Get GlowOps** → service **`getglowop`** → **Variables**, then redeploy.

Related: `docs-secrets-inventory.md` (rotate after chat pastes), `docs-clerk-production-cutover.md`, `docs-setup-log.md`.

---

## Critical fix (from 2026-12-03 paste)

Your paste had **Clerk keys swapped / mismatched**:

| Variable | Wrong pattern | Correct |
| --- | --- | --- |
| `CLERK_PUBLISHABLE_KEY` | `pk_test_…` on production | Production **`pk_live_…`** |
| `CLERK_SECRET_KEY` | A **`pk_live_…`** (publishable) | Production **`sk_live_…`** (secret) |
| `NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY` | Same as secret / mismatched | Same **`pk_live_…`** as `CLERK_PUBLISHABLE_KEY` |

`pk_` = browser. `sk_` = server only. They must be the **same Clerk instance** (both Production).

Because secrets were pasted into chat again: **rotate** Clerk secret, Supabase DB password + service role, Stripe restricted/secret key, then put the **new** values on Railway. See `docs-secrets-inventory.md`.

---

## Required (production)

Copy into Railway (replace `…` with real values from each vendor dashboard):

```text
# --- Clerk (Production instance) ---
CLERK_PUBLISHABLE_KEY=pk_live_…
CLERK_SECRET_KEY=sk_live_…
NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY=pk_live_…
CLERK_AUTHORIZED_PARTIES=https://getglowop.com,http://127.0.0.1:8787

# --- App ---
GLOWOPS_PUBLIC_URL=https://getglowop.com
GLOWOPS_DATA=/data

# --- Supabase / Postgres ---
SUPABASE_URL=https://goxottatihejvzakhdho.supabase.co
SUPABASE_ANON_KEY=sb_publishable_…   # or legacy eyJ… anon
SUPABASE_SERVICE_ROLE_KEY=sb_secret_… # or legacy service_role JWT
DATABASE_URL=postgresql://postgres.goxottatihejvzakhdho:…@aws-0-us-east-2.pooler.supabase.com:5432/postgres

# --- Stripe (live) ---
STRIPE_SECRET_KEY=rk_live_…   # or sk_live_…
```

Also ensure a **volume** is mounted at `/data` (matches `GLOWOPS_DATA`). Railway sets `PORT` itself.

---

## Required for email (free-use + Help + fleet alerts)

Without these, free-use requests still **save** (Admin → Licensing) but **no mail is sent**.

```text
SUPPORT_EMAIL=support@getglowop.com
SMTP_HOST=smtp.resend.com
SMTP_PORT=587
SMTP_USER=resend
SMTP_PASSWORD=re_…              # Resend API key, or provider app password
SMTP_FROM=GlowOps <support@getglowop.com>
```

**Notes**

- `SUPPORT_EMAIL` is where free-use + help tickets are delivered. Default in code is `support@getglowop.com` if unset.
- Forward that address to your Gmail with **Cloudflare Email Routing** (MX must be on Cloudflare). Prove with a test message.
- Prefer sending as `support@getglowop.com` (SPF/DKIM on the domain). Gmail “send as” app passwords work but are brittle; Resend/Postmark/Mailgun are cleaner.
- Domain spelling: product host is **`getglowop.com`** (one “op”). Do not rely on `getglowops.com` unless that domain also has MX + routing.

**Minimal Resend path**

1. Create Resend account → verify `getglowop.com` → API key.
2. Set the `SMTP_*` + `SUPPORT_EMAIL` block above.
3. Redeploy → submit a free-use request → expect mail at `SUPPORT_EMAIL` (and Gmail if routed).

---

## Recommended soon

```text
GLOWOPS_REQUIRE_AUTH=1
```

Set to `1` only after partner sign-in + paywall smoke pass (`docs-clerk-production-cutover.md`).

Optional owner extras (comma-separated; code already hard-codes primary owner):

```text
GLOWOPS_OWNER_EMAILS=brandon.sardelli@gmail.com
GLOWOPS_OWNER_CLERK_IDS=user_…
```

---

## Optional

| Name | When |
| --- | --- |
| `GLOWOPS_STRIPE_PAYMENT_LINK` | Override default Stripe Payment Link URL |
| `GLOWOPS_FREE_LICENSE_EMAILS` | Extra emails allowed to hold free-use |
| `GLOWOPS_SEED_DEMO=1` | Seed demo data (dev/lab only) |
| `GLOWOPS_AGENT_RELEASE_URL` | Override agent download URL |
| `GLOWOPS_INTUNE_CLIENT_ID` / `GLOWOPS_INTUNE_CLIENT_SECRET` | Intune Graph deploy |
| `CLERK_SECRET_KEY_LIVE` | Fallback secret if primary unset |
| `CLERK_ISSUER` | Override issuer (rare) |
| `CLERK_UNSAFE_DECODE=1` | Never on production |
| `SUPABASE_POOLER_HOST` | Override pooler host (default us-east-2) |

---

## Checklist vs your current paste

| Variable | In your paste? | Action |
| --- | --- | --- |
| `CLERK_AUTHORIZED_PARTIES` | Yes | Keep |
| `CLERK_PUBLISHABLE_KEY` | Yes (`pk_test_`) | Replace with **`pk_live_`** |
| `CLERK_SECRET_KEY` | Yes (**wrong: `pk_live_`**) | Replace with **`sk_live_`** |
| `NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY` | Yes | Match publishable `pk_live_` |
| `DATABASE_URL` | Yes | Keep after **password rotate** |
| `GLOWOPS_PUBLIC_URL` | Yes | Keep |
| `SUPABASE_*` | Yes | Keep after **rotate** service/anon if leaked |
| `STRIPE_SECRET_KEY` | Yes | Keep after **rotate** restricted key |
| `GLOWOPS_DATA` | Missing | Add `/data` + volume |
| `SUPPORT_EMAIL` | Missing | Add |
| `SMTP_HOST` / `PORT` / `USER` / `PASSWORD` / `FROM` | Missing | Add (needed for email) |
| `GLOWOPS_REQUIRE_AUTH` | Missing | Add `1` when ready |

---

## After changing Variables

1. Railway → **Redeploy** (or wait for auto-deploy).
2. `https://getglowop.com/api/health` and `/api/config/public` (publishable should be `pk_live_`).
3. Free-use submit → Admin list + inbox mail.
4. Do not paste secret values back into Cursor.
