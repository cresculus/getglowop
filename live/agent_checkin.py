"""Device check-in.

Join checks the enrollment password once and returns a device token.
A heartbeat updates last_seen_at on that one device. Inventory writes that
one device and scores it. Neither request stores a history row or calls Stripe.
"""
from __future__ import annotations

import hashlib
import secrets
import time
from typing import Any

import agent_policy
from db import record_ingest, upsert_device
from enrollment import key_open, renew_reporting, verify_for_report
from graph_map import map_managed_devices

HEARTBEAT_SECONDS = 15 * 60
INVENTORY_SECONDS = 6 * 3600
HEARTBEAT_SPREAD = 3 * 60
INVENTORY_SPREAD = 30 * 60

_ready = False
_missing_until = 0.0
_policy_cache: dict[str, tuple[float, dict[str, Any]]] = {}


class StoreNotReady(Exception):
    """Migration 10 has not been applied."""


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def mint_token() -> str:
    return secrets.token_urlsafe(32)


def interval_seconds(device_id: str, base: int, spread: int) -> int:
    """Stable per device, inside [base - spread, base + spread)."""
    digest = hashlib.sha256(device_id.encode("utf-8")).digest()
    offset = int.from_bytes(digest[:4], "big") % (spread * 2)
    return base - spread + offset


def schedule_for(device_id: str) -> dict[str, int]:
    return {
        "nextHeartbeatSeconds": interval_seconds(device_id, HEARTBEAT_SECONDS, HEARTBEAT_SPREAD),
        "nextInventorySeconds": interval_seconds(device_id, INVENTORY_SECONDS, INVENTORY_SPREAD),
    }


def store_ready(conn) -> bool:
    """True once the check-in tables and last_seen_at exist."""
    global _ready, _missing_until
    if _ready:
        return True
    now = time.monotonic()
    if _missing_until and now < _missing_until:
        return False
    try:
        row = conn.execute_native(
            """
            select to_regclass('public.device_tokens') is not null as tokens,
                   to_regclass('public.report_days') is not null as days,
                   exists (
                     select 1 from information_schema.columns
                     where table_schema = 'public'
                       and table_name = 'devices'
                       and column_name = 'last_seen_at'
                   ) as seen
            """
        ).fetchone()
    except Exception as exc:
        print(f"check-in store check failed: {exc}", flush=True)
        return False
    _ready = bool(row and row["tokens"] and row["days"] and row["seen"])
    if not _ready:
        _missing_until = now + 60
    return _ready


def require_store(conn) -> None:
    if not store_ready(conn):
        raise StoreNotReady("check-in tables are missing — apply migration 10")


def _token_row(conn, token: str):
    return conn.execute_native(
        """
        select t.device_id, t.business_id, e.partner_id, e.revoked_at, e.expires_at
        from public.device_tokens t
        join public.enrollment_keys e on e.id = t.enrollment_id
        where t.token_hash = %s
        """,
        (token_hash(token),),
    ).fetchone()


def lookup(conn, token: str) -> dict[str, str] | None:
    row = _token_row(conn, token)
    if not row or row["revoked_at"] or not key_open(row["expires_at"]):
        return None
    return {"device_id": str(row["device_id"]), "business_id": str(row["business_id"])}


def lookup_for_report(conn, token: str) -> dict[str, str] | None:
    """Reject an expired key. Billing may extend it once when the account is paid."""
    bound = lookup(conn, token)
    if bound:
        return bound
    row = _token_row(conn, token)
    if not row or row["revoked_at"]:
        return None
    if renew_reporting(conn, str(row["partner_id"])):
        return lookup(conn, token)
    return None


def save_token(conn, device_id: str, business_id: str, enrollment_id: str, token: str) -> None:
    conn.execute_native(
        """
        insert into public.device_tokens (device_id, business_id, enrollment_id, token_hash)
        values (%s, %s, %s, %s)
        on conflict (device_id) do update set
          business_id = excluded.business_id,
          enrollment_id = excluded.enrollment_id,
          token_hash = excluded.token_hash,
          created_at = now()
        """,
        (device_id, business_id, enrollment_id, token_hash(token)),
    )


