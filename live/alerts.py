"""Fleet conditions and where the notice goes.

A rule watches one business, or every business the partner can see.
When the condition is true, GLOW Ops emails the chosen people and can open
a ticket in ConnectWise, Halo, Autotask, or any system that accepts a webhook.
"""
from __future__ import annotations

import base64
import ipaddress
import json
import os
import secrets
import smtplib
import ssl
from datetime import datetime, timezone
from email.message import EmailMessage
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from db import fleet_summary
from partners import list_partner_businesses, partner_may_access
from rbac import list_members

METRICS = {
    "ghost_count": "Ghost devices",
    "repair_count": "Repair calls",
    "refresh_count": "Refresh calls",
    "recycle_count": "Recycle calls",
    "avg_glow": "Average GLOW Score",
    "device_count": "Device count",
    "glow_next_kg": "GLOW OP kg saved",
}

OPERATORS = {
    "gte": "at least",
    "gt": "above",
    "lte": "at most",
    "lt": "below",
    "eq": "equal to",
}

KINDS = ("connectwise", "halo", "autotask", "webhook")

SECRET_KEYS = ("privateKey", "secret", "clientSecret", "password")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _id(prefix: str) -> str:
    return prefix + secrets.token_hex(8)


def ensure_alerts_schema(conn) -> None:
    statements = [
        """
        CREATE TABLE IF NOT EXISTS alert_rules (
          id text PRIMARY KEY,
          partner_id text NOT NULL,
          business_id text NOT NULL DEFAULT '',
          name text NOT NULL,
          metric text NOT NULL,
          operator text NOT NULL,
          threshold text NOT NULL,
          send_alert boolean NOT NULL DEFAULT true,
          send_report boolean NOT NULL DEFAULT false,
          include_members boolean NOT NULL DEFAULT false,
          extra_emails text NOT NULL DEFAULT '',
          channel_ids text NOT NULL DEFAULT '',
          enabled boolean NOT NULL DEFAULT true,
          created_at timestamptz NOT NULL DEFAULT now()
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS alert_channels (
          id text PRIMARY KEY,
          partner_id text NOT NULL,
          kind text NOT NULL,
          name text NOT NULL,
          config_json text NOT NULL,
          created_at timestamptz NOT NULL DEFAULT now()
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS alert_deliveries (
          id text PRIMARY KEY,
          rule_id text NOT NULL,
          partner_id text NOT NULL,
          business_id text NOT NULL DEFAULT '',
          channel_kind text NOT NULL,
          target text NOT NULL,
          status text NOT NULL,
          detail text NOT NULL DEFAULT '',
          created_at timestamptz NOT NULL DEFAULT now()
        )
        """,
    ]
    for sql in statements:
        conn.execute_native(sql)


def _rows(conn, sql: str, params: tuple = ()) -> list[dict[str, Any]]:
    return conn.execute_native(sql, params).fetchall()


def _mask(config: dict[str, Any]) -> dict[str, Any]:
    out = {}
    for key, value in config.items():
        if key in SECRET_KEYS and value:
            out[key] = "set"
        else:
            out[key] = value
    return out


def _channel_out(row: dict[str, Any]) -> dict[str, Any]:
    try:
        config = json.loads(row.get("config_json") or "{}")
    except json.JSONDecodeError:
        config = {}
    return {
        "id": row["id"],
        "kind": row["kind"],
        "name": row["name"],
        "config": _mask(config),
        "createdAt": str(row.get("created_at") or ""),
    }


def _rule_out(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "businessId": row.get("business_id") or "",
        "name": row["name"],
        "metric": row["metric"],
        "operator": row["operator"],
        "threshold": row["threshold"],
        "sendAlert": bool(row.get("send_alert")),
        "sendReport": bool(row.get("send_report")),
        "includeMembers": bool(row.get("include_members")),
        "extraEmails": row.get("extra_emails") or "",
        "channelIds": [x for x in (row.get("channel_ids") or "").split(",") if x],
        "enabled": bool(row.get("enabled")),
        "createdAt": str(row.get("created_at") or ""),
    }


