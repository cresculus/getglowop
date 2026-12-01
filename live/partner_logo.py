"""Partner and account logo bytes. Schema is migrations 07 and 08."""
from __future__ import annotations

import base64
import binascii

MAX_BYTES = 512 * 1024
ALLOWED = {
    "image/png": b"\x89PNG\r\n\x1a\n",
    "image/jpeg": b"\xff\xd8\xff",
    "image/webp": b"RIFF",
}


def _missing(exc: Exception) -> bool:
    return "partner_logos" in str(exc)


def decode_upload(mime: str, data: str) -> tuple[str, bytes]:
    kind = (mime or "").split(";")[0].strip().lower()
    if kind not in ALLOWED:
        raise ValueError("Use a PNG, JPEG, or WebP logo.")
    raw_b64 = data or ""
    if raw_b64.startswith("data:"):
        raw_b64 = raw_b64.split(",", 1)[-1]
    try:
        blob = base64.b64decode(raw_b64, validate=False)
    except (binascii.Error, ValueError) as exc:
        raise ValueError("Logo file could not be read.") from exc
    if not blob or len(blob) > MAX_BYTES:
        raise ValueError("Logo must be under 512 KB.")
    magic = ALLOWED[kind]
    if kind == "image/webp":
        if not (blob.startswith(b"RIFF") and blob[8:12] == b"WEBP"):
            raise ValueError("That file is not a WebP image.")
    elif not blob.startswith(magic):
        raise ValueError("That file does not match the image type.")
    return kind, blob


def get_logo(conn, partner_id: str) -> tuple[str, bytes] | None:
    try:
        rows = conn.execute_native(
            "SELECT mime, logo FROM partner_logos WHERE partner_id = %s",
            (partner_id,),
        ).fetchall()
    except Exception as exc:
        if _missing(exc):
            return None
        raise
    if not rows:
        return None
    mime = rows[0].get("mime") or "image/png"
    blob = rows[0].get("logo") or b""
    if isinstance(blob, memoryview):
        blob = blob.tobytes()
    return mime, bytes(blob)


def save_logo(conn, partner_id: str, mime: str, blob: bytes) -> None:
    conn.execute_native(
        """
        INSERT INTO partner_logos (partner_id, mime, logo, updated_at)
        VALUES (%s, %s, %s, now())
        ON CONFLICT (partner_id) DO UPDATE
          SET mime = excluded.mime, logo = excluded.logo, updated_at = now()
        """,
        (partner_id, mime, blob),
    )


def delete_logo(conn, partner_id: str) -> None:
    conn.execute_native("DELETE FROM partner_logos WHERE partner_id = %s", (partner_id,))


def _no_brand_column(exc: Exception) -> bool:
    return "brand_name" in str(exc)


def get_brand_name(conn, partner_id: str) -> str:
    try:
        rows = conn.execute_native(
            "SELECT brand_name FROM partners WHERE id = %s",
            (partner_id,),
        ).fetchall()
    except Exception as exc:
        if _no_brand_column(exc):
            return ""
        raise
    if not rows:
        return ""
    return str(rows[0].get("brand_name") or "").strip()


def save_brand_name(conn, partner_id: str, name: str) -> str:
    cleaned = " ".join((name or "").split())[:48]
    try:
        conn.execute_native(
            "UPDATE partners SET brand_name = %s WHERE id = %s",
            (cleaned, partner_id),
        )
    except Exception as exc:
        if _no_brand_column(exc):
            raise ValueError("Run migration 09 before saving a console name.") from exc
        raise
    return cleaned


def get_business_logo(conn, business_id: str) -> tuple[str, bytes] | None:
    try:
        rows = conn.execute_native(
            "SELECT mime, logo FROM business_logos WHERE business_id = %s",
            (business_id,),
        ).fetchall()
    except Exception as exc:
        if "business_logos" in str(exc):
            return None
        raise
    if not rows:
        return None
    mime = rows[0].get("mime") or "image/png"
    blob = rows[0].get("logo") or b""
    if isinstance(blob, memoryview):
        blob = blob.tobytes()
    return mime, bytes(blob)


def save_business_logo(conn, business_id: str, mime: str, blob: bytes) -> None:
    conn.execute_native(
        """
        INSERT INTO business_logos (business_id, mime, logo, updated_at)
        VALUES (%s, %s, %s, now())
        ON CONFLICT (business_id) DO UPDATE
          SET mime = excluded.mime, logo = excluded.logo, updated_at = now()
        """,
        (business_id, mime, blob),
    )


def delete_business_logo(conn, business_id: str) -> None:
    conn.execute_native("DELETE FROM business_logos WHERE business_id = %s", (business_id,))


def business_logo_ids(conn, business_ids: list[str]) -> list[str]:
    ids = [bid for bid in business_ids if bid]
    if not ids:
        return []
    marks = ",".join(["%s"] * len(ids))
    try:
        rows = conn.execute_native(
            f"SELECT business_id FROM business_logos WHERE business_id IN ({marks})",
            tuple(ids),
        ).fetchall()
    except Exception as exc:
        if "business_logos" in str(exc):
            return []
        raise
    return [r["business_id"] for r in rows if r.get("business_id")]

