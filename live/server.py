#!/usr/bin/env python3
"""GlowOps live dashboard + partner MCP.

Serves:
  /app/                 live devices UI (demo, no login)
  /partner/             partner login + MCP key console
  /demo/                demo dashboard (owner and added admins)
  /admin/               admin portal (owner and added admins)
  /mcp                  partner MCP JSON-RPC (Bearer gow_mcp_…)
  /api/*                JSON API
  /download/*           agent artifacts
  /*                    optional marketing site
"""
from __future__ import annotations

import csv
import io
import json
import os
import shutil
import sys
import threading
import traceback
import zipfile
from datetime import datetime, timezone
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from db import (  # noqa: E402
    business_activity,
    fleet_summary,
    get_tenant,
    reporting_trend,
    list_devices,
    purge_seed_devices,
    record_ingest,
    seed_if_empty,
    set_tenant_name,
    upsert_device,
)
from clerk_auth import (  # noqa: E402
    clerk_configured,
    partner_from_claims,
    public_clerk_config,
    verify_bearer_token,
)
import agent_checkin  # noqa: E402
import agent_policy  # noqa: E402
import billing_sync  # noqa: E402
import device_groups  # noqa: E402
import deploy_kits  # noqa: E402
import intune_graph  # noqa: E402
from graph_map import map_managed_devices  # noqa: E402
from mcp_protocol import handle_mcp_rpc  # noqa: E402
from enrollment import (  # noqa: E402
    list_enrollment_keys,
    mint_enrollment_key,
    revoke_enrollment_key,
)
from partners import (  # noqa: E402
    authenticate_partner,
    bind_business,
    create_session,
    ensure_clerk_partner,
    list_mcp_keys,
    list_partner_businesses,
    mint_mcp_key,
    partner_from_mcp_key,
    partner_from_session,
    revoke_mcp_key,
    revoke_session,
    seed_demo_partner,
)
from rbac import (  # noqa: E402
    accept_invitation,
    create_invitation,
    ensure_rbac_schema,
    list_invitations,
    list_members,
    partner_can,
    partner_role_on_business,
    permission_catalog,
    revoke_invitation,
    revoke_membership,
    set_member_role,
)
import re  # noqa: E402

def _resolve_data_dir() -> Path:
    """Prefer an explicit GLOWOPS_DATA, then a mounted /data volume, then local ./data.

    Never silently use /tmp in production — Railway wipes it on every deploy, which
    erases renamed businesses and joined devices.
    """
    raw = (os.environ.get("GLOWOPS_DATA") or "").strip()
    candidates: list[Path] = []
    if raw:
        candidates.append(Path(raw))
    candidates.append(Path("/data"))
    candidates.append(ROOT / "data")
    for path in candidates:
        try:
            path.mkdir(parents=True, exist_ok=True)
            probe = path / ".glowops-write-test"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink(missing_ok=True)
            resolved = str(path.resolve()).replace("\\", "/").lower()
            if "/tmp/" in resolved or resolved.endswith("/tmp") or "/temp/" in resolved:
                print(
                    f"WARNING: GLOWOPS_DATA={path} looks ephemeral — renames and device records will vanish on restart.",
                    flush=True,
                )
            else:
                print(f"GLOWOPS_DATA={path}", flush=True)
            return path
        except OSError as exc:
            print(f"data dir not usable ({path}): {exc}", flush=True)
    fallback = ROOT / "data"
    fallback.mkdir(parents=True, exist_ok=True)
    print(f"GLOWOPS_DATA fallback={fallback}", flush=True)
    return fallback


def _data_looks_persistent(path: Path) -> bool:
    resolved = str(path.resolve()).replace("\\", "/").lower()
    if resolved.startswith("/tmp") or "/temp/" in resolved or resolved.endswith("/tmp"):
        return False
    # Linux: treat /data as persistent only when it is a real mount (Railway volume).
    try:
        mounts = Path("/proc/mounts").read_text(encoding="utf-8", errors="ignore")
        target = str(path.resolve())
        if any(line.split()[1] == target for line in mounts.splitlines() if line.strip()):
            return True
        if target == "/data":
            return False
    except OSError:
        pass
    # Local Windows / macOS lab paths under the repo are fine.
    try:
        return path.resolve() == (ROOT / "data").resolve() or "glowops" in resolved
    except OSError:
        return False


DATA_DIR = Path("supabase")
DB_PATH = None
STATIC_DIR = ROOT / "static"
AGENT_DIR = ROOT / "agent"
HOST = os.environ.get("GLOWOPS_HOST", "0.0.0.0")
PORT = int(os.environ.get("PORT") or os.environ.get("GLOWOPS_PORT") or "8787")
# Lab snapshot shipped with the image — used when runtime volume/tmp is empty.
BOOTSTRAP_DB = next(
    (
        p
        for p in (ROOT / "bootstrap" / "glowops.db", ROOT / "data" / "glowops.db")
        if p.is_file()
    ),
    ROOT / "bootstrap" / "glowops.db",
)

_marketing_env = os.environ.get("GLOWOPS_MARKETING_ROOT")
if _marketing_env:
    MARKETING_ROOT = Path(_marketing_env).resolve()
elif (ROOT.parent / "index.html").is_file() and (ROOT.parent / "dashboard.html").is_file():
    MARKETING_ROOT = ROOT.parent
elif (ROOT / "index.html").is_file() and ROOT.name != "static":
    MARKETING_ROOT = ROOT
else:
    MARKETING_ROOT = None


from pgstore import CheckinBusy, connect_checkin_pool, connect_postgres, import_sqlite_if_present  # noqa: E402

CONN = connect_postgres()
CHECKIN = connect_checkin_pool()
import_sqlite_if_present(CONN)
ensure_rbac_schema(CONN)
from alerts import ensure_alerts_schema  # noqa: E402

ensure_alerts_schema(CONN)
# Fake sample rows never belong in a Supabase/production fleet.
try:
    _purged_seeds = purge_seed_devices(CONN)
    if _purged_seeds:
        print(f"purged {_purged_seeds} seed/sample devices", flush=True)
except Exception as exc:
    print(f"seed purge skipped: {exc}", flush=True)

# Local lab only: seed fake devices when there is no DATABASE_URL.
DEMO_PARTNER = None
_has_supabase = bool((os.environ.get("DATABASE_URL") or "").strip())
if os.environ.get("GLOWOPS_SEED_DEMO", "").strip() == "1" and not _has_supabase:
    seed_if_empty(CONN, "demo")
    DEMO_PARTNER = seed_demo_partner(CONN)
    try:
        from rbac import grant_membership, get_membership

        _demo_id = (DEMO_PARTNER.get("partner") or {}).get("id") or "partner_demo"
        if not get_membership(CONN, _demo_id, "demo"):
            grant_membership(CONN, business_id="demo", partner_id=_demo_id, role="owner")
    except Exception:
        pass
elif os.environ.get("GLOWOPS_SEED_DEMO", "").strip() == "1" and _has_supabase:
    print("GLOWOPS_SEED_DEMO ignored with DATABASE_URL — real devices only", flush=True)

import agent_release

AGENT_EXE_NAME = agent_release.AGENT_EXE_NAME
AGENT_MISSING = (
    b"Windows agent is not published on this host. "
    b"Place GlowOpsAgent.exe in live/agent/ on the server; do not use a GitHub redirect."
)


def _public_url() -> str:
    return (os.environ.get("GLOWOPS_PUBLIC_URL") or "https://getglowop.com").rstrip("/")


def _audit(partner_id: str, business_id: str, action: str, meta: dict) -> None:
    try:
        CONN.execute(
            "INSERT INTO audit_events (partner_id, business_id, action, meta, created_at) VALUES (?,?,?,CAST(? AS jsonb),?)",
            (partner_id, business_id, action, json.dumps(meta), datetime.now(timezone.utc).isoformat()),
        )
        CONN.commit()
    except Exception as exc:
        print(f"audit write failed: {exc}", flush=True)


def _business_name(partner_id: str, business_id: str) -> str:
    for b in list_partner_businesses(CONN, partner_id):
        if b.get("business_id") == business_id:
            return b.get("business_name") or business_id
    return business_id


def _json_bytes(obj: object, status: int = 200) -> tuple[int, bytes, str]:
    return status, json.dumps(obj, default=str).encode("utf-8"), "application/json; charset=utf-8"


def _read_json(handler: BaseHTTPRequestHandler) -> object:
    length = int(handler.headers.get("Content-Length") or 0)
    raw = handler.rfile.read(length) if length else b"{}"
    if not raw:
        return {}
    return json.loads(raw.decode("utf-8"))


def _agent_exe_path() -> Path | None:
    candidate = AGENT_DIR / AGENT_EXE_NAME
    return candidate if candidate.is_file() else None


def _newer_version(offered: str, reported: str) -> bool:
    return agent_release.newer_version(offered, reported)


def _agent_update_offer() -> dict | None:
    return agent_release.agent_update_offer()


def _attach_agent_update(answer: dict, payload: dict) -> None:
    agent_release.attach_agent_update(answer, payload)


_win32_cache: bytes | None = None
_win32_lock = threading.Lock()


def _release_exe_bytes() -> bytes:
    local = _agent_exe_path()
    if not local:
        raise FileNotFoundError("GlowOpsAgent.exe is not published on this host")
    data = local.read_bytes()
    if not data.startswith(b"MZ"):
        raise RuntimeError("agent download is not a Windows executable")
    return data


def _agent_downloads_payload() -> dict:
    return agent_release.agent_download_status(AGENT_DIR)


def _win32_zip() -> bytes:
    """Generic Intune pack: the agent and the launcher. No join key."""
    global _win32_cache
    if _win32_cache is not None:
        return _win32_cache
    with _win32_lock:
        if _win32_cache is not None:
            return _win32_cache
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_STORED) as zf:
            zf.writestr("GlowOpsAgent-Win32/GlowOpsAgent.exe", _release_exe_bytes())
            for name in (
                "Open-GlowOpsAgent.cmd",
                "Install.ps1",
                "Register-GlowOpsTasks.ps1",
                "Run-Hidden.vbs",
                "Make-Tasks-Hidden.cmd",
            ):
                path = AGENT_DIR / name
                if path.is_file():
                    zf.write(path, arcname=f"GlowOpsAgent-Win32/{name}")
            zf.writestr(
                "GlowOpsAgent-Win32/README.txt",
                "Generic pack. No join key inside.\n"
                "Keyed Intune and RMM packages are minted from Deploy for one business.\n"
                "On one PC: unzip, run Open-GlowOpsAgent.cmd, and paste the URL, key, and password from Enroll.\n"
                "Silent install: run Install.ps1 as Administrator with a join key (hidden scheduled tasks).\n"
                "Already enrolled and seeing window flashes: run Make-Tasks-Hidden.cmd as Administrator.\n",
            )
        _win32_cache = buf.getvalue()
        return _win32_cache


def _agent_zip() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        exe = _agent_exe_path()
        if exe:
            zf.write(exe, arcname=f"glowops-agent/{AGENT_EXE_NAME}")
        sidecar = AGENT_DIR / "glowops.agent.json"
        if sidecar.is_file():
            zf.write(sidecar, arcname="glowops-agent/glowops.agent.json")
        py = AGENT_DIR / "agent.py"
        if py.is_file():
            zf.write(py, arcname="glowops-agent/agent.py")
        for name in (
            "Open-GlowOpsAgent.cmd",
            "Install.ps1",
            "Register-GlowOpsTasks.ps1",
            "Run-Hidden.vbs",
            "Make-Tasks-Hidden.cmd",
        ):
            path = AGENT_DIR / name
            if path.is_file():
                zf.write(path, arcname=f"glowops-agent/{name}")
        zf.writestr(
            "glowops-agent/README.txt",
            "GlowOps Agent (Windows)\n"
            "1. Prefer Open-GlowOpsAgent.cmd (clears download block / SmartScreen MOTW)\n"
            "2. Or double-click GlowOpsAgent.exe — paste join key + password from Partner → Enroll\n"
            "3. Installs register hidden check-in tasks by default (Run-Hidden.vbs)\n"
            "4. Already enrolled and seeing flashes: run Make-Tasks-Hidden.cmd as Administrator\n"
            "5. If Windows says it protected your PC: More info → Run anyway, or Unblock in Properties\n"
            f"Direct EXE: /download/{AGENT_EXE_NAME}\n"
            "Devices (Intune/RMM/SCCM): silent Install.ps1 in the Win32 package (hidden tasks by default)\n"
            "Partner console: /partner/\n",
        )
    return buf.getvalue()


def _content_type(path: Path) -> str:
    return {
        ".html": "text/html; charset=utf-8",
        ".css": "text/css; charset=utf-8",
        ".js": "application/javascript; charset=utf-8",
        ".svg": "image/svg+xml",
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".webp": "image/webp",
        ".gif": "image/gif",
        ".ico": "image/x-icon",
        ".xml": "application/xml",
        ".txt": "text/plain; charset=utf-8",
        ".json": "application/json; charset=utf-8",
        ".pdf": "application/pdf",
        ".toml": "text/plain; charset=utf-8",
    }.get(path.suffix.lower(), "application/octet-stream")


def _safe_file(root: Path, rel: str) -> Path | None:
    if not rel or ".." in Path(rel).parts:
        return None
    candidate = (root / rel).resolve()
    try:
        candidate.relative_to(root.resolve())
    except ValueError:
        return None
    return candidate if candidate.is_file() else None


def _checkin_call(fn, payload: object) -> tuple[int, dict]:
    body = payload if isinstance(payload, dict) else {}
    try:
        with CHECKIN.connection() as conn:
            return fn(conn, body)
    except CheckinBusy:
        return 503, {"error": "check-in busy"}
    except agent_checkin.StoreNotReady:
        return 503, {"error": "Apply migration 10 to the database.", "storageReady": False}
    except Exception as exc:
        print(f"check-in failed: {exc}", flush=True)
        return 500, {"error": "check-in failed"}


def _billing_summary(partner: dict) -> dict:
    from billing import (
        Billing,
        StripeClient,
        apply_license,
        device_count,
        known_cards,
        may_grant_free_use,
        partner_license,
        partner_roster,
        remember_card,
        stripe_key,
        reporting_deadline,
        trial_card_verdict,
    )
    from partners import list_partner_businesses

    businesses = list_partner_businesses(CONN, partner["id"])
    ids = [b["business_id"] for b in businesses]
    counted = device_count(CONN, ids)
    email = str(partner.get("email") or "")
    # Repair placeholder emails so Stripe can find the real subscription.
    try:
        from clerk_auth import clerk_user_primary_email, is_synthetic_partner_email
        from partners import ensure_clerk_partner

        if is_synthetic_partner_email(email):
            pid = str(partner.get("id") or "")
            uid = pid[6:] if pid.startswith("clerk_") else str(partner.get("clerkUserId") or partner.get("clerk_user_id") or "")
            real = clerk_user_primary_email(uid) if uid else ""
            if real:
                repaired = ensure_clerk_partner(
                    CONN,
                    partner_id=pid,
                    name=str(partner.get("name") or "Partner"),
                    email=real,
                )
                email = str(repaired.get("email") or real)
                partner["email"] = email
    except Exception as exc:
        print(f"billing email repair failed: {exc}", flush=True)
    license_mode = partner_license(CONN, partner["id"])
    key = stripe_key()
    if not key:
        summary = {"configured": False, "linked": False, "businessCount": len(ids), "deviceCount": counted}
    else:
        bill = Billing(StripeClient(key))
        summary = bill.summary(email, len(ids), counted)
    summary["email"] = email
    try:
        from clerk_auth import is_synthetic_partner_email

        summary["emailSynthetic"] = is_synthetic_partner_email(email)
    except Exception:
        summary["emailSynthetic"] = False
    summary = apply_license(summary, license_mode)
    try:
        from billing import seat_room

        room = seat_room(summary)
        summary["canAddBusiness"] = bool(room.get("canAddBusiness"))
        summary["seatLimit"] = room.get("seatLimit")
        if room.get("error"):
            summary["seatError"] = room["error"]
    except Exception as exc:
        print(f"billing seat room failed: {exc}", flush=True)
    try:
        summary["canGrantFree"] = may_grant_free_use(email, partner_roster(CONN))
    except Exception as exc:
        print(f"billing roster failed: {exc}", flush=True)
        summary["canGrantFree"] = partner.get("id") != "partner_demo"
    if summary.get("license") == "free" or not key:
        return summary
    fingerprint = str(summary.get("cardFingerprint") or "")
    customer = str(summary.get("customerId") or "")
    if summary.get("status") == "trialing" and fingerprint:
        if trial_card_verdict(fingerprint, known_cards(CONN), customer) == "reuse":
            try:
                bill.cancel(str(summary.get("subscriptionId") or ""))
            except Exception as exc:
                print(f"repeat trial cancel failed: {exc}", flush=True)
            summary["status"] = "canceled"
            summary["canAddBusiness"] = False
            summary["error"] = "This card already started a free trial."
        else:
            remember_card(CONN, fingerprint, customer)
    if summary.get("linked"):
        try:
            from billing import billable_device_count

            sub_id = str(summary["subscriptionId"])
            try:
                bill.ensure_platform(sub_id)
                summary["accountQuantity"] = 1
                summary["platformQuantity"] = 1
            except Exception as exc:
                print(f"billing platform ensure failed: {exc}", flush=True)
            status = str(summary.get("status") or "")
            billable = billable_device_count(counted, status=status, license_mode="stripe")
            bill.set_devices(sub_id, billable, status == "trialing")
            summary["deviceQuantity"] = billable
            summary["billableDeviceCount"] = billable
            summary["includedDevices"] = summary.get("includedDevices") or 5
        except Exception as exc:
            print(f"billing device sync failed: {exc}", flush=True)
            summary["deviceSyncError"] = str(exc)
    try:
        if summary.get("license") == "free" or summary.get("linked"):
            from enrollment import align_reporting

            align_reporting(
                CONN,
                partner["id"],
                reporting_deadline(summary),
                cap=summary.get("license") != "free" and str(summary.get("status") or "") == "trialing",
            )
    except Exception as exc:
        print(f"enrollment window sync failed: {exc}", flush=True)
    return summary


