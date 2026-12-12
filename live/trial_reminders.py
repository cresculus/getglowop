"""Day-10 and final-day trial reminders for partners still on Stripe trial."""
from __future__ import annotations

import math
import os
from datetime import datetime, timezone
from typing import Any, Callable

DAY10_COLUMN = "trial_reminder_day10_sent_at"
FINAL_COLUMN = "trial_reminder_final_sent_at"


def reminder_kind(trial_end: Any, now_ts: float | None = None) -> str | None:
    """Return day10, final, or None. Catch up if a daily run was missed."""
    try:
        end = float(trial_end)
    except (TypeError, ValueError):
        return None
    now = float(now_ts if now_ts is not None else datetime.now(timezone.utc).timestamp())
    left = end - now
    if left <= 0:
        return None
    days_left = math.ceil(left / 86400)
    if days_left <= 1:
        return "final"
    if days_left <= 4:
        return "day10"
    return None


def format_trial_date(trial_end: Any) -> str:
    end = datetime.fromtimestamp(float(trial_end), timezone.utc)
    return f"{end.strftime('%B')} {end.day}, {end.year}"


def reminder_mail(kind: str, trial_end: Any, public_url: str) -> tuple[str, str]:
    when = format_trial_date(trial_end)
    billing = public_url.rstrip("/") + "/partner/?view=billing"
    if kind == "final":
        subject = "Your GLOW Ops trial ends today"
        body = "\n".join(
            [
                "Today is the last day of your GLOW Ops trial.",
                "",
                f"The trial ends on {when}. Pay before it ends so enrolled devices keep checking in.",
                f"Open Billing: {billing}",
                "",
                "Questions: support@getglowop.com",
            ]
        )
        return subject, body
    subject = "Your GLOW Ops trial ends in 4 days"
    body = "\n".join(
        [
            f"Your 14-day GLOW Ops trial ends on {when}.",
            "",
            "After that, new device enrollment stops until the account is paid.",
            f"Open Billing to keep the account running: {billing}",
            "",
            "Questions: support@getglowop.com",
        ]
    )
    return subject, body


def ensure_reminder_columns(conn) -> None:
    statements = (
        f"alter table public.partners add column if not exists {DAY10_COLUMN} timestamptz",
        f"alter table public.partners add column if not exists {FINAL_COLUMN} timestamptz",
    )
    if hasattr(conn, "execute_native"):
        for sql in statements:
            try:
                conn.execute_native(sql)
            except Exception as exc:
                print(f"trial reminder column: {exc}", flush=True)
        return
    for column in (DAY10_COLUMN, FINAL_COLUMN):
        try:
            conn.execute(f"alter table partners add column {column} text")
        except Exception:
            pass


def _rows(conn, sql: str, params: tuple = ()) -> list[dict[str, Any]]:
    if hasattr(conn, "execute_native"):
        raw = conn.execute_native(sql, params).fetchall()
    else:
        raw = conn.execute(sql.replace("public.", "").replace("%s", "?"), params).fetchall()
    out = []
    for row in raw:
        out.append(dict(row) if not isinstance(row, dict) else row)
    return out


def _mark_sent(conn, partner_id: str, kind: str) -> None:
    column = FINAL_COLUMN if kind == "final" else DAY10_COLUMN
    stamp = datetime.now(timezone.utc).isoformat()
    if hasattr(conn, "execute_native"):
        conn.execute_native(
            f"update public.partners set {column} = %s where id = %s",
            (stamp, partner_id),
        )
        return
    conn.execute(f"update partners set {column} = ? where id = ?", (stamp, partner_id))
    if hasattr(conn, "commit"):
        conn.commit()


def _usable_email(email: str) -> bool:
    value = (email or "").strip().lower()
    if "@" not in value:
        return False
    if value.endswith("@getglowop.internal") or value.endswith("@clerk.local"):
        return False
    return True


def reminder_stamps(conn, partner_id: str) -> dict[str, Any]:
    ensure_reminder_columns(conn)
    rows = _rows(
        conn,
        f"""
        select {DAY10_COLUMN} as day10_sent, {FINAL_COLUMN} as final_sent
        from public.partners
        where id = %s
        """,
        (partner_id,),
    )
    row = rows[0] if rows else {}
    return {
        "day10SentAt": row.get("day10_sent") or None,
        "finalSentAt": row.get("final_sent") or None,
    }