def touch(conn, device_id: str, business_id: str, hostname: str) -> bool:
    """One update. The name changes only when the agent sent one."""
    host = (hostname or "")[:80]
    result = conn.execute_native(
        """
        update public.devices
        set last_seen_at = now(),
            last_sync_at = now(),
            device_name = case when %s <> '' then %s else device_name end
        where id = %s and business_id = %s
        """,
        (host, host, device_id, business_id),
    )
    return result.rowcount > 0


def bump_reported(conn, business_id: str) -> None:
    conn.execute_native(
        """
        insert into public.report_days (business_id, day, reported)
        values (%s, (now() at time zone 'utc')::date, 1)
        on conflict (business_id, day) do update
        set reported = public.report_days.reported + 1
        """,
        (business_id,),
    )


def _hostname(payload: dict[str, Any]) -> str:
    return str(payload.get("hostname") or "")[:80].strip()


def _mapped_devices(payload: dict[str, Any]) -> list[dict[str, Any]]:
    one = payload.get("device")
    if isinstance(one, dict):
        rows = map_managed_devices([one])
        if rows:
            return rows
    body = payload.get("devices")
    if body is None:
        body = payload.get("value") or payload.get("managedDevices")
    devices = map_managed_devices(body) if body is not None else []
    if not devices and (payload.get("deviceName") or payload.get("serialNumber")):
        devices = map_managed_devices([payload])
    return devices


def clear_policy_cache() -> None:
    _policy_cache.clear()


def _policy(conn, business_id: str) -> dict[str, Any]:
    now = time.monotonic()
    hit = _policy_cache.get(business_id)
    if hit and now - hit[0] < 60:
        return hit[1]
    reply: dict[str, Any] = {}
    try:
        reply = agent_policy.heartbeat_reply(conn, business_id, {}, [])
    except Exception as exc:
        print(f"agent policy on heartbeat failed: {exc}", flush=True)
    _policy_cache[business_id] = (now, reply)
    return reply


def _decision_body(saved: dict[str, Any], business_id: str, device_id: str) -> dict[str, Any]:
    decision = saved.get("decision") or {}
    return {
        "ok": True,
        "businessId": business_id,
        "deviceId": device_id,
        "ingested": 1,
        "call": decision.get("call"),
        "glowScore": decision.get("glowScore"),
        "results": [{"id": device_id, "decision": decision}],
        **schedule_for(device_id),
    }


