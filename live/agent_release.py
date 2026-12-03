"""Published Windows agent version + auto-update offer helpers."""
from __future__ import annotations

import os
from pathlib import Path

AGENT_DIR = Path(__file__).resolve().parent / "agent"
AGENT_EXE_NAME = "GlowOpsAgent.exe"

_offer_cache: dict | None = None
_offer_cache_key: tuple[float, float] | None = None


def public_url() -> str:
    return (os.environ.get("GLOWOPS_PUBLIC_URL") or "https://getglowop.com").rstrip("/")


def version_key(text: str) -> tuple[int, ...]:
    parts: list[int] = []
    for piece in str(text or "0").split("."):
        digits = ""
        for ch in piece:
            if ch.isdigit():
                digits += ch
            else:
                break
        parts.append(int(digits or "0"))
    return tuple(parts)


def newer_version(offered: str, reported: str) -> bool:
    left = version_key(offered)
    right = version_key(reported)
    width = max(len(left), len(right))
    left = left + (0,) * (width - len(left))
    right = right + (0,) * (width - len(right))
    return left > right


def clear_offer_cache() -> None:
    global _offer_cache, _offer_cache_key
    _offer_cache = None
    _offer_cache_key = None


def _sidecar_mtime_key(version_path: Path, sha_path: Path) -> tuple[float, float] | None:
    try:
        return (version_path.stat().st_mtime, sha_path.stat().st_mtime)
    except OSError:
        return None


def agent_download_status(agent_dir: Path | None = None) -> dict:
    """Which agent artifacts this host can serve without a GitHub redirect."""
    root = agent_dir or AGENT_DIR
    exe = (root / AGENT_EXE_NAME).is_file()
    return {
        "windowsExe": exe,
        "win32Zip": exe,
        "launcher": (root / "Open-GlowOpsAgent.cmd").is_file(),
        "mac": (root / "GlowOps-Mac.sh").is_file(),
        "linux": (root / "GlowOps-Linux.sh").is_file(),
        "windowsReady": exe,
        "note": (
            None
            if exe
            else "Windows agent is not published on this host yet. Mac and Linux scripts may still download."
        ),
    }


def agent_update_offer(agent_dir: Path | None = None) -> dict | None:
    """Published Windows agent. Empty until VERSION and SHA256 sit next to the download."""
    global _offer_cache, _offer_cache_key
    root = agent_dir or AGENT_DIR
    version_path = root / "VERSION"
    sha_path = root / "SHA256"
    key = _sidecar_mtime_key(version_path, sha_path)
    if agent_dir is None and _offer_cache is not None and key is not None and key == _offer_cache_key:
        return _offer_cache or None
    if not version_path.is_file() or not sha_path.is_file():
        if agent_dir is None:
            _offer_cache = {}
            _offer_cache_key = key
        return None
    version = version_path.read_text(encoding="utf-8").strip()
    sha = sha_path.read_text(encoding="utf-8").strip().lower()
    if not version or len(sha) != 64:
        if agent_dir is None:
            _offer_cache = {}
            _offer_cache_key = key
        return None
    offer = {
        "version": version,
        "url": public_url() + f"/download/{AGENT_EXE_NAME}",
        "sha256": sha,
    }
    if agent_dir is None:
        _offer_cache = offer
        _offer_cache_key = key
    return offer


def attach_agent_update(answer: dict, payload: dict, offer: dict | None = None) -> None:
    """Tell an agent that is allowed to update where the newer program is."""
    policy = answer.get("policy")
    if not isinstance(policy, dict) or not policy.get("autoUpdate"):
        return
    if offer is None:
        offer = agent_update_offer()
    if not offer:
        return
    reported = str(payload.get("version") or "")
    if newer_version(str(offer["version"]), reported):
        policy["update"] = offer