def send_manual_reminder(
    conn,
    partner: dict[str, Any],
    summary: dict[str, Any],
    kind: str,
    send_email: Callable[..., str] | None = None,
    public_url: str | None = None,
) -> dict[str, Any]:
    """Admin send. Works outside the automatic day window, and may resend."""
    from alerts import _send_email
    from support_inbox import smtp_ready

    if kind not in ("day10", "final"):
        raise ValueError("Choose the day-10 reminder or the final-day reminder.")
    if str(summary.get("license") or "") == "free":
        raise ValueError("Free-use accounts do not get trial reminders.")
    if str(summary.get("status") or "") != "trialing":
        raise ValueError("This account is not on a trial.")
    if not summary.get("trialEnd"):
        raise ValueError("This trial has no end date.")
    email = str(partner.get("email") or "").strip()
    if not _usable_email(email):
        raise ValueError("This account has no email that can receive the reminder.")
    if send_email is None and not smtp_ready():
        raise RuntimeError("Email is not configured. Set SMTP_HOST before sending reminders.")
    sender = send_email or _send_email
    base = (public_url or os.environ.get("GLOWOPS_PUBLIC_URL") or "https://getglowop.com").rstrip("/")
    subject, body = reminder_mail(kind, summary.get("trialEnd"), base)
    detail = sender([email], subject, body, reply_to="support@getglowop.com")
    _mark_sent(conn, str(partner.get("id") or ""), kind)
    return {"ok": True, "kind": kind, "to": email, "detail": detail}


def run_due_reminders(
    conn,
    summary_for: Callable[[dict[str, Any]], dict[str, Any]],
    send_email: Callable[[list[str], str, str], str] | None = None,
    now_ts: float | None = None,
    public_url: str | None = None,
) -> dict[str, int]:
    """Send each due reminder once. summary_for(partner) must return billing fields."""
    from alerts import _send_email
    from support_inbox import smtp_ready

    ensure_reminder_columns(conn)
    sender = send_email or _send_email
    base = (public_url or os.environ.get("GLOWOPS_PUBLIC_URL") or "https://getglowop.com").rstrip("/")
    now = float(now_ts if now_ts is not None else datetime.now(timezone.utc).timestamp())
    sent = 0
    skipped = 0
    failed = 0
    partners = _rows(
        conn,
        f"""
        select id, name, email,
               coalesce(billing_license, 'stripe') as billing_license,
               {DAY10_COLUMN} as day10_sent,
               {FINAL_COLUMN} as final_sent
        from public.partners
        where active = true
        """,
    )
    for row in partners:
        if str(row.get("billing_license") or "") == "free":
            skipped += 1
            continue
        email = str(row.get("email") or "").strip()
        if not _usable_email(email):
            skipped += 1
            continue
        partner = {"id": row.get("id"), "name": row.get("name"), "email": email}
        try:
            summary = summary_for(partner) or {}
        except Exception as exc:
            print(f"trial reminder billing failed for {row.get('id')}: {exc}", flush=True)
            failed += 1
            continue
        if str(summary.get("license") or "") == "free" or str(summary.get("status") or "") != "trialing":
            skipped += 1
            continue
        kind = reminder_kind(summary.get("trialEnd"), now)
        if not kind:
            skipped += 1
            continue
        already = row.get("final_sent") if kind == "final" else row.get("day10_sent")
        if already:
            skipped += 1
            continue
        if send_email is None and not smtp_ready():
            print("trial reminder skipped: SMTP is not configured", flush=True)
            failed += 1
            continue
        subject, body = reminder_mail(kind, summary.get("trialEnd"), base)
        try:
            sender([email], subject, body, reply_to="support@getglowop.com")
            _mark_sent(conn, str(row.get("id") or ""), kind)
            sent += 1
        except Exception as exc:
            print(f"trial reminder send failed for {email}: {exc}", flush=True)
            failed += 1
    return {"sent": sent, "skipped": skipped, "failed": failed, "checked": len(partners)}