def _resolve_partner_email(partner: dict) -> str:
    """Prefer a real Clerk email over JWT-minted synthetic placeholders."""
    email = str(partner.get("email") or "").strip().lower()
    try:
        from clerk_auth import (
            clerk_user_emails,
            clerk_user_id_from_partner,
            is_synthetic_partner_email,
        )

        if not is_synthetic_partner_email(email):
            return email
        uid = clerk_user_id_from_partner(partner)
        emails = clerk_user_emails(uid) if uid else []
        if emails:
            email = emails[0]
            partner["email"] = email
            return email
    except Exception as exc:
        print(f"partner email resolve failed: {exc}", flush=True)
    return email


def _is_operator(partner: dict) -> bool:
    from billing import (
        is_platform_admin,
        owner_clerk_user_ids,
        owner_emails,
        partner_platform_admin,
        partner_roster,
    )
    from clerk_auth import (
        clerk_user_emails,
        clerk_user_id_from_partner,
        is_synthetic_partner_email,
    )

    if not partner or partner.get("id") == "partner_demo":
        return False
    # Clerk user id is always on the partner row / JWT sub — works even when
    # Backend email lookup fails (revoked or mismatched CLERK_SECRET_KEY).
    try:
        uid = clerk_user_id_from_partner(partner)
        if uid and uid in owner_clerk_user_ids():
            owners = sorted(owner_emails())
            if owners and is_synthetic_partner_email(str(partner.get("email") or "")):
                partner["email"] = owners[0]
            return True
    except Exception as exc:
        print(f"owner clerk id check failed: {exc}", flush=True)
    email = _resolve_partner_email(partner)
    # Owners must never depend on roster/DB — synthetic-email or roster outages
    # were bouncing brandon.sardelli@gmail.com onto the Stripe trial paywall.
    try:
        if email and email in owner_emails():
            return True
        if is_synthetic_partner_email(email) or not email:
            uid = clerk_user_id_from_partner(partner)
            owners = owner_emails()
            if uid and any(addr in owners for addr in clerk_user_emails(uid)):
                return True
    except Exception as exc:
        print(f"owner email check failed: {exc}", flush=True)
    try:
        return is_platform_admin(
            email,
            str(partner.get("id") or ""),
            partner_roster(CONN),
            partner_platform_admin(CONN, str(partner.get("id") or "")),
        )
    except Exception as exc:
        print(f"billing roster failed: {exc}", flush=True)
        try:
            return bool(email and email in owner_emails())
        except Exception:
            return False


def _admin_portal(partner: dict) -> bool:
    """Owner login, or a partner the owner has marked. Customers are refused."""
    from billing import admin_portal_allowed, partner_platform_admin
    from clerk_auth import (
        clerk_user_emails,
        clerk_user_id_from_partner,
        is_synthetic_partner_email,
    )

    if not partner or partner.get("id") == "partner_demo":
        return False
    uid = ""
    try:
        uid = clerk_user_id_from_partner(partner) or ""
    except Exception as exc:
        print(f"admin portal clerk id failed: {exc}", flush=True)
    email = _resolve_partner_email(partner)
    if (is_synthetic_partner_email(email) or not email) and uid:
        try:
            emails = clerk_user_emails(uid)
            if emails:
                email = emails[0]
                partner["email"] = email
        except Exception as exc:
            print(f"admin portal email failed: {exc}", flush=True)
    flagged = False
    try:
        flagged = partner_platform_admin(CONN, str(partner.get("id") or ""))
    except Exception as exc:
        print(f"admin portal flag failed: {exc}", flush=True)
    return admin_portal_allowed(email, str(partner.get("id") or ""), uid, flagged)


def _partner_access(partner: dict) -> dict:
    from billing import dashboard_access

    if not partner:
        return {"ok": False, "reason": "unpaid"}
    if _is_operator(partner):
        return dashboard_access(None, operator=True)
    try:
        return dashboard_access(_billing_summary(partner), operator=False)
    except Exception as exc:
        print(f"partner access check failed: {exc}", flush=True)
        return {"ok": False, "reason": "unpaid"}


_PARTNER_OPEN_PATHS = {
    "/api/partner/me",
    "/api/partner/billing",
    "/api/partner/billing/checkout",
    "/api/partner/billing/portal",
    "/api/partner/billing/license",
    "/api/partner/billing/keep-offer",
    "/api/partner/billing/seats",
    "/api/partner/support",
    "/api/partner/free-use/request",
    "/api/partner/free-use/options",
    "/api/partner/login",
    "/api/partner/logout",
}


def _partner_path_open(path: str) -> bool:
    clean = path.rstrip("/") or "/"
    if clean in _PARTNER_OPEN_PATHS:
        return True
    if clean.startswith("/api/partner/admin"):
        return True
    return False


def _admin_billing_rows() -> list[dict]:
    from billing import (
        Billing,
        StripeClient,
        StripeError,
        admin_account,
        device_count,
        ensure_billing_license,
        founding_email,
        is_platform_admin,
        owner_clerk_user_ids,
        owner_emails,
        partner_license,
        partner_platform_admin,
        partner_roster,
        stripe_key,
    )
    from clerk_auth import clerk_user_id_from_partner
    from partners import list_partner_businesses

    ensure_billing_license(CONN)
    roster = partner_roster(CONN)
    owner = founding_email(roster)

    rows = CONN.execute_native(
        """
        select id, name, email
        from public.partners
        where coalesce(active, true) is true
        order by created_at
        """
    ).fetchall()
    key = stripe_key()
    bill = Billing(StripeClient(key)) if key else None
    owners = owner_emails()
    owner_ids = owner_clerk_user_ids()
    out = []
    for row in rows:
        pid = str(row.get("id") or "")
        email = str(row.get("email") or "")
        email_l = email.lower()
        if pid == "partner_demo" or email_l == "partner@getglowop.com":
            continue
        if email_l.startswith("deleted+"):
            continue
        businesses = [
            b for b in list_partner_businesses(CONN, pid) if b.get("business_id") and b.get("business_id") != "demo"
        ]
        ids = [b["business_id"] for b in businesses]
        counted = device_count(CONN, ids)
        stripe_summary: dict = {"configured": bool(key), "linked": False}
        if bill and email and not email_l.endswith("@getglowop.internal"):
            try:
                stripe_summary = bill.summary(email, len(ids), counted)
                stripe_summary["configured"] = True
            except StripeError as exc:
                stripe_summary = {"configured": True, "linked": False, "error": str(exc)}
        account = admin_account(
            partner_id=pid,
            email=email,
            name=str(row.get("name") or ""),
            businesses=businesses,
            device_count=counted,
            license_mode=partner_license(CONN, pid),
            stripe=stripe_summary,
        )
        flagged = partner_platform_admin(CONN, pid)
        uid = clerk_user_id_from_partner({"id": pid})
        account["owner"] = email_l in owners or email_l == owner or (uid in owner_ids if uid else False)
        account["platformAdmin"] = is_platform_admin(email, pid, roster, flagged) or account["owner"]
        try:
            from trial_reminders import reminder_stamps

            account.update(reminder_stamps(CONN, pid))
        except Exception as exc:
            print(f"trial reminder stamps failed: {exc}", flush=True)
            account["day10SentAt"] = None
            account["finalSentAt"] = None
        out.append(account)
    return out


def _sync_license_to_stripe(email: str, mode: str) -> str | None:
    """Pause collection for free use, or start charging again. None when there is no subscription."""
    from billing import Billing, StripeClient, StripeError, stripe_key

    if not stripe_key() or not email:
        return None
    bill = Billing(StripeClient(stripe_key()))
    try:
        summary = bill.summary(email, 0, 0)
        sub_id = str(summary.get("subscriptionId") or "")
        if not sub_id:
            return None
        if mode == "free":
            bill.hold_for_free_use(sub_id)
        else:
            bill.release_free_use(sub_id)
    except StripeError as exc:
        return str(exc)
    return None


def _partner_email(partner_id: str) -> dict | None:
    rows = CONN.execute_native(
        "select id, name, email from public.partners where id = %s",
        (partner_id,),
    ).fetchall()
    return rows[0] if rows else None


