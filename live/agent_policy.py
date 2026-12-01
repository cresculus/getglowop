"""Per-business agent policy and script jobs.

The policy is what one business's agent collects and whether it accepts scripts.
A job is a named script queued for that business. The agent reads both on
heartbeat. Nothing here runs a script. The agent does, and posts the result.

Tables come from supabase/migrations/..._04_agent_policy_jobs.sql. Until that
file is applied, every write raises StoreNotReady and heartbeat still answers.
"""
from __future__ import annotations

import json
import secrets
import time
from typing import Any

HEARTBEAT_MINUTES = 15
INVENTORY_HOURS = 6

# Collectors the agent and the Graph mapping already upload. Do not add a key
# here unless something collects it.
COLLECTORS = (
    "heartbeat",
    "inventory",
    "identity",
    "os",
    "checkin",
    "compliance",
    "battery",
    "disk",
)

MAX_NAME_CHARS = 80
MAX_SCRIPT_BYTES = 16_000
MAX_OUTPUT_CHARS = 64_000
MAX_OPEN_JOBS = 25
MAX_TARGETS = 500
SEEN_WINDOW = "7 days"

_ready = False
_checked_at = 0.0
_auto_ready = False
_auto_missing_until = 0.0


class StoreNotReady(Exception):
    """Migration 04 has not been applied to this database."""


