"""Stripe device quantity, off the check-in path.

Runs a few times an hour. Calls Stripe only when the number of devices on a
partner's books changed since the last successful sync.

Partner-level only: counts enrolled devices across all of the partner's
businesses, then sets the device line to billable overage (enrolled minus
the platform include). No per-business seat pool or allocation.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

_counts: dict[str, int] = {}
_loaded = False


def _remember(conn, partner_id: str, count: int) -> None:
    _counts[partner_id] = count
    now = datetime.now(timezone.utc).isoformat()
    try:
        conn.execute(
            """
            INSERT INTO billing_device_counts (partner_id, device_count, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT (partner_id) DO UPDATE SET
              device_count = excluded.device_count,
              updated_at = excluded.updated_at
            """,
            (partner_id, count, now),
        )
    except Exception as exc:
        print(f"billing count remember failed: {exc}", flush=True)


def _load(conn) -> None:
    global _loaded
    if _loaded:
        return
    _loaded = True
    try:
        for row in conn.execute("SELECT partner_id, device_count FROM billing_device_counts").fetchall():
            _counts[str(row["partner_id"])] = int(row["device_count"])
    except Exception as exc:
        print(f"billing count load skipped: {exc}", flush=True)


def sync_once(conn) -> int:
    from billing import (
        Billing,
        StripeClient,
        billable_device_count,
        device_count,
        partner_license,
        stripe_key,
    )
    from partners import list_partner_businesses

    if not stripe_key():
        return 0
    _load(conn)
    rows = conn.execute("SELECT id, email FROM partners WHERE active = true").fetchall()
    bill = Billing(StripeClient(stripe_key()))
    changed = 0
    for row in rows:
        partner_id = str(row["id"])
        email = str(row["email"] or "")
        businesses = list_partner_businesses(conn, partner_id)
        ids = [
            b["business_id"]
            for b in businesses
            if b.get("business_id") and b["business_id"] != "demo"
        ]
        if not ids or not email:
            continue
        count = device_count(conn, ids)
        if _counts.get(partner_id) == count:
            continue
        if partner_license(conn, partner_id) == "free":
            _remember(conn, partner_id, count)
            continue
        summary: dict[str, Any] = bill.summary(email, len(ids), count)
        if summary.get("linked"):
            sub_id = str(summary["subscriptionId"])
            try:
                bill.ensure_platform(sub_id)
            except Exception as exc:
                print(f"billing platform ensure failed: {exc}", flush=True)
            status = str(summary.get("status") or "")
            billable = billable_device_count(count, status=status, license_mode="stripe")
            bill.set_devices(sub_id, billable, status == "trialing")
        _remember(conn, partner_id, count)
        changed += 1
    return changed
