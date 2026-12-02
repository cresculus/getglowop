# Business structure — Augmatic Holdings → product LLCs

**Not legal, tax, or banking advice.** Confirm filings with a NY attorney / CPA before you form or transfer entities.  
**Updated:** 2026-12-02

Related: `docs-setup-log.md` (entity + Stripe notes), `docs-trademark-plan.md` (marks filed under Holdings).

---

## 1. What we want (end state)

**Augmatic Holdings LLC** is the parent. Each operating brand is its **own LLC**, owned by Holdings.

```text
Augmatic Holdings LLC  (NY)          ← parent / owner of subsidiaries
├── GLOWOps LLC  (or similar)        ← SaaS product, own EIN, bank, Stripe
├── [Next product] LLC               ← next business
└── …                                ← more brands as they earn it
```

- Holdings: ownership, capital allocation, shared brand umbrella (`augmaticholdings.com`), optional shared services.
- Each product LLC: its own customers, contracts, bank account, Stripe, risk, and P&L.
- You still control everything through ownership of Holdings (today: single-member; later: whatever ownership % you set).

---

## 2. What we have now (current state)

| Slot | Today |
| --- | --- |
| Legal entity | **Augmatic Holdings LLC** (NY single-member LLC) |
| EIN | One EIN — Holdings |
| Operating brand | **GLOWOps** (public product name) |
| DBA / assumed name for GLOWOps | **Not filed** (as of 2026-12-02) |
| Separate GLOWOps LLC | **No** |
| Site (product) | `https://getglowop.com` |
| Site (holdings) | `https://augmaticholdings.com/` |
| Stripe | Under **Augmatic Holdings LLC** (`acct_1UhhsbA1T7sDjMfA`) |
| Relay / ops banking | Holdings business account |
| Chase business card (in progress) | Apply as **Holdings** — legal name on formation/EIN; **no** DBA listed until filed |
| Trademarks (planned/filed) | Under Augmatic Holdings LLC — see `docs-trademark-plan.md` |

**How it works in practice:** one LLC does everything. GLOWOps is a product line under Holdings, not a separate company. Revenue, liability, Stripe, cards, and contracts all sit on Holdings.

```text
Augmatic Holdings LLC
└── operates GLOWOps (brand / product)   ← same EIN, same bank, same Stripe
```

That is fine for early stage. It is **not** the long-term multi-business shape.

---

## 3. Why move to subsidiaries later

| Benefit | Why it matters |
| --- | --- |
| Liability isolation | A claim against GLOWOps customers/product is less likely to drag a second product’s assets (if corporate formalities are respected). |
| Clean P&L and banking | Each LLC has its own bank, Stripe, cards, books — easy to see what each business makes. |
| Sell / partner / raise per brand | Investors or a buyer can deal with **GLOWOps LLC** without buying the whole holdings stack. |
| Holdco flexibility | Holdings can own many LLCs, lend between them, or hold IP — without every brand sharing one EIN. |
| Credit and underwriting clarity | Banks/cards classify the entity correctly (holdings vs SaaS) once ops entities exist. |

**What it does *not* automatically do:** erase personal guarantees on cards/loans, fix taxes by itself, or let a new LLC “take over” an old Stripe account (see §6).

---

## 4. Complexity (honest)

| Area | Effort | Notes |
| --- | --- | --- |
| Form GLOWOps LLC (NY) | Medium | Articles, registered agent, fees; get EIN. |
| Ownership by Holdings | Medium | Membership interest issued to **Augmatic Holdings LLC**, not to you personally (or transfer later). Docs must match. |
| Assumed name / DBA | Low–medium | Only needed while a brand runs **under** a different legal name. After GLOWOps LLC exists and uses its own name, DBA on Holdings for “GLOWOps” may be unnecessary. |
| Bank account per LLC | Low | New account; move operating cash carefully. |
| Stripe migration | **High** | New Stripe account for the new LLC. Catalog, subscriptions, and history do **not** copy. See `docs-setup-log.md` §18. |
| Contracts / ToS / privacy | Medium | Update party name to the operating LLC; keep Holdings only where it truly owns IP or is the contracting party. |
| Cards / vendors | Medium | New cards or authorized users; update billing profiles (Railway, Cloudflare, Clerk, etc.). |
| Tax / books | Medium | Separate books; CPA for consolidated vs separate returns and any transfer pricing / management fees. |
| Ongoing formalities | Ongoing | Separate bank accounts, no mixing personal/holdings/ops funds; document intercompany loans/fees. |

**Rule of thumb:** stay on one LLC until a second real business (or real liability/revenue) makes the split worth the Stripe + admin cost.

---

## 5. Path — phases

### Phase A — Now (single LLC)

**Goal:** Ship GLOWOps; keep paperwork consistent.

