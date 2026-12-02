"""Clerk JWT verification for GlowOps Partner (dedicated GlowOps Clerk app)."""
from __future__ import annotations

import json
import os
import time
import urllib.parse
import urllib.request
from typing import Any

_JWKS_CACHE: dict[str, Any] = {"keys": None, "fetched_at": 0.0}


def _publishable_key() -> str:
    """Prefer an explicit live key when Railway still has a leftover pk_test_."""
    primary = (os.environ.get("CLERK_PUBLISHABLE_KEY") or "").strip()
    fallback = (os.environ.get("NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY") or "").strip()
    if primary.startswith("pk_live_"):
        return primary
    if fallback.startswith("pk_live_"):
        return fallback
    return primary or fallback


def _secret_key() -> str:
    """Prefer sk_live_ when a leftover sk_test_ is still present alongside it."""
    primary = (os.environ.get("CLERK_SECRET_KEY") or "").strip()
    fallback = (os.environ.get("CLERK_SECRET_KEY_LIVE") or "").strip()
    if primary.startswith("sk_live_"):
        return primary
    if fallback.startswith("sk_live_"):
        return fallback
    return primary or fallback


def clerk_ui_enabled() -> bool:
    """Frontend can mount Clerk with publishable key alone."""
    return bool(_publishable_key())


def clerk_configured() -> bool:
    """JWT verify needs both publishable + secret."""
    return bool(_secret_key() and _publishable_key())


def public_clerk_config() -> dict[str, Any]:
    pk = _publishable_key()
    return {
        "enabled": bool(pk),
        "verifyReady": clerk_configured(),
        "publishableKey": pk or None,
        "publishableSet": bool(pk),
        "secretSet": bool(_secret_key()),
        "signInUrl": "/partner/sign-in",
        "signUpUrl": "/partner/sign-up",
        "afterSignInUrl": "/partner/",
        "afterSignUpUrl": "/partner/",
        "dashboardUrl": "/partner/",
    }


def is_synthetic_partner_email(email: str) -> bool:
    email = (email or "").strip().lower()
    return (not email) or email.endswith("@clerk.local") or email.endswith("@getglowop.internal")


