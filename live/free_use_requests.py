"""Free-use license applications — survey on paywall, approve in Admin Licensing."""
from __future__ import annotations

import json
import secrets
from datetime import datetime, timezone
from typing import Any

SIZE_OPTIONS = {
    "1-10": "1–10 people",
    "11-50": "11–50 people",
    "51-200": "51–200 people",
    "201-1000": "201–1,000 people",
    "1000+": "1,000+ people",
}

DEVICE_OPTIONS = {
    "1-5": "1–5 devices",
    "6-25": "6–25 devices",
    "26-100": "26–100 devices",
    "101-500": "101–500 devices",
    "500+": "500+ devices",
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _new_id() -> str:
    return "fur_" + secrets.token_hex(8)


def ensure_free_use_requests(conn) -> None:
    conn.execute_native(
        """
        create table if not exists public.free_use_requests (
          id text primary key,
          partner_id text not null,
          email text not null,
          contact_name text not null default '',
          company text not null default '',
          website text not null default '',
          title_role text not null default '',
          company_size text not null default '',
          device_count text not null default '',
          industry text not null default '',
          use_case text not null default '',
          phone text not null default '',
          status text not null default 'pending',
          admin_note text not null default '',
          decided_by text not null default '',
          decided_at timestamptz,
          created_at timestamptz not null default now(),
          updated_at timestamptz not null default now()
        )
        """
    )
    conn.execute_native(
        """
        create index if not exists free_use_requests_partner_idx
        on public.free_use_requests (partner_id)
        """
    )
    conn.execute_native(
        """
        create index if not exists free_use_requests_status_idx
        on public.free_use_requests (status, created_at desc)
        """
    )


def _row(r: dict[str, Any] | None) -> dict[str, Any] | None:
    if not r:
        return None
    return {
        "id": str(r.get("id") or ""),
        "partnerId": str(r.get("partner_id") or ""),
        "email": str(r.get("email") or ""),
        "contactName": str(r.get("contact_name") or ""),
        "company": str(r.get("company") or ""),
        "website": str(r.get("website") or ""),
        "titleRole": str(r.get("title_role") or ""),
        "companySize": str(r.get("company_size") or ""),
        "deviceCount": str(r.get("device_count") or ""),
        "industry": str(r.get("industry") or ""),
        "useCase": str(r.get("use_case") or ""),
        "phone": str(r.get("phone") or ""),
        "status": str(r.get("status") or "pending"),
        "adminNote": str(r.get("admin_note") or ""),
        "decidedBy": str(r.get("decided_by") or ""),
        "decidedAt": str(r.get("decided_at") or "") or None,
        "createdAt": str(r.get("created_at") or ""),
        "updatedAt": str(r.get("updated_at") or ""),
    }


def latest_for_partner(conn, partner_id: str) -> dict[str, Any] | None:
    ensure_free_use_requests(conn)
    rows = conn.execute_native(
        """
        select * from public.free_use_requests
        where partner_id = %s
        order by created_at desc
        limit 1
        """,
        (partner_id,),
    ).fetchall()
    return _row(rows[0] if rows else None)


def list_requests(conn, *, status: str = "pending", limit: int = 100) -> list[dict[str, Any]]:
    ensure_free_use_requests(conn)
    status = (status or "pending").strip().lower()
    limit = max(1, min(int(limit or 100), 200))
    if status == "all":
        rows = conn.execute_native(
            """
            select * from public.free_use_requests
            order by created_at desc
            limit %s
            """,
            (limit,),
        ).fetchall()
    else:
        rows = conn.execute_native(
            """
            select * from public.free_use_requests
            where status = %s
            order by created_at desc
            limit %s
            """,
            (status, limit),
        ).fetchall()
    return [_row(r) for r in rows if r]


def submit_request(conn, partner: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    ensure_free_use_requests(conn)
    partner_id = str(partner.get("id") or "").strip()
    if not partner_id:
        raise ValueError("Sign in required.")
    existing = latest_for_partner(conn, partner_id)
    if existing and existing.get("status") == "pending":
        raise ValueError("You already have a free-use request waiting for review.")
    if existing and existing.get("status") == "approved":
        raise ValueError("This account already has an approved free-use license.")

    email = str(payload.get("email") or partner.get("email") or "").strip().lower()
    contact = str(payload.get("contactName") or payload.get("name") or "").strip()
    company = str(payload.get("company") or "").strip()
    website = str(payload.get("website") or "").strip()
    title = str(payload.get("titleRole") or payload.get("title") or "").strip()
    size = str(payload.get("companySize") or "").strip()
    devices = str(payload.get("deviceCount") or "").strip()
    industry = str(payload.get("industry") or "").strip()
    use_case = str(payload.get("useCase") or payload.get("note") or "").strip()
    phone = str(payload.get("phone") or "").strip()

    if not email or "@" not in email or email.endswith("@getglowop.internal"):
        raise ValueError("Use a real work email for this request.")
    if len(contact) < 2:
        raise ValueError("Add your name.")
    if len(company) < 2:
        raise ValueError("Add your company or business name.")
    if size not in SIZE_OPTIONS:
        raise ValueError("Select company size.")
    if devices not in DEVICE_OPTIONS:
        raise ValueError("Select approximate device count.")
    if len(use_case) < 20:
        raise ValueError("Tell us a bit more about how you plan to use GLOW Ops (at least a sentence).")
    if len(use_case) > 4000:
        raise ValueError("Keep the use-case note under 4,000 characters.")

    rid = _new_id()
    now = _now()
    conn.execute_native(
        """
        insert into public.free_use_requests (
          id, partner_id, email, contact_name, company, website, title_role,
          company_size, device_count, industry, use_case, phone, status,
          admin_note, decided_by, decided_at, created_at, updated_at
        ) values (
          %s, %s, %s, %s, %s, %s, %s,
          %s, %s, %s, %s, %s, 'pending',
          '', '', null, %s, %s
        )
        """,
        (
            rid,
            partner_id,
            email,
            contact[:120],
            company[:160],
            website[:200],
            title[:120],
            size,
            devices,
            industry[:120],
            use_case[:4000],
            phone[:40],
            now,
            now,
        ),
    )
    row = latest_for_partner(conn, partner_id)
    return row or {"id": rid, "status": "pending", "partnerId": partner_id, "email": email}


def decide_request(
    conn,
    *,
    request_id: str,
    approve: bool,
    admin_partner: dict[str, Any],
    note: str = "",
) -> dict[str, Any]:
    ensure_free_use_requests(conn)
    request_id = (request_id or "").strip()
    rows = conn.execute_native(
        "select * from public.free_use_requests where id = %s",
        (request_id,),
    ).fetchall()
    if not rows:
        raise ValueError("Request not found.")
    current = rows[0]
    if str(current.get("status") or "") != "pending":
        raise ValueError("This request was already decided.")

    status = "approved" if approve else "denied"
    now = _now()
    admin_id = str(admin_partner.get("id") or "")
    conn.execute_native(
        """
        update public.free_use_requests
        set status = %s,
            admin_note = %s,
            decided_by = %s,
            decided_at = %s,
            updated_at = %s
        where id = %s
        """,
        (status, (note or "").strip()[:2000], admin_id, now, now, request_id),
    )
    partner_id = str(current.get("partner_id") or "")
    if approve and partner_id:
        from billing import set_partner_license

        set_partner_license(conn, partner_id, "free")
    refreshed = conn.execute_native(
        "select * from public.free_use_requests where id = %s",
        (request_id,),
    ).fetchall()
    return _row(refreshed[0]) if refreshed else {"id": request_id, "status": status}


def notify_new_request(request: dict[str, Any]) -> dict[str, Any] | None:
    """Email support inbox when a survey is submitted (best-effort)."""
    try:
        from support_inbox import smtp_ready, support_inbox
        from alerts import _send_email
    except Exception:
        return None
    if not smtp_ready():
        return {"ok": False, "reason": "smtp_not_configured"}
    size = SIZE_OPTIONS.get(str(request.get("companySize") or ""), request.get("companySize") or "—")
    devices = DEVICE_OPTIONS.get(str(request.get("deviceCount") or ""), request.get("deviceCount") or "—")
    subject = f"[GLOW Ops] Free-use request — {request.get('email') or 'unknown'}"
    body = "\n".join(
        [
            "New free-use license request (approve in Admin → Licensing).",
            "",
            f"Request ID: {request.get('id') or '—'}",
            f"Partner ID: {request.get('partnerId') or '—'}",
            f"Email: {request.get('email') or '—'}",
            f"Name: {request.get('contactName') or '—'}",
            f"Company: {request.get('company') or '—'}",
            f"Website: {request.get('website') or '—'}",
            f"Title: {request.get('titleRole') or '—'}",
            f"Company size: {size}",
            f"Devices: {devices}",
            f"Industry: {request.get('industry') or '—'}",
            f"Phone: {request.get('phone') or '—'}",
            "",
            "Use case:",
            str(request.get("useCase") or "—"),
            "",
            "—",
            "GlowOps paywall free-use survey",
        ]
    )
    try:
        detail = _send_email([support_inbox()], subject, body, reply_to=str(request.get("email") or "") or None)
        return {"ok": True, "detail": detail}
    except Exception as exc:
        print(f"free-use notify failed: {exc}", flush=True)
        return {"ok": False, "reason": str(exc)}


def survey_options() -> dict[str, Any]:
    return {
        "companySizes": [{"id": k, "label": v} for k, v in SIZE_OPTIONS.items()],
        "deviceCounts": [{"id": k, "label": v} for k, v in DEVICE_OPTIONS.items()],
    }
