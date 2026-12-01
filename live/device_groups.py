"""Logical device groups for one business.

A group is a name and a set of device ids. It is not an Intune group and it
does not run anything. Membership is many-to-many: a device can sit in Pilot
and in Laptops at the same time.

Tables come from supabase/migrations/..._05_device_groups.sql. Until that file
is applied, reads return an empty list and writes raise StoreNotReady.
"""
from __future__ import annotations

import secrets
import time
from typing import Any

from score import glow_op

from db import fleet_summary, get_tenant, list_devices

MAX_NAME_CHARS = 40
MAX_GROUPS = 40

_ready = False
_checked_at = 0.0


class StoreNotReady(Exception):
    """Migration 05 has not been applied to this database."""


class GroupError(Exception):
    def __init__(self, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.status = status


def store_ready(conn) -> bool:
    """True once both group tables exist. A miss is rechecked after a minute."""
    global _ready, _checked_at
    if _ready:
        return True
    now = time.monotonic()
    if _checked_at and now - _checked_at < 60:
        return False
    _checked_at = now
    try:
        row = conn.execute_native(
            """
            select to_regclass('public.device_groups') is not null as groups,
                   to_regclass('public.device_group_members') is not null as members
            """
        ).fetchone()
        _ready = bool(row and row["groups"] and row["members"])
    except Exception as exc:
        print(f"device group store check failed: {exc}", flush=True)
        _ready = False
    return _ready


def _require_store(conn) -> None:
    if not store_ready(conn):
        raise StoreNotReady("device group tables are missing - apply migration 05")


def clean_name(raw: Any) -> str:
    name = " ".join(str(raw or "").split())
    if not name:
        raise GroupError("Name the group.")
    if len(name) > MAX_NAME_CHARS:
        raise GroupError(f"Group name is over {MAX_NAME_CHARS} characters.")
    if any(ord(ch) < 32 for ch in name):
        raise GroupError("Group name has invalid characters.")
    return name


def _device_ids(conn, business_id: str) -> set[str]:
    return {str(row.get("id")) for row in list_devices(conn, business_id) if row.get("id")}


def list_groups(conn, business_id: str) -> list[dict[str, Any]]:
    """Groups for this business, each with the device ids that are still in the fleet."""
    if not store_ready(conn):
        return []
    groups = conn.execute_native(
        """
        select id, name
        from public.device_groups
        where business_id = %s
        order by lower(name), id
        """,
        (business_id,),
    ).fetchall()
    if not groups:
        return []
    live = _device_ids(conn, business_id)
    members = conn.execute_native(
        """
        select group_id, device_id
        from public.device_group_members
        where business_id = %s
        order by device_id
        """,
        (business_id,),
    ).fetchall()
    by_group: dict[str, list[str]] = {}
    for row in members:
        device_id = str(row["device_id"])
        if device_id not in live:
            continue
        by_group.setdefault(row["group_id"], []).append(device_id)
    return [
        {"id": row["id"], "name": row["name"], "deviceIds": by_group.get(row["id"], [])}
        for row in groups
    ]


def list_view(conn, business_id: str, can_write: bool) -> dict[str, Any]:
    ready = store_ready(conn)
    groups = list_groups(conn, business_id) if ready else []
    return {
        "businessId": business_id,
        "storageReady": ready,
        "canWrite": bool(can_write and ready),
        "groups": groups,
    }


def _group_in_business(conn, business_id: str, group_id: str) -> dict[str, Any]:
    row = conn.execute_native(
        "select id, name from public.device_groups where id = %s and business_id = %s",
        (group_id, business_id),
    ).fetchone()
    if not row:
        raise GroupError("That group is not in this business.", 404)
    return row


def create_group(conn, business_id: str, name: Any) -> dict[str, Any]:
    _require_store(conn)
    name = clean_name(name)
    taken = conn.execute_native(
        "select id from public.device_groups where business_id = %s and lower(name) = lower(%s)",
        (business_id, name),
    ).fetchone()
    if taken:
        raise GroupError("A group with that name already exists.", 409)
    count = conn.execute_native(
        "select count(*) as n from public.device_groups where business_id = %s",
        (business_id,),
    ).fetchone()
    if int((count or {}).get("n") or 0) >= MAX_GROUPS:
        raise GroupError(f"{MAX_GROUPS} groups already exist. Delete one first.", 409)
    group_id = "grp_" + secrets.token_hex(8)
    conn.execute_native(
        "insert into public.device_groups (id, business_id, name) values (%s, %s, %s)",
        (group_id, business_id, name),
    )
    return {"id": group_id, "name": name, "deviceIds": []}


def rename_group(conn, business_id: str, group_id: Any, name: Any) -> dict[str, Any]:
    _require_store(conn)
    group_id = str(group_id or "").strip()
    _group_in_business(conn, business_id, group_id)
    name = clean_name(name)
    taken = conn.execute_native(
        """
        select id from public.device_groups
        where business_id = %s and lower(name) = lower(%s) and id <> %s
        """,
        (business_id, name, group_id),
    ).fetchone()
    if taken:
        raise GroupError("A group with that name already exists.", 409)
    conn.execute_native(
        "update public.device_groups set name = %s where id = %s and business_id = %s",
        (name, group_id, business_id),
    )
    return {"id": group_id, "name": name}


def delete_group(conn, business_id: str, group_id: Any) -> bool:
    _require_store(conn)
    group_id = str(group_id or "").strip()
    result = conn.execute_native(
        "delete from public.device_groups where id = %s and business_id = %s",
        (group_id, business_id),
    )
    return result.rowcount > 0


def set_member(conn, business_id: str, group_id: Any, device_id: Any, present: bool) -> None:
    """Add or remove one device. The device must already be in this business."""
    _require_store(conn)
    group_id = str(group_id or "").strip()
    device_id = str(device_id or "").strip()
    if not device_id:
        raise GroupError("Pick a device.")
    _group_in_business(conn, business_id, group_id)
    if device_id not in _device_ids(conn, business_id):
        raise GroupError("That device is not in this business.", 404)
    if present:
        conn.execute_native(
            """
            insert into public.device_group_members (group_id, device_id, business_id)
            values (%s, %s, %s)
            on conflict do nothing
            """,
            (group_id, device_id, business_id),
        )
    else:
        conn.execute_native(
            """
            delete from public.device_group_members
            where group_id = %s and device_id = %s and business_id = %s
            """,
            (group_id, device_id, business_id),
        )


def members_or_all(conn, business_id: str, group_id: str | None) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    """Fleet rows for one group, or every device when group_id is empty.

    Returns (rows, group). group is None for the whole fleet.
    """
    rows = list_devices(conn, business_id)
    if not group_id or group_id == "all":
        return rows, None
    if not store_ready(conn):
        raise StoreNotReady("device group tables are missing - apply migration 05")
    group = _group_in_business(conn, business_id, group_id)
    wanted = {
        str(row["device_id"])
        for row in conn.execute_native(
            "select device_id from public.device_group_members where group_id = %s and business_id = %s",
            (group_id, business_id),
        ).fetchall()
    }
    kept = [row for row in rows if str(row.get("id")) in wanted]
    return kept, {"id": group["id"], "name": group["name"]}


def process_rows(
    rows: list[dict[str, Any]],
    *,
    business_id: str,
    business_name: str | None,
    group: dict[str, Any] | None,
) -> dict[str, Any]:
    """The same fleet totals, limited to the rows that were passed in."""
    by_call = {"keep": 0, "repair": 0, "redeploy": 0, "refresh": 0, "recycle": 0, "ghost": 0}
    mfg = 0.0
    op_kg = 0.0
    op_gal = 0.0
    avoidable = 0
    glow_sum = 0
    glow_n = 0
    attention: list[dict[str, Any]] = []
    for device in rows:
        call = device.get("call_label") or "keep"
        by_call[call] = by_call.get(call, 0) + 1
        kg = float(device.get("mfg_kg") or 0)
        mfg += kg
        saved, gallons = glow_op(call, kg, device.get("rationale") or "", device.get("device_class") or "")
        op_kg += saved
        op_gal += gallons
        if device.get("glow_score") is not None:
            glow_sum += int(device.get("glow_score"))
            glow_n += 1
        age = device.get("age_years")
        if age is not None and float(age) >= 3 and call in ("keep", "repair"):
            avoidable += 1
        if call in ("ghost", "repair", "recycle") and len(attention) < 25:
            attention.append(
                {
                    "id": device.get("id"),
                    "deviceName": device.get("device_name"),
                    "serialNumber": device.get("serial_number"),
                    "call": call,
                    "glowScore": device.get("glow_score"),
                    "rationale": device.get("rationale"),
                }
            )
    count = len(rows)
    return {
        "scope": "group" if group else "all",
        "groupId": group["id"] if group else None,
        "groupName": group["name"] if group else None,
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
        "attention": attention,
        "tenantId": business_id,
        "businessId": business_id,
        "businessName": business_name,
    }


def process_scope(conn, business_id: str, group_id: str | None) -> dict[str, Any]:
    """Processed totals for one group, or for every device in the business."""
    if group_id and group_id != "all":
        rows, group = members_or_all(conn, business_id, group_id)
        biz = get_tenant(conn, business_id)
        return process_rows(rows, business_id=business_id, business_name=biz.get("name"), group=group)
    summary = fleet_summary(conn, business_id)
    summary["scope"] = "all"
    summary["groupId"] = None
    summary["groupName"] = None
    summary["attention"] = [
        {
            "id": row.get("id"),
            "deviceName": row.get("device_name"),
            "serialNumber": row.get("serial_number"),
            "call": row.get("call_label"),
            "glowScore": row.get("glow_score"),
            "rationale": row.get("rationale"),
        }
        for row in list_devices(conn, business_id)
        if (row.get("call_label") or "") in ("ghost", "repair", "recycle")
    ][:25]
    return summary
