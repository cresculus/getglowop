"""GLOW Score — ported from Go Live Device Lifecycle Advisor (Phase 0)."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

GHOST_CHECKIN_DAYS = 90
DEFAULT_REFRESH_POLICY_YEARS = 3
# Carbon already manufactured into a device on the books.
# Laptop: Ferreira et al. 2025, 218.7 kg, rounded.
# Desktop: family estimate used when the record is classed as a desktop.
DEFAULT_LAPTOP_MFG_KG = 219.0
DESKTOP_MFG_KG = 320.0
# Avoid counts purchases, not kilograms. A device counts once enrollment
# age reaches the refresh calendar and the call is still keep or repair.
AVOID_MIN_AGE_YEARS = DEFAULT_REFRESH_POLICY_YEARS
AVOID_CALLS = ("keep", "repair")

PERSONA_KEEP_YEARS = {
    "default": 5.0,
    "kiosk": 6.0,
    "clinical": 4.0,
    "finance": 4.0,
    "knowledge": 5.0,
}


def _parse_dt(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        dt = value
    else:
        raw = str(value).strip()
        if not raw:
            return None
        raw = raw.replace("Z", "+00:00")
        try:
            dt = datetime.fromisoformat(raw)
        except ValueError:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _years_between(a: datetime, b: datetime) -> float:
    return (b - a).total_seconds() / (365.25 * 24 * 3600)


def _days_between(a: datetime, b: datetime) -> float:
    return (b - a).total_seconds() / (24 * 3600)


def _clamp(n: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, n))


# Relative weights. A missing fact is dropped and the rest are reweighted.
# Carbon stays on GLOW OP. It is the same number for every laptop, so it
# does not belong in a per-device fitness score.
_SCORE_WEIGHTS = {
    "age": 34,
    "health": 28,
    "check_in": 20,
    "warranty": 9,
    "compliance": 9,
}


def _age_points(age_years: float, keep_years: float) -> float:
    """100 when new, 70 at the end of the keep window, then down toward 0."""
    if keep_years <= 0:
        return 70.0
    ratio = age_years / keep_years
    if ratio <= 1:
        return 100 - ratio * 30
    over = (ratio - 1) / 0.6
    return _clamp(70 - over * 50, 0, 100)


def _check_in_points(days: float) -> float:
    if days >= GHOST_CHECKIN_DAYS:
        return 0.0
    if days <= 14:
        return 100.0
    span = GHOST_CHECKIN_DAYS - 14
    return _clamp(100 - ((days - 14) / span) * 100, 0, 100)


def _compliance_points(raw: Any) -> float | None:
    state = str(raw or "").strip().lower()
    if not state or state in {"unknown", "unavailable", "notavailable", "none", "n/a"}:
        return None
    if "noncompliant" in state or "non-compliant" in state or state == "error":
        return 0.0
    if "conflict" in state:
        return 40.0
    if "grace" in state:
        return 70.0
    if "compliant" in state:
        return 100.0
    return None


def _english_list(items: list[str]) -> str:
    if not items:
        return ""
    if len(items) == 1:
        return items[0]
    if len(items) == 2:
        return f"{items[0]} and {items[1]}"
    return ", ".join(items[:-1]) + ", and " + items[-1]


def _normalize_persona(raw: str | None) -> str:
    if not raw:
        return "default"
    key = str(raw).strip().lower()
    return key if key in PERSONA_KEEP_YEARS else "default"


def _infer_class(model: str | None, manufacturer: str | None, hint: str | None) -> str:
    if hint in ("laptop", "desktop", "tablet", "unknown"):
        return hint  # type: ignore[return-value]
    blob = f"{manufacturer or ''} {model or ''}".lower()
    if any(x in blob for x in ("optiplex", "thinkcentre", "prodesk", "elite desk", "desktop", "tower")):
        return "desktop"
    if any(x in blob for x in ("ipad", "surface go", "tablet")):
        return "tablet"
    return "laptop"


# Manufacturing spend of the one part a repair still buys: (kg CO2e, US gallons).
# Carbon is the module, not a slice of the whole machine.
#   Battery 8 kg: Framework Laptop 2022 LCA, battery module 8.46 kg.
#     UBA Texte 52/2016 measured a 55 Wh notebook pack at 3.5 kg (NMC) to 6.0 kg (LCO).
#   Memory 18 kg: Framework RAM module 18.44 kg.
#   Storage 16 kg: Framework storage module 16.28 kg.
#   Laptop display 36 kg: Framework display 36.20 kg, almost all of it the panel.
#   Mainboard 27 kg: Framework mainboard 26.57 kg, processor included.
#   Cover 9 kg, keyboard 4 kg, trackpad 2 kg: the same Framework module results.
# Water uses the published machine totals (50,000 gal laptop, 80,000 gal desktop
# with a monitor). Chip fabrication and the display carry that water. A battery
# does not: its process water is about a liter a cell, so the pack is priced at
# 500 gallons for the materials, not for wafer rinsing.
# A desktop monitor is the extra 30,000 gallons between the two published totals.
PART_SPEND = {
    "laptop": {
        "battery": (8.0, 500.0),
        "ram": (18.0, 6_000.0),
        "storage": (16.0, 4_000.0),
        "screen": (36.0, 18_000.0),
        "motherboard": (27.0, 14_000.0),
        "cpu": (12.0, 6_000.0),
        "case": (9.0, 800.0),
        "keyboard": (4.0, 300.0),
        "trackpad": (2.0, 200.0),
        "charger": (8.0, 1_200.0),
    },
    "desktop": {
        "battery": (1.0, 50.0),
        "ram": (18.0, 6_000.0),
        "storage": (16.0, 4_000.0),
        "screen": (90.0, 30_000.0),
        "motherboard": (40.0, 18_000.0),
        "cpu": (15.0, 8_000.0),
        "case": (12.0, 1_000.0),
        "keyboard": (4.0, 300.0),
        "trackpad": (0.0, 0.0),
        "charger": (6.0, 1_000.0),
    },
}

_PART_WORDS = (
    ("motherboard", ("motherboard", "logic board", "mainboard")),
    ("cpu", ("cpu", "processor")),
    ("screen", ("screen", "display", "lcd", "panel")),
    ("keyboard", ("keyboard",)),
    ("trackpad", ("trackpad", "touchpad", "mousepad")),
    ("ram", (" ram", "memory")),
    ("storage", ("ssd", "hdd", "disk", "storage")),
    ("charger", ("charger", "adapter", "power brick")),
    ("case", ("chassis", "enclosure", "case")),
    ("battery", ("battery",)),
)


def _is_desktop(device_class: str, device_kg: float = 0) -> bool:
    kind = (device_class or "").strip().lower()
    if kind == "desktop":
        return True
    if kind in ("laptop", "tablet"):
        return False
    return float(device_kg or 0) >= 300


def _part_for(call: str, rationale: str, device_class: str = "") -> str | None:
    text = f" {rationale or ''}".lower()
    for part, words in _PART_WORDS:
        if any(word in text for word in words):
            return part
    if call == "repair":
        return "storage" if _is_desktop(device_class) else "battery"
    if call == "redeploy":
        return "storage"
    return None


def part_spend(call: str, rationale: str = "", device_class: str = "", device_kg: float = 0) -> tuple[float, float]:
    """CO2e kg and gallons still manufactured for the one part the call buys."""
    part = _part_for(call, rationale, device_class)
    if not part:
        return 0.0, 0.0
    family = "desktop" if _is_desktop(device_class, device_kg) else "laptop"
    kg, gallons = PART_SPEND[family].get(part, (0.0, 0.0))
    return float(kg), float(gallons)


def glow_next_kg(call: str, device_kg: float, rationale: str = "", device_class: str = "") -> float:
    """CO2e still to manufacture if the call is followed.

    Keeping adds nothing: the device's manufacturing is already spent.
    A part repair adds only that part. Replacing the device adds a whole new one.
    """
    device_kg = max(0.0, float(device_kg or 0))
    call = (call or "keep").lower()
    if device_kg == 0 or call in ("keep", "ghost"):
        return 0.0
    if call in ("refresh", "recycle"):
        return device_kg
    still, _gallons = part_spend(call, rationale, device_class, device_kg)
    return min(device_kg, still)


# Carbon and water of a new machine you do not buy.
# These are not the on-the-books factors above: a kept laptop avoids 300 kg
# here, while the device record stores 219 kg already manufactured.
LAPTOP_KG = 300.0
DESKTOP_KG = 320.0
LAPTOP_GALLONS = 50_000.0
DESKTOP_GALLONS = 80_000.0


def _published_machine(device_class: str, device_kg: float) -> tuple[float, float]:
    if _is_desktop(device_class, device_kg):
        return DESKTOP_KG, DESKTOP_GALLONS
    return LAPTOP_KG, LAPTOP_GALLONS


def glow_op(call: str, device_kg: float, rationale: str = "", device_class: str = "") -> tuple[float, float]:
    """CO2e kg and gallons saved after the call is applied.

    The full new machine is the spend you avoid. The part the call still
    replaces is priced on its own, carbon and water separately. Water does
    not follow the carbon ratio: a battery is not a share of the chip rinse.
    A missing device has not saved anything yet.
    """
    device_kg = max(0.0, float(device_kg or 0))
    call = (call or "keep").lower()
    if device_kg <= 0 or call == "ghost":
        return 0.0, 0.0
    baseline_kg, baseline_gal = _published_machine(device_class, device_kg)
    if call == "keep":
        return baseline_kg, baseline_gal
    if call in ("refresh", "recycle"):
        return 0.0, 0.0
    still_kg, still_gal = part_spend(call, rationale, device_class, device_kg)
    saved_kg = max(0.0, baseline_kg - min(baseline_kg, still_kg))
    saved_gal = max(0.0, baseline_gal - min(baseline_gal, still_gal))
    return saved_kg, saved_gal


def fleet_impact(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Fleet totals, plus the variables that produce CO2 used and Avoid.

    CO2 used is the sum of each device's stored manufacturing factor.
    Avoid is a purchase count: enrollment age at least AVOID_MIN_AGE_YEARS
    and the call still in AVOID_CALLS.
    """
    by_call = {"keep": 0, "repair": 0, "redeploy": 0, "refresh": 0, "recycle": 0, "ghost": 0}
    mfg = 0.0
    op_kg = 0.0
    op_gal = 0.0
    avoidable = 0
    glow_sum = 0
    glow_n = 0
    classes: dict[tuple[str, float], int] = {}
    age_min: float | None = None
    age_max: float | None = None
    enrolled_past_refresh = 0
    for device in rows:
        call = str(device.get("call_label") or device.get("call") or "keep").lower()
        by_call[call] = by_call.get(call, 0) + 1
        kg = float(device.get("mfg_kg") or 0)
        mfg += kg
        kind = str(device.get("device_class") or "laptop").strip().lower() or "laptop"
        kg_each = round(kg, 1)
        classes[(kind, kg_each)] = classes.get((kind, kg_each), 0) + 1
        saved, gallons = glow_op(call, kg, device.get("rationale") or "", device.get("device_class") or "")
        op_kg += saved
        op_gal += gallons
        if device.get("glow_score") is not None:
            glow_sum += int(device.get("glow_score"))
            glow_n += 1
        age = device.get("age_years")
        if age is None or age == "":
            continue
        age_f = float(age)
        age_min = age_f if age_min is None else min(age_min, age_f)
        age_max = age_f if age_max is None else max(age_max, age_f)
        if age_f >= AVOID_MIN_AGE_YEARS:
            enrolled_past_refresh += 1
            if call in AVOID_CALLS:
                avoidable += 1
    lines = [
        {
            "deviceClass": kind,
            "kgEach": kg_each,
            "count": count,
            "kgTotal": round(kg_each * count),
        }
        for (kind, kg_each), count in sorted(classes.items())
    ]
    count = len(rows)
    return {
        "deviceCount": count,
        "byCall": by_call,
        "manufacturingKgOnBooks": round(mfg),
        "glowOpKg": round(op_kg),
        "glowOpGallons": round(op_gal),
        "glowNextKg": round(op_kg),
        "avoidablePurchasesIfExtended": avoidable,
        "ghostCount": by_call.get("ghost", 0),
        "repairBeforeReplaceCount": by_call.get("repair", 0),
        "avgGlowScore": round(glow_sum / glow_n) if glow_n else None,
        "co2Used": {
            "totalKg": round(mfg),
            "laptopKgEach": DEFAULT_LAPTOP_MFG_KG,
            "desktopKgEach": DESKTOP_MFG_KG,
            "lines": lines,
        },
        "avoid": {
            "count": avoidable,
            "minAgeYears": AVOID_MIN_AGE_YEARS,
            "calls": list(AVOID_CALLS),
            "devicesAtLeastMinAge": enrolled_past_refresh,
            "ageYearsMin": None if age_min is None else round(age_min, 1),
            "ageYearsMax": None if age_max is None else round(age_max, 1),
        },
    }


