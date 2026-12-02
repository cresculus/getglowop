# Clerk Production cutover + owner access (repeatable)

**Use this when:** taking GlowOps (or a clone) from Clerk **Development** (`pk_test_` / Dev badge) to **Production** on a real domain, and making a hard-coded owner skip the Stripe trial paywall.

**Filled for:** GLOW Ops / `getglowop.com` — completed 2026-12-02.  
**Related:** `docs-clerk-glowops-app.md`, `docs-secrets-inventory.md`, `docs-setup-log.md` §7, `docs-saas-stack-bootstrap.md`.

---

## 0. Facts for this product (copy when cloning)

| Slot | GlowOps value |
| --- | --- |
| Clerk app | **GLOW Ops** (`app_3Ma3wH8TshJH0g0Y0AWakxD7cY0`) |
| Production instance | `ins_3MvisPrnrjK0cAofi0MCaxKwBOJ` |
| Public site | `https://getglowop.com` |
| Partner home | `/partner/` |
| Sign-in / Sign-up | `/partner/sign-in`, `/partner/sign-up` |
| Clerk Frontend API host | `clerk.getglowop.com` |
| Account Portal host | `accounts.getglowop.com` |
| Owner email | `brandon.sardelli@gmail.com` |
| Owner Clerk user id (Production) | `user_3Mw60mnIB0yCjIuZPZrDDYlNG5b` |
| Code: owner emails | `OWNER_EMAILS` in `live/billing.py` |
| Code: owner Clerk ids | `OWNER_CLERK_USER_IDS` in `live/billing.py` |
| Railway | project **Get GlowOps** → service **`getglowop`** → Variables |

Never paste `sk_live_`, DB passwords, or service-role keys into chat or git.

---

## 1. Create / open Production instance

