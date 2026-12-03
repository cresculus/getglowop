# GlowOps secrets inventory — recover & rotate

**Never commit secret values to git.** This tracked file stays value-free on purpose.

Full name checklist (no values): **`docs-MASTER-deploy-playbook.md` Phase F**.

Pastes into chat (2026-12-02 and **2026-12-03**) are **compromised** — rotate at each vendor, then update Railway. Do not re-paste values into Cursor.

Where secrets live: **Railway → project Get GlowOps → service `getglowop` → Variables**.

---

## Exposed in chat (rotate these)

| Railway / env name | What it is | Public? | Recover (view / copy) | Rotate / revoke | After rotate |
| --- | --- | --- | --- | --- | --- |
| `CLERK_SECRET_KEY` | Clerk **Backend** secret (`sk_live_…` or `sk_test_…`). Verifies sessions server-side. | **No** | [Clerk Dashboard](https://dashboard.clerk.com) → app **GLOW Ops** → instance **Production** (or Development) → **Configure / Developer → API keys** → Secret key → Reveal | Same page → create/rotate secret; revoke old key | Set Railway `CLERK_SECRET_KEY` → redeploy |
| `CLERK_PUBLISHABLE_KEY` | Clerk frontend key (`pk_live_…` / `pk_test_…`). Browser + `/api/config/public`. | Semi-public | Same **API keys** page → Publishable key | Cannot “revoke” like a secret; minting a new app/instance changes it. **Must match instance of `CLERK_SECRET_KEY`.** Production = `pk_live_`. | Set Railway `CLERK_PUBLISHABLE_KEY` (do **not** leave `pk_test_` on prod) → redeploy |
| `NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY` | Duplicate of publishable key (fallback if `CLERK_PUBLISHABLE_KEY` unset). App prefers `CLERK_PUBLISHABLE_KEY` first. | Semi-public | Same as publishable | Keep identical to `CLERK_PUBLISHABLE_KEY` | Update both together |
| `DATABASE_URL` | Postgres URI (user, **password**, host, db). Supabase pooler. | **No** | [Supabase](https://supabase.com/dashboard) → project **GLOWOpsDB** (`goxottatihejvzakhdho`) → **Project Settings → Database** → connection string / reset password | **Database settings → Database password → Reset**. Update URI. | Set Railway `DATABASE_URL` with new password → redeploy. Old password dies immediately. |
| `SUPABASE_URL` | Project API URL `https://<ref>.supabase.co` | Semi-public | Supabase → **Settings → API** | Changes only if you create a new project | Railway `SUPABASE_URL` |
| `SUPABASE_ANON_KEY` | Publishable / anon key (`sb_publishable_…` or legacy `eyJ…`) | Semi-public (RLS-bound) | Supabase → **Settings → API Keys** | **API Keys → rotate/reveal** for publishable; prefer new API keys UI | Railway `SUPABASE_ANON_KEY` → redeploy |
| `SUPABASE_SERVICE_ROLE_KEY` | Service role (`sb_secret_…` or legacy JWT). Bypasses RLS. Server only. | **No** | Supabase → **Settings → API Keys** → service_role | Rotate service_role / secret key in API Keys | Railway `SUPABASE_SERVICE_ROLE_KEY` → redeploy |
| `STRIPE_SECRET_KEY` | Stripe secret or restricted key (`sk_live_…` / `rk_live_…`). Billing API. | **No** | [Stripe Dashboard](https://dashboard.stripe.com) → **Developers → API keys** (live mode) | Roll / create new secret or restricted key; revoke old | Railway `STRIPE_SECRET_KEY` → redeploy |

Also shown (not secret, but confirm correct on prod):

| Name | Expected prod value | Where |
| --- | --- | --- |
| `CLERK_AUTHORIZED_PARTIES` | `https://getglowop.com,http://127.0.0.1:8787` | Railway only (app config) |
| `GLOWOPS_PUBLIC_URL` | `https://getglowop.com` | Railway only |

---

## Other GlowOps env vars (not pasted in that incident; still know the map)

| Name | Recover | Rotate |
| --- | --- | --- |
| `GLOWOPS_DATA` | Railway (usually `/data`) | N/A (path) |
| `GLOWOPS_REQUIRE_AUTH` | Railway (`1` when ready) | N/A |
| `GLOWOPS_INTUNE_CLIENT_ID` / `GLOWOPS_INTUNE_CLIENT_SECRET` | Entra app registration → Certificates & secrets | New client secret in Entra → Railway |
| `SUPPORT_EMAIL` | Destination for free-use + Help (`support@getglowop.com`) | Railway only; forward via Cloudflare Email Routing |
| `SMTP_HOST` / `SMTP_PORT` / `SMTP_USER` / `SMTP_PASSWORD` / `SMTP_FROM` | Outbound mail (Resend) for free-use, Help, fleet alerts | Rotate API key at Resend → Railway (playbook Phase F / F2) |
| `GLOWOPS_DATA` | Usually `/data` + volume | N/A |
| `GLOWOPS_REQUIRE_AUTH` | `1` when ready | N/A |
| `GLOWOPS_OWNER_EMAILS` / `GLOWOPS_OWNER_CLERK_IDS` | Optional extras | Railway |
| `OWNER_EMAILS` (code) | `live/billing.py` (`brandon.sardelli@gmail.com`) | Change code + deploy |

---

## Production cutover checklist (Clerk)

Full steps: **`docs-clerk-production-cutover.md`**.

1. Clerk instance = **Production**.
2. Railway `CLERK_PUBLISHABLE_KEY` = `pk_live_…` (same as `NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY`).
3. Railway `CLERK_SECRET_KEY` = **rotated** `sk_live_…` matching that same Production instance (never the value that appeared in chat).
4. Session token claim includes `email: {{user.primary_email_address}}`.
5. Redeploy → incognito sign-in at `https://getglowop.com/partner/sign-in` with owner email.
6. Owner/admin: `OWNER_EMAILS` **and** Production `OWNER_CLERK_USER_IDS` in `live/billing.py` (Dev user ids do not work on Production).

---

## If a secret was pasted in chat

1. Rotate at the vendor **first**.
2. Update Railway with the new value.
3. Redeploy.
4. Confirm old key fails (Clerk/Stripe/Supabase dashboards show revoked).
5. Do not commit values; do not re-paste into Cursor.

---

## Related docs

- `docs-MASTER-deploy-playbook.md` — rebuild + Phase F env + Phase F2 Resend  
- `docs-setup-log.md` — what was actually done  
- `docs-clerk-glowops-app.md` — Clerk app + Railway key names  
- `docs-saas-stack-bootstrap.md` — older Clerk + Supabase click-path (prefer MASTER)  