def list_state(conn, partner_id: str) -> dict[str, Any]:
    ensure_alerts_schema(conn)
    rules = _rows(
        conn,
        "SELECT * FROM alert_rules WHERE partner_id = %s ORDER BY created_at DESC",
        (partner_id,),
    )
    channels = _rows(
        conn,
        "SELECT * FROM alert_channels WHERE partner_id = %s ORDER BY created_at DESC",
        (partner_id,),
    )
    deliveries = _rows(
        conn,
        """
        SELECT * FROM alert_deliveries
        WHERE partner_id = %s
        ORDER BY created_at DESC
        LIMIT 40
        """,
        (partner_id,),
    )
    return {
        "rules": [_rule_out(r) for r in rules],
        "channels": [_channel_out(c) for c in channels],
        "deliveries": [
            {
                "id": d["id"],
                "ruleId": d["rule_id"],
                "businessId": d.get("business_id") or "",
                "kind": d["channel_kind"],
                "target": d["target"],
                "status": d["status"],
                "detail": d.get("detail") or "",
                "createdAt": str(d.get("created_at") or ""),
            }
            for d in deliveries
        ],
        "metrics": METRICS,
        "operators": OPERATORS,
        "smtpConfigured": bool(os.environ.get("SMTP_HOST", "").strip()),
    }


def _emails(raw: str) -> list[str]:
    out = []
    for bit in raw.replace(";", ",").replace("\n", ",").split(","):
        email = bit.strip().lower()
        if email and "@" in email and email not in out:
            out.append(email)
    return out