class Handler(BaseHTTPRequestHandler):
    server_version = "GlowOps/0.2"

    def log_message(self, fmt: str, *args) -> None:
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    def handle_error(self) -> None:  # noqa: N802
        """A dropped socket becomes Railway's HTTP 502. Send the real error instead."""
        if getattr(self, "_handling_error", False):
            return
        self._handling_error = True
        traceback.print_exc()
        if getattr(self, "_responded", False):
            return
        exc_type, exc, _tb = sys.exc_info()
        text = "request failed"
        if exc is not None:
            text = f"{exc_type.__name__ if exc_type else 'Error'}: {exc}"
        text = " ".join(str(text).split())[:400]
        try:
            self._send(500, json.dumps({"error": text}).encode(), "application/json")
        except Exception:
            pass

    def _cors(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")

    def _send(self, status: int, body: bytes, content_type: str, extra: dict | None = None) -> None:
        self._responded = True
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self._cors()
        if extra:
            for k, v in extra.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _redirect(self, location: str, status: int = 302) -> None:
        self.send_response(status)
        self.send_header("Location", location)
        self.send_header("Content-Length", "0")
        self._cors()
        self.end_headers()

    def _serve_static_html(self, name: str, status: int = 200) -> bool:
        """Serve a file from STATIC_DIR with no-store. Returns False if missing."""
        f = STATIC_DIR / name
        if not f.is_file():
            return False
        self._send(
            status,
            f.read_bytes(),
            _content_type(f),
            {"Cache-Control": "no-store, max-age=0"},
        )
        return True

    def _wants_html(self) -> bool:
        accept = (self.headers.get("Accept") or "").lower()
        return "text/html" in accept or "*/*" in accept or not accept

    def _not_found(self) -> None:
        """JSON for APIs; branded HTML shell when a browser navigates to a missing path."""
        if self._wants_html() and self._serve_static_html("partner-not-found.html", status=404):
            return
        self._send(404, b'{"error":"not found"}', "application/json")

    def _cookie(self, name: str) -> str | None:
        raw = self.headers.get("Cookie")
        if not raw:
            return None
        jar = SimpleCookie()
        jar.load(raw)
        morsel = jar.get(name)
        return morsel.value if morsel else None

    def _bearer(self) -> str | None:
        auth = self.headers.get("Authorization") or ""
        if auth.lower().startswith("bearer "):
            return auth[7:].strip()
        return None

    def _session_partner(self):
        return partner_from_session(CONN, self._cookie("glowops_partner"))

    def _console_mode(self) -> str:
        raw = (self.headers.get("X-Glow-Console") or "").strip().lower()
        return raw if raw in ("demo", "admin", "account") else "account"

    def _actor_partner(self):
        """Signed-in partner (never the demo console stand-in)."""
        token = self._bearer()
        if token and token.count(".") == 2 and clerk_configured():
            claims = verify_bearer_token(token)
            if claims:
                from clerk_auth import clerk_user_primary_email, is_synthetic_partner_email

                stub = partner_from_claims(claims)
                email = str(stub.get("email") or "").strip()
                if is_synthetic_partner_email(email):
                    email = clerk_user_primary_email(str(claims.get("sub") or stub.get("clerkUserId") or "")) or email
                return ensure_clerk_partner(
                    CONN,
                    partner_id=stub["id"],
                    name=stub.get("name") or "Partner",
                    email=email or "",
                )
        return self._session_partner()

    def _demo_partner_dict(self):
        if DEMO_PARTNER and isinstance(DEMO_PARTNER.get("partner"), dict):
            return dict(DEMO_PARTNER["partner"])
        try:
            row = CONN.execute(
                "SELECT id, name, email FROM partners WHERE id = ?",
                ("partner_demo",),
            ).fetchone()
        except Exception:
            row = None
        if not row:
            return None
        if isinstance(row, dict):
            return {"id": row["id"], "name": row.get("name") or "Demo", "email": row.get("email") or ""}
        return {"id": row[0], "name": row[1] or "Demo", "email": row[2] or ""}

    def _partner_principal(self):
        """Signed-in partner used for Global Level data."""
        return self._actor_partner()

    def _demo_console_active(self, actor: dict | None = None) -> bool:
        partner = actor or self._actor_partner()
        return bool(partner and self._console_mode() == "demo" and _admin_portal(partner))

    def _ensure_operator_demo_fleet(self, partner: dict) -> None:
        """Demo console is the operator's own accounts plus the seeded Demo devices."""
        if not partner or partner.get("id") == "partner_demo":
            return
        try:
            from partners import bind_business

            bind_business(CONN, partner["id"], "demo", "Demo devices")
        except Exception as exc:
            print(f"demo devices bind failed: {exc}", flush=True)

    def _deny_locked_partner(self, path: str):
        """Block unpaid accounts from partner APIs (billing + me stay open)."""
        if not path.startswith("/api/partner"):
            return None
        if _partner_path_open(path):
            return None
        actor = self._actor_partner()
        if not actor:
            return self._send(401, b'{"error":"unauthorized"}', "application/json")
        if _is_operator(actor):
            return None
        access = _partner_access(actor)
        if access.get("ok"):
            return None
        status, body, ctype = _json_bytes(
            {
                "error": "Start a trial or get a free-use license before using the dashboard.",
                "access": access,
            },
            402,
        )
        return self._send(status, body, ctype)

    def _alerts_post(self, payload, action: str):
        partner = self._partner_principal()
        if not partner:
            return self._send(401, b'{"error":"unauthorized"}', "application/json")
        if not isinstance(payload, dict):
            payload = {}
        from alerts import delete_channel, delete_rule, list_state, run_rules, save_channel, save_rule

        try:
            if action == "rule":
                data = {"ok": True, "rule": save_rule(CONN, partner["id"], payload)}
            elif action == "rule-delete":
                data = {"ok": delete_rule(CONN, partner["id"], str(payload.get("id") or ""))}
            elif action == "channel":
                data = {"ok": True, "channel": save_channel(CONN, partner["id"], payload)}
            elif action == "channel-delete":
                data = {"ok": delete_channel(CONN, partner["id"], str(payload.get("id") or ""))}
            else:
                data = run_rules(CONN, partner["id"])
        except ValueError as exc:
            return self._send(400, json.dumps({"error": str(exc)}).encode(), "application/json")
        if action != "run":
            data = {**data, **list_state(CONN, partner["id"])}
        status, body, ctype = _json_bytes(data)
        return self._send(status, body, ctype)

    def _fleet_tenant_for_read(self, tenant: str) -> str | None:
        """Business id this caller may read. None means deny.

        Signed-in partners only see businesses they belong to. Anonymous callers
        only see the lab demo tenant, and only when GLOWOPS_SEED_DEMO=1.
        """
        asked = (tenant or "").strip()
        if asked in ("*", "all"):
            return None
        partner = self._partner_principal()
        actor = self._actor_partner()
        demo_on = os.environ.get("GLOWOPS_SEED_DEMO", "").strip() == "1"
        if actor and not _is_operator(actor) and not _partner_access(actor).get("ok"):
            return None
        if partner and asked == "demo" and actor and _is_operator(actor):
            if self._demo_console_active(actor):
                self._ensure_operator_demo_fleet(partner)
            return "demo"
        if partner and partner.get("id") != "partner_demo":
            # Never rewrite an explicit tenant=demo request into the home business.
            if not asked:
                from partners import ensure_partner_home_business

                asked = ensure_partner_home_business(CONN, partner).get("business_id") or ""
            if asked == "demo":
                return None
            if asked and partner_can(CONN, partner["id"], asked, "devices.read"):
                return asked
            return None
        if demo_on and asked in ("", "demo"):
            return "demo"
        return None

    def do_OPTIONS(self) -> None:  # noqa: N802
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)
        tenant = (qs.get("tenant") or [""])[0].strip()
        denied = self._deny_locked_partner(path)
        if denied is not None:
            return denied
        if path.startswith("/api/") and not path.startswith("/api/partner/"):
            partner_for_tenant = self._partner_principal()
            actor_for_tenant = self._actor_partner()
            # Signed-in customers use their own business. Admins may open the demo devices on purpose.
            if actor_for_tenant and not _is_operator(actor_for_tenant) and not _partner_access(actor_for_tenant).get("ok"):
                if path.rstrip("/") in ("/api/summary", "/api/devices", "/api/business", "/api/device-groups"):
                    return self._send(
                        402,
                        b'{"error":"Start a trial or get a free-use license before using the dashboard.","access":{"ok":false,"reason":"unpaid"}}',
                        "application/json",
                    )
            if partner_for_tenant and partner_for_tenant.get("id") != "partner_demo":
                if tenant == "demo" and actor_for_tenant and _is_operator(actor_for_tenant):
                    pass
                elif not tenant or tenant == "demo":
                    from partners import ensure_partner_home_business

                    try:
                        if actor_for_tenant and _partner_access(actor_for_tenant).get("ok"):
                            tenant = ensure_partner_home_business(CONN, partner_for_tenant).get("business_id") or ""
                    except Exception as exc:
                        print(f"home business failed: {exc}", flush=True)
            elif not tenant:
                if os.environ.get("GLOWOPS_SEED_DEMO", "").strip() == "1":
                    tenant = "demo"
                elif path.rstrip("/") in ("/api/summary", "/api/devices", "/api/business"):
                    status, body, ctype = _json_bytes(
                        {
                            "tenantId": None,
                            "businessId": None,
                            "businessName": None,
                            "deviceCount": 0,
                            "avgGlowScore": None,
                            "ghostCount": 0,
                            "repairBeforeReplaceCount": 0,
                            "manufacturingKgOnBooks": 0,
                            "glowOpKg": 0,
                            "glowOpGallons": 0,
                            "glowNextKg": 0,
                            "avoidablePurchasesIfExtended": 0,
                            "byCall": {
                                "keep": 0,
                                "repair": 0,
                                "redeploy": 0,
                                "refresh": 0,
                                "recycle": 0,
                                "ghost": 0,
                            },
                            "devices": [],
                            "count": 0,
                            "business": None,
                        }
                    )
                    return self._send(status, body, ctype)

        if path.rstrip("/") in ("/api/health", "/health"):
            status, body, ctype = _json_bytes(
                {
                    "ok": True,
                    "service": "glowops",
                    "app": "/app/",
                    "partner": "/partner/",
                    "demo": "/demo/",
                    "admin": "/admin/",
                    "mcp": "/mcp",
                    "fleetAuth": "none-demo",
                    "partnerAuth": "clerk+session+mcp-key" if clerk_configured() else "session+mcp-key",
                    "clerk": clerk_configured(),
                    "clerkPublishableSet": bool(
                        (os.environ.get("CLERK_PUBLISHABLE_KEY") or os.environ.get("NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY") or "").strip()
                    ),
                    "clerkSecretSet": bool((os.environ.get("CLERK_SECRET_KEY") or "").strip()),
                    "dataDir": "supabase",
                    "dataPersistent": True,
                    "database": "supabase",
                    "agentIntervals": {
                        "inventoryHours": agent_policy.INVENTORY_HOURS,
                        "heartbeatMinutes": agent_policy.HEARTBEAT_MINUTES,
                    },
                    # "migration-needed" until that supabase migration is applied.
                    "agentPolicy": "ready" if agent_policy.store_ready(CONN) else "migration-needed",
                    "deviceCheckin": "ready" if agent_checkin.store_ready(CONN) else "migration-needed",
                    "deviceGroups": "ready" if device_groups.store_ready(CONN) else "migration-needed",
                }
            )
            return self._send(status, body, ctype)

        # Scripts are not available. The queue is not readable from the page.
        if path.rstrip("/") == "/api/agent/jobs":
            return self._send(410, b'{"error":"Scripts are not available."}', "application/json")

        # ---- Agent properties: one business's collectors. ----
        if path.rstrip("/") == "/api/agent/policy":
            partner = self._partner_principal()
            if not partner or partner.get("id") == "partner_demo":
                return self._send(401, b'{"error":"sign in"}', "application/json")
            if not tenant or not partner_can(CONN, partner["id"], tenant, "devices.read"):
                return self._send(403, b'{"error":"business not assigned"}', "application/json")
            can_manage = partner_can(CONN, partner["id"], tenant, "agent.manage")
            try:
                answer = agent_policy.policy_view(CONN, tenant, can_manage)
            except Exception as exc:
                print(f"agent policy read failed: {exc}", flush=True)
                return self._send(500, b'{"error":"agent policy read failed"}', "application/json")
            status, body, ctype = _json_bytes(answer)
            return self._send(status, body, ctype)

        if path.rstrip("/") == "/api/partner/trend":
            partner = self._partner_principal()
            if not partner:
                return self._send(401, b'{"error":"unauthorized"}', "application/json")
            ids = [b["business_id"] for b in list_partner_businesses(CONN, partner["id"])]
            status, body, ctype = _json_bytes({"days": reporting_trend(CONN, ids)})
            return self._send(status, body, ctype)

        fleet_read = path.rstrip("/") in (
            "/api/summary",
            "/api/business",
            "/api/devices",
            "/api/device-groups",
            "/api/export.csv",
            "/api/trend",
        ) or path.startswith("/api/devices/")
        if fleet_read:
            allowed = self._fleet_tenant_for_read(tenant)
            if not allowed:
                return self._send(403, b'{"error":"business not assigned"}', "application/json")
            tenant = allowed

        if path.rstrip("/") == "/api/summary":
            summary = fleet_summary(CONN, tenant)
            try:
                actor = self._actor_partner()
                if actor and actor.get("id") != "partner_demo":
                    bill = _billing_summary(actor)
                    summary["reportWatermark"] = bool(bill.get("reportWatermark"))
                    summary["trialDeviceLimit"] = bill.get("trialDeviceLimit")
                    summary["billingStatus"] = bill.get("status")
            except Exception as exc:
                print(f"summary billing flags failed: {exc}", flush=True)
            status, body, ctype = _json_bytes(summary)
            return self._send(status, body, ctype)

        if path.rstrip("/") == "/api/trend":
            status, body, ctype = _json_bytes({"days": reporting_trend(CONN, [tenant])})
            return self._send(status, body, ctype)

        if path.rstrip("/") == "/api/logs":
            partner = self._partner_principal()
            if not partner or partner.get("id") == "partner_demo":
                return self._send(401, b'{"error":"sign in"}', "application/json")
            try:
                result = CONN.execute(
                    "SELECT business_id, action, meta, created_at FROM audit_events WHERE partner_id = ? ORDER BY created_at DESC LIMIT 200",
                    (partner["id"],),
                )
                logs = []
                for raw in result.fetchall():
                    row = dict(raw)
                    meta = row.get("meta")
                    if isinstance(meta, str):
                        try:
                            meta = json.loads(meta)
                        except json.JSONDecodeError:
                            meta = {"note": meta}
                    created = row.get("created_at")
                    logs.append({
                        "at": created.isoformat() if hasattr(created, "isoformat") else created,
                        "action": row.get("action"),
                        "businessId": row.get("business_id"),
                        "detail": meta if isinstance(meta, dict) else {},
                    })
            except Exception as exc:
                return self._send(500, json.dumps({"error": "logs unavailable"}).encode(), "application/json")
            return self._send(*_json_bytes({"logs": logs}))

        if path.rstrip("/") == "/api/business":
            status, body, ctype = _json_bytes(
                {"business": get_tenant(CONN, tenant), "tenantId": tenant}
            )
            return self._send(status, body, ctype)

        if path.rstrip("/") == "/api/devices":
            rows = list_devices(CONN, tenant)
            # Drop bulky raw_json from list responses — keeps the devices table reliable.
            slim = []
            for r in rows:
                item = dict(r)
                item.pop("raw_json", None)
                slim.append(item)
            status, body, ctype = _json_bytes({"tenantId": tenant, "devices": slim, "count": len(slim)})
            return self._send(status, body, ctype)

        if path.rstrip("/") == "/api/device-groups":
            partner = self._partner_principal()
            can_write = bool(
                partner
                and partner.get("id") != "partner_demo"
                and partner_can(CONN, partner["id"], tenant, "devices.write")
            )
            status, body, ctype = _json_bytes(device_groups.list_view(CONN, tenant, can_write))
            return self._send(status, body, ctype)

        if path.startswith("/api/devices/"):
            device_id = path[len("/api/devices/") :].strip("/")
            if not device_id:
                return self._send(400, b'{"error":"device id required"}', "application/json")
            rows = list_devices(CONN, tenant)
            match = next((dict(r) for r in rows if str(r.get("id")) == device_id), None)
            if not match:
                return self._send(404, b'{"error":"device not found"}', "application/json")
            inv = None
            raw = match.get("raw_json")
            if raw:
                try:
                    parsed = json.loads(raw) if isinstance(raw, str) else raw
                    inv = parsed.get("glowopsInventory") if isinstance(parsed, dict) else None
                    if inv is None and isinstance(parsed, dict) and parsed.get("device"):
                        inv = parsed
                    match["inventory"] = inv
                    match["raw"] = parsed
                except Exception:
                    match["inventory"] = None
                    match["raw"] = None
            status, body, ctype = _json_bytes({"tenantId": match.get("business_id") or match.get("tenant_id") or tenant, "device": match})
            return self._send(status, body, ctype)

        if path.rstrip("/") == "/api/export.csv":
            rows = list_devices(CONN, tenant)
            out = io.StringIO()
            w = csv.writer(out)
            w.writerow(
                [
                    "device_name",
                    "manufacturer",
                    "model",
                    "serial_number",
                    "call",
                    "glow_score",
                    "age_years",
                    "check_in_days",
                    "compliance_state",
                    "rationale",
                ]
            )
            for d in rows:
                w.writerow(
                    [
                        d.get("device_name"),
                        d.get("manufacturer"),
                        d.get("model"),
                        d.get("serial_number"),
                        d.get("call_label"),
                        d.get("glow_score"),
                        d.get("age_years"),
                        d.get("check_in_days"),
                        d.get("compliance_state"),
                        d.get("rationale"),
                    ]
                )
            data = out.getvalue().encode("utf-8")
            return self._send(
                200,
                data,
                "text/csv; charset=utf-8",
                {"Content-Disposition": f'attachment; filename="glowops-{tenant}.csv"'},
            )

        if path.rstrip("/") == "/api/config/public":
            status, body, ctype = _json_bytes(
                {
                    "clerk": public_clerk_config(),
                    "publicUrl": (os.environ.get("GLOWOPS_PUBLIC_URL") or "https://getglowop.com").rstrip("/"),
                    "authRequired": os.environ.get("GLOWOPS_REQUIRE_AUTH") == "1",
                }
            )
            return self._send(status, body, ctype)

        # Partner session APIs
        if path.rstrip("/") == "/api/partner/me":
            actor = self._actor_partner()
            if not actor:
                return self._send(401, b'{"error":"unauthorized"}', "application/json")
            partner = self._partner_principal() or actor
            operator = _is_operator(actor)
            admin_portal = _admin_portal(actor)
            # Persist owner email when we recognized them by Clerk user id only.
            try:
                from clerk_auth import is_synthetic_partner_email
                from billing import owner_emails

                stamped = str(actor.get("email") or "")
                if operator and is_synthetic_partner_email(stamped):
                    owners = sorted(owner_emails())
                    if owners:
                        actor = ensure_clerk_partner(
                            CONN,
                            partner_id=str(actor.get("id") or ""),
                            name=str(actor.get("name") or "Partner"),
                            email=owners[0],
                        )
                        partner = actor
            except Exception as exc:
                print(f"owner email stamp failed: {exc}", flush=True)
            access = _partner_access(actor)
            demo_console = self._demo_console_active(actor)
            try:
                from partners import ensure_partner_home_business

                if not access.get("ok") and not demo_console:
                    status, body, ctype = _json_bytes(
                        {
                            "partner": {
                                "id": actor.get("id"),
                                "email": actor.get("email"),
                                "name": actor.get("name"),
                            },
                            "operator": operator,
                            "adminPortal": admin_portal,
                            "console": "account",
                            "access": access,
                            "clerk": clerk_configured(),
                            "roles": [],
                            "primaryBusinessId": None,
                            "primaryBusinessName": None,
                            "permissions": permission_catalog(),
                        }
                    )
                    return self._send(status, body, ctype)

                keep_demo = demo_console or admin_portal
                if keep_demo:
                    self._ensure_operator_demo_fleet(partner)
                businesses = list_partner_businesses(CONN, partner["id"])
                if demo_console:
                    # Demo dashboard opens on the seeded Demo devices.
                    home = next(
                        (b for b in businesses if b.get("business_id") == "demo"),
                        businesses[0] if businesses else {"business_id": "demo", "business_name": "Demo devices"},
                    )
                else:
                    home = ensure_partner_home_business(CONN, partner)
                    if not keep_demo:
                        businesses = [b for b in businesses if b.get("business_id") != "demo"]
                roles = []
                for b in businesses:
                    bid = b["business_id"]
                    roles.append(
                        {
                            "businessId": bid,
                            "businessName": b.get("business_name") or bid,
                            "role": partner_role_on_business(CONN, partner["id"], bid) or "owner",
                        }
                    )
                status, body, ctype = _json_bytes(
                    {
                        "partner": partner,
                        "operator": operator,
                        "adminPortal": admin_portal,
                        "console": "demo" if demo_console else "account",
                        "access": access,
                        "clerk": clerk_configured(),
                        "roles": roles,
                        "primaryBusinessId": home.get("business_id"),
                        "primaryBusinessName": home.get("business_name"),
                        "permissions": permission_catalog(),
                    }
                )
                return self._send(status, body, ctype)
            except Exception as exc:
                print(f"partner me failed: {exc}", flush=True)
                status, body, ctype = _json_bytes(
                    {
                        "partner": partner,
                        "operator": operator,
                        "adminPortal": admin_portal,
                        "console": "demo" if demo_console else "account",
                        "access": access,
                        "clerk": clerk_configured(),
                        "roles": [],
                        "primaryBusinessId": None,
                        "primaryBusinessName": None,
                        "permissions": permission_catalog(),
                    }
                )
                return self._send(status, body, ctype)

        if path.rstrip("/") == "/api/partner/businesses":
            partner = self._partner_principal()
            if not partner:
                return self._send(401, b'{"error":"unauthorized"}', "application/json")
            demo_console = self._demo_console_active(partner)
            keep_demo = demo_console or _admin_portal(partner)
            if keep_demo:
                self._ensure_operator_demo_fleet(partner)
            businesses = list_partner_businesses(CONN, partner["id"])
            if not keep_demo:
                businesses = [b for b in businesses if b.get("business_id") != "demo"]
            status, body, ctype = _json_bytes({"businesses": businesses, "console": "demo" if demo_console else "account"})
            return self._send(status, body, ctype)

        if path.rstrip("/") == "/api/partner/billing":
            partner = self._actor_partner()
            if not partner:
                return self._send(401, b'{"error":"unauthorized"}', "application/json")
            summary = _billing_summary(partner)
            summary["access"] = _partner_access(partner)
            status, body, ctype = _json_bytes(summary)
            return self._send(status, body, ctype)

        if path.rstrip("/") == "/api/partner/free-use/options":
            from free_use_requests import survey_options
            from support_inbox import support_inbox

            status, body, ctype = _json_bytes(
                {**survey_options(), "supportEmail": support_inbox()}
            )
            return self._send(status, body, ctype)

        if path.rstrip("/") == "/api/partner/free-use/request":
            partner = self._actor_partner()
            if not partner:
                return self._send(401, b'{"error":"unauthorized"}', "application/json")
            from free_use_requests import latest_for_partner

            try:
                row = latest_for_partner(CONN, str(partner.get("id") or ""))
            except Exception as exc:
                print(f"free-use request read failed: {exc}", flush=True)
                return self._send(503, b'{"error":"Could not load free-use status."}', "application/json")
            status, body, ctype = _json_bytes({"request": row})
            return self._send(status, body, ctype)

        if path.rstrip("/") == "/api/partner/admin/free-use-requests":
            partner = self._actor_partner()
            if not partner:
                return self._send(401, b'{"error":"unauthorized"}', "application/json")
            if not _admin_portal(partner):
                return self._send(403, b'{"error":"You\'re unauthorized."}', "application/json")
            from free_use_requests import list_requests

            q = parse_qs(urlparse(self.path).query)
            status_filter = (q.get("status") or ["pending"])[0]
            try:
                rows = list_requests(CONN, status=status_filter)
            except Exception as exc:
                print(f"free-use admin list failed: {exc}", flush=True)
                return self._send(503, b'{"error":"Could not load free-use requests."}', "application/json")
            status, body, ctype = _json_bytes({"requests": rows})
            return self._send(status, body, ctype)

        if path.rstrip("/") == "/api/partner/admin/billing":
            partner = self._actor_partner()
            if not partner:
                return self._send(401, b'{"error":"unauthorized"}', "application/json")
            if not _admin_portal(partner):
                return self._send(403, b'{"error":"You\'re unauthorized."}', "application/json")
            try:
                accounts = _admin_billing_rows()
            except Exception as exc:
                print(f"admin billing failed: {exc}", flush=True)
                return self._send(503, b'{"error":"Could not load accounts."}', "application/json")
            status, body, ctype = _json_bytes({"accounts": accounts})
            return self._send(status, body, ctype)

        if path.rstrip("/") == "/api/partner/alerts":
            partner = self._partner_principal()
            if not partner:
                return self._send(401, b'{"error":"unauthorized"}', "application/json")
            from alerts import list_state

            status, body, ctype = _json_bytes(list_state(CONN, partner["id"]))
            return self._send(status, body, ctype)

        if path.rstrip("/") == "/api/partner/saved-reports":
            partner = self._partner_principal()
            if not partner:
                return self._send(401, b'{"error":"unauthorized"}', "application/json")
            business_id = (qs.get("businessId") or [""])[0].strip()
            if business_id and not partner_can(CONN, partner["id"], business_id, "devices.read"):
                return self._send(403, b'{"error":"not allowed for this account"}', "application/json")
            from saved_reports import list_saved_reports

            try:
                rows = list_saved_reports(CONN, partner["id"], business_id)
            except Exception as exc:
                print(f"saved reports list failed: {exc}", flush=True)
                return self._send(503, b'{"error":"Could not load reports."}', "application/json")
            status, body, ctype = _json_bytes({"reports": rows, "scope": "account" if business_id else "global"})
            return self._send(status, body, ctype)

        if path.rstrip("/") == "/api/repair-shops":
            from repair_map import find_repair_shops

            q = (qs.get("q") or [""])[0].strip()
            lat_s = (qs.get("lat") or [""])[0].strip()
            lng_s = (qs.get("lng") or [""])[0].strip()
            rad_s = (qs.get("radius_miles") or ["25"])[0].strip()
            try:
                lat = float(lat_s) if lat_s else None
                lng = float(lng_s) if lng_s else None
                rad = float(rad_s) if rad_s else 25.0
                data = find_repair_shops(query=q, lat=lat, lng=lng, radius_miles=rad)
            except ValueError as exc:
                status, body, ctype = _json_bytes({"error": str(exc)}, 400)
                return self._send(status, body, ctype)
            except Exception as exc:
                print(f"repair shops lookup failed: {exc}", flush=True)
                status, body, ctype = _json_bytes({"error": str(exc)}, 502)
                return self._send(status, body, ctype)
            status, body, ctype = _json_bytes(data)
            return self._send(status, body, ctype)

        if path.rstrip("/") == "/api/partner/portfolio":
            partner = self._partner_principal()
            if not partner:
                return self._send(401, b'{"error":"unauthorized"}', "application/json")
            businesses = list_partner_businesses(CONN, partner["id"])
            rolls = {
                "businessCount": len(businesses),
                "deviceCount": 0,
                "ghostCount": 0,
                "repairCount": 0,
                "avgGlowScore": None,
                "manufacturingKgOnBooks": 0,
                "glowOpKg": 0,
                "glowOpGallons": 0,
                "glowNextKg": 0,
                "byCall": {"keep": 0, "repair": 0, "redeploy": 0, "refresh": 0, "recycle": 0, "ghost": 0},
                "businesses": [],
            }
            glow_sum = 0
            glow_n = 0
            for b in businesses:
                bid = b["business_id"]
                s = fleet_summary(CONN, bid)
                rolls["deviceCount"] += int(s.get("deviceCount") or 0)
                rolls["ghostCount"] += int(s.get("ghostCount") or 0)
                rolls["repairCount"] += int(s.get("repairBeforeReplaceCount") or 0)
                rolls["manufacturingKgOnBooks"] += int(s.get("manufacturingKgOnBooks") or 0)
                rolls["glowOpKg"] += int(s.get("glowOpKg") or s.get("glowNextKg") or 0)
                rolls["glowOpGallons"] += int(s.get("glowOpGallons") or 0)
                rolls["glowNextKg"] += int(s.get("glowOpKg") or s.get("glowNextKg") or 0)
                for call, n in (s.get("byCall") or {}).items():
                    rolls["byCall"][call] = rolls["byCall"].get(call, 0) + int(n or 0)
                if s.get("avgGlowScore") is not None and s.get("deviceCount"):
                    glow_sum += int(s["avgGlowScore"]) * int(s["deviceCount"])
                    glow_n += int(s["deviceCount"])
                try:
                    activity = business_activity(CONN, bid)
                except Exception:
                    activity = {"firstCheckIn": None, "lastCheckIn": None}
                rolls["businesses"].append(
                    {
                        "businessId": bid,
                        "businessName": b.get("business_name") or s.get("businessName") or bid,
                        "deviceCount": s.get("deviceCount") or 0,
                        "avgGlowScore": s.get("avgGlowScore"),
                        "ghostCount": s.get("ghostCount") or 0,
                        "repairCount": s.get("repairBeforeReplaceCount") or 0,
                        "byCall": s.get("byCall") or {},
                        "firstCheckIn": activity["firstCheckIn"],
                        "lastCheckIn": activity["lastCheckIn"],
                        "canDeploy": partner_can(CONN, partner["id"], bid, "enroll.manage"),
                    }
                )
            urgent = ("recycle", "refresh", "ghost", "repair", "redeploy")
            rank = {name: i for i, name in enumerate(urgent)}
            at_risk = []
            for b in businesses:
                bid = b["business_id"]
                if not partner_can(CONN, partner["id"], bid, "devices.read"):
                    continue
                bname = b.get("business_name") or bid
                rows = CONN.execute(
                    """
                    SELECT id, device_name, serial_number, model, operating_system,
                           call_label, glow_score, rationale, battery_health
                    FROM devices WHERE tenant_id = ? AND call_label IN ('recycle','refresh','ghost','repair','redeploy')
                    """,
                    (bid,),
                ).fetchall()
                for d in rows:
                    call = str(d.get("call_label") or "keep").lower()
                    if call not in rank:
                        continue
                    at_risk.append(
                        {
                            "deviceId": d.get("id") or "",
                            "businessId": bid,
                            "businessName": bname,
                            "deviceName": d.get("device_name") or d.get("serial_number") or d.get("id"),
                            "model": d.get("model") or "",
                            "serial": d.get("serial_number") or "",
                            "operatingSystem": d.get("operating_system") or "",
                            "call": call,
                            "glowScore": d.get("glow_score"),
                            "rationale": d.get("rationale") or "",
                            "battery": d.get("battery_health"),
                        }
                    )
            at_risk.sort(
                key=lambda row: (
                    rank.get(row["call"], 9),
                    row["glowScore"] if row["glowScore"] is not None else 101,
                    str(row["businessName"] or ""),
                    str(row["deviceName"] or ""),
                )
            )
            rolls["atRiskCount"] = len(at_risk)
            rolls["atRisk"] = at_risk[:80]
            rolls["healthyCount"] = int(rolls["byCall"].get("keep") or 0)
            rolls["avgGlowScore"] = round(glow_sum / glow_n) if glow_n else None
            status, body, ctype = _json_bytes(rolls)
            return self._send(status, body, ctype)

        if path.rstrip("/") == "/api/partner/logo":
            partner = self._partner_principal()
            if not partner:
                return self._send(401, b'{"error":"unauthorized"}', "application/json")
            from partner_logo import get_business_logo, get_logo

            bid = (qs.get("businessId") or [""])[0].strip()
            if bid:
                if not partner_can(CONN, partner["id"], bid, "devices.read"):
                    return self._send(403, b'{"error":"business not assigned"}', "application/json")
                found = get_business_logo(CONN, bid)
            else:
                found = get_logo(CONN, partner["id"])
            if not found:
                return self._send(404, b'{"error":"no logo"}', "application/json")
            mime, blob = found
            return self._send(200, blob, mime, {"Cache-Control": "private, max-age=60"})

        if path.rstrip("/") == "/api/partner/agent-updates":
            partner = self._partner_principal()
            if not partner:
                return self._send(401, b'{"error":"unauthorized"}', "application/json")
            ready = agent_policy.auto_update_ready(CONN)
            status, body, ctype = _json_bytes(
                {
                    "autoUpdate": agent_policy.global_auto_update(CONN, partner["id"]) if ready else False,
                    "ready": ready,
                }
            )
            return self._send(status, body, ctype)

        if path.rstrip("/") == "/api/partner/logos":
            partner = self._partner_principal()
            if not partner:
                return self._send(401, b'{"error":"unauthorized"}', "application/json")
            from partner_logo import business_logo_ids, get_brand_name, get_logo

            ids = [
                b["business_id"]
                for b in list_partner_businesses(CONN, partner["id"])
                if partner_can(CONN, partner["id"], b["business_id"], "devices.read")
            ]
            status, body, ctype = _json_bytes(
                {
                    "global": get_logo(CONN, partner["id"]) is not None,
                    "brandName": get_brand_name(CONN, partner["id"]),
                    "businesses": business_logo_ids(CONN, ids),
                }
            )
            return self._send(status, body, ctype)

        if path.rstrip("/") == "/api/partner/mcp-keys":
            partner = self._partner_principal()
            if not partner:
                return self._send(401, b'{"error":"unauthorized"}', "application/json")
            status, body, ctype = _json_bytes({"keys": list_mcp_keys(CONN, partner["id"])})
            return self._send(status, body, ctype)

        if path.rstrip("/") == "/api/partner/enrollment-keys":
            partner = self._partner_principal()
            if not partner:
                return self._send(401, b'{"error":"unauthorized"}', "application/json")
            status, body, ctype = _json_bytes({"keys": list_enrollment_keys(CONN, partner["id"])})
            return self._send(status, body, ctype)

        if path.rstrip("/") == "/api/partner/rbac/catalog":
            partner = self._partner_principal()
            if not partner:
                return self._send(401, b'{"error":"unauthorized"}', "application/json")
            status, body, ctype = _json_bytes(
                {
                    "roles": ["owner", "admin", "operator", "viewer"],
                    "permissions": permission_catalog(),
                }
            )
            return self._send(status, body, ctype)

        if path.rstrip("/") == "/api/partner/members":
            partner = self._partner_principal()
            if not partner:
                return self._send(401, b'{"error":"unauthorized"}', "application/json")
            business_id = (qs.get("businessId") or qs.get("tenant") or [""])[0].strip()
            if not business_id:
                return self._send(400, b'{"error":"businessId required"}', "application/json")
            if not partner_can(CONN, partner["id"], business_id, "members.read"):
                return self._send(403, b'{"error":"forbidden"}', "application/json")
            status, body, ctype = _json_bytes(
                {
                    "businessId": business_id,
                    "myRole": partner_role_on_business(CONN, partner["id"], business_id),
                    "members": list_members(CONN, business_id),
                    "invitations": list_invitations(CONN, business_id),
                    "canManage": partner_can(CONN, partner["id"], business_id, "members.manage"),
                }
            )
            return self._send(status, body, ctype)

        if path.rstrip("/") == "/api/downloads":
            status, body, ctype = _json_bytes(_agent_downloads_payload())
            return self._send(status, body, ctype)

        if path.rstrip("/") in (f"/download/{AGENT_EXE_NAME}", "/download/agent.exe"):
            exe = _agent_exe_path()
            if exe:
                return self._send(
                    200,
                    exe.read_bytes(),
                    "application/vnd.microsoft.portable-executable",
                    {"Content-Disposition": f'attachment; filename="{AGENT_EXE_NAME}"'},
                )
            return self._send(404, AGENT_MISSING, "text/plain; charset=utf-8")

        if path.rstrip("/") == "/download/Open-GlowOpsAgent.cmd":
            cmd = AGENT_DIR / "Open-GlowOpsAgent.cmd"
            if cmd.is_file():
                return self._send(
                    200,
                    cmd.read_bytes(),
                    "application/x-bat",
                    {"Content-Disposition": 'attachment; filename="Open-GlowOpsAgent.cmd"'},
                )
            return self._send(404, b"Open-GlowOpsAgent.cmd missing", "text/plain; charset=utf-8")

        if path.rstrip("/") == "/download/GlowOps-Mac.sh":
            mac = AGENT_DIR / "GlowOps-Mac.sh"
            if mac.is_file():
                return self._send(
                    200,
                    mac.read_bytes().replace(b"\r\n", b"\n"),
                    "text/x-shellscript; charset=utf-8",
                    {"Content-Disposition": 'attachment; filename="GlowOps-Mac.sh"'},
                )
            return self._send(404, b"GlowOps-Mac.sh missing", "text/plain; charset=utf-8")

        if path.rstrip("/") == "/download/GlowOps-Linux.sh":
            linux = AGENT_DIR / "GlowOps-Linux.sh"
            if linux.is_file():
                return self._send(
                    200,
                    linux.read_bytes().replace(b"\r\n", b"\n"),
                    "text/x-shellscript; charset=utf-8",
                    {"Content-Disposition": 'attachment; filename="GlowOps-Linux.sh"'},
                )
            return self._send(404, b"GlowOps-Linux.sh missing", "text/plain; charset=utf-8")

        if path.rstrip("/") in ("/download/GlowOpsAgent-Win32.zip", "/download/agent-win32.zip"):
            try:
                data = _win32_zip()
            except Exception as exc:
                print(f"win32 pack failed: {exc}", flush=True)
                return self._send(502, b"Win32 pack is not available", "text/plain; charset=utf-8")
            return self._send(
                200,
                data,
                "application/zip",
                {"Content-Disposition": 'attachment; filename="GlowOpsAgent-Win32.zip"'},
            )

        if path.rstrip("/") == "/download/agent.zip":
            if _agent_exe_path() is None and not (AGENT_DIR / "agent.py").is_file():
                return self._send(404, AGENT_MISSING, "text/plain; charset=utf-8")
            data = _agent_zip()
            return self._send(
                200,
                data,
                "application/zip",
                {"Content-Disposition": 'attachment; filename="glowops-agent.zip"'},
            )

        if path.rstrip("/") == "/api/partner/intune/status":
            partner = self._partner_principal()
            if not partner:
                return self._send(401, b'{"error":"unauthorized"}', "application/json")
            business_id = (qs.get("businessId") or [""])[0].strip()
            if not business_id or not partner_can(CONN, partner["id"], business_id, "enroll.manage"):
                return self._send(403, b'{"error":"forbidden"}', "application/json")
            try:
                connection = intune_graph.get_connection(CONN, business_id)
            except Exception:
                connection = None
            status, body, ctype = _json_bytes(
                {
                    "configured": intune_graph.configured() or bool(intune_graph.business_app(CONN, business_id)),
                    "connected": bool(connection),
                    "connection": connection,
                    "canConnect": partner_can(CONN, partner["id"], business_id, "connections.manage"),
                }
            )
            return self._send(status, body, ctype)

        if path.rstrip("/") == "/partner/intune/callback":
            # The signed-in console finishes this, so a consent link sent to someone
            # else's admin cannot attach their directory to the sender's business.
            from urllib.parse import urlencode

            raw_state = (qs.get("state") or [""])[0]
            consented = (qs.get("admin_consent") or [""])[0].lower() == "true"
            if not consented:
                return self._redirect("/partner/?view=biz&intune=failed")
            return self._redirect(
                "/partner/?"
                + urlencode(
                    {
                        "view": "biz",
                        "intuneState": raw_state,
                        "intuneDirectory": (qs.get("tenant") or [""])[0].strip(),
                    }
                )
            )

        if path.rstrip("/") == "/partner/intune/setup-callback":
            # Browser Microsoft sign-in returns here; create the tenant app registration.
            from urllib.parse import urlencode

            err = (qs.get("error_description") or qs.get("error") or [""])[0]
            if err:
                return self._redirect("/partner/?" + urlencode({"view": "biz", "intune": "setup_failed", "detail": err[:180]}))
            code = (qs.get("code") or [""])[0].strip()
            raw_state = (qs.get("state") or [""])[0]
            tenant_hint = (qs.get("tenant") or ["organizations"])[0].strip() or "organizations"
            state = intune_graph.verify_state(raw_state)
            if not code or not state:
                return self._redirect("/partner/?" + urlencode({"view": "biz", "intune": "setup_expired"}))
            business_id = str(state.get("b") or "")
            partner_id = str(state.get("p") or "")
            redirect_uri = f"{_public_url()}/partner/intune/setup-callback"
            try:
                token_payload = intune_graph.exchange_setup_code(code, redirect_uri, tenant_hint)
                user_token = str(token_payload.get("access_token") or "")
                biz_name = _business_name(partner_id, business_id) if partner_id and business_id else "business"
                created = intune_graph.provision_tenant_app(user_token, biz_name)
                intune_graph.save_business_app(CONN, business_id, created["clientId"], created["clientSecret"])
                intune_graph.save_connection(
                    CONN,
                    business_id,
                    created["tenantId"],
                    scopes=(
                        "DeviceManagementManagedDevices.Read.All "
                        "DeviceManagementManagedDevices.PrivilegedOperations.All "
                        "DeviceManagementApps.ReadWrite.All"
                    ),
                )
                _audit(partner_id, business_id, "intune.register", {"clientId": created["clientId"], "via": "browser"})
            except intune_graph.IntuneError as exc:
                return self._redirect(
                    "/partner/?" + urlencode({"view": "biz", "intune": "setup_failed", "detail": str(exc)[:180]})
                )
            except Exception as exc:
                print(f"intune browser setup failed: {exc}", flush=True)
                return self._redirect("/partner/?" + urlencode({"view": "biz", "intune": "setup_failed"}))
            return self._redirect(
                "/partner/?"
                + urlencode({"view": "biz", "intune": "created", "businessId": business_id})
            )

        # Partner console + Clerk auth pages.
        # Clerk path routing hits /partner/sign-in/continue, /factor-one, /sso-callback, etc.
        # Those must serve the same HTML shells (SPA fallback) or the browser gets JSON 404.
        if path.rstrip("/") in ("/partner", "/partner/", "/admin", "/demo"):
            if self._serve_static_html("partner.html"):
                return
        if path == "/partner/sign-in" or path.startswith("/partner/sign-in/"):
            if self._serve_static_html("partner-sign-in.html"):
                return
        if path == "/partner/sign-up" or path.startswith("/partner/sign-up/"):
            if self._serve_static_html("partner-sign-up.html"):
                return
        if path.rstrip("/") == "/partner/accept-invite" or path.startswith("/partner/accept-invite/"):
            if self._serve_static_html("partner-accept-invite.html"):
                return
        if path.rstrip("/") == "/partner/sso-callback" or path.startswith("/partner/sso-callback/"):
            if self._serve_static_html("partner-sso-callback.html"):
                return
        # Clerk sometimes lands on /sso-callback at the site root.
        if path.rstrip("/") == "/sso-callback":
            if self._serve_static_html("partner-sso-callback.html"):
                return

        # Live app static under /app/
        if path == "/app" or path == "/app/":
            f = STATIC_DIR / "index.html"
            return self._send(
                200,
                f.read_bytes(),
                _content_type(f),
                {"Cache-Control": "no-store, max-age=0"},
            )
        if path.startswith("/app/"):
            rel = path[len("/app/") :]
            if not rel or rel.endswith("/"):
                rel = "index.html"
            f = _safe_file(STATIC_DIR, rel)
            if f:
                # HTML/JS/CSS change often during partner UX work — never serve stale shells.
                return self._send(
                    200,
                    f.read_bytes(),
                    _content_type(f),
                    {"Cache-Control": "no-store, max-age=0"},
                )
            return self._send(404, b'{"error":"not found"}', "application/json")

        if path.rstrip("/") in ("/live", "/dashboard-live"):
            return self._redirect("/app/")

        marketing_redirects = {
            "/why.html": "/why/calendar-refresh",
            "/report.html": "/features/glow-op-report",
            "/how.html": "/features/how-reports-are-made",
            "/deploy.html": "/integrations/deploy",
            "/cases.html": "/features/repair-pile",
            "/dashboard.html": "/features/harbor-clinic",
            "/calculator.html": "/resources/screening-calculator",
            "/tax.html": "/resources/tax-and-spend",
            "/sources.html": "/resources/sources",
            "/security.html": "/security/tenant-isolation",
            "/demo.html": "/start/demo",
            "/trial.html": "/start/trial",
            "/early.html": "/start/early-access",
        }
        old = path.rstrip("/") or "/"
        if old in marketing_redirects:
            return self._redirect(marketing_redirects[old], 301)

        if MARKETING_ROOT:
            rel = path.lstrip("/") or "index.html"
            if path.endswith("/") and path != "/":
                rel = path.strip("/") + "/index.html"
            direct = MARKETING_ROOT / rel
            if direct.is_dir() and (direct / "index.html").is_file():
                rel = str(Path(rel) / "index.html").replace("\\", "/")
            f = _safe_file(MARKETING_ROOT, rel)
            if f and "live" not in Path(rel).parts[:1]:
                return self._send(
                    200,
                    f.read_bytes(),
                    _content_type(f),
                    {"Cache-Control": "no-store, max-age=0"},
                )
            if path == "/" or path == "":
                index = MARKETING_ROOT / "index.html"
                if index.is_file():
                    return self._send(
                        200,
                        index.read_bytes(),
                        _content_type(index),
                        {"Cache-Control": "no-store, max-age=0"},
                    )

        if path in ("/", ""):
            return self._redirect("/app/")

        return self._not_found()

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        qs = parse_qs(parsed.query)
        try:
            payload = _read_json(self)
        except json.JSONDecodeError:
            return self._send(400, b'{"error":"invalid json"}', "application/json")

        denied = self._deny_locked_partner(path)
        if denied is not None:
            return denied

        if path == "/api/internal/trial-reminders":
            import hmac

            secret = (os.environ.get("TRIAL_REMINDER_SECRET") or "").strip()
            auth = self.headers.get("Authorization") or ""
            if not secret:
                return self._send(503, b'{"error":"trial reminder secret is not configured"}', "application/json")
            if not hmac.compare_digest(auth, f"Bearer {secret}"):
                return self._send(401, b'{"error":"unauthorized"}', "application/json")
            from trial_reminders import run_due_reminders

            result = run_due_reminders(CONN, _billing_summary)
            status, body, ctype = _json_bytes({"ok": True, **result})
            return self._send(status, body, ctype)

        if path == "/api/partner/saved-reports":
            partner = self._partner_principal()
            if not partner:
                return self._send(401, b'{"error":"unauthorized"}', "application/json")
            business_id = str((payload or {}).get("businessId") or "").strip()
            if business_id and not partner_can(CONN, partner["id"], business_id, "devices.read"):
                return self._send(403, b'{"error":"not allowed for this account"}', "application/json")
            from saved_reports import create_saved_report

            try:
                row = create_saved_report(CONN, partner["id"], business_id, payload or {})
            except ValueError as exc:
                return self._send(400, json.dumps({"error": str(exc)}).encode(), "application/json")
            except Exception as exc:
                print(f"saved report create failed: {exc}", flush=True)
                return self._send(503, b'{"error":"Could not save the report."}', "application/json")
            status, body, ctype = _json_bytes({"report": row})
            return self._send(status, body, ctype)

        if path == "/api/partner/saved-reports/delete":
            partner = self._partner_principal()
            if not partner:
                return self._send(401, b'{"error":"unauthorized"}', "application/json")
            business_id = str((payload or {}).get("businessId") or "").strip()
            report_id = str((payload or {}).get("id") or "").strip()
            if business_id and not partner_can(CONN, partner["id"], business_id, "devices.read"):
                return self._send(403, b'{"error":"not allowed for this account"}', "application/json")
            from saved_reports import delete_saved_report

            ok = delete_saved_report(CONN, partner["id"], business_id, report_id)
            if not ok:
                return self._send(404, b'{"error":"report not found"}', "application/json")
            status, body, ctype = _json_bytes({"ok": True})
            return self._send(status, body, ctype)

        if path == "/api/partner/billing/checkout":
            partner = self._actor_partner()
            if not partner:
                return self._send(401, b'{"error":"unauthorized"}', "application/json")
            from billing import (
                OPEN_STATUSES,
                Billing,
                StripeClient,
                StripeError,
                payment_link,
                stripe_key,
            )
            from clerk_auth import is_synthetic_partner_email

            # Operators / free-use can still open checkout when no Stripe sub is linked.
            summary = _billing_summary(partner)
            if summary.get("linked") and str(summary.get("status") or "") in OPEN_STATUSES:
                return self._send(
                    409,
                    b'{"error":"This account already has a GlowOps subscription. Open the Stripe portal."}',
                    "application/json",
                )
            public = (os.environ.get("GLOWOPS_PUBLIC_URL") or "https://getglowop.com").rstrip("/")
            email = str(summary.get("email") or partner.get("email") or "").strip().lower()
            # UI may show Clerk's real address while the partner row still has a
            # placeholder (@getglowop.internal). Resolve from Clerk before Stripe.
            if is_synthetic_partner_email(email):
                from clerk_auth import (
                    clerk_user_emails,
                    clerk_user_id_from_partner,
                    clerk_user_owns_email,
                    clerk_user_primary_email,
                )
                from partners import ensure_clerk_partner

                uid = clerk_user_id_from_partner(partner)
                known = clerk_user_emails(uid) if uid else []
                real = known[0] if known else (clerk_user_primary_email(uid) if uid else "")
                candidate = str(payload.get("email") or "").strip().lower()
                if candidate and not is_synthetic_partner_email(candidate):
                    if candidate in known or (uid and clerk_user_owns_email(uid, candidate)):
                        real = candidate
                    elif not known and uid and str(partner.get("id") or "").startswith("clerk_"):
                        # Clerk API unavailable — signed-in partner may still checkout
                        # with the address shown in the Clerk session UI.
                        real = candidate
                if real and not is_synthetic_partner_email(real):
                    repaired = ensure_clerk_partner(
                        CONN,
                        partner_id=str(partner.get("id") or ""),
                        name=str(partner.get("name") or "Partner"),
                        email=real,
                    )
                    email = str(repaired.get("email") or real).strip().lower()
                    partner["email"] = email
            if is_synthetic_partner_email(email):
                return self._send(
                    400,
                    b'{"error":"Checkout needs the email on your sign-in account. Refresh, or sign out and sign back in, then try again. Personal or work emails both work."}',
                    "application/json",
                )
            if not stripe_key():
                link = payment_link()
                if not link:
                    return self._send(503, b'{"error":"Stripe is not configured."}', "application/json")
                status, body, ctype = _json_bytes({"url": link, "fallback": True})
                return self._send(status, body, ctype)
            try:
                url = Billing(StripeClient(stripe_key())).start_trial_checkout(
                    email,
                    f"{public}/partner/?billing=ok",
                    f"{public}/partner/?billing=cancel",
                )
            except StripeError as exc:
                link = payment_link()
                status, body, ctype = _json_bytes(
                    {"error": str(exc), "url": link, "fallback": True},
                    200 if link else exc.status,
                )
                return self._send(status, body, ctype)
            status, body, ctype = _json_bytes({"url": url})
            return self._send(status, body, ctype)

        if path == "/api/partner/support":
            partner = self._actor_partner()
            if not partner:
                return self._send(401, b'{"error":"unauthorized"}', "application/json")
            from support_inbox import send_support_message, smtp_ready, support_inbox

            if not smtp_ready():
                inbox = support_inbox()
                status, body, ctype = _json_bytes(
                    {
                        "error": f"Email is not configured yet. Write to {inbox} and include your Partner ID from Settings.",
                        "mailto": inbox,
                    },
                    503,
                )
                return self._send(status, body, ctype)
            try:
                raw_id = str(partner.get("id") or "")
                code = (
                    raw_id.replace("clerk_user_", "")
                    .replace("clerk_", "")
                    .lstrip("#")
                    .upper()
                )
                result = send_support_message(
                    partner=partner,
                    topic=str(payload.get("topic") or "support"),
                    message=str(payload.get("message") or ""),
                    reply_email=str(payload.get("email") or partner.get("email") or ""),
                    page=str(payload.get("page") or ""),
                    partner_code=code,
                )
            except ValueError as exc:
                status, body, ctype = _json_bytes({"error": str(exc)}, 400)
                return self._send(status, body, ctype)
            except Exception as exc:
                print(f"support mail failed: {exc}", flush=True)
                status, body, ctype = _json_bytes(
                    {
                        "error": "Could not send right now. Email support@getglowop.com and include your Partner ID.",
                        "mailto": "support@getglowop.com",
                    },
                    502,
                )
                return self._send(status, body, ctype)
            status, body, ctype = _json_bytes(result)
            return self._send(status, body, ctype)

        if path.rstrip("/") == "/api/partner/free-use/request":
            partner = self._actor_partner()
            if not partner:
                return self._send(401, b'{"error":"unauthorized"}', "application/json")
            from free_use_requests import notify_new_request, submit_request

            try:
                row = submit_request(CONN, partner, payload or {})
                mail = notify_new_request(row or {})
            except ValueError as exc:
                status, body, ctype = _json_bytes({"error": str(exc)}, 400)
                return self._send(status, body, ctype)
            except Exception as exc:
                print(f"free-use request save failed: {exc}", flush=True)
                return self._send(503, b'{"error":"Could not save free-use request."}', "application/json")
            status, body, ctype = _json_bytes({"ok": True, "request": row, "notified": mail})
            return self._send(status, body, ctype)

        if path.startswith("/api/partner/admin/free-use-requests/") and path.rstrip("/").endswith("/decide"):
            partner = self._actor_partner()
            if not partner:
                return self._send(401, b'{"error":"unauthorized"}', "application/json")
            if not _admin_portal(partner):
                return self._send(403, b'{"error":"You\'re unauthorized."}', "application/json")
            from free_use_requests import decide_request

            parts = path.rstrip("/").split("/")
            # /api/partner/admin/free-use-requests/{id}/decide
            req_id = parts[-2] if len(parts) >= 2 else ""
            approve = bool((payload or {}).get("approve"))
            note = str((payload or {}).get("note") or "")
            try:
                row = decide_request(
                    CONN,
                    request_id=req_id,
                    approve=approve,
                    admin_partner=partner,
                    note=note,
                )
            except ValueError as exc:
                status, body, ctype = _json_bytes({"error": str(exc)}, 400)
                return self._send(status, body, ctype)
            except Exception as exc:
                print(f"free-use decide failed: {exc}", flush=True)
                return self._send(503, b'{"error":"Could not update free-use request."}', "application/json")
            status, body, ctype = _json_bytes({"ok": True, "request": row})
            return self._send(status, body, ctype)

        if path == "/api/partner/billing/seats":
            partner = self._partner_principal()
            if not partner:
                return self._send(401, b'{"error":"unauthorized"}', "application/json")
            # Client businesses are unlimited under the platform fee; device overage syncs automatically.
            status, body, ctype = _json_bytes(
                {
                    "error": (
                        "Client seats are no longer sold. The $50 platform fee includes "
                        "unlimited businesses and 5 devices; extra devices bill automatically."
                    ),
                    "ok": False,
                },
                400,
            )
            return self._send(status, body, ctype)

        if path == "/api/partner/billing/keep-offer":
            partner = self._partner_principal()
            if not partner:
                return self._send(401, b'{"error":"unauthorized"}', "application/json")
            from billing import Billing, StripeClient, StripeError, stripe_key

            accept = bool((payload or {}).get("accept"))
            summary = _billing_summary(partner)
            if summary.get("license") == "free":
                return self._send(400, b'{"error":"Free-use accounts do not use this offer."}', "application/json")
            if not summary.get("linked") or not summary.get("subscriptionId"):
                return self._send(400, b'{"error":"No subscription to update."}', "application/json")
            if not summary.get("keepOfferAvailable") and accept:
                return self._send(409, b'{"error":"This one-time offer is no longer available."}', "application/json")
            if not stripe_key():
                return self._send(503, b'{"error":"Stripe is not configured."}', "application/json")
            try:
                bill = Billing(StripeClient(stripe_key()))
                sub_id = str(summary["subscriptionId"])
                if accept:
                    bill.apply_keep_offer(sub_id)
                else:
                    bill.decline_keep_offer(sub_id, cancel=True)
            except StripeError as exc:
                status, body, ctype = _json_bytes({"error": str(exc)}, exc.status)
                return self._send(status, body, ctype)
            refreshed = _billing_summary(partner)
            status, body, ctype = _json_bytes({"ok": True, "accepted": accept, "billing": refreshed})
            return self._send(status, body, ctype)

        if path == "/api/partner/logo":
            partner = self._partner_principal()
            if not partner:
                return self._send(401, b'{"error":"unauthorized"}', "application/json")
            from partner_logo import (
                decode_upload,
                delete_business_logo,
                delete_logo,
                save_business_logo,
                save_logo,
            )

            if not isinstance(payload, dict):
                return self._send(400, b'{"error":"object required"}', "application/json")
            bid = str(payload.get("businessId") or "").strip()
            try:
                if bid and not partner_can(CONN, partner["id"], bid, "enroll.manage"):
                    return self._send(403, b'{"error":"forbidden"}', "application/json")
                if payload.get("remove"):
                    if bid:
                        delete_business_logo(CONN, bid)
                    else:
                        delete_logo(CONN, partner["id"])
                else:
                    mime, blob = decode_upload(str(payload.get("mime") or ""), str(payload.get("data") or ""))
                    if bid:
                        save_business_logo(CONN, bid, mime, blob)
                    else:
                        save_logo(CONN, partner["id"], mime, blob)
            except ValueError as exc:
                status, body, ctype = _json_bytes({"error": str(exc)}, 400)
                return self._send(status, body, ctype)
            except Exception as exc:
                if "partner_logos" in str(exc) or "business_logos" in str(exc):
                    return self._send(
                        503,
                        b'{"error":"run migration 07 and 08 before uploading a logo"}',
                        "application/json",
                    )
                print(f"logo save failed: {exc}", flush=True)
                return self._send(500, b'{"error":"logo save failed"}', "application/json")
            status, body, ctype = _json_bytes({"ok": True})
            return self._send(status, body, ctype)

        if path == "/api/partner/agent-updates":
            partner = self._partner_principal()
            if not partner:
                return self._send(401, b'{"error":"unauthorized"}', "application/json")
            if not isinstance(payload, dict) or "autoUpdate" not in payload:
                return self._send(400, b'{"error":"autoUpdate required"}', "application/json")
            on = bool(payload.get("autoUpdate"))
            ids = [
                b["business_id"]
                for b in list_partner_businesses(CONN, partner["id"])
                if b.get("business_id")
                and b["business_id"] != "demo"
                and partner_can(CONN, partner["id"], b["business_id"], "agent.manage")
            ]
            try:
                count = agent_policy.set_global_auto_update(CONN, partner["id"], ids, on)
            except agent_policy.StoreNotReady:
                return self._send(
                    503,
                    b'{"error":"Auto updates are not live yet. Apply migration 11 to the database.","ready":false}',
                    "application/json",
                )
            except Exception as exc:
                print(f"auto update save failed: {exc}", flush=True)
                return self._send(500, b'{"error":"auto update save failed"}', "application/json")
            agent_checkin.clear_policy_cache()
            status, body, ctype = _json_bytes({"ok": True, "autoUpdate": on, "businesses": count, "ready": True})
            return self._send(status, body, ctype)

        if path == "/api/partner/brand":
            partner = self._partner_principal()
            if not partner:
                return self._send(401, b'{"error":"unauthorized"}', "application/json")
            from partner_logo import save_brand_name

            if not isinstance(payload, dict):
                return self._send(400, b'{"error":"object required"}', "application/json")
            try:
                saved = save_brand_name(CONN, partner["id"], str(payload.get("name") or ""))
            except ValueError as exc:
                status, body, ctype = _json_bytes({"error": str(exc)}, 400)
                return self._send(status, body, ctype)
            except Exception as exc:
                print(f"brand name save failed: {exc}", flush=True)
                return self._send(500, b'{"error":"brand name save failed"}', "application/json")
            status, body, ctype = _json_bytes({"ok": True, "brandName": saved})
            return self._send(status, body, ctype)

        # ---- MCP (partner API key) ----
        if path in ("/mcp", "/mcp/"):
            partner = partner_from_mcp_key(CONN, self._bearer())
            if not partner:
                return self._send(401, b'{"error":"invalid or revoked MCP key"}', "application/json")
            if not isinstance(payload, dict):
                return self._send(400, b'{"error":"JSON-RPC object required"}', "application/json")
            # batch support
            if isinstance(payload.get("method"), str) or "method" in payload:
                result = handle_mcp_rpc(CONN, partner, payload)
                status, body, ctype = _json_bytes(result)
                return self._send(status, body, ctype)
            return self._send(400, b'{"error":"JSON-RPC method required"}', "application/json")

        # ---- Partner auth ----
        if path == "/api/business":
            tenant_id = str(
                payload.get("tenantId") or payload.get("businessId") or (qs.get("tenant") or ["demo"])[0]
            ).strip()
            name = str(payload.get("name") or payload.get("businessName") or "").strip()
            if not tenant_id:
                return self._send(400, b'{"error":"tenantId required"}', "application/json")
            if not name:
                return self._send(400, b'{"error":"name required"}', "application/json")
            partner = self._partner_principal()
            if partner and not partner_can(CONN, partner["id"], tenant_id, "business.write"):
                return self._send(403, b'{"error":"forbidden - need admin/owner"}', "application/json")
            biz = set_tenant_name(CONN, tenant_id, name)
            status, body, ctype = _json_bytes({"ok": True, "business": biz})
            return self._send(status, body, ctype)

        if path == "/api/partner/invitations":
            partner = self._partner_principal()
            if not partner:
                return self._send(401, b'{"error":"unauthorized"}', "application/json")
            if not isinstance(payload, dict):
                return self._send(400, b'{"error":"object required"}', "application/json")
            business_id = str(payload.get("businessId") or payload.get("tenantId") or "").strip()
            email = str(payload.get("email") or "").strip()
            role = str(payload.get("role") or "viewer").strip()
            if not business_id or not email:
                return self._send(400, b'{"error":"businessId and email required"}', "application/json")
            if not partner_can(CONN, partner["id"], business_id, "invite.create"):
                return self._send(403, b'{"error":"forbidden - need admin/owner to invite"}', "application/json")
            try:
                invited = create_invitation(
                    CONN,
                    business_id=business_id,
                    email=email,
                    role=role,
                    invited_by=partner["id"],
                )
            except ValueError as exc:
                return self._send(400, json.dumps({"error": str(exc)}).encode(), "application/json")
            status, body, ctype = _json_bytes(invited)
            return self._send(status, body, ctype)

        if path == "/api/partner/invitations/accept":
            partner = self._partner_principal()
            if not partner:
                return self._send(401, b'{"error":"unauthorized - sign in first"}', "application/json")
            token = str((payload or {}).get("token") or "").strip()
            if not token:
                return self._send(400, b'{"error":"token required"}', "application/json")
            result = accept_invitation(
                CONN,
                token=token,
                partner_id=partner["id"],
                partner_email=partner.get("email") or "",
            )
            if not result:
                return self._send(
                    400,
                    b'{"error":"invalid, expired, or email mismatch for invite"}',
                    "application/json",
                )
            status, body, ctype = _json_bytes(result)
            return self._send(status, body, ctype)

        if path.startswith("/api/partner/invitations/") and path.endswith("/revoke"):
            partner = self._partner_principal()
            if not partner:
                return self._send(401, b'{"error":"unauthorized"}', "application/json")
            inv_id = path[len("/api/partner/invitations/") : -len("/revoke")]
            business_id = str((payload or {}).get("businessId") or "").strip()
            if not business_id:
                return self._send(400, b'{"error":"businessId required"}', "application/json")
            if not partner_can(CONN, partner["id"], business_id, "members.manage"):
                return self._send(403, b'{"error":"forbidden"}', "application/json")
            ok = revoke_invitation(CONN, inv_id, business_id)
            status, body, ctype = _json_bytes({"ok": ok})
            return self._send(status if ok else 404, body, ctype)

        if path == "/api/partner/members/role":
            partner = self._partner_principal()
            if not partner:
                return self._send(401, b'{"error":"unauthorized"}', "application/json")
            business_id = str((payload or {}).get("businessId") or "").strip()
            target_id = str((payload or {}).get("partnerId") or "").strip()
            role = str((payload or {}).get("role") or "").strip()
            if not business_id or not target_id or not role:
                return self._send(400, b'{"error":"businessId, partnerId, role required"}', "application/json")
            if not partner_can(CONN, partner["id"], business_id, "members.manage"):
                return self._send(403, b'{"error":"forbidden"}', "application/json")
            updated = set_member_role(
                CONN, business_id=business_id, partner_id=target_id, role=role, actor_id=partner["id"]
            )
            if not updated:
                return self._send(400, b'{"error":"could not change role (last owner?)"}', "application/json")
            status, body, ctype = _json_bytes({"ok": True, "membership": updated})
            return self._send(status, body, ctype)

        if path == "/api/partner/members/revoke":
            partner = self._partner_principal()
            if not partner:
                return self._send(401, b'{"error":"unauthorized"}', "application/json")
            business_id = str((payload or {}).get("businessId") or "").strip()
            target_id = str((payload or {}).get("partnerId") or "").strip()
            if not business_id or not target_id:
                return self._send(400, b'{"error":"businessId and partnerId required"}', "application/json")
            if not partner_can(CONN, partner["id"], business_id, "members.manage"):
                return self._send(403, b'{"error":"forbidden"}', "application/json")
            ok = revoke_membership(
                CONN, business_id=business_id, partner_id=target_id, actor_id=partner["id"]
            )
            if not ok:
                return self._send(400, b'{"error":"could not remove member (last owner?)"}', "application/json")
            status, body, ctype = _json_bytes({"ok": True})
            return self._send(status, body, ctype)

        if path == "/api/partner/admin/trial-reminder":
            partner = self._actor_partner()
            if not partner:
                return self._send(401, b'{"error":"unauthorized"}', "application/json")
            if not _admin_portal(partner):
                return self._send(403, b'{"error":"You\'re unauthorized."}', "application/json")
            from trial_reminders import run_due_reminders, send_manual_reminder

            kind = str((payload or {}).get("kind") or "").strip().lower()
            if kind == "due":
                try:
                    result = run_due_reminders(CONN, _billing_summary)
                except Exception as exc:
                    print(f"manual due reminders failed: {exc}", flush=True)
                    return self._send(503, b'{"error":"Could not send due reminders."}', "application/json")
                status, body, ctype = _json_bytes({"ok": True, **result})
                return self._send(status, body, ctype)
            target = str((payload or {}).get("partnerId") or "").strip()
            found = _partner_email(target) if target else None
            if not found:
                return self._send(404, b'{"error":"account not found"}', "application/json")
            try:
                result = send_manual_reminder(CONN, found, _billing_summary(found), kind)
            except ValueError as exc:
                status, body, ctype = _json_bytes({"error": str(exc)}, 400)
                return self._send(status, body, ctype)
            except Exception as exc:
                print(f"manual trial reminder failed: {exc}", flush=True)
                status, body, ctype = _json_bytes({"error": str(exc) or "Could not send the reminder."}, 502)
                return self._send(status, body, ctype)
            status, body, ctype = _json_bytes(result)
            return self._send(status, body, ctype)

        if path == "/api/partner/admin/billing/license":
            partner = self._actor_partner()
            if not partner:
                return self._send(401, b'{"error":"unauthorized"}', "application/json")
            if not _admin_portal(partner):
                return self._send(403, b'{"error":"You\'re unauthorized."}', "application/json")
            from billing import set_partner_license

            target = str((payload or {}).get("partnerId") or "").strip()
            mode = str((payload or {}).get("mode") or "").strip().lower()
            if not target or mode not in ("free", "stripe"):
                return self._send(400, b'{"error":"partnerId and mode are required"}', "application/json")
            if target == "partner_demo":
                return self._send(400, b'{"error":"The demo account cannot hold a license."}', "application/json")
            found = _partner_email(target)
            if not found or str(found.get("email") or "").lower() == "partner@getglowop.com":
                return self._send(404, b'{"error":"account not found"}', "application/json")
            stripe_error = _sync_license_to_stripe(str(found.get("email") or ""), mode)
            if stripe_error:
                status, body, ctype = _json_bytes({"error": stripe_error}, 402)
                return self._send(status, body, ctype)
            try:
                set_partner_license(CONN, target, mode)
            except Exception as exc:
                print(f"admin license save failed: {exc}", flush=True)
                return self._send(503, b'{"error":"Could not save the license."}', "application/json")
            status, body, ctype = _json_bytes({"ok": True, "partnerId": target, "license": mode})
            return self._send(status, body, ctype)

        if path == "/api/partner/admin/access":
            partner = self._actor_partner()
            if not partner:
                return self._send(401, b'{"error":"unauthorized"}', "application/json")
            if not _admin_portal(partner):
                return self._send(403, b'{"error":"You\'re unauthorized."}', "application/json")
            from billing import (
                founding_email,
                owner_clerk_user_ids,
                owner_emails,
                partner_roster,
                set_partner_platform_admin,
            )
            from clerk_auth import clerk_user_id_from_partner

            target = str((payload or {}).get("partnerId") or "").strip()
            enabled = bool((payload or {}).get("admin"))
            confirmed = bool((payload or {}).get("confirmed"))
            if not confirmed:
                return self._send(
                    400,
                    b'{"error":"Confirm this admin change in the dialog before saving."}',
                    "application/json",
                )
            found = _partner_email(target) if target else None
            if not found or str(found.get("email") or "").lower() == "partner@getglowop.com":
                return self._send(404, b'{"error":"account not found"}', "application/json")
            email_l = str(found.get("email") or "").lower()
            uid = clerk_user_id_from_partner({"id": target})
            try:
                owner = founding_email(partner_roster(CONN))
            except Exception as exc:
                print(f"billing roster failed: {exc}", flush=True)
                return self._send(503, b'{"error":"Could not check the owner."}', "application/json")
            if email_l == owner or email_l in owner_emails() or (uid and uid in owner_clerk_user_ids()):
                return self._send(400, b'{"error":"The owner account stays an admin."}', "application/json")
            try:
                set_partner_platform_admin(CONN, target, enabled)
            except Exception as exc:
                print(f"admin access save failed: {exc}", flush=True)
                return self._send(503, b'{"error":"Could not save admin access."}', "application/json")
            status, body, ctype = _json_bytes({"ok": True, "partnerId": target, "admin": enabled})
            return self._send(status, body, ctype)

        if path == "/api/partner/admin/delete":
            partner = self._actor_partner()
            if not partner:
                return self._send(401, b'{"error":"unauthorized"}', "application/json")
            if not _admin_portal(partner):
                return self._send(403, b'{"error":"You\'re unauthorized."}', "application/json")
            from billing import (
                founding_email,
                owner_clerk_user_ids,
                owner_emails,
                partner_roster,
                set_partner_license,
                set_partner_platform_admin,
            )
            from clerk_auth import clerk_user_id_from_partner
            from partners import deactivate_partner

            target = str((payload or {}).get("partnerId") or "").strip()
            confirmed = bool((payload or {}).get("confirmed"))
            if not confirmed:
                return self._send(
                    400,
                    b'{"error":"Confirm deletion in the dialog before removing this account."}',
                    "application/json",
                )
            if not target or target == "partner_demo":
                return self._send(400, b'{"error":"account not found"}', "application/json")
            if target == str(partner.get("id") or ""):
                return self._send(400, b'{"error":"You cannot delete the account you are signed into."}', "application/json")
            found = _partner_email(target)
            if not found:
                return self._send(404, b'{"error":"account not found"}', "application/json")
            email_l = str(found.get("email") or "").lower()
            uid = clerk_user_id_from_partner({"id": target})
            try:
                owner = founding_email(partner_roster(CONN))
            except Exception as exc:
                print(f"billing roster failed: {exc}", flush=True)
                return self._send(503, b'{"error":"Could not check the owner."}', "application/json")
            if email_l == owner or email_l in owner_emails() or (uid and uid in owner_clerk_user_ids()):
                return self._send(400, b'{"error":"The owner account cannot be deleted."}', "application/json")
            try:
                set_partner_platform_admin(CONN, target, False)
            except Exception:
                pass
            try:
                set_partner_license(CONN, target, "stripe")
            except Exception:
                pass
            removed = deactivate_partner(CONN, target)
            if not removed:
                return self._send(503, b'{"error":"Could not delete this account."}', "application/json")
            status, body, ctype = _json_bytes(
                {
                    "ok": True,
                    "partnerId": target,
                    "email": removed.get("email"),
                }
            )
            return self._send(status, body, ctype)

        if path == "/api/partner/admin/billing/portal":
            partner = self._actor_partner()
            if not partner:
                return self._send(401, b'{"error":"unauthorized"}', "application/json")
            if not _admin_portal(partner):
                return self._send(403, b'{"error":"You\'re unauthorized."}', "application/json")
            from billing import Billing, StripeClient, StripeError, stripe_key

            target = str((payload or {}).get("partnerId") or "").strip()
            found = _partner_email(target) if target else None
            if not found:
                return self._send(404, b'{"error":"account not found"}', "application/json")
            if not stripe_key():
                return self._send(503, b'{"error":"Stripe is not configured"}', "application/json")
            bill = Billing(StripeClient(stripe_key()))
            summary = bill.summary(str(found.get("email") or ""), 0, 0)
            customer = str(summary.get("customerId") or "")
            if not customer:
                return self._send(
                    404,
                    b'{"error":"No Stripe customer for this email. Checkout has to use that same address."}',
                    "application/json",
                )
            public = (os.environ.get("GLOWOPS_PUBLIC_URL") or "https://getglowop.com").rstrip("/")
            try:
                url = bill.portal(customer, f"{public}/admin/")
            except StripeError as exc:
                status, body, ctype = _json_bytes({"error": str(exc)}, exc.status)
                return self._send(status, body, ctype)
            status, body, ctype = _json_bytes({"url": url})
            return self._send(status, body, ctype)

        if path == "/api/partner/billing/license":
            partner = self._partner_principal()
            if not partner:
                return self._send(401, b'{"error":"unauthorized"}', "application/json")
            from billing import may_grant_free_use, partner_roster, set_partner_license

            mode = str((payload or {}).get("mode") or "").strip().lower()
            if mode not in ("free", "stripe"):
                return self._send(400, b'{"error":"mode must be free or stripe"}', "application/json")
            email = str(partner.get("email") or "")
            if mode == "free":
                try:
                    allowed = may_grant_free_use(email, partner_roster(CONN))
                except Exception as exc:
                    print(f"billing roster failed: {exc}", flush=True)
                    allowed = partner.get("id") != "partner_demo"
                if not allowed:
                    return self._send(
                        403,
                        b'{"error":"Only the operator account can turn on free use."}',
                        "application/json",
                    )
            stripe_error = _sync_license_to_stripe(email, mode)
            if stripe_error:
                status, body, ctype = _json_bytes({"error": stripe_error}, 402)
                return self._send(status, body, ctype)
            try:
                saved = set_partner_license(CONN, partner["id"], mode)
            except Exception as exc:
                print(f"billing license save failed: {exc}", flush=True)
                return self._send(503, b'{"error":"Could not save the license."}', "application/json")
            summary = _billing_summary(partner)
            summary["license"] = saved
            status, body, ctype = _json_bytes(summary)
            return self._send(status, body, ctype)

        if path == "/api/partner/billing/portal":
            partner = self._partner_principal()
            if not partner:
                return self._send(401, b'{"error":"unauthorized"}', "application/json")
            from billing import Billing, StripeClient, StripeError, stripe_key

            summary = _billing_summary(partner)
            if summary.get("license") == "free":
                return self._send(
                    409,
                    b'{"error":"This account is on free use. Turn on real billing before opening the Stripe page."}',
                    "application/json",
                )
            if not summary.get("linked"):
                return self._send(
                    404,
                    b'{"error":"No GlowOps subscription for this sign-in email. Checkout has to use that same email."}',
                    "application/json",
                )
            if not stripe_key():
                return self._send(503, b'{"error":"Stripe is not configured"}', "application/json")
            public = (os.environ.get("GLOWOPS_PUBLIC_URL") or "https://getglowop.com").rstrip("/")
            try:
                url = Billing(StripeClient(stripe_key())).portal(
                    str(summary["customerId"]),
                    f"{public}/partner/",
                )
            except StripeError as exc:
                status, body, ctype = _json_bytes({"error": str(exc)}, exc.status)
                return self._send(status, body, ctype)
            status, body, ctype = _json_bytes({"url": url})
            return self._send(status, body, ctype)

        if path == "/api/partner/businesses/unbind":
            partner = self._partner_principal()
            if not partner:
                return self._send(401, b'{"error":"unauthorized"}', "application/json")
            from partners import unbind_business

            business_id = str((payload or {}).get("businessId") or (payload or {}).get("tenantId") or "").strip()
            if not business_id:
                return self._send(400, b'{"error":"businessId required"}', "application/json")
            if not partner_can(CONN, partner["id"], business_id, "business.write"):
                return self._send(403, b'{"error":"forbidden - need admin/owner"}', "application/json")
            ok = unbind_business(CONN, partner["id"], business_id)
            if not ok:
                return self._send(404, b'{"error":"business not linked"}', "application/json")
            from billing import Billing, StripeClient, StripeError, removal_plan, stripe_key

            billing_out: dict = {"ok": True, "businessId": business_id}
            try:
                summary = _billing_summary(partner)
                if summary.get("license") != "free" and summary.get("linked") and stripe_key():
                    plan = removal_plan(
                        str(summary.get("status") or ""),
                        int(summary.get("accountQuantity") or 0),
                        int(summary.get("businessCount") or 0),
                    )
                    bill = Billing(StripeClient(stripe_key()))
                    sub_id = str(summary.get("subscriptionId") or "")
                    if plan.get("cancel") and sub_id:
                        bill.cancel_at_period_end(sub_id)
                        billing_out["canceledAtPeriodEnd"] = True
            except StripeError as exc:
                billing_out["billingError"] = str(exc)
            except Exception as exc:
                print(f"billing shrink on unbind failed: {exc}", flush=True)
                billing_out["billingError"] = str(exc)
            status, body, ctype = _json_bytes(billing_out)
            return self._send(status, body, ctype)

        if path == "/api/partner/businesses":
            partner = self._partner_principal()
            if not partner:
                return self._send(401, b'{"error":"unauthorized"}', "application/json")
            if not isinstance(payload, dict):
                return self._send(400, b'{"error":"object required"}', "application/json")
            from partners import new_business_id

            name = str(payload.get("name") or payload.get("businessName") or "").strip()
            raw_id = str(payload.get("businessId") or payload.get("id") or "").strip().lower()
            if not name:
                return self._send(400, b'{"error":"name required"}', "application/json")
            # Opaque biz_ ids by default. Optional slug only if it looks intentional (not Clerk-derived).
            if raw_id and not raw_id.startswith("clerk") and "@" not in raw_id and raw_id not in ("*", "all", "demo"):
                slug = re.sub(r"[^a-z0-9]+", "-", raw_id).strip("-")[:40]
                business_id = slug if slug.startswith("biz_") else f"biz_{slug}" if slug else new_business_id()
            else:
                business_id = new_business_id()
            if business_id in ("*", "all", "demo"):
                return self._send(400, b'{"error":"reserved business id"}', "application/json")
            from billing import addition_plan, free_use_plan, operate_entitlement

            summary = _billing_summary(partner)
            entitled = operate_entitlement(summary)
            if not entitled.get("ok"):
                status, body, ctype = _json_bytes({"error": entitled.get("error")}, 402)
                return self._send(status, body, ctype)
            if summary.get("license") == "free":
                plan = free_use_plan(int(summary.get("businessCount") or 0))
                if not plan.get("ok"):
                    status, body, ctype = _json_bytes({"error": plan.get("error")}, 402)
                    return self._send(status, body, ctype)
            elif summary.get("error"):
                status, body, ctype = _json_bytes({"error": summary["error"]}, 402)
                return self._send(status, body, ctype)
            else:
                plan = addition_plan(
                    str(summary.get("status") or ""),
                    int(summary.get("accountQuantity") or 0),
                    int(summary.get("businessCount") or 0),
                )
                if not plan.get("ok"):
                    status, body, ctype = _json_bytes({"error": plan.get("error")}, 402)
                    return self._send(status, body, ctype)
            set_tenant_name(CONN, business_id, name)
            bind_business(CONN, partner["id"], business_id, name)
            try:
                agent_policy.inherit_auto_update(CONN, partner["id"], business_id)
            except Exception as exc:
                print(f"auto update inherit failed: {exc}", flush=True)
            status, body, ctype = _json_bytes(
                {
                    "ok": True,
                    "business": {"business_id": business_id, "business_name": name},
                }
            )
            return self._send(status, body, ctype)

        if path == "/api/partner/alerts/rules":
            return self._alerts_post(payload, "rule")
        if path == "/api/partner/alerts/rules/delete":
            return self._alerts_post(payload, "rule-delete")
        if path == "/api/partner/alerts/channels":
            return self._alerts_post(payload, "channel")
        if path == "/api/partner/alerts/channels/delete":
            return self._alerts_post(payload, "channel-delete")
        if path == "/api/partner/alerts/run":
            return self._alerts_post(payload, "run")

        if path == "/api/partner/login":
            if not isinstance(payload, dict):
                return self._send(400, b'{"error":"object required"}', "application/json")
            partner = authenticate_partner(
                CONN, str(payload.get("email") or ""), str(payload.get("password") or "")
            )
            if not partner:
                return self._send(401, b'{"error":"invalid credentials"}', "application/json")
            token = create_session(CONN, partner["id"])
            operator = _is_operator(partner)
            status, body, ctype = _json_bytes(
                {
                    "ok": True,
                    "partner": partner,
                    "operator": operator,
                    "adminPortal": _admin_portal(partner),
                    "access": _partner_access(partner),
                    "roles": [],
                }
            )
            cookie = (
                f"glowops_partner={token}; Path=/; HttpOnly; SameSite=Lax; Max-Age={12 * 3600}"
            )
            return self._send(status, body, ctype, {"Set-Cookie": cookie})

        if path == "/api/partner/logout":
            revoke_session(CONN, self._cookie("glowops_partner"))
            status, body, ctype = _json_bytes({"ok": True})
            return self._send(
                status,
                body,
                ctype,
                {"Set-Cookie": "glowops_partner=; Path=/; HttpOnly; Max-Age=0"},
            )

        if path == "/api/partner/mcp-keys":
            partner = self._partner_principal()
            if not partner:
                return self._send(401, b'{"error":"unauthorized"}', "application/json")
            # MCP mint is partner-scoped; require admin on at least one business or any membership
            businesses = list_partner_businesses(CONN, partner["id"])
            if businesses and not any(
                partner_can(CONN, partner["id"], b["business_id"], "settings.mcp") for b in businesses
            ):
                return self._send(403, b'{"error":"forbidden - need admin/owner for MCP keys"}', "application/json")
            label = "Default"
            if isinstance(payload, dict):
                label = str(payload.get("label") or "Default")
            minted = mint_mcp_key(CONN, partner["id"], label=label, scopes="read")
            status, body, ctype = _json_bytes(minted)
            return self._send(status, body, ctype)

        if path.startswith("/api/partner/mcp-keys/") and path.endswith("/revoke"):
            partner = self._partner_principal()
            if not partner:
                return self._send(401, b'{"error":"unauthorized"}', "application/json")
            key_id = path[len("/api/partner/mcp-keys/") : -len("/revoke")]
            ok = revoke_mcp_key(CONN, partner["id"], key_id)
            if not ok:
                return self._send(404, b'{"error":"key not found"}', "application/json")
            status, body, ctype = _json_bytes({"ok": True, "id": key_id})
            return self._send(status, body, ctype)

        if path == "/api/partner/enrollment-keys":
            partner = self._partner_principal()
            if not partner:
                return self._send(401, b'{"error":"unauthorized"}', "application/json")
            if not isinstance(payload, dict):
                return self._send(400, b'{"error":"object required"}', "application/json")
            business_id = str(payload.get("businessId") or "").strip()
            if not business_id or not partner_can(CONN, partner["id"], business_id, "enroll.manage"):
                return self._send(403, b'{"error":"forbidden - need operator+ to enroll"}', "application/json")
            from billing import join_ttl_hours, operate_entitlement

            # Demo console may mint for the demo tenant without a paid seat.
            demo_ok = business_id == "demo" and self._demo_console_active(partner)
            summary = _billing_summary(partner)
            if not demo_ok:
                entitled = operate_entitlement(summary)
                if not entitled.get("ok"):
                    status, body, ctype = _json_bytes({"error": entitled.get("error")}, 402)
                    return self._send(status, body, ctype)
            ttl = join_ttl_hours(summary, int(payload.get("ttlHours") or 24))
            label = str(payload.get("label") or "Device join")
            minted = mint_enrollment_key(
                CONN,
                partner_id=partner["id"],
                business_id=business_id,
                label=label,
                ttl_hours=ttl,
            )
            status, body, ctype = _json_bytes(minted)
            return self._send(status, body, ctype)

        if path.startswith("/api/partner/enrollment-keys/") and path.endswith("/revoke"):
            partner = self._partner_principal()
            if not partner:
                return self._send(401, b'{"error":"unauthorized"}', "application/json")
            key_id = path[len("/api/partner/enrollment-keys/") : -len("/revoke")]
            ok = revoke_enrollment_key(CONN, partner["id"], key_id)
            if not ok:
                return self._send(404, b'{"error":"key not found"}', "application/json")
            status, body, ctype = _json_bytes({"ok": True, "id": key_id})
            return self._send(status, body, ctype)

        if path == "/api/partner/deploy-kit":
            partner = self._partner_principal()
            if not partner:
                return self._send(401, b'{"error":"unauthorized"}', "application/json")
            if not isinstance(payload, dict):
                return self._send(400, b'{"error":"object required"}', "application/json")
            business_id = str(payload.get("businessId") or "").strip()
            channel = str(payload.get("channel") or "").strip()
            if channel not in deploy_kits.CHANNELS:
                return self._send(400, b'{"error":"channel must be intune, rmm, or device"}', "application/json")
            if not business_id or not partner_can(CONN, partner["id"], business_id, "enroll.manage"):
                return self._send(403, b'{"error":"forbidden - need operator+ to deploy"}', "application/json")
            from billing import join_ttl_hours, operate_entitlement

            demo_ok = business_id == "demo" and self._demo_console_active(partner)
            summary = _billing_summary(partner)
            if not demo_ok:
                entitled = operate_entitlement(summary)
                if not entitled.get("ok"):
                    status, body, ctype = _json_bytes({"error": entitled.get("error")}, 402)
                    return self._send(status, body, ctype)
            ttl = join_ttl_hours(summary, int(payload.get("ttlHours") or deploy_kits.DEFAULT_TTL_HOURS[channel]))
            name = _business_name(partner["id"], business_id)
            who = partner.get("email") or partner.get("name") or partner["id"]
            minted = mint_enrollment_key(
                CONN,
                partner_id=partner["id"],
                business_id=business_id,
                label=f"{ {'intune': 'Intune', 'rmm': 'RMM', 'device': 'Device'}[channel] } package · {who}"[:64],
                ttl_hours=ttl,
            )
            base = f"GlowOps-{deploy_kits.slug(name)}"
            if channel == "intune":
                data, _ = deploy_kits.intune_bundle(minted, name)
                filename, ctype = f"{base}-Intune.zip", "application/zip"
            elif channel == "rmm":
                data = deploy_kits.rmm_script(minted, name)
                filename, ctype = f"{base}-RMM.ps1", "text/plain; charset=utf-8"
            else:
                data = deploy_kits.device_zip(minted, name)
                filename, ctype = f"{base}-Install.zip", "application/zip"
            _audit(partner["id"], business_id, "deploy.download",
                   {"channel": channel, "keyId": minted["id"], "expiresAt": minted["expiresAt"]})
            return self._send(
                200,
                data,
                ctype,
                {
                    "Content-Disposition": f'attachment; filename="{filename}"',
                    "Cache-Control": "no-store",
                    "X-GlowOps-Key-Id": minted["id"],
                    "X-GlowOps-Expires": minted["expiresAt"],
                    "Access-Control-Expose-Headers": "Content-Disposition, X-GlowOps-Key-Id, X-GlowOps-Expires",
                },
            )

        if path in ("/api/partner/intune/connect", "/api/partner/intune/complete", "/api/partner/intune/disconnect"):
            partner = self._partner_principal()
            if not partner:
                return self._send(401, b'{"error":"unauthorized"}', "application/json")
            if not isinstance(payload, dict):
                return self._send(400, b'{"error":"object required"}', "application/json")
            if not intune_graph.configured():
                return self._send(503, b'{"error":"Intune push is not set up on this host yet"}', "application/json")
            if path.endswith("/complete"):
                state = intune_graph.verify_state(str(payload.get("state") or ""))
                directory = str(payload.get("directoryId") or "").strip()
                if not state or state.get("p") != partner["id"]:
                    return self._send(403, b'{"error":"this consent link was started by someone else or expired"}', "application/json")
                if not re.fullmatch(r"[0-9a-fA-F-]{36}", directory):
                    return self._send(400, b'{"error":"Microsoft did not return a directory id"}', "application/json")
                business_id = state["b"]
            else:
                business_id = str(payload.get("businessId") or "").strip()
            if not business_id or not partner_can(CONN, partner["id"], business_id, "connections.manage"):
                return self._send(403, b'{"error":"forbidden - need admin or owner"}', "application/json")
            if path.endswith("/connect"):
                url = intune_graph.consent_url(
                    intune_graph.sign_state(partner["id"], business_id),
                    f"{_public_url()}/partner/intune/callback",
                )
                status, body, ctype = _json_bytes({"consentUrl": url})
                return self._send(status, body, ctype)
            if path.endswith("/complete"):
                intune_graph.save_connection(CONN, business_id, directory)
                _audit(partner["id"], business_id, "intune.connect", {"directoryId": directory})
                status, body, ctype = _json_bytes({"ok": True, "businessId": business_id})
                return self._send(status, body, ctype)
            intune_graph.clear_connection(CONN, business_id)
            _audit(partner["id"], business_id, "intune.disconnect", {})
            status, body, ctype = _json_bytes({"ok": True})
            return self._send(status, body, ctype)

        if path in ("/api/partner/intune/setup-script", "/api/partner/intune/setup-start"):
            # setup-script kept as alias; browser Microsoft sign-in creates the app (no PowerShell).
            partner = self._partner_principal()
            if not partner or partner.get("id") == "partner_demo":
                return self._send(401, b'{"error":"sign in"}', "application/json")
            if not isinstance(payload, dict):
                return self._send(400, b'{"error":"object required"}', "application/json")
            business_id = str(payload.get("businessId") or "").strip()
            if not business_id or not partner_can(CONN, partner["id"], business_id, "connections.manage"):
                return self._send(403, b'{"error":"forbidden - need admin or owner"}', "application/json")
            if not intune_graph.configured():
                return self._send(
                    503,
                    b'{"error":"Set GLOWOPS_INTUNE_CLIENT_ID and GLOWOPS_INTUNE_CLIENT_SECRET on the host, then try again."}',
                    "application/json",
                )
            try:
                url = intune_graph.setup_auth_url(
                    intune_graph.sign_state(partner["id"], business_id),
                    f"{_public_url()}/partner/intune/setup-callback",
                )
            except intune_graph.IntuneError as exc:
                status, body, ctype = _json_bytes({"error": str(exc)}, 503)
                return self._send(503, body, ctype)
            _audit(partner["id"], business_id, "intune.setup", {"via": "browser"})
            status, body, ctype = _json_bytes({"authUrl": url, "role": intune_graph.ROLE_NOTE})
            return self._send(status, body, ctype)

        if path == "/api/partner/intune/register":
            # The signed-in Microsoft admin's script posts the new app. One-time token, not a Clerk session.
            if not isinstance(payload, dict):
                return self._send(400, b'{"error":"object required"}', "application/json")
            header = self.headers.get("Authorization") or ""
            raw_token = header[7:].strip() if header.lower().startswith("bearer ") else ""
            try:
                setup = intune_graph.consume_setup_token(CONN, raw_token)
            except Exception as exc:
                print(f"intune setup token failed: {exc}", flush=True)
                return self._send(503, b'{"error":"Apply migration 06, then create the script again."}', "application/json")
            if not setup:
                return self._send(401, b'{"error":"This setup link has expired. Create it again from GlowOps."}', "application/json")
            tenant_id = str(payload.get("tenantId") or "").strip()
            client_id = str(payload.get("clientId") or "").strip()
            client_secret = str(payload.get("clientSecret") or "")
            if not re.fullmatch(r"[0-9a-fA-F-]{36}", tenant_id) or not re.fullmatch(r"[0-9a-fA-F-]{36}", client_id):
                return self._send(400, b'{"error":"tenant id and client id must be ids from Microsoft"}', "application/json")
            if not (20 <= len(client_secret) <= 256):
                return self._send(400, b'{"error":"client secret was not returned"}', "application/json")
            business_id = str(setup["business_id"])
            try:
                intune_graph.save_business_app(CONN, business_id, client_id, client_secret)
                intune_graph.save_connection(
                    CONN, business_id, tenant_id, scopes="DeviceManagementManagedDevices.Read.All"
                )
            except Exception as exc:
                print(f"intune app save failed: {exc}", flush=True)
                return self._send(500, b'{"error":"could not store the app registration"}', "application/json")
            _audit(setup["partner_id"], business_id, "intune.register", {"clientId": client_id})
            return self._send(200, b'{"ok":true}', "application/json")

        if path == "/api/partner/intune/sync":
            partner = self._partner_principal()
            if not partner:
                return self._send(401, b'{"error":"unauthorized"}', "application/json")
            if not isinstance(payload, dict):
                return self._send(400, b'{"error":"object required"}', "application/json")
            business_id = str(payload.get("businessId") or "").strip()
            if not business_id or not partner_can(CONN, partner["id"], business_id, "connections.manage"):
                return self._send(403, b'{"error":"forbidden - need admin or owner"}', "application/json")
            if not intune_graph.configured() and not intune_graph.business_app(CONN, business_id):
                return self._send(503, b'{"error":"The Microsoft app is not ready on this host yet"}', "application/json")
            try:
                connection = intune_graph.get_connection(CONN, business_id)
            except Exception as exc:
                print(f"intune connection read failed: {exc}", flush=True)
                return self._send(503, b'{"error":"Could not read the Microsoft connection."}', "application/json")
            if not connection:
                return self._send(409, b'{"error":"Connect the Microsoft app first."}', "application/json")
            try:
                token = intune_graph.token_for_business(CONN, business_id, connection["directoryId"])
                raw, truncated = intune_graph.list_managed_devices(connection["directoryId"], token)
                devices = map_managed_devices(raw)
                for device in devices:
                    upsert_device(CONN, business_id, device, source="intune")
                if devices:
                    record_ingest(CONN, business_id, "intune", len(devices))
            except intune_graph.IntuneError as exc:
                status, body, ctype = _json_bytes({"error": str(exc)}, 502)
                return self._send(502, body, ctype)
            except Exception as exc:
                print(f"intune sync failed: {exc}", flush=True)
                return self._send(500, b'{"error":"device read failed"}', "application/json")
            _audit(partner["id"], business_id, "intune.sync", {"count": len(devices), "truncated": truncated})
            status, body, ctype = _json_bytes(
                {"ok": True, "received": len(devices), "truncated": truncated}
            )
            return self._send(status, body, ctype)

        if path == "/api/partner/intune/logs":
            partner = self._partner_principal()
            if not partner:
                return self._send(401, b'{"error":"unauthorized"}', "application/json")
            if not isinstance(payload, dict):
                return self._send(400, b'{"error":"object required"}', "application/json")
            business_id = str(payload.get("businessId") or "").strip()
            if not business_id or not partner_can(CONN, partner["id"], business_id, "connections.manage"):
                return self._send(403, b'{"error":"forbidden - need admin or owner"}', "application/json")
            if not intune_graph.configured() and not intune_graph.business_app(CONN, business_id):
                return self._send(503, b'{"error":"The Microsoft app is not ready on this host yet"}', "application/json")
            try:
                connection = intune_graph.get_connection(CONN, business_id)
            except Exception as exc:
                print(f"intune connection read failed: {exc}", flush=True)
                return self._send(503, b'{"error":"Could not read the Microsoft connection."}', "application/json")
            if not connection:
                return self._send(409, b'{"error":"Connect the Microsoft app first."}', "application/json")
            try:
                token = intune_graph.token_for_business(CONN, business_id, connection["directoryId"])
                reports = intune_graph.list_analytics(connection["directoryId"], token)
            except intune_graph.IntuneError as exc:
                status, body, ctype = _json_bytes({"error": str(exc)}, 502)
                return self._send(502, body, ctype)
            except Exception as exc:
                print(f"intune analytics read failed: {exc}", flush=True)
                return self._send(500, b'{"error":"analytics read failed"}', "application/json")
            updated = 0
            now = datetime.now(timezone.utc).isoformat()
            for row in reports["battery"]:
                score = None
                for key in ("batteryHealthScore", "healthScore", "maxCapacityPercentage"):
                    raw_score = row.get(key)
                    if raw_score is None or raw_score == "":
                        continue
                    try:
                        score = int(round(float(raw_score)))
                    except (TypeError, ValueError):
                        continue
                    break
                if score is None:
                    continue
                device_id = str(row.get("deviceId") or row.get("intuneDeviceId") or row.get("id") or "").strip()
                device_name = str(row.get("deviceName") or "").strip()
                if not device_id and not device_name:
                    continue
                result = CONN.execute(
                    """
                    UPDATE devices SET battery_health = ?, updated_at = ?
                    WHERE tenant_id = ? AND (
                      (? <> '' AND intune_device_id = ?)
                      OR (? <> '' AND lower(device_name) = lower(?))
                    )
                    """,
                    (score, now, business_id, device_id, device_id, device_name, device_name),
                )
                updated += int(getattr(result, "rowcount", 0) or 0)
            _audit(
                partner["id"],
                business_id,
                "intune.logs",
                {
                    "battery": len(reports["battery"]),
                    "resource": len(reports["resource"]),
                    "updated": updated,
                },
            )
            status, body, ctype = _json_bytes(
                {
                    "ok": True,
                    "battery": len(reports["battery"]),
                    "resource": len(reports["resource"]),
                    "updated": updated,
                    "truncated": reports["truncated"],
                }
            )
            return self._send(status, body, ctype)

        if path == "/api/partner/intune/deploy":
            partner = self._partner_principal()
            if not partner:
                return self._send(401, b'{"error":"unauthorized"}', "application/json")
            if not isinstance(payload, dict):
                return self._send(400, b'{"error":"object required"}', "application/json")
            business_id = str(payload.get("businessId") or "").strip()
            if not business_id or not partner_can(CONN, partner["id"], business_id, "enroll.manage"):
                return self._send(403, b'{"error":"forbidden - need operator+ to deploy"}', "application/json")
            connection = intune_graph.get_connection(CONN, business_id)
            if not connection:
                return self._send(409, b'{"error":"connect this business to Intune first"}', "application/json")
            if not intune_graph.configured() and not intune_graph.business_app(CONN, business_id):
                return self._send(503, b'{"error":"Intune push is not set up on this host yet"}', "application/json")
            assign = str(payload.get("assign") or "all").strip() or "all"
            group_id = str(payload.get("groupId") or "").strip()
            if assign not in ("none", "all", "group"):
                return self._send(400, b'{"error":"assign must be none, all, or group"}', "application/json")
            if assign == "group" and not re.fullmatch(r"[0-9a-fA-F-]{36}", group_id):
                return self._send(400, b'{"error":"group id must be the Entra group object id"}', "application/json")
            name = _business_name(partner["id"], business_id)
            who = partner.get("email") or partner.get("name") or partner["id"]
            from billing import join_ttl_hours as _join_ttl_hours

            minted = mint_enrollment_key(
                CONN,
                partner_id=partner["id"],
                business_id=business_id,
                label=f"Intune push · {who}"[:64],
                ttl_hours=_join_ttl_hours(_billing_summary(partner), deploy_kits.DEFAULT_TTL_HOURS["intune"]),
            )
            try:
                win = deploy_kits.build_intunewin(deploy_kits.payload_files(minted, name, "intune"))
                graph_token = intune_graph.token_for_business(
                    CONN, business_id, connection["directoryId"]
                )
                result = intune_graph.deploy_win32(
                    connection["directoryId"],
                    business_name=name,
                    win=win,
                    expires=minted["expiresAt"][:10],
                    assign=assign,
                    group_id=group_id,
                    token=graph_token,
                )
            except intune_graph.IntuneError as exc:
                revoke_enrollment_key(CONN, partner["id"], minted["id"])
                status, body, ctype = _json_bytes({"error": str(exc)}, 502)
                return self._send(502, body, ctype)
            _audit(partner["id"], business_id, "intune.deploy",
                   {"keyId": minted["id"], "appId": result["appId"], "assigned": result["assigned"]})
            status, body, ctype = _json_bytes({**result, "expiresAt": minted["expiresAt"], "keyId": minted["id"]})
            return self._send(status, body, ctype)

        # Scripts are not available. Queue, remove, and result posts do nothing.
        if path in ("/api/agent/jobs", "/api/agent/jobs/remove", "/api/agent/jobs/result"):
            return self._send(410, b'{"error":"Scripts are not available."}', "application/json")

        # ---- Device groups: name a set of devices in this business. ----
        if path == "/api/device-groups":
            if not isinstance(payload, dict):
                return self._send(400, b'{"error":"object required"}', "application/json")
            partner = self._partner_principal()
            if not partner or partner.get("id") == "partner_demo":
                return self._send(401, b'{"error":"sign in"}', "application/json")
            business_id = str(
                payload.get("businessId") or payload.get("tenantId") or (qs.get("tenant") or [""])[0]
            ).strip()
            if not business_id or not partner_can(CONN, partner["id"], business_id, "devices.write"):
                return self._send(403, b'{"error":"forbidden - need operator, admin, or owner"}', "application/json")
            action = str(payload.get("action") or "").strip()
            try:
                if action == "create":
                    group = device_groups.create_group(CONN, business_id, payload.get("name"))
                    _audit(partner["id"], business_id, "device.group.create", {"id": group["id"], "name": group["name"]})
                elif action == "rename":
                    group = device_groups.rename_group(CONN, business_id, payload.get("groupId"), payload.get("name"))
                    _audit(partner["id"], business_id, "device.group.rename", {"id": group["id"], "name": group["name"]})
                elif action == "delete":
                    group_id = str(payload.get("groupId") or "").strip()
                    if not device_groups.delete_group(CONN, business_id, group_id):
                        return self._send(404, b'{"error":"That group is not in this business."}', "application/json")
                    _audit(partner["id"], business_id, "device.group.delete", {"id": group_id})
                elif action in ("add", "remove"):
                    device_groups.set_member(
                        CONN,
                        business_id,
                        payload.get("groupId"),
                        payload.get("deviceId"),
                        action == "add",
                    )
                    _audit(
                        partner["id"],
                        business_id,
                        "device.group." + action,
                        {"id": str(payload.get("groupId") or ""), "deviceId": str(payload.get("deviceId") or "")},
                    )
                else:
                    return self._send(400, b'{"error":"action must be create, rename, delete, add, or remove"}', "application/json")
            except device_groups.StoreNotReady:
                return self._send(
                    503,
                    b'{"error":"Device groups are not live yet. Apply migration 05 to the database.","storageReady":false}',
                    "application/json",
                )
            except device_groups.GroupError as exc:
                status, body, ctype = _json_bytes({"error": str(exc)}, exc.status)
                return self._send(status, body, ctype)
            except Exception as exc:
                print(f"device group write failed: {exc}", flush=True)
                return self._send(500, b'{"error":"device group write failed"}', "application/json")
            status, body, ctype = _json_bytes(device_groups.list_view(CONN, business_id, True))
            return self._send(status, body, ctype)

        # ---- Agent properties: save which collectors this business keeps. ----
        if path == "/api/agent/policy":
            if not isinstance(payload, dict):
                return self._send(400, b'{"error":"object required"}', "application/json")
            partner = self._partner_principal()
            if not partner or partner.get("id") == "partner_demo":
                return self._send(401, b'{"error":"sign in"}', "application/json")
            business_id = str(
                payload.get("businessId") or payload.get("tenantId") or (qs.get("tenant") or [""])[0]
            ).strip()
            if not business_id or not partner_can(CONN, partner["id"], business_id, "agent.manage"):
                return self._send(403, b'{"error":"forbidden - need admin/owner"}', "application/json")
            try:
                auto_update = payload.get("autoUpdate") if "autoUpdate" in payload else None
                if auto_update is not None and not agent_policy.auto_update_ready(CONN):
                    auto_update = None
                saved = agent_policy.save_policy(
                    CONN, business_id, payload.get("collectors"), False, partner["id"], auto_update
                )
                agent_checkin.clear_policy_cache()
                _audit(partner["id"], business_id, "agent.policy.save",
                       {"version": saved["version"], "collectors": saved["collectors"],
                        "autoUpdate": saved.get("autoUpdate"),
                        "acceptScripts": False})
                answer = agent_policy.policy_view(CONN, business_id, True)
            except agent_policy.StoreNotReady:
                return self._send(
                    503,
                    b'{"error":"Agent policy storage is not live yet. Apply migration 04 to the database.","storageReady":false}',
                    "application/json",
                )
            except agent_policy.JobError as exc:
                status, body, ctype = _json_bytes({"error": str(exc)}, exc.status)
                return self._send(status, body, ctype)
            except Exception as exc:
                print(f"agent policy write failed: {exc}", flush=True)
                return self._send(500, b'{"error":"agent policy write failed"}', "application/json")
            status, body, ctype = _json_bytes(answer)
            return self._send(status, body, ctype)

        if path in ("/api/agent/join", "/api/agent/heartbeat", "/api/agent/inventory"):
            if not isinstance(payload, dict):
                return self._send(400, b'{"error":"object required"}', "application/json")
            handler = {
                "/api/agent/join": agent_checkin.join,
                "/api/agent/heartbeat": agent_checkin.heartbeat,
                "/api/agent/inventory": agent_checkin.inventory,
            }[path]
            code, answer = _checkin_call(handler, payload)
            if path == "/api/agent/heartbeat" and code == 200:
                _attach_agent_update(answer, payload)
            status, body_out, ctype = _json_bytes(answer, code)
            return self._send(status, body_out, ctype)

        if path == "/api/ingest":
            if not isinstance(payload, dict):
                return self._send(400, b'{"error":"object required"}', "application/json")
            source = str(payload.get("source") or "api")
            if payload.get("deviceToken"):
                code, answer = _checkin_call(agent_checkin.inventory, payload)
                status, body_out, ctype = _json_bytes(answer, code)
                return self._send(status, body_out, ctype)
            if source.startswith("agent") or payload.get("joinKey") or payload.get("joinPassword"):
                code, answer = _checkin_call(agent_checkin.legacy_ingest, payload)
                status, body_out, ctype = _json_bytes(answer, code)
                return self._send(status, body_out, ctype)
            # Dashboard paste only into a business this partner belongs to.
            partner = self._partner_principal()
            tenant = str(payload.get("tenantId") or payload.get("businessId") or "").strip()
            demo_on = os.environ.get("GLOWOPS_SEED_DEMO", "").strip() == "1"
            if tenant in ("*", "all"):
                return self._send(400, b'{"error":"business id required"}', "application/json")
            if partner and partner.get("id") != "partner_demo":
                if not tenant or tenant == "demo":
                    from partners import ensure_partner_home_business

                    tenant = ensure_partner_home_business(CONN, partner).get("business_id") or ""
                if not tenant or not partner_can(CONN, partner["id"], tenant, "devices.write"):
                    return self._send(403, b'{"error":"business not assigned"}', "application/json")
            elif not (demo_on and (not tenant or tenant == "demo")):
                return self._send(401, b'{"error":"unauthorized"}', "application/json")
            else:
                tenant = "demo"
            enrollment = None
            body = payload.get("devices") or payload.get("value") or payload.get("managedDevices") or payload
            devices = map_managed_devices(body)
            if not devices and (payload.get("deviceName") or payload.get("serialNumber")):
                devices = map_managed_devices([payload])
            results = []
            for d in devices:
                results.append(upsert_device(CONN, str(tenant), d, source=str(source)))
            record_ingest(CONN, str(tenant), str(source), len(results))
            status, body_out, ctype = _json_bytes(
                {
                    "ok": True,
                    "tenantId": tenant,
                    "businessId": tenant,
                    "ingested": len(results),
                    "results": results,
                    "summary": fleet_summary(CONN, str(tenant)),
                    "enrollment": {"expiresAt": enrollment["expiresAt"]} if enrollment else None,
                }
            )
            return self._send(status, body_out, ctype)

        if path == "/api/score":
            from score import decide_device

            device = payload if isinstance(payload, dict) else {}
            if "device" in device:
                device = device["device"]
            status, body_out, ctype = _json_bytes({"decision": decide_device(device)})
            return self._send(status, body_out, ctype)

        return self._send(404, b'{"error":"not found"}', "application/json")