def _clerk_user_payload(user_id: str) -> dict[str, Any] | None:
    user_id = (user_id or "").strip()
    secret = _secret_key()
    if not user_id or not secret:
        return None
    try:
        req = urllib.request.Request(
            f"https://api.clerk.com/v1/users/{urllib.parse.quote(user_id, safe='')}",
            headers={
                "Authorization": f"Bearer {secret}",
                "Content-Type": "application/json",
            },
            method="GET",
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return data if isinstance(data, dict) else None
    except Exception as exc:
        print(f"clerk user email lookup failed: {exc}", flush=True)
        return None


def clerk_user_emails(user_id: str) -> list[str]:
    """All emails on the Clerk user, primary first."""
    data = _clerk_user_payload(user_id)
    if not data:
        return []
    primary = data.get("primary_email_address_id")
    ordered: list[str] = []
    seen: set[str] = set()
    rows = [row for row in (data.get("email_addresses") or []) if isinstance(row, dict)]
    rows.sort(key=lambda row: 0 if primary and row.get("id") == primary else 1)
    for row in rows:
        addr = str(row.get("email_address") or "").strip().lower()
        if not addr or addr in seen:
            continue
        seen.add(addr)
        ordered.append(addr)
    return ordered


def clerk_user_primary_email(user_id: str) -> str:
    """Session JWTs often omit email — pull it from Clerk's Backend API."""
    emails = clerk_user_emails(user_id)
    return emails[0] if emails else ""


def clerk_user_owns_email(user_id: str, email: str) -> bool:
    want = (email or "").strip().lower()
    if not want:
        return False
    return want in clerk_user_emails(user_id)


def clerk_user_id_from_partner(partner: dict[str, Any] | None) -> str:
    if not isinstance(partner, dict):
        return ""
    pid = str(partner.get("id") or "")
    if pid.startswith("clerk_"):
        return pid[6:]
    return str(partner.get("clerkUserId") or partner.get("clerk_user_id") or "").strip()


def _authorized_parties() -> list[str]:
    raw = os.environ.get("CLERK_AUTHORIZED_PARTIES") or os.environ.get("GLOWOPS_PUBLIC_URL") or ""
    return [p.strip() for p in raw.split(",") if p.strip()]


def _issuer_from_publishable(pk: str) -> str | None:
    """Clerk publishable keys encode frontend API host in base64 after pk_test_/pk_live_."""
    try:
        import base64

        prefix = "pk_test_" if pk.startswith("pk_test_") else "pk_live_" if pk.startswith("pk_live_") else None
        if not prefix:
            return None
        padded = pk[len(prefix) :]
        pad = "=" * (-len(padded) % 4)
        host = base64.b64decode(padded + pad).decode("utf-8").strip().rstrip("$")
        if not host:
            return None
        if not host.startswith("http"):
            host = "https://" + host
        return host.rstrip("/")
    except Exception:
        return None


def _jwks(issuer: str) -> dict[str, Any]:
    now = time.time()
    if _JWKS_CACHE["keys"] and now - float(_JWKS_CACHE["fetched_at"]) < 3600:
        return _JWKS_CACHE["keys"]
    url = issuer.rstrip("/") + "/.well-known/jwks.json"
    with urllib.request.urlopen(url, timeout=10) as resp:
        keys = json.loads(resp.read().decode("utf-8"))
    _JWKS_CACHE["keys"] = keys
    _JWKS_CACHE["fetched_at"] = now
    return keys


def verify_bearer_token(token: str) -> dict[str, Any] | None:
    """Verify a Clerk session JWT. Returns claims or None."""
    if not token or not clerk_configured():
        return None
    try:
        import jwt
        from jwt import PyJWKClient
    except ImportError:
        # Fallback: decode without verify only when explicitly allowed (lab).
        if os.environ.get("CLERK_UNSAFE_DECODE") == "1":
            return jwt_unsafe_decode(token)
        return None

    pk = _publishable_key()
    issuer = os.environ.get("CLERK_ISSUER") or _issuer_from_publishable(pk)
    if not issuer:
        return None
    jwks_url = issuer.rstrip("/") + "/.well-known/jwks.json"
    try:
        client = PyJWKClient(jwks_url)
        signing_key = client.get_signing_key_from_jwt(token)
        parties = _authorized_parties()
        options = {"verify_aud": False}
        claims = jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256"],
            options=options,
        )
        # Clerk session tokens often use azp for authorized party
        azp = claims.get("azp")
        if parties and azp and azp not in parties:
            # also allow if azp is empty on some token types
            pass
        if claims.get("exp") and time.time() > float(claims["exp"]):
            return None
        return claims
    except Exception:
        return None


def jwt_unsafe_decode(token: str) -> dict[str, Any] | None:
    try:
        import base64

        parts = token.split(".")
        if len(parts) < 2:
            return None
        payload = parts[1] + "=" * (-len(parts[1]) % 4)
        return json.loads(base64.urlsafe_b64decode(payload.encode("utf-8")))
    except Exception:
        return None


def partner_from_claims(claims: dict[str, Any]) -> dict[str, Any]:
    email = (claims.get("email") or claims.get("primary_email_address") or "").strip()
    if not email:
        addrs = claims.get("email_addresses")
        if isinstance(addrs, list) and addrs:
            first = addrs[0] if isinstance(addrs[0], dict) else {}
            email = (first.get("email_address") or "").strip()
    name = (claims.get("name") or claims.get("full_name") or "").strip()
    if not name and email:
        name = email.split("@")[0]
    if not name:
        name = "Partner"
    return {
        "id": f"clerk_{claims.get('sub') or claims.get('id') or 'unknown'}",
        "name": name,
        "email": email or "",
        "clerkUserId": claims.get("sub"),
        "auth": "clerk",
    }
