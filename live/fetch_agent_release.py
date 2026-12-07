"""Pull GlowOpsAgent.exe into live/agent/ from the matching GitHub Release.

Used at Docker build so Railway serves /download/GlowOpsAgent.exe without
committing the binary. Version comes from live/agent/VERSION.
"""
from __future__ import annotations

import hashlib
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
AGENT_DIR = ROOT / "agent"
VERSION_PATH = AGENT_DIR / "VERSION"
SHA_PATH = AGENT_DIR / "SHA256"
DEST = AGENT_DIR / "GlowOpsAgent.exe"
REPO = "cresculus/getglowop"


def main() -> int:
    version = VERSION_PATH.read_text(encoding="utf-8").strip()
    if not version:
        print("live/agent/VERSION is empty", file=sys.stderr)
        return 1
    expected = SHA_PATH.read_text(encoding="utf-8").strip().lower() if SHA_PATH.is_file() else ""
    url = f"https://github.com/{REPO}/releases/download/v{version}/GlowOpsAgent-{version}.exe"
    print(f"Fetching {url}")
    try:
        with urllib.request.urlopen(url, timeout=300) as resp:
            data = resp.read()
    except urllib.error.HTTPError as err:
        print(f"download failed: HTTP {err.code} {err.reason}", file=sys.stderr)
        return 1
    except Exception as err:  # noqa: BLE001 — surface any network/build failure
        print(f"download failed: {err}", file=sys.stderr)
        return 1
    if len(data) < 1_000_000:
        print(f"download too small ({len(data)} bytes)", file=sys.stderr)
        return 1
    digest = hashlib.sha256(data).hexdigest()
    if expected and digest != expected:
        print(f"SHA256 mismatch: got {digest}, expected {expected}", file=sys.stderr)
        return 1
    DEST.write_bytes(data)
    print(f"Wrote {DEST} ({len(data)} bytes, sha256={digest})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
