# UI styling QA prompt — GlowOps customer console

Paste this into Cursor (or any reviewer) when checking layout on **Devices, Deployments, Agent, Settings** (and partner Deploy / People if open).

---

## Prompt

```text
Review the GlowOps customer-level console UI (Devices, Deployments, Agent, Settings) for visual structure and tone.

Goals
- Friendly, smart, competent — calm MSP/IT product, not playful, not enterprise-gray sludge.
- Clear sectioning: every major block should read as a bordered panel (snapshot KPIs, device list, reporting, empty-state actions, Intune, agent policy, settings cards).
- One job per section; no floating orphan text outside panels.
- Borders + light surface separation (not heavy shadows, not purple gradients, not pill spam).
- Tables and action rows sit inside panels; notes/callouts are nested with their own light border.
- Mobile: panels still stack cleanly; nothing clipped; buttons stay tappable.

Check each page
1. Devices — stats pane, ledger (groups + table/empty + connect cards), reporting trend, selected-device detail.
2. Deployments — Agent packages panel vs Microsoft Intune panel.
3. Agent — policy panel.
4. Settings — each props-card (name, TZ, export, account).

Pass criteria
- Sections are visually distinct at a glance.
- Hierarchy: page title → panel title → content → secondary notes.
- Empty states feel guided (clear next action), not blank.
- Copy tone stays direct and professional.
- No regressions: deploy Intune flow, sync/connect buttons, KPI filters, device selection still work.

If something fails: fix CSS/markup for panel borders/spacing only — don’t redesign brand colors or invent a new layout system. Prefer the shared `.qc-panel` / `.deploy-panel` / bordered `.pane` / `.props-card` patterns already in quiet-command.css.
```

---

## Quick manual pass (human)

| Page | Look for |
| --- | --- |
| Devices | Bordered snapshot, list, reporting, detail |
| Deployments | Two panels (packages / Intune) |
| Agent | Policy in a panel |
| Settings | Each card bordered |
| Tone | Friendly · smart · competent |