def join(conn, payload: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    enrollment = verify_for_report(
        conn,
        join_key=str(payload.get("joinKey") or payload.get("key") or ""),
        join_password=str(payload.get("joinPassword") or payload.get("password") or ""),
        business_id=payload.get("businessId") or payload.get("tenantId"),
        record_use=True,
    )
    if not enrollment:
        return 401, {"error": "invalid, revoked, or expired join key"}
    devices = _mapped_devices(payload)
    if not devices:
        return 200, {
            "ok": True,
            "businessId": enrollment["businessId"],
            "expiresAt": enrollment["expiresAt"],
            "scope": enrollment["scope"],
            "label": enrollment["label"],
        }
    require_store(conn)
    from billing import trial_device_room

    existing_id = str(devices[0].get("id") or devices[0].get("deviceId") or "")
    room = trial_device_room(conn, enrollment["businessId"], existing_device_id=existing_id)
    if not room.get("ok"):
        return 402, {"error": room.get("error") or "Trial device limit reached", "trialDeviceLimit": room.get("limit")}
    saved = upsert_device(conn, enrollment["businessId"], devices[0], source="agent-join")
    device_id = str(saved["id"])
    token = mint_token()
    save_token(conn, device_id, enrollment["businessId"], str(enrollment["enrollmentId"]), token)
    touch(conn, device_id, enrollment["businessId"], _hostname(payload) or str(devices[0].get("deviceName") or ""))
    bump_reported(conn, enrollment["businessId"])
    body = _decision_body(saved, enrollment["businessId"], device_id)
    body["deviceToken"] = token
    body["expiresAt"] = enrollment["expiresAt"]
    return 200, body


def heartbeat(conn, payload: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    token = str(payload.get("deviceToken") or "").strip()
    if token:
        require_store(conn)
        bound = lookup_for_report(conn, token)
        if not bound:
            return 401, {"error": "device token rejected"}
        touch(conn, bound["device_id"], bound["business_id"], _hostname(payload))
        return 200, {
            "ok": True,
            "received": True,
            "businessId": bound["business_id"],
            "deviceId": bound["device_id"],
            **schedule_for(bound["device_id"]),
            **_policy(conn, bound["business_id"]),
        }
    enrollment = verify_for_report(
        conn,
        join_key=str(payload.get("joinKey") or ""),
        join_password=str(payload.get("joinPassword") or ""),
        business_id=payload.get("tenantId") or payload.get("businessId"),
        record_use=False,
    )
    if not enrollment:
        return 401, {"error": "join key required - invalid, revoked, or expired"}
    tenant = str(enrollment["businessId"])
    devices = _mapped_devices(payload)
    seen = ""
    ready = store_ready(conn)
    for device in devices:
        device_id = str(device.get("id") or "")
        host = _hostname(payload) or str(device.get("deviceName") or "")
        if ready and device_id and touch(conn, device_id, tenant, host):
            seen = device_id
            continue
        saved = upsert_device(conn, tenant, device, source="agent")
        seen = str(saved["id"])
        if ready:
            touch(conn, seen, tenant, host)
    body: dict[str, Any] = {
        "ok": True,
        "received": True,
        "devices": len(devices),
        "businessId": tenant,
        "expiresAt": enrollment["expiresAt"],
        **_policy(conn, tenant),
    }
    if seen:
        body["deviceId"] = seen
        body.update(schedule_for(seen))
    return 200, body


def inventory(conn, payload: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    token = str(payload.get("deviceToken") or "").strip()
    if not token:
        return 401, {"error": "device token required"}
    require_store(conn)
    bound = lookup_for_report(conn, token)
    if not bound:
        return 401, {"error": "device token rejected"}
    devices = _mapped_devices(payload)
    if not devices:
        return 400, {"error": "device required"}
    device = devices[0]
    device["id"] = bound["device_id"]
    saved = upsert_device(conn, bound["business_id"], device, source="agent-refresh")
    touch(conn, bound["device_id"], bound["business_id"], _hostname(payload) or str(device.get("deviceName") or ""))
    bump_reported(conn, bound["business_id"])
    return 200, _decision_body(saved, bound["business_id"], bound["device_id"])


def legacy_ingest(conn, payload: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    """Older agents still post the join password to /api/ingest."""
    source = str(payload.get("source") or "api")
    refresh = str(payload.get("mode") or "").lower() in ("refresh", "inventory", "heartbeat")
    enrollment = verify_for_report(
        conn,
        join_key=str(payload.get("joinKey") or ""),
        join_password=str(payload.get("joinPassword") or ""),
        business_id=payload.get("tenantId") or payload.get("businessId"),
        record_use=not refresh,
    )
    if not enrollment:
        return 401, {"error": "join key required - invalid, revoked, or expired"}
    tenant = str(enrollment["businessId"])
    source = "agent-refresh" if enrollment.get("refreshOnly") else "agent-join"
    devices = _mapped_devices(payload)
    if source == "agent-join" and devices:
        from billing import trial_device_room

        existing_id = str(devices[0].get("id") or devices[0].get("deviceId") or "")
        room = trial_device_room(conn, tenant, existing_device_id=existing_id)
        if not room.get("ok"):
            return 402, {"error": room.get("error") or "Trial device limit reached", "trialDeviceLimit": room.get("limit")}
    results = [upsert_device(conn, tenant, device, source=source) for device in devices]
    if store_ready(conn):
        host = _hostname(payload)
        for saved in results:
            touch(conn, str(saved["id"]), tenant, host)
            bump_reported(conn, tenant)
    elif results:
        record_ingest(conn, tenant, source, len(results))
    return 200, {
        "ok": True,
        "tenantId": tenant,
        "businessId": tenant,
        "ingested": len(results),
        "results": results,
        "enrollment": {"expiresAt": enrollment["expiresAt"]},
    }