class JobError(Exception):
    def __init__(self, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.status = status


def store_ready(conn) -> bool:
    """True once the three tables exist. A miss is rechecked after a minute."""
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
            select to_regclass('public.agent_policies') is not null as policies,
                   to_regclass('public.agent_jobs') is not null as jobs,
                   to_regclass('public.agent_job_runs') is not null as runs
            """
        ).fetchone()
        _ready = bool(row and row["policies"] and row["jobs"] and row["runs"])
    except Exception as exc:
        print(f"agent policy store check failed: {exc}", flush=True)
        _ready = False
    return _ready


def _require_store(conn) -> None:
    if not store_ready(conn):
        raise StoreNotReady("agent policy tables are missing - apply migration 04")


def auto_update_ready(conn) -> bool:
    """True once the partner switch and the per-business column both exist."""
    global _auto_ready, _auto_missing_until
    if _auto_ready:
        return True
    now = time.monotonic()
    if _auto_missing_until and now < _auto_missing_until:
        return False
    try:
        row = conn.execute_native(
            """
            select
              exists (
                select 1 from information_schema.columns
                where table_schema = 'public' and table_name = 'partners'
                  and column_name = 'agent_auto_update'
              ) as partner_col,
              exists (
                select 1 from information_schema.columns
                where table_schema = 'public' and table_name = 'agent_policies'
                  and column_name = 'auto_update'
              ) as policy_col
            """
        ).fetchone()
    except Exception as exc:
        print(f"auto update store check failed: {exc}", flush=True)
        return False
    _auto_ready = bool(row and row["partner_col"] and row["policy_col"])
    if not _auto_ready:
        _auto_missing_until = now + 60
    return _auto_ready


def _iso(value: Any) -> str | None:
    if value is None:
        return None
    return value.isoformat() if hasattr(value, "isoformat") else str(value)


def intervals() -> dict[str, int]:
    return {"heartbeatMinutes": HEARTBEAT_MINUTES, "inventoryHours": INVENTORY_HOURS}


def clean_collectors(raw: Any) -> dict[str, bool]:
    """Every known collector, on unless the caller said false. Unknown keys are dropped."""
    src = raw if isinstance(raw, dict) else {}
    return {key: src.get(key) is not False for key in COLLECTORS}


def default_policy() -> dict[str, Any]:
    return {
        "version": 0,
        "collectors": clean_collectors(None),
        "acceptScripts": False,
        "autoUpdate": False,
        "updatedAt": None,
    }


def _policy_from_row(row: dict[str, Any] | None) -> dict[str, Any]:
    if not row:
        return default_policy()
    collectors = row.get("collectors")
    if isinstance(collectors, str):
        try:
            collectors = json.loads(collectors)
        except json.JSONDecodeError:
            collectors = {}
    return {
        "version": int(row.get("version") or 0),
        "collectors": clean_collectors(collectors),
        "acceptScripts": bool(row.get("accept_scripts")),
        "autoUpdate": bool(row.get("auto_update")),
        "updatedAt": _iso(row.get("updated_at")),
    }


def get_policy(conn, business_id: str) -> dict[str, Any]:
    """Saved policy for one business, or the built-in defaults at version 0."""
    if not store_ready(conn):
        return default_policy()
    columns = "version, collectors, accept_scripts, updated_at"
    if auto_update_ready(conn):
        columns = "version, collectors, accept_scripts, auto_update, updated_at"
    row = conn.execute_native(
        f"select {columns} from public.agent_policies where business_id = %s",
        (business_id,),
    ).fetchone()
    return _policy_from_row(row)


def save_policy(
    conn,
    business_id: str,
    collectors: Any,
    accept_scripts: Any,
    partner_id: str,
    auto_update: bool | None = None,
) -> dict[str, Any]:
    _require_store(conn)
    if auto_update is not None and not auto_update_ready(conn):
        raise StoreNotReady("Auto updates are not live yet. Apply migration 11 to the database.")
    conn.execute_native(
        """
        insert into public.agent_policies (business_id, version, collectors, accept_scripts, updated_by, updated_at)
        values (%s, 1, %s::jsonb, %s, %s, now())
        on conflict (business_id) do update set
          version = public.agent_policies.version + 1,
          collectors = excluded.collectors,
          accept_scripts = excluded.accept_scripts,
          updated_by = excluded.updated_by,
          updated_at = now()
        """,
        # Scripts stay off. The argument is ignored so a save cannot turn them on.
        (business_id, json.dumps(clean_collectors(collectors)), False, partner_id),
    )
    if auto_update is not None:
        conn.execute_native(
            "update public.agent_policies set auto_update = %s where business_id = %s",
            (bool(auto_update), business_id),
        )
    return get_policy(conn, business_id)


def global_auto_update(conn, partner_id: str) -> bool:
    if not auto_update_ready(conn):
        return False
    row = conn.execute_native(
        "select agent_auto_update from public.partners where id = %s",
        (partner_id,),
    ).fetchone()
    return bool(row and row["agent_auto_update"])


def _write_business_auto(conn, business_id: str, on: bool, partner_id: str) -> None:
    """Set one business. A missing policy row is created with the built-in collectors."""
    conn.execute_native(
        """
        insert into public.agent_policies (
          business_id, version, collectors, accept_scripts, auto_update, updated_by, updated_at
        )
        values (%s, 1, %s::jsonb, false, %s, %s, now())
        on conflict (business_id) do update set
          auto_update = excluded.auto_update,
          version = public.agent_policies.version + 1,
          updated_by = excluded.updated_by,
          updated_at = now()
        """,
        (business_id, json.dumps(clean_collectors(None)), bool(on), partner_id),
    )


def set_global_auto_update(conn, partner_id: str, business_ids: list[str], on: bool) -> int:
    """The global switch. Every listed customer is set, and new ones follow it."""
    if not auto_update_ready(conn):
        raise StoreNotReady("Auto updates are not live yet. Apply migration 11 to the database.")
    conn.execute_native(
        "update public.partners set agent_auto_update = %s where id = %s",
        (bool(on), partner_id),
    )
    for business_id in business_ids:
        if business_id and business_id != "demo":
            _write_business_auto(conn, business_id, on, partner_id)
    return len([b for b in business_ids if b and b != "demo"])


def inherit_auto_update(conn, partner_id: str, business_id: str) -> None:
    """A new customer follows the global switch."""
    if not business_id or business_id == "demo" or not auto_update_ready(conn):
        return
    if global_auto_update(conn, partner_id):
        _write_business_auto(conn, business_id, True, partner_id)


def policy_status(conn, business_id: str, policy: dict[str, Any]) -> dict[str, Any]:
    """Who has read this policy.

    An agent counts as having read it only when a heartbeat after the save
    carries policyVersion equal to the saved version. A heartbeat from an agent
    that does not send policyVersion proves nothing, so the row stays pending.
    """
    out = {
        "state": "default",
        "agentsSeen": 0,
        "agentsApplied": 0,
        "agentsReadPolicy": 0,
        "agentsRunScripts": 0,
    }
    version = int(policy.get("version") or 0)
    row = conn.execute_native(
        f"""
        select
          count(distinct agent_id) as seen,
          count(distinct agent_id) filter (
            where (payload_json -> 'policyVersion') is not null
          ) as reads,
          count(distinct agent_id) filter (
            where created_at >= %s::timestamptz
              and payload_json ->> 'policyVersion' = %s
          ) as applied,
          count(distinct agent_id) filter (
            where jsonb_typeof(payload_json -> 'capabilities') = 'array'
              and payload_json -> 'capabilities' @> '["jobs"]'::jsonb
          ) as scripts
        from public.agent_heartbeats
        where business_id = %s
          and created_at >= now() - interval '{SEEN_WINDOW}'
        """,
        (policy.get("updatedAt") or "infinity", str(version), business_id),
    ).fetchone() or {}
    seen = int(row.get("seen") or 0)
    applied = int(row.get("applied") or 0) if version else 0
    out["agentsSeen"] = seen
    out["agentsApplied"] = applied
    out["agentsReadPolicy"] = int(row.get("reads") or 0)
    out["agentsRunScripts"] = int(row.get("scripts") or 0)
    if version:
        out["state"] = "applied" if seen and applied >= seen else "pending"
    return out


def policy_view(conn, business_id: str, can_manage: bool) -> dict[str, Any]:
    """What the Agent page reads."""
    policy = get_policy(conn, business_id)
    return {
        "businessId": business_id,
        "storageReady": store_ready(conn),
        "autoUpdateReady": auto_update_ready(conn),
        "canManage": bool(can_manage),
        "intervals": intervals(),
        "policy": policy,
        "status": policy_status(conn, business_id, policy),
    }


# ---- Jobs ----


def _job_state(runs: list[dict[str, Any]]) -> str:
    """Queued until an agent takes it. Finished or Failed only from the agent's own result."""
    if not runs or not any(r.get("pickedUpAt") for r in runs):
        return "queued"
    if not all(r.get("finishedAt") for r in runs):
        return "picked_up"
    return "failed" if any(r.get("exitCode") != 0 for r in runs) else "finished"


def list_jobs(conn, business_id: str, limit: int = 50) -> list[dict[str, Any]]:
    if not store_ready(conn):
        return []
    jobs = conn.execute_native(
        """
        select id, name, script, target_device_id, queued_at
        from public.agent_jobs
        where business_id = %s
        order by queued_at desc
        limit %s
        """,
        (business_id, limit),
    ).fetchall()
    if not jobs:
        return []
    runs = conn.execute_native(
        """
        select r.job_id, r.device_id, r.agent_id, r.picked_up_at, r.finished_at,
               r.exit_code, r.stdout, r.stderr, d.device_name
        from public.agent_job_runs r
        left join public.devices d on d.id = r.device_id and d.business_id = %s
        where r.job_id = any(%s::text[])
        order by d.device_name nulls last, r.device_id
        """,
        (business_id, [j["id"] for j in jobs]),
    ).fetchall()
    by_job: dict[str, list[dict[str, Any]]] = {}
    for r in runs:
        by_job.setdefault(r["job_id"], []).append(
            {
                "deviceId": r["device_id"],
                "deviceName": r.get("device_name"),
                "agentId": r.get("agent_id"),
                "pickedUpAt": _iso(r.get("picked_up_at")),
                "finishedAt": _iso(r.get("finished_at")),
                "exitCode": r.get("exit_code"),
                "stdout": r.get("stdout"),
                "stderr": r.get("stderr"),
            }
        )
    out = []
    for j in jobs:
        job_runs = by_job.get(j["id"], [])
        out.append(
            {
                "id": j["id"],
                "name": j["name"],
                "script": j["script"],
                "targetDeviceId": j.get("target_device_id"),
                "queuedAt": _iso(j.get("queued_at")),
                "state": _job_state(job_runs),
                "runs": job_runs,
            }
        )
    return out


def queue_job(conn, business_id: str, name: Any, script: Any, target: Any, partner_id: str) -> dict[str, Any]:
    """Queue one named script for one device, or for every agent this business has now."""
    _require_store(conn)
    name = str(name or "").strip()
    script = str(script or "").replace("\x00", "")
    target = str(target or "all").strip() or "all"
    if not name:
        raise JobError("Name the script.")
    if len(name) > MAX_NAME_CHARS:
        raise JobError(f"Name is over {MAX_NAME_CHARS} characters.")
    if not script.strip():
        raise JobError("Script text is empty.")
    if len(script.encode("utf-8")) > MAX_SCRIPT_BYTES:
        raise JobError(f"Script is over {MAX_SCRIPT_BYTES // 1000} KB.")
    if not get_policy(conn, business_id)["acceptScripts"]:
        raise JobError("Scripts are off for this business. Turn Scripts on and save the policy first.", 409)

    waiting = conn.execute_native(
        """
        select count(*) as n
        from public.agent_jobs j
        where j.business_id = %s
          and not exists (
            select 1 from public.agent_job_runs r
            where r.job_id = j.id and r.picked_up_at is not null
          )
        """,
        (business_id,),
    ).fetchone()
    if int((waiting or {}).get("n") or 0) >= MAX_OPEN_JOBS:
        raise JobError(f"{MAX_OPEN_JOBS} scripts are already queued. Remove one first.", 409)

    if target == "all":
        rows = conn.execute_native(
            """
            select id from public.devices
            where business_id = %s and source like 'agent%%'
            order by id
            limit %s
            """,
            (business_id, MAX_TARGETS),
        ).fetchall()
        device_ids = [r["id"] for r in rows]
        if not device_ids:
            raise JobError("No agent has checked in for this business yet.", 409)
        target_device_id = None
    else:
        row = conn.execute_native(
            "select id from public.devices where id = %s and business_id = %s",
            (target, business_id),
        ).fetchone()
        if not row:
            raise JobError("That device is not in this business.", 404)
        device_ids = [row["id"]]
        target_device_id = row["id"]

    job_id = "job_" + secrets.token_hex(8)
    conn.execute_native(
        """
        insert into public.agent_jobs (id, business_id, name, script, target_device_id, queued_by, queued_at)
        values (%s, %s, %s, %s, %s, %s, now())
        """,
        (job_id, business_id, name, script, target_device_id, partner_id),
    )
    conn.execute_native(
        """
        insert into public.agent_job_runs (job_id, device_id)
        select %s, unnest(%s::text[])
        on conflict do nothing
        """,
        (job_id, device_ids),
    )
    return {"id": job_id, "name": name, "targets": len(device_ids), "targetDeviceId": target_device_id}


def remove_job(conn, business_id: str, job_id: Any) -> bool:
    """Only a job no agent has taken can be removed. Results are never deleted from here."""
    _require_store(conn)
    result = conn.execute_native(
        """
        delete from public.agent_jobs j
        where j.id = %s and j.business_id = %s
          and not exists (
            select 1 from public.agent_job_runs r
            where r.job_id = j.id and r.picked_up_at is not null
          )
        """,
        (str(job_id or ""), business_id),
    )
    return result.rowcount > 0


def _take_jobs(conn, business_id: str, device_ids: list[str], agent_id: str) -> list[dict[str, Any]]:
    """Hand this agent its pending jobs and stamp them picked up, in one statement."""
    if not device_ids:
        return []
    rows = conn.execute_native(
        """
        update public.agent_job_runs r
        set picked_up_at = now(), agent_id = %s
        from public.agent_jobs j
        where j.id = r.job_id
          and j.business_id = %s
          and r.device_id = any(%s::text[])
          and r.picked_up_at is null
        returning r.job_id, r.device_id, j.name, j.script, j.queued_at
        """,
        (agent_id, business_id, device_ids),
    ).fetchall()
    rows.sort(key=lambda r: str(r.get("queued_at") or ""))
    return [
        {"id": r["job_id"], "deviceId": r["device_id"], "name": r["name"], "script": r["script"]}
        for r in rows
    ]


def heartbeat_reply(conn, business_id: str, payload: dict[str, Any], device_ids: list[str]) -> dict[str, Any]:
    """The part of the heartbeat answer the agent reads.

    policy   always present. Version 0 means nothing was saved: use built-in defaults.
    jobs     always empty. Scripts are not handed to an agent.
    """
    del payload, device_ids
    policy = get_policy(conn, business_id)
    reply: dict[str, Any] = {
        "policy": {
            "version": policy["version"],
            "updatedAt": policy["updatedAt"],
            "heartbeatMinutes": HEARTBEAT_MINUTES,
            "inventoryHours": INVENTORY_HOURS,
            "collectors": policy["collectors"],
            "autoUpdate": bool(policy.get("autoUpdate")),
            # Scripts are off. A heartbeat never receives a job.
            "acceptScripts": False,
        },
        "jobs": [],
    }
    return reply


def _clip(text: Any) -> str | None:
    if text is None:
        return None
    return str(text).replace("\x00", "")[:MAX_OUTPUT_CHARS]


def record_result(
    conn,
    business_id: str,
    job_id: Any,
    device_id: Any,
    exit_code: Any,
    stdout: Any,
    stderr: Any,
) -> bool:
    """Store the agent's own result. Only a run that was picked up and has no result yet."""
    _require_store(conn)
    if isinstance(exit_code, bool) or not isinstance(exit_code, int):
        raise JobError("exitCode must be an integer.")
    # Windows reports some exit codes as unsigned 32-bit.
    if not -(2**31) <= exit_code < 2**32:
        raise JobError("exitCode is out of range.")
    result = conn.execute_native(
        """
        update public.agent_job_runs r
        set finished_at = now(), exit_code = %s, stdout = %s, stderr = %s
        from public.agent_jobs j
        where j.id = r.job_id
          and j.business_id = %s
          and r.job_id = %s
          and r.device_id = %s
          and r.picked_up_at is not null
          and r.finished_at is null
        """,
        (exit_code, _clip(stdout), _clip(stderr), business_id, str(job_id or ""), str(device_id or "")),
    )
    return result.rowcount > 0
