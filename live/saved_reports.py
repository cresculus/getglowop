"""Saved report definitions. Global rows have an empty business_id. Account rows never leave that business."""
from __future__ import annotations

import json
import secrets
from datetime import datetime, timezone
from typing import Any

TEMPLATES = {
    "board",
    "repair",
    "atrisk",
    "keep",
    "carbon",
    "ghost",
    "blank",
}
CALLS = {"keep", "repair", "redeploy", "refresh", "recycle", "ghost"}
SECTIONS = {"summary", "calls", "devices", "glowop", "next"}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _id() -> str:
    return "rpt_" + secrets.token_hex(8)


def ensure_saved_reports(conn) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS saved_reports (
          id text PRIMARY KEY,
          partner_id text NOT NULL,
          business_id text NOT NULL DEFAULT '',
          name text NOT NULL,
          template text NOT NULL,
          description text NOT NULL DEFAULT '',
          calls_json text NOT NULL DEFAULT '[]',
          sections_json text NOT NULL DEFAULT '[]',
          status text NOT NULL DEFAULT 'saved',
          created_at text NOT NULL,
          updated_at text NOT NULL
        )
        """
    )


def _clean_list(raw, allowed: set[str]) -> list[str]:
    if not isinstance(raw, list):
        return []
    out = []
    for item in raw:
        key = str(item or "").strip().lower()
        if key in allowed and key not in out:
            out.append(key)
    return out


def _out(row: dict[str, Any]) -> dict[str, Any]:
    try:
        calls = json.loads(row.get("calls_json") or "[]")
    except json.JSONDecodeError:
        calls = []
    try:
        sections = json.loads(row.get("sections_json") or "[]")
    except json.JSONDecodeError:
        sections = []
    business_id = str(row.get("business_id") or "")
    return {
        "id": row["id"],
        "businessId": business_id,
        "scope": "account" if business_id else "global",
        "name": row.get("name") or "Report",
        "template": row.get("template") or "blank",
        "description": row.get("description") or "",
        "calls": calls if isinstance(calls, list) else [],
        "sections": sections if isinstance(sections, list) else [],
        "status": row.get("status") or "saved",
        "createdAt": row.get("created_at") or "",
        "updatedAt": row.get("updated_at") or "",
    }


def list_saved_reports(conn, partner_id: str, business_id: str) -> list[dict[str, Any]]:
    ensure_saved_reports(conn)
    rows = conn.execute(
        """
        SELECT * FROM saved_reports
        WHERE partner_id = ? AND business_id = ?
        ORDER BY updated_at DESC
        """,
        (partner_id, business_id or ""),
    ).fetchall()
    return [_out(row) for row in rows]


def create_saved_report(conn, partner_id: str, business_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    ensure_saved_reports(conn)
    name = str(payload.get("name") or "").strip()[:120]
    if not name:
        raise ValueError("Name the report.")
    template = str(payload.get("template") or "blank").strip().lower()
    if template not in TEMPLATES:
        raise ValueError("Unknown template.")
    calls = _clean_list(payload.get("calls"), CALLS) or ["keep", "repair", "redeploy", "refresh", "recycle", "ghost"]
    sections = _clean_list(payload.get("sections"), SECTIONS) or ["summary", "calls", "devices"]
    description = str(payload.get("description") or "").strip()[:500]
    now = _now()
    row_id = _id()
    conn.execute(
        """
        INSERT INTO saved_reports (
          id, partner_id, business_id, name, template, description,
          calls_json, sections_json, status, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'saved', ?, ?)
        """,
        (
            row_id,
            partner_id,
            business_id or "",
            name,
            template,
            description,
            json.dumps(calls),
            json.dumps(sections),
            now,
            now,
        ),
    )
    row = conn.execute("SELECT * FROM saved_reports WHERE id = ? AND partner_id = ?", (row_id, partner_id)).fetchone()
    return _out(row or {"id": row_id, "business_id": business_id, "name": name, "template": template})


def delete_saved_report(conn, partner_id: str, business_id: str, report_id: str) -> bool:
    ensure_saved_reports(conn)
    found = conn.execute(
        "SELECT id FROM saved_reports WHERE id = ? AND partner_id = ? AND business_id = ?",
        (report_id, partner_id, business_id or ""),
    ).fetchone()
    if not found:
        return False
    conn.execute(
        "DELETE FROM saved_reports WHERE id = ? AND partner_id = ? AND business_id = ?",
        (report_id, partner_id, business_id or ""),
    )
    return True