1. [Clerk Dashboard](https://dashboard.clerk.com) → app **GLOW Ops**.
2. Instance switcher → **Production** (not Development).
3. Complete Clerk’s Production checklist (domain, DNS, SSL, email).

Development and Production are separate: users, keys, and Domains do **not** carry over. The owner must sign up again on Production (same Gmail is fine).

---

## 2. Domains + Cloudflare DNS

Clerk → **Developer → Domains** (Production). Add / confirm:

| Host | Purpose |
| --- | --- |
| `clerk.getglowop.com` | Frontend API |
| `accounts.getglowop.com` | Account Portal (hosted sign-in) |
| Mail / DKIM / SPF records Clerk shows | Deliverability for OTP / MFA mail |

**Cloudflare** (zone `getglowop.com`): create every CNAME/TXT Clerk lists as **DNS only** (grey cloud), not proxied.

Also keep apex / `www` pointing at Railway as in `docs-setup-log.md`.

Wait until Clerk Domains show the production domain as **Complete**.

---

## 3. Paths (Production)

Clerk → **Developer → Paths**:

| Field | Value |
| --- | --- |
| Application / Home | `https://getglowop.com/partner/` |
| Sign-in | Account Portal or `/partner/sign-in` |
| Sign-up | Account Portal or `/partner/sign-up` |
| After sign-in / sign-up | `/partner/` |

App also exposes `/partner/sign-in` and `/partner/sign-up` that mount Clerk.js when publishable key is live.

---

## 4. API keys → Railway (critical)

Clerk → **Developer → API keys** on the **Production** instance:

| Railway variable | Must be |
| --- | --- |
| `CLERK_PUBLISHABLE_KEY` | `pk_live_…` for this Production instance |
| `NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY` | Same `pk_live_…` (optional duplicate) |
| `CLERK_SECRET_KEY` | Matching `sk_live_…` (same instance) |
| `CLERK_AUTHORIZED_PARTIES` | `https://getglowop.com,http://127.0.0.1:8787` |
| `GLOWOPS_PUBLIC_URL` | `https://getglowop.com` |

**Rules that burned us:**

1. **`pk_` and `sk_` must be the same instance.** `pk_live_` + `sk_test_` (or a revoked `sk_live_`) → browser signs in, JWT verifies via JWKS, but Backend email lookup fails.
2. App code **prefers** `pk_live_` / `sk_live_` if a leftover test key is also present (`live/clerk_auth.py`).
3. Do **not** leave Development keys on the production Railway service.
4. After any key change: **redeploy** Railway, then hard-refresh the browser.

Smoke: `https://getglowop.com/api/config/public` → `"publishableKey": "pk_live_…"`, `"secretSet": true`, no Dev badge on Account Portal.

---

## 5. Session token must include email

Default Clerk session JWTs often **omit** email. Partner rows then get synthetic addresses like `partner+….@getglowop.internal`, Stripe/owner checks break, and the UI still shows Gmail from Clerk.js.

**Fix (do once per instance):**

Clerk → **Sessions** → Customize session token → Claims:

```json
{
  "email": "{{user.primary_email_address}}"
}
```

Or via Clerk MCP / CLI:

```text
patch session.claims.email = {{user.primary_email_address}}
```

(GlowOps Production was set this way on 2026-12-02.)

Users need a **fresh session** (sign out / sign in, or wait ~60s for token refresh) before the claim appears.

---

## 6. Account Portal branding (colors + logo)

Clerk → **Customization → Account Portal → Appearance** (Production):

| Mode | Primary | Background |
| --- | --- | --- |
| Light | `#0d7a72` (teal) | `#edf1e8` (canvas) |
| Dark | `#bff747` (lime) | `#0e171b` |
| Color mode | Prefer **Light** (partner setup is light-locked) |
| Elevation | Flush |

Do **not** leave Clerk default `#6C47FF`.

**Logo upload:**

1. **Account Portal → Customization** — hosted sign-in / sign-up mark.
2. **Application → Settings → Branding** — emails / MFA templates (`{{> app_logo}}`).

Use PNG/SVG with transparent background; dark mark on `#edf1e8`.

Source tokens: `live/static/tokens.css`.

---

## 7. Owner / admin bypass (no Stripe trial)

Owners must open the partner dashboard without “Start your 14-day trial”.

### 7a. Code allowlists (`live/billing.py`)

```text
OWNER_EMAILS = {"brandon.sardelli@gmail.com"}
OWNER_CLERK_USER_IDS = {"user_3Mw60mnIB0yCjIuZPZrDDYlNG5b"}
```

Optional env overlays:

| Env | Purpose |
| --- | --- |
| `GLOWOPS_OWNER_EMAILS` | Extra owner emails (comma list) |
| `GLOWOPS_OWNER_CLERK_IDS` | Extra Clerk `user_…` ids |

`_is_operator` in `live/server.py`:

1. Match Clerk user id → operator (works even if Backend secret is wrong).
2. Resolve synthetic email via Clerk Backend API when possible.
3. Match `OWNER_EMAILS` / founding / `platform_admin` flag.

### 7b. How to get the Production user id

Clerk → **Users** (Production) → open the owner → copy `user_…`.  
Or Clerk MCP: `list_users` with `email_address` + `instance: production`.

Update `OWNER_CLERK_USER_IDS`, commit, push, wait for Railway deploy.

### 7c. Symptom → cause

| What you see | Likely cause |
| --- | --- |
| Paywall shows Gmail, still unpaid | Server partner email is synthetic / missing; JWT had no email |
| `/api/config/public` has `pk_live_` but owner still blocked | `CLERK_SECRET_KEY` wrong/revoked → email repair fails; rely on `OWNER_CLERK_USER_IDS` |
| “Development” badge on auth | Still serving `pk_test_` (fix Railway vars + prefer-live code) |
| Refresh access → “No active trial…” | `operator: false` and no Stripe/free license |

### 7d. Smoke test owner access

1. Wait for Railway deploy of latest `main`.
2. Incognito → `https://getglowop.com/partner/sign-in`.
3. Sign in as owner Gmail (Production user).
4. Land on partner dashboard (Account / Admin / Demo), **not** Stripe paywall.
5. If paywalled: Sign out → Sign in once (new session claim) → **Refresh access**.

---

## 8. Secrets hygiene

If any secret was pasted into chat:

1. Rotate at Clerk / Stripe / Supabase **first** (`docs-secrets-inventory.md`).
2. Put new values only in Railway Variables.
3. Redeploy.
4. Keep a local gitignored snapshot if needed (`.env.railway-snapshot`) — **never commit values**.

Confirm after rotate: Production `sk_live_` still matches Production `pk_live_`.

---

## 9. Ordered checklist (blank for next product)

- [ ] Dedicated Clerk app (not another product’s)
- [ ] Production instance created
- [ ] Cloudflare DNS for Clerk Frontend API + Account Portal + mail (DNS only)
- [ ] Clerk Domains = Complete
- [ ] Paths → `/partner/` home
- [ ] Railway `pk_live_` + matching `sk_live_` + authorized parties + public URL
- [ ] Redeploy; `/api/config/public` shows live publishable
- [ ] Session token claim `email: {{user.primary_email_address}}`
- [ ] Account Portal colors + logo (+ Application Branding logo)
- [ ] Owner signs up on **Production**
- [ ] Copy Production `user_…` into `OWNER_CLERK_USER_IDS` (+ email in `OWNER_EMAILS`)
- [ ] Deploy; owner skips paywall
- [ ] Rotate any leaked secrets; confirm keys still matched

---

## 10. Code touchpoints

| File | Role |
| --- | --- |
| `live/clerk_auth.py` | Prefer live keys; JWT verify; Backend email lookup; synthetic email detect |
| `live/billing.py` | `OWNER_EMAILS`, `OWNER_CLERK_USER_IDS`, `dashboard_access` |
| `live/server.py` | `_actor_partner`, `_is_operator`, `/api/partner/me` paywall gate |
| `live/partners.py` | `ensure_clerk_partner` (never downgrade real email → synthetic) |
| `live/static/partner.js` | `accessOk` / `showPaywall` (UI email from Clerk.js can disagree with server) |
| `live/static/tokens.css` | Brand colors for Account Portal |

---

## 11. Commits (GlowOps 2026-12-02 cutover)

| Commit | What |
| --- | --- |
| `b38d7d0` | Prefer `pk_live_` when Railway still has leftover `pk_test_` |
| `a52ec0c` | Resolve synthetic emails + short-circuit owner emails before roster |
| `dc53ae7` | Owner bypass by Clerk user id; stamp email; session email claim applied in Clerk |

---

## 12. Still open after cutover (product, not Clerk)

See also todos / `docs-setup-log.md` open items:

1. Smoke-test owner + a fresh trial customer on production.
2. Rotate leaked Railway secrets if not done yet.
3. Relay billing on cloud resources.
4. Microsoft Dev E5 / Intune lab tenant + map which GlowOps business uses it.
5. Optional: MFA / system email copy branding beyond logo.