def _match_factor(model: str | None, device_class: str) -> dict[str, Any]:
    kg = DESKTOP_MFG_KG if device_class == "desktop" else DEFAULT_LAPTOP_MFG_KG
    label = model or ("Desktop-class device" if device_class == "desktop" else "Laptop-class device")
    return {
        "label": label,
        "manufacturingKgCo2e": kg,
        "confidence": "fallback",
        "source": "GlowOps Phase 0 family estimate (Ferreira-style laptop ~219 kg)",
        "year": 2025,
    }


def decide_device(inp: dict[str, Any], *, now: datetime | None = None, refresh_policy_years: float = DEFAULT_REFRESH_POLICY_YEARS) -> dict[str, Any]:
    now = now or datetime.now(timezone.utc)
    persona_key = _normalize_persona(inp.get("persona"))
    persona_keep = PERSONA_KEEP_YEARS[persona_key]
    device_class = _infer_class(inp.get("model"), inp.get("manufacturer"), inp.get("deviceClass"))
    factor = _match_factor(inp.get("model"), device_class)

    enrolled = _parse_dt(inp.get("enrolledDateTime"))
    last_sync = _parse_dt(inp.get("lastSyncDateTime"))
    age_years = _years_between(enrolled, now) if enrolled else None
    check_in_days = _days_between(last_sync, now) if last_sync else None
    battery = inp.get("batteryHealthPercent")
    if battery is not None:
        try:
            battery = float(battery)
        except (TypeError, ValueError):
            battery = None

    notes = f"{inp.get('healthNotes') or ''} {inp.get('model') or ''}".lower()
    within_persona = True if age_years is None else age_years < persona_keep
    calendar_would = age_years is not None and age_years >= refresh_policy_years

    board_failed = any(x in notes for x in ("board", "motherboard", "logic board", "no boot", "dead"))
    disk_failing = any(x in notes for x in ("disk", "ssd", "hdd", "storage fail", "failing disk", "predictive failure"))
    os_blocked = any(x in notes for x in ("cannot take", "unsupported os", "windows 10 eol"))

    if check_in_days is not None and check_in_days >= GHOST_CHECKIN_DAYS:
        call = "ghost"
        rationale = f"Last check-in {round(check_in_days)} days ago. Find it before buying a replacement — ghost hardware is a security and spend problem."
    elif board_failed or (age_years is not None and age_years >= 8) or os_blocked:
        call = "recycle"
        if board_failed:
            rationale = "Hardware failure looks chassis-level. Recycle or remarket — this is the refresh the policy was for."
        elif os_blocked:
            rationale = "Device cannot take the current OS baseline. Refresh or certified recycle."
        else:
            rationale = f"About {age_years:.1f} years in service. Manufacturing is already spent; schedule certified recycle / remarket."
    elif disk_failing and (battery is None or battery >= 60):
        call = "redeploy"
        rationale = "Storage looks like the failure, not the chassis. Redeploy after SSD repair when the device is otherwise sound."
    elif battery is not None and battery < 70 and (age_years is None or age_years < 8):
        call = "repair"
        rationale = f"Battery health {battery}%. Repair the battery before buying a new laptop to celebrate a calendar."
    elif age_years is not None and age_years >= persona_keep and (battery is None or battery < 80):
        call = "refresh"
        rationale = f"Past the {persona_keep:.0f}-year {persona_key} keep window ({age_years:.1f} yrs) with limited health headroom. Plan a controlled refresh."
    elif (not within_persona) and calendar_would:
        call = "refresh"
        rationale = f"Outside the {persona_keep:.0f}-year persona window. Align purchase with real health, not only the {refresh_policy_years:.0f}-year calendar."
    else:
        call = "keep"
        if battery is not None and battery >= 80:
            rationale = f"Keep. Health {battery}% and still inside the {persona_keep:.0f}-year {persona_key} window. Tune power policy; the calendar is early."
        else:
            rationale = f"Keep and optimize. Inside the {persona_keep:.0f}-year {persona_key} window. Extend use before manufacturing another device."

    parts: dict[str, float] = {}
    used: list[str] = []
    if age_years is not None:
        parts["age"] = _age_points(age_years, persona_keep)
        used.append(f"age ({age_years:.1f} years of a {persona_keep:.0f}-year keep window)")
    if battery is not None:
        parts["health"] = _clamp(battery, 0, 100)
        used.append(f"battery health {battery:g}%")
    if check_in_days is not None:
        parts["check_in"] = _check_in_points(check_in_days)
        shown_days = round(check_in_days)
        if shown_days <= 0:
            used.append("a check-in today")
        else:
            used.append(f"a check-in {shown_days} days ago")
    warranty_end = _parse_dt(inp.get("warrantyEndDate"))
    if warranty_end is not None:
        active = warranty_end > now
        parts["warranty"] = 100.0 if active else 25.0
        used.append("an active warranty" if active else "an ended warranty")
    compliance_points = _compliance_points(inp.get("complianceState"))
    if compliance_points is not None:
        parts["compliance"] = compliance_points
        if compliance_points >= 100:
            used.append("a clear compliance state")
        elif compliance_points <= 0:
            used.append("a failing compliance state")
        else:
            used.append("a mixed compliance state")

    weight = sum(_SCORE_WEIGHTS[name] for name in parts)
    glow: int | None
    if weight <= 0:
        glow = None
        score_note = "Not enough reported facts to score this device."
    else:
        raw = sum(parts[name] * _SCORE_WEIGHTS[name] for name in parts) / weight
        uncapped = int(round(_clamp(raw, 0, 100)))
        glow = uncapped
        held = False
        if check_in_days is not None and check_in_days >= GHOST_CHECKIN_DAYS and glow > 39:
            glow = 39
            held = True
        if held and check_in_days is not None:
            score_note = (
                f"The reported facts average {uncapped}. "
                f"Held at 39 because the last check-in was {round(check_in_days)} days ago."
            )
        else:
            score_note = f"{glow} comes from {_english_list(used)}."
        left: list[str] = []
        if "health" not in parts:
            if device_class == "desktop":
                left.append("battery (this desktop has none)")
            elif device_class in ("laptop", "tablet"):
                left.append("battery (not reported)")
        if "warranty" not in parts:
            left.append("warranty (not reported)")
        if "compliance" not in parts:
            left.append("compliance (not reported)")
        if "age" not in parts:
            left.append("age (not reported)")
        if "check_in" not in parts:
            left.append("check-in (not reported)")
        if left:
            score_note += f" Left out: {_english_list(left)}."

    return {
        "call": call,
        "rationale": rationale,
        "glowScore": glow,
        "scoreNote": score_note,
        "ageYears": None if age_years is None else round(age_years, 1),
        "checkInDaysAgo": None if check_in_days is None else round(check_in_days),
        "withinPersonaWindow": within_persona,
        "personaKey": persona_key,
        "personaKeepYears": persona_keep,
        "factor": factor,
        "calendarWouldRefresh": calendar_would,
    }