1. Operate everything under **Augmatic Holdings LLC**.
2. Public brand = GLOWOps; legal name everywhere money/legal matters = Holdings (+ “LLC” as on formation docs).
3. Optional but recommended in NY if you *market* heavily as GLOWOps without the LLC name: file a **NY assumed-name certificate** for GLOWOps under Holdings. Not done yet — do this before answering “Yes” to DBA on bank/card apps.
4. Chase / banks: legal name = Holdings; DBA = No until filed; classify Holdings as holding / management (e.g. NAICS **551112**) when describing the entity, or software only if the app forces an ops code and you are still single-entity SaaS — prefer accurate holdco classification for the Holdings card.
5. Stripe / Relay / domains stay on Holdings until Phase C.

### Phase B — Decide to split (triggers)

Split when **any** of these are true:

- Second product will take real customers or spend.
- GLOWOps revenue/liability is large enough that isolation matters.
- You want to sell, partner, or raise against GLOWOps alone.

### Phase C — Form GLOWOps LLC under Holdings

1. **Form** GLOWOps LLC (or exact chosen legal name) in NY (or chosen state) with counsel/formation service.
2. **EIN** for GLOWOps LLC.
3. **Ownership:** 100% membership interest owned by **Augmatic Holdings LLC** (operating agreement / membership ledger says so).
4. **Bank:** open GLOWOps LLC business account; fund from Holdings with a recorded contribution or loan.
5. **Books:** separate QuickBooks (or equivalent) file for the ops LLC.
6. **Do not** “rename” Holdings into GLOWOps — keep Holdings as parent.

### Phase D — Move operations onto GLOWOps LLC

Order matters; plan a cutover weekend.

1. **Legal pages:** terms, privacy, support — contracting party = GLOWOps LLC; update `getglowop.com`.
2. **Stripe:** create **new** Stripe account in GLOWOps LLC’s legal name + EIN. Recreate products/prices from `docs-setup-log.md`. Migrate customers/subscriptions carefully (new subs → cancel old at period end). Holdings Stripe stays for anything that remains on Holdings, or is closed when empty.
3. **Vendors:** Railway, Cloudflare, Clerk billing, domain renewals, email — move payment methods to the ops card/bank when the LLC owns the product spend.
4. **Business card:** GLOWOps LLC gets its own card if needed; Holdings card stays for holdco / shared / new ventures.
5. **Trademarks / IP:** decide with counsel whether marks stay owned by Holdings and **licensed** to GLOWOps LLC, or are assigned to the ops LLC. Document the license/assignment.
6. **Customers:** invoices and Checkout must show the correct legal entity after cutover.

### Phase E — Next businesses

For each new brand:

1. Form `[Brand] LLC`.
2. Issue ownership to Augmatic Holdings LLC.
3. Own bank + Stripe + ops stack from day one (cleaner than another later migration).
4. Holdings remains the umbrella; do not co-mingle product liability on one ops LLC.

```text
Timeline (conceptual)

Now ───────────────► First real second product / scale trigger ──► Ongoing
Phase A                 Phase B → C → D                           Phase E
Holdings runs           Spin out GLOWOps LLC                      New LLCs
GLOWOps brand           under Holdings                            under Holdings
```

---

## 6. Hard constraints (already learned)

- **Stripe does not transfer** to a new LLC. New entity ⇒ new Stripe account. Copy customers/cards where Stripe tools allow; **rebuild** catalog; replace subscriptions at period end so nobody is double-charged. Details: `docs-setup-log.md` §18.
- **EIN name** is the IRS legal name. Product/DBA names do not replace it on tax or many bank forms.
- **Personal guarantees** on Chase-style business cards usually stay personal even after you add LLCs — read the certs; notify Chase if the authorizing officer or entity changes.
- **Mixing funds** between Holdings and a subsidiary without paperwork weakens liability protection.

---

## 7. Cheat sheet

| Question | Answer |
| --- | --- |
| Who is the legal business today? | Augmatic Holdings LLC |
| Is GLOWOps its own company today? | No — brand/product under Holdings |
| Have we filed a DBA for GLOWOps? | No |
| Future shape? | Holdings owns GLOWOps LLC + other product LLCs |
| When to split? | Second business or meaningful GLOWOps scale/risk |
| Biggest migration pain? | Stripe + subscriptions + vendor billing |
| Card for Holdings right now? | Yes — legal name Holdings; no DBA until filed |

---

## 8. Open decisions (fill in when known)

| Decision | Status |
| --- | --- |
| Exact legal name of ops entity (`GLOWOps LLC` vs other) | TBD |
| NY assumed-name for GLOWOps under Holdings before spin-out | TBD (not filed) |
| IP: marks stay at Holdings + license vs assign to ops LLC | TBD |
| State of formation for future ops LLCs (all NY vs other) | Default NY unless counsel says otherwise |
| Management fee Holdings ↔ ops LLCs | TBD with CPA |