def save_rule(conn, partner_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    ensure_alerts_schema(conn)
    name = str(payload.get("name") or "").strip()[:80]
    metric = str(payload.get("metric") or "")
    operator = str(payload.get("operator") or "")
    threshold = str(payload.get("threshold") or "").strip()
    business_id = str(payload.get("businessId") or "").strip()
    if not name:
        raise ValueError("Name the condition.")
    if metric not in METRICS or operator not in OPERATORS:
        raise ValueError("Pick a metric and a comparison.")
    try:
        float(threshold)
    except ValueError as exc:
        raise ValueError("Threshold must be a number.") from exc
    if business_id and business_id != "all" and not partner_may_access(conn, partner_id, business_id):
        raise ValueError("That business is not on this account.")
    if business_id == "all":
        business_id = ""
    channel_ids = payload.get("channelIds") or []
    if isinstance(channel_ids, str):
        channel_ids = [x for x in channel_ids.split(",") if x]
    owned = {
        row["id"]
        for row in _rows(conn, "SELECT id FROM alert_channels WHERE partner_id = %s", (partner_id,))
    }
    channel_ids = [cid for cid in channel_ids if cid in owned]
    rule_id = _id("alr_")
    conn.execute_native(
        """
        INSERT INTO alert_rules (
          id, partner_id, business_id, name, metric, operator, threshold,
          send_alert, send_report, include_members, extra_emails, channel_ids, enabled
        ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
        """,
        (
            rule_id,
            partner_id,
            business_id,
            name,
            metric,
            operator,
            threshold,
            bool(payload.get("sendAlert", True)),
            bool(payload.get("sendReport")),
            bool(payload.get("includeMembers")),
            ",".join(_emails(str(payload.get("extraEmails") or ""))),
            ",".join(channel_ids),
            True,
        ),
    )
    row = _rows(conn, "SELECT * FROM alert_rules WHERE id = %s", (rule_id,))[0]
    return _rule_out(row)


def delete_rule(conn, partner_id: str, rule_id: str) -> bool:
    ensure_alerts_schema(conn)
    result = conn.execute_native(
        "DELETE FROM alert_rules WHERE id = %s AND partner_id = %s",
        (rule_id, partner_id),
    )
    return result.rowcount > 0


def save_channel(conn, partner_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    ensure_alerts_schema(conn)
    kind = str(payload.get("kind") or "")
    name = str(payload.get("name") or "").strip()[:80]
    config = payload.get("config") if isinstance(payload.get("config"), dict) else {}
    if kind not in KINDS:
        raise ValueError("Pick ConnectWise, Halo, Autotask, or a webhook.")
    if not name:
        raise ValueError("Name this connection.")
    _check_config(kind, config)
    channel_id = _id("alc_")
    conn.execute_native(
        """
        INSERT INTO alert_channels (id, partner_id, kind, name, config_json)
        VALUES (%s, %s, %s, %s, %s)
        """,
        (channel_id, partner_id, kind, name, json.dumps(config)),
    )
    row = _rows(conn, "SELECT * FROM alert_channels WHERE id = %s", (channel_id,))[0]
    return _channel_out(row)


def delete_channel(conn, partner_id: str, channel_id: str) -> bool:
    ensure_alerts_schema(conn)
    result = conn.execute_native(
        "DELETE FROM alert_channels WHERE id = %s AND partner_id = %s",
        (channel_id, partner_id),
    )
    return result.rowcount > 0


def _check_config(kind: str, config: dict[str, Any]) -> None:
    if kind == "webhook":
        _public_https(str(config.get("url") or ""))
        return
    if kind == "connectwise":
        _public_https(str(config.get("site") or ""))
        for key in ("company", "publicKey", "privateKey", "clientId", "boardId"):
            if not str(config.get(key) or "").strip():
                raise ValueError("ConnectWise needs site, company, public key, private key, client id, and board id.")
        return
    if kind == "halo":
        _public_https(str(config.get("base") or ""))
        for key in ("clientId", "clientSecret"):
            if not str(config.get(key) or "").strip():
                raise ValueError("Halo needs the site URL, client id, and client secret.")
        return
    if kind == "autotask":
        _public_https(str(config.get("base") or ""))
        for key in ("user", "secret", "integrationCode"):
            if not str(config.get(key) or "").strip():
                raise ValueError("Autotask needs the API URL, user, secret, and integration code.")


def _public_https(url: str) -> str:
    parsed = urlparse(url.strip())
    host = parsed.hostname or ""
    if parsed.scheme != "https" or not host:
        raise ValueError("Use an https URL.")
    if host in ("localhost",) or host.endswith(".local") or host.endswith(".internal"):
        raise ValueError("That host is not allowed.")
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        ip = None
    if ip and (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved):
        raise ValueError("That host is not allowed.")
    return url.rstrip("/")


def _metric_value(summary: dict[str, Any], metric: str) -> float | None:
    by = summary.get("byCall") or {}
    if metric == "ghost_count":
        return float(summary.get("ghostCount") or 0)
    if metric == "repair_count":
        return float(summary.get("repairBeforeReplaceCount") or summary.get("repairCount") or 0)
    if metric == "refresh_count":
        return float(by.get("refresh") or 0)
    if metric == "recycle_count":
        return float(by.get("recycle") or 0)
    if metric == "avg_glow":
        raw = summary.get("avgGlowScore")
        return None if raw is None else float(raw)
    if metric == "device_count":
        return float(summary.get("deviceCount") or 0)
    if metric == "glow_next_kg":
        return float(summary.get("glowOpKg") or summary.get("glowNextKg") or 0)
    return None


def _matches(operator: str, value: float, threshold: float) -> bool:
    if operator == "gte":
        return value >= threshold
    if operator == "gt":
        return value > threshold
    if operator == "lte":
        return value <= threshold
    if operator == "lt":
        return value < threshold
    return value == threshold


def _report_body(name: str, summary: dict[str, Any]) -> str:
    by = summary.get("byCall") or {}
    lines = [
        f"Business: {name}",
        f"Devices: {summary.get('deviceCount') or 0}",
        f"Average GLOW Score: {summary.get('avgGlowScore') if summary.get('avgGlowScore') is not None else 'n/a'}",
        f"GLOW OP: {summary.get('glowOpKg') or summary.get('glowNextKg') or 0} kg CO2e, {summary.get('glowOpGallons') or 0} gal saved",
        f"Manufacturing CO2 already used: {summary.get('manufacturingKgOnBooks') or 0}",
        "Calls:",
    ]
    for call in ("keep", "repair", "redeploy", "refresh", "recycle", "ghost"):
        lines.append(f"  {call}: {by.get(call) or 0}")
    return "\n".join(lines)


def _post_json(url: str, payload: dict[str, Any], headers: dict[str, str]) -> str:
    data = json.dumps(payload).encode("utf-8")
    req = Request(url, data=data, headers={"Content-Type": "application/json", **headers}, method="POST")
    try:
        with urlopen(req, timeout=20) as resp:
            body = resp.read(500).decode("utf-8", "replace")
            return f"HTTP {resp.status} {body[:180]}"
    except HTTPError as exc:
        detail = exc.read(300).decode("utf-8", "replace")
        raise RuntimeError(f"HTTP {exc.code} {detail[:180]}") from exc
    except URLError as exc:
        raise RuntimeError(str(exc.reason)) from exc


def _send_psa(kind: str, config: dict[str, Any], subject: str, body: str) -> str:
    if kind == "webhook":
        return _post_json(str(config["url"]), {"subject": subject, "body": body}, {})
    if kind == "connectwise":
        site = _public_https(str(config["site"]))
        token = base64.b64encode(
            f"{config['company']}+{config['publicKey']}:{config['privateKey']}".encode()
        ).decode()
        payload = {
            "summary": subject[:100],
            "initialDescription": body,
            "board": {"id": int(config["boardId"])},
        }
        return _post_json(
            site + "/v4_6_apis/3/service/tickets",
            payload,
            {"Authorization": f"Basic {token}", "clientId": str(config["clientId"])},
        )
    if kind == "autotask":
        base = _public_https(str(config["base"]))
        return _post_json(
            base.rstrip("/") + "/Tickets",
            {"title": subject[:255], "description": body},
            {
                "UserName": str(config["user"]),
                "Secret": str(config["secret"]),
                "ApiIntegrationCode": str(config["integrationCode"]),
            },
        )
    raise RuntimeError("Unknown system.")


def _halo_ticket(base: str, config: dict[str, Any], subject: str, body: str) -> str:
    form = (
        f"grant_type=client_credentials&client_id={config['clientId']}&client_secret={config['clientSecret']}"
        "&scope=all"
    ).encode()
    req = Request(
        base + "/auth/token",
        data=form,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    try:
        with urlopen(req, timeout=20) as resp:
            token = json.loads(resp.read().decode("utf-8")).get("access_token") or ""
    except HTTPError as exc:
        detail = exc.read(200).decode("utf-8", "replace")
        raise RuntimeError(f"Halo login HTTP {exc.code} {detail[:160]}") from exc
    if not token:
        raise RuntimeError("Halo did not return a token.")
    return _post_json(
        base + "/api/Tickets",
        {"summary": subject[:200], "details": body},
        {"Authorization": f"Bearer {token}"},
    )


def _send_email(
    recipients: list[str],
    subject: str,
    body: str,
    *,
    reply_to: str | None = None,
) -> str:
    host = os.environ.get("SMTP_HOST", "").strip()
    if not host:
        raise RuntimeError("Email is not configured on this host yet. Set SMTP_HOST, SMTP_FROM, and the password.")
    port = int(os.environ.get("SMTP_PORT") or "587")
    user = os.environ.get("SMTP_USER", "").strip()
    password = os.environ.get("SMTP_PASSWORD", "")
    sender = os.environ.get("SMTP_FROM", "").strip() or user
    if not sender:
        raise RuntimeError("Set SMTP_FROM to the address mail should come from.")
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = ", ".join(recipients)
    if reply_to and "@" in reply_to:
        msg["Reply-To"] = reply_to.strip()
    msg.set_content(body)
    context = ssl.create_default_context()
    with smtplib.SMTP(host, port, timeout=20) as smtp:
        smtp.starttls(context=context)
        if user:
            smtp.login(user, password)
        smtp.send_message(msg)
    return f"Sent to {len(recipients)} address(es)."


def _record(conn, partner_id: str, rule_id: str, business_id: str, kind: str, target: str, status: str, detail: str) -> None:
    conn.execute_native(
        """
        INSERT INTO alert_deliveries
          (id, rule_id, partner_id, business_id, channel_kind, target, status, detail)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
        """,
        (_id("ald_"), rule_id, partner_id, business_id, kind, target[:180], status, detail[:400]),
    )


def run_rules(conn, partner_id: str) -> dict[str, Any]:
    ensure_alerts_schema(conn)
    rules = _rows(
        conn,
        "SELECT * FROM alert_rules WHERE partner_id = %s AND enabled = true ORDER BY created_at",
        (partner_id,),
    )
    businesses = list_partner_businesses(conn, partner_id)
    names = {b["business_id"]: b.get("business_name") or b["business_id"] for b in businesses}
    channels = {
        row["id"]: row
        for row in _rows(conn, "SELECT * FROM alert_channels WHERE partner_id = %s", (partner_id,))
    }
    fired = 0
    for rule in rules:
        scope = rule.get("business_id") or ""
        targets = businesses if not scope else [b for b in businesses if b["business_id"] == scope]
        threshold = float(rule["threshold"])
        for biz in targets:
            bid = biz["business_id"]
            summary = fleet_summary(conn, bid)
            value = _metric_value(summary, rule["metric"])
            if value is None or not _matches(rule["operator"], value, threshold):
                continue
            fired += 1
            label = names.get(bid, bid)
            metric_name = METRICS.get(rule["metric"], rule["metric"])
            comparison = OPERATORS.get(rule["operator"], rule["operator"])
            subject = f"GLOW Ops: {label} {metric_name} is {comparison} {rule['threshold']}"
            parts = [
                f"{rule['name']}",
                f"{label}: {metric_name} is {value:g}. The condition is {comparison} {rule['threshold']}.",
            ]
            if rule.get("send_report"):
                parts.append("")
                parts.append(_report_body(label, summary))
            body = "\n".join(parts)
            _deliver(conn, partner_id, rule, bid, label, subject, body, channels)
    return {"ok": True, "matched": fired, **{k: v for k, v in list_state(conn, partner_id).items() if k != "ok"}}


def _deliver(conn, partner_id, rule, business_id, label, subject, body, channels) -> None:
    emails = _emails(rule.get("extra_emails") or "")
    if rule.get("include_members"):
        for member in list_members(conn, business_id):
            if member.get("email"):
                emails.append(member["email"].lower())
        emails = list(dict.fromkeys(emails))
    if emails and (rule.get("send_alert") or rule.get("send_report")):
        try:
            detail = _send_email(emails, subject, body)
            _record(conn, partner_id, rule["id"], business_id, "email", ", ".join(emails), "sent", detail)
        except Exception as exc:
            _record(conn, partner_id, rule["id"], business_id, "email", ", ".join(emails), "failed", str(exc))
    for cid in [x for x in (rule.get("channel_ids") or "").split(",") if x]:
        row = channels.get(cid)
        if not row:
            continue
        try:
            config = json.loads(row.get("config_json") or "{}")
        except json.JSONDecodeError:
            config = {}
        try:
            if row["kind"] == "halo":
                detail = _halo_ticket(_public_https(str(config.get("base") or "")), config, subject, body)
            else:
                detail = _send_psa(row["kind"], config, subject, body)
            _record(conn, partner_id, rule["id"], business_id, row["kind"], row["name"], "sent", detail)
        except Exception as exc:
            _record(conn, partner_id, rule["id"], business_id, row["kind"], row["name"], "failed", str(exc))
    if not emails and not (rule.get("channel_ids") or "").strip():
        _record(conn, partner_id, rule["id"], business_id, "none", label, "skipped", "Condition matched. No email or ticket system is selected.")