def _billing_loop() -> None:
    import time

    time.sleep(90)
    while True:
        try:
            changed = billing_sync.sync_once(CONN)
            if changed:
                print(f"billing device sync updated {changed}", flush=True)
        except Exception as exc:
            print(f"billing device sync failed: {exc}", flush=True)
        time.sleep(20 * 60)


def _trial_reminder_loop() -> None:
    import time

    from trial_reminders import run_due_reminders

    time.sleep(120)
    while True:
        try:
            result = run_due_reminders(CONN, _billing_summary)
            if result.get("sent"):
                print(f"trial reminders sent {result['sent']}", flush=True)
        except Exception as exc:
            print(f"trial reminders failed: {exc}", flush=True)
        time.sleep(60 * 60)


def main() -> None:
    print(f"GlowOps dashboard  http://127.0.0.1:{PORT}/app/")
    print(f"  Partner MCP UI   http://127.0.0.1:{PORT}/partner/")
    print(f"  MCP endpoint     http://127.0.0.1:{PORT}/mcp")
    if DEMO_PARTNER and DEMO_PARTNER.get("bootstrapKey"):
        print(f"  Demo partner     partner@getglowop.com / GlowOps-Partner-2026!")
        print(f"  Bootstrap key    {DEMO_PARTNER['bootstrapKey']['apiKey']}")
    else:
        print("  Demo seed        off (set GLOWOPS_SEED_DEMO=1 for lab sample devices)")
    print("  Database         Supabase (DATABASE_URL)")
    threading.Thread(target=_billing_loop, name="billing-sync", daemon=True).start()
    threading.Thread(target=_trial_reminder_loop, name="trial-reminders", daemon=True).start()
    httpd = ThreadingHTTPServer((HOST, PORT), Handler)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
