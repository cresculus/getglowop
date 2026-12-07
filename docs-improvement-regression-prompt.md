# GlowOps — Layout + feature improvement prompt (with regression gates)

Paste this into Cursor (Agent) when you want to **improve** the business dashboard and whole product — not just catch bugs. Architecture source of truth: `docs-architecture-design.md` (§2 principles, §4 surfaces, §19 leverage backlog). UI tone baseline: `docs-ui-styling-prompt.md`.

---

## Prompt

```text
You are improving GlowOps (getglowop.com) end-to-end: partner console (/partner/), business/customer dashboard (/app/), deploy flows, and shared layout system. Read docs-architecture-design.md (§1–2, §4, §6.4, §9, §19) and docs-ui-styling-prompt.md before changing UI.

Mission
- Raise layout quality and ship leverage features from §19.3 — while keeping every existing critical path green.
- Product = device lifecycle intelligence (keep / repair / recycle + quantified cost/ESG), MSP-native, multi-tenant by business_id.
- Operating model: self-serve Connect → Deploy → Score → board-ready report with almost no human support.
- Stay thin: scoring + decisions on top of Intune/RMM/agent — not a full RMM/ITAM suite.
- Stack stays the monolith (Railway Python + Clerk + Supabase). Do not invent a new frontend framework or break business_id isolation.

════════════════════════════════════════
PART A — LAYOUT & INFORMATION DESIGN
════════════════════════════════════════

Goals (apply to BOTH /partner/ and /app/)
1. First viewport of each major view = one clear job (not a dashboard collage). Brand/product hierarchy stays calm and MSP-competent.
2. One job per section: page title → one short sub → one primary panel → secondary notes inside panels.
3. Shared patterns only: .qc-panel / .deploy-panel / bordered .pane / .props-card / .biz-grid-table. No purple gradients, pill spam, multi-shadow stacks, or orphan text outside panels.
4. Tables: content-sized columns (auto layout). Compact cols (status, dates, counts, actions) hug content; one primary text col absorbs leftover width. No stretched % gaps on ultrawide. Horizontal scroll only when content truly overflows.
5. Nested nav where channels exist (e.g. Deployments → Agent / Intune / RMM in the left rail). Do not bury channel switches only as in-page pills on desktop.
6. Density: useful at 1280–1920 without huge whitespace; usable at ~375–768 without clipped actions.
7. Empty states: guided next action (Connect Intune, Deploy agent, mint join key) — never a blank void.
8. Copy: short, production, direct. No lecture walls. Page titles match nav labels (e.g. Agent Settings ≠ Deployments → Agent).

Audit & improve these surfaces

Partner console (/partner/)
- Accounts (biz grid): density, status, check-in, actions; Deploy account dialog clarity.
- Global Deployments: enroll-keys table density; Open/Revoke actions; verify vs mint story stays clear.
- Billing, Analytics (reports), Alerts, Settings, People, Licensing (admin): panel sectioning + table fit.
- Deploy dialog (account-scoped): join key mint, kits, Intune push ceremony — one composition, no clutter.

Business dashboard (/app/?tenant=…)
- Devices: KPI strip, call filters, ledger/table or empty connect cards, reporting trend, device detail — tighten hierarchy; selected row → detail must feel intentional.
- Deployments (nested Agent / Intune / RMM): stats strip relevance per channel; installer table always shows Windows EXE + Win32 zip + launcher + Mac/Linux; Intune connect/sync; RMM CTA.
- Agent Settings: policy table readability; save/disabled states obvious.
- Settings: props-cards for business name, TZ, export, account — consistent spacing.
- Switch Account / Go back / People link: keep partner ↔ business handoff obvious.

Marketing (only if it blocks console trust)
- Do not redesign the marketing site unless a console CTA or /why narrative link is broken. Prefer console + deploy UX.

Deliverable for Part A
- Concrete CSS/HTML/JS layout fixes (list files).
- Before/after notes for the worst 3 screens.
- Screenshot or browser pass on Desktop (~1440) and Mobile (~390) for Devices + Deployments + Accounts + Global Deployments.

════════════════════════════════════════
PART B — FEATURE IMPROVEMENTS (leverage backlog)
════════════════════════════════════════

Implement or harden the highest-leverage items that fit the current monolith. Prefer productized self-serve over new ops work.

Priority order (from docs-architecture-design.md §19.3)
1. Production connectors
   - Intune: create/connect/sync/push paths reliable; errors actionable; business-scoped tokens.
   - Agent: Windows EXE served from host (/download/GlowOpsAgent.exe); Deployments list never hides Windows rows.
   - RMM: clear keyed script path from partner Deploy → business Deployments → RMM.
2. Self-serve reporting
   - Business Devices reporting pane: clearer keep/repair/recycle signal and trend.
   - Partner Analytics: portfolio + per-business report actions that feel board-ready (export/print), watermark rules respected on trial.
   - Stretch: scheduled or “copy for QBR” export affordance without building a new service.
3. Partner enablement inside product
   - Empty/demo paths that showcase sample decisions without fake seed devices mixed into real fleets.
   - Short “what to do next” on Accounts when a business has 0 devices / no Intune / no agent.
4. Instrumentation hooks (lightweight)
   - Where easy, ensure key actions are identifiable in UI state or network (connect, sync, deploy open, report open) so later telemetry can attach — do not build a full analytics pipeline unless already started.
5. Explicit non-goals (do NOT build)
   - Remote arbitrary agent scripting / full RMM parity
   - Calendar-only refresh tools
   - Supabase Auth for partners
   - New microservice or React rewrite

For each feature you touch: name surface (/partner, /app, agent, MCP), business_id boundary, and owning module (server.py / intune_graph.py / static app).

════════════════════════════════════════
PART C — REGRESSION GATES (must stay green)
════════════════════════════════════════

Auth & tenancy
- Clerk partner session still gates /api/partner/*.
- Opening a business keeps business_id isolation; no cross-tenant device bleed.
- Demo console vs live console still distinguishable; seed/sample devices must not reappear in real fleets.

Partner
- Accounts list loads; open business → /app/ with correct tenant.
- Deploy account: mint key, download pack links, Intune push entry.
- Global Deployments: list keys, Open, Revoke.
- Billing paywall/trial copy still coherent; checkout/portal links not broken.
- People / Settings / Alerts / Analytics views still open.

Business /app/
- Devices: filter by call, select row, open record, back to fleet.
- Deployments nested nav: Agent / Intune / RMM switch panes; Windows agent download when published.
- Intune Connect + Sync still work when connected; errors readable.
- Agent Settings: policy load/save (or honest disabled/default state).
- Settings + Switch Account + Go back to partner.

Agent / downloads
- GET /api/downloads reflects windowsExe/win32Zip when EXE present.
- /download/GlowOpsAgent.exe, launcher, Mac/Linux scripts respond (404 only if truly missing).
- Docker/build still fetches agent release from VERSION (fetch_agent_release.py) — do not reintroduce GitHub redirect for the EXE.

Platform
- GET /api/health still ok with clerk + supabase.
- No secrets committed; no RLS bypass without membership checks.

════════════════════════════════════════
PART D — EXECUTION RULES
════════════════════════════════════════

1. Explore first: grep/read current partner.html, index.html, quiet-command.css, partner.css, app.js, partner.js, docs-architecture-design.md §19.
2. Prefer improving existing patterns over new design systems.
3. Ship in small vertical slices: layout fix OR feature harden, with regression check after each slice.
4. Bump ?v= cache on touched static assets; commit with clear why; push only if the repo’s normal deploy path expects it.
5. End with a short scorecard:

| Area | Improved | Regressions | Follow-ups |
| Partner Accounts | … | … | … |
| Global Deployments | … | … | … |
| Business Devices | … | … | … |
| Deployments (Agent/Intune/RMM) | … | … | … |
| Agent Settings | … | … | … |
| Reporting | … | … | … |
| Connectors / downloads | … | … | … |

If blocked (missing EXE on host, Intune tenant consent, Stripe test mode), document the blocker and the next exact step — do not fake green.
```

---

## How to use

| Mode | What to say |
| --- | --- |
| Full pass | Paste the whole prompt |
| Layout only | “Run Part A + Part C only” |
| Features only | “Run Part B + Part C only” |
| One surface | “Part A+C for business Devices + Deployments only” |

## Architecture anchors (do not contradict)

| Doc section | Constraint |
| --- | --- |
| §2 | One stack; Clerk humans; Supabase data; `business_id` isolation |
| §6.4 | `/app/` is not the production tenancy boundary — partner-scoped access for real features |
| §16 / §19.3 | No RMM parity, no arbitrary remote scripts, no Supabase Auth |
| §19.1–19.2 | Keep/repair/recycle + self-serve Connect→Deploy→Score→Report |
| `docs-ui-styling-prompt.md` | Panel sectioning + calm MSP tone |
