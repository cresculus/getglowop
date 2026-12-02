"""Partner help desk → support@getglowop.com (or SUPPORT_EMAIL)."""
from __future__ import annotations

import os
import re
from typing import Any

TOPICS = {
    "support": "Support",
    "feature": "Feature request",
    "bug": "Bug report",
    "billing": "Billing",
    "security": "Security question",
    "other": "Other",
}

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def support_inbox() -> str:
    return (os.environ.get("SUPPORT_EMAIL") or "support@getglowop.com").strip().lower()


def smtp_ready() -> bool:
    return bool(os.environ.get("SMTP_HOST", "").strip())


def normalize_topic(raw: str) -> str:
    key = (raw or "").strip().lower()
    return key if key in TOPICS else "support"


def validate_message(message: str) -> str:
    text = (message or "").strip()
    if len(text) < 12:
        raise ValueError("Add a few more details so we can help.")
    if len(text) > 4000:
        raise ValueError("Keep the message under 4,000 characters.")
    return text


def validate_reply_email(email: str, fallback: str = "") -> str:
    cand = (email or "").strip().lower() or (fallback or "").strip().lower()
    if not cand or not _EMAIL_RE.match(cand):
        raise ValueError("A valid reply email is required.")
    if cand.endswith("@getglowop.internal") or cand.endswith("@clerk.local"):
        raise ValueError("Use the email on your sign-in account.")
    return cand


def build_support_mail(
    *,
    partner: dict[str, Any],
    topic: str,
    message: str,
    reply_email: str,
    page: str = "",
    partner_code: str = "",
) -> tuple[str, str]:
    topic_key = normalize_topic(topic)
    label = TOPICS[topic_key]
    pid = str(partner.get("id") or "").strip()
    name = str(partner.get("name") or "").strip() or "Partner"
    stored = str(partner.get("email") or "").strip()
    page_s = (page or "").strip()[:200]
    code = (partner_code or pid)[:64]
    subject = f"[GLOW Ops] {label} — {reply_email}"
    body = "\n".join(
        [
            f"Topic: {label}",
            f"From: {reply_email}",
            f"Partner name: {name}",
            f"Partner ID: {code}",
            f"Stored email: {stored or '—'}",
            f"Page: {page_s or '—'}",
            "",
            "Message:",
            message.strip(),
            "",
            "—",
            "Sent from the in-app Help panel.",
        ]
    )
    return subject, body


def send_support_message(
    *,
    partner: dict[str, Any],
    topic: str,
    message: str,
    reply_email: str,
    page: str = "",
    partner_code: str = "",
) -> dict[str, Any]:
    from alerts import _send_email

    text = validate_message(message)
    reply = validate_reply_email(reply_email, str(partner.get("email") or ""))
    subject, body = build_support_mail(
        partner=partner,
        topic=topic,
        message=text,
        reply_email=reply,
        page=page,
        partner_code=partner_code,
    )
    inbox = support_inbox()
    detail = _send_email([inbox], subject, body, reply_to=reply)
    return {"ok": True, "to": inbox, "detail": detail, "topic": normalize_topic(topic)}
