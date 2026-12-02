#!/usr/bin/env python3
"""GlowOps agent protocol: join once, then check in with a device token."""
from __future__ import annotations

import argparse
import json
import os
import socket
import sys
import urllib.error
import urllib.request
from pathlib import Path

VERSION = "0.4.1"
DEFAULT_URL = os.environ.get("GLOWOPS_URL", "https://getglowop.com").rstrip("/")
TOKEN_PATH = Path(os.environ.get("GLOWOPS_TOKEN_FILE") or Path(__file__).with_name("agent.token.json"))


def _post(url: str, payload: dict) -> dict:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json", "User-Agent": f"GlowOpsAgent/{VERSION}"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=45) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _load() -> dict:
    if not TOKEN_PATH.is_file():
        return {}
    return json.loads(TOKEN_PATH.read_text(encoding="utf-8"))


def _save(doc: dict) -> None:
    TOKEN_PATH.write_text(json.dumps(doc, indent=2), encoding="utf-8")


def _device(hostname: str) -> dict:
    return {
        "id": hostname,
        "deviceName": hostname,
        "manufacturer": "Unknown",
        "model": "Unknown",
        "serialNumber": hostname,
        "operatingSystem": sys.platform,
        "lastSyncDateTime": None,
    }


def cmd_join(args: argparse.Namespace) -> int:
    payload = {
        "joinKey": args.join_key,
        "joinPassword": args.password,
        "hostname": socket.gethostname(),
        "version": VERSION,
        "device": _device(socket.gethostname()),
    }
    try:
        result = _post(f"{args.url.rstrip('/')}/api/agent/join", payload)
    except urllib.error.URLError as exc:
        print(f"ERROR: could not reach {args.url}: {exc}", file=sys.stderr)
        return 1
    token = result.get("deviceToken") or ""
    if not token:
        print("ERROR: join did not return a device token", file=sys.stderr)
        return 1
    _save(
        {
            "url": args.url.rstrip("/"),
            "deviceToken": token,
            "deviceId": result.get("deviceId") or "",
            "businessId": result.get("businessId") or "",
        }
    )
    print(json.dumps({"businessId": result.get("businessId"), "deviceId": result.get("deviceId"), "call": result.get("call"), "glowScore": result.get("glowScore")}, indent=2))
    return 0


def _session(args: argparse.Namespace) -> dict:
    saved = _load()
    url = (args.url or saved.get("url") or DEFAULT_URL).rstrip("/")
    token = saved.get("deviceToken") or ""
    if not token:
        print("ERROR: no device token. Run join once.", file=sys.stderr)
        raise SystemExit(2)
    return {"url": url, "deviceToken": token, "hostname": socket.gethostname(), "version": VERSION}


def cmd_heartbeat(args: argparse.Namespace) -> int:
    session = _session(args)
    try:
        result = _post(f"{session['url']}/api/agent/heartbeat", session)
    except urllib.error.URLError as exc:
        print(f"ERROR: could not reach {session['url']}: {exc}", file=sys.stderr)
        return 1
    print(json.dumps({"ok": result.get("ok"), "nextHeartbeatSeconds": result.get("nextHeartbeatSeconds")}, indent=2))
    return 0


def cmd_inventory(args: argparse.Namespace) -> int:
    session = _session(args)
    device = _device(session["hostname"])
    if args.file:
        raw = json.loads(Path(args.file).read_text(encoding="utf-8"))
        if isinstance(raw, list):
            device = raw[0] if raw else device
        elif isinstance(raw, dict):
            device = (raw.get("devices") or raw.get("value") or [raw])[0]
    payload = {**session, "device": device}
    try:
        result = _post(f"{session['url']}/api/agent/inventory", payload)
    except urllib.error.URLError as exc:
        print(f"ERROR: could not reach {session['url']}: {exc}", file=sys.stderr)
        return 1
    print(json.dumps({"ingested": result.get("ingested"), "call": result.get("call"), "glowScore": result.get("glowScore")}, indent=2))
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description="GlowOps agent")
    p.add_argument("--url", default="", help="Dashboard base URL")
    sub = p.add_subparsers(dest="cmd", required=True)

    join = sub.add_parser("join", help="Join once with a key and password")
    join.add_argument("--url", default=DEFAULT_URL)
    join.add_argument("--join-key", required=True)
    join.add_argument("--password", required=True)
    join.set_defaults(func=cmd_join)

    hb = sub.add_parser("heartbeat", help="Token check-in")
    hb.add_argument("--url", default="")
    hb.set_defaults(func=cmd_heartbeat)

    inv = sub.add_parser("inventory", help="Send this machine's facts")
    inv.add_argument("--url", default="")
    inv.add_argument("--file", help="Optional device JSON")
    inv.set_defaults(func=cmd_inventory)

    args = p.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
