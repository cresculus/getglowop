"""Partner billing against the GlowOps Stripe subscription.

One subscription: $50 per client account, plus a graduated device price.
Signup is one account on a 30-day trial. Another business during the trial
ends the trial and bills. After that, a full account count is raised by one
and invoiced immediately. Removes lower the account quantity with no
proration — next month’s invoice simply drops that seat. Closing the last
business cancels at period end. No contract, no cancel fee. Device quantity
follows the machines on the books.
"""

from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone
from typing import Any
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ACCOUNT_LOOKUP = "glowops_client_account_monthly"
DEVICE_LOOKUP = "glowops_device_monthly"
OPEN_STATUSES = ("trialing", "active")


def stripe_key() -> str:
    return (os.environ.get("STRIPE_SECRET_KEY") or "").strip()


def operator_emails() -> set[str]:
    """Extra sign-in emails that may hold a free-use license."""
    raw = os.environ.get("GLOWOPS_FREE_LICENSE_EMAILS") or ""
    return {part.strip().lower() for part in raw.split(",") if part.strip()}


# Seeded demo sign-in. It is older than the real account, so it must not
# count as the operator or the free-use control stays hidden.
SYSTEM_EMAILS = {"partner@getglowop.com"}

# Hard owner console (Account / Admin / Demo). Not a customer.
OWNER_EMAILS = {"brandon.sardelli@gmail.com"}


def founding_email(roster: list[tuple[str, str]]) -> str:
    for owner in OWNER_EMAILS:
        if any((addr or "").strip().lower() == owner for addr, _ in roster):
            return owner
    ordered = sorted(
        (
            (addr.strip().lower(), created or "")
            for addr, created in roster
            if (addr or "").strip() and addr.strip().lower() not in SYSTEM_EMAILS
        ),
        key=lambda item: item[1],
    )
    return ordered[0][0] if ordered else ""


def is_platform_admin(email: str, partner_id: str, roster: list[tuple[str, str]], flagged: bool) -> bool:
    """The owner, anyone they mark, and listed emails. Customers are not admins."""
    email = (email or "").strip().lower()
    if not email or partner_id == "partner_demo" or email in SYSTEM_EMAILS:
        return False
    if email in OWNER_EMAILS:
        return True
    if email == founding_email(roster):
        return True
    if flagged:
        return True
    return email in operator_emails()


def may_grant_free_use(email: str, roster: list[tuple[str, str]]) -> bool:
    """Owner / listed emails only. A later customer cannot grant themselves free use."""
    email = (email or "").strip().lower()
    if not email or email in SYSTEM_EMAILS:
        return False
    if email in OWNER_EMAILS or email in operator_emails():
        return True
    return email == founding_email(roster)


FAILED_PAYMENT = {"past_due", "unpaid", "incomplete"}


def admin_account(
    *,
    partner_id: str,
    email: str,
    name: str,
    businesses: list[dict[str, Any]],
    device_count: int,
    license_mode: str,
    stripe: dict[str, Any] | None,
) -> dict[str, Any]:
    """One operator row. Stripe still owns the invoice; this only reports it."""
    stripe = stripe or {}
    status = str(stripe.get("status") or "")
    linked = bool(stripe.get("linked"))
    failed = linked and status in FAILED_PAYMENT
    names = [
        {
            "id": str(b.get("business_id") or b.get("id") or ""),
            "name": str(b.get("business_name") or b.get("name") or b.get("business_id") or ""),
        }
        for b in businesses
        if str(b.get("business_id") or b.get("id") or "") not in ("", "demo")
    ]
    return {
        "partnerId": partner_id,
        "email": email,
        "name": name,
        "businesses": names,
        "businessCount": len(names),
        "license": "free" if license_mode == "free" else "stripe",
        "linked": linked,
        "status": status if linked else "none",
        "accountQuantity": stripe.get("accountQuantity") if linked else None,
        "deviceQuantity": stripe.get("deviceQuantity") if linked else None,
        "deviceCount": device_count,
        "nextAmount": stripe.get("nextAmount") if linked else None,
        "nextInvoiceAt": stripe.get("nextInvoiceAt") if linked else None,
        "paymentFailed": failed,
        "customerId": str(stripe.get("customerId") or ""),
        "stripeConfigured": bool(stripe.get("configured", True)),
        "error": str(stripe.get("error") or ""),
    }


FREE_USE_ACCOUNTS = 1


def free_use_plan(business_count: int, limit: int = FREE_USE_ACCOUNTS) -> dict[str, Any]:
    """A free-use account may open one business. The next one needs real billing."""
    if business_count < limit:
        return {"ok": True, "limit": limit}
    return {
        "ok": False,
        "limit": limit,
        "error": "Free use includes 1 business. Turn on real billing to add another.",
    }


def apply_license(summary: dict[str, Any], mode: str) -> dict[str, Any]:
    """Free use licenses the account and leaves Stripe quantities alone."""
    mode = "free" if mode == "free" else "stripe"
    summary["license"] = mode
    if mode != "free":
        return summary
    plan = free_use_plan(int(summary.get("businessCount") or 0))
    summary["licensed"] = True
    summary["freeUseLimit"] = plan["limit"]
    summary["canAddBusiness"] = bool(plan["ok"])
    if plan["ok"]:
        summary.pop("error", None)
    else:
        summary["error"] = plan["error"]
    return summary


def dashboard_access(summary: dict[str, Any] | None, *, operator: bool = False) -> dict[str, Any]:
    """Whether this sign-in may use Global Level / devices.

    Operators always pass. Everyone else needs free use, an open trial, or a paid sub.
    """
    if operator:
        return {"ok": True, "reason": "operator"}
    summary = summary or {}
    if summary.get("license") == "free":
        return {"ok": True, "reason": "free"}
    status = str(summary.get("status") or "")
    if summary.get("linked") and status in OPEN_STATUSES:
        return {"ok": True, "reason": status}
    if summary.get("linked") and status in FAILED_PAYMENT:
        return {"ok": False, "reason": "payment_failed"}
    if summary.get("linked") and status == "canceled":
        return {"ok": False, "reason": "canceled"}
    return {"ok": False, "reason": "unpaid"}


def payment_link() -> str:
    return (os.environ.get("GLOWOPS_STRIPE_PAYMENT_LINK") or "https://buy.stripe.com/28E8wO4HLax133n66X1ZS00").strip()


def addition_plan(status: str, account_qty: int, business_count: int) -> dict[str, Any]:
    """Decide whether a new client business is already paid for."""
    if status not in OPEN_STATUSES:
        return {"ok": False, "error": "The subscription is not active. Open billing to update the card."}
    if status == "trialing":
        if business_count < 1 and account_qty >= 1:
            return {"ok": True, "raise_to": None, "end_trial": False}
        return {"ok": True, "raise_to": max(account_qty, business_count) + 1, "end_trial": True}
    if business_count < account_qty:
        return {"ok": True, "raise_to": None, "end_trial": False}
    return {"ok": True, "raise_to": business_count + 1, "end_trial": False}


def removal_plan(status: str, account_qty: int, business_count: int) -> dict[str, Any]:
    """Shrink seats to match businesses still on the console.

    Month-to-month: drop unused seats so the next invoice does not charge for
    them. Closing every business ends the subscription at period end.
    """
    if status not in OPEN_STATUSES:
        return {"ok": True, "lower_to": None, "cancel": False}
    if business_count <= 0:
        return {"ok": True, "lower_to": None, "cancel": True}
    if account_qty > business_count:
        return {"ok": True, "lower_to": business_count, "cancel": False}
    return {"ok": True, "lower_to": None, "cancel": False}


def trial_card_verdict(fingerprint: str, known: dict[str, str], customer_id: str) -> str:
    """allow, or reuse when this card already started a trial for someone else."""
    if not fingerprint:
        return "allow"
    owner = known.get(fingerprint)
    if owner and owner != customer_id:
        return "reuse"
    return "allow"


class StripeError(Exception):
    def __init__(self, message: str, status: int = 402):
        super().__init__(message)
        self.status = status


class StripeClient:
    def __init__(self, key: str, opener=None):
        self.key = key
        self._opener = opener or urlopen

    def request(self, method: str, path: str, params: dict | None = None, form: dict | None = None) -> dict:
        url = "https://api.stripe.com" + path
        data = None
        headers = {"Authorization": f"Bearer {self.key}"}
        if params:
            url += "?" + urlencode(params, doseq=True)
        if form is not None:
            data = _form(form).encode("utf-8")
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        req = Request(url, data=data, headers=headers, method=method)
        try:
            with self._opener(req, timeout=30) as resp:
                raw = resp.read().decode("utf-8")
        except HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            message = detail
            try:
                message = json.loads(detail).get("error", {}).get("message") or detail
            except json.JSONDecodeError:
                pass
            raise StripeError(message, exc.code) from exc
        return json.loads(raw) if raw else {}


def _form(values: dict, prefix: str = "") -> str:
    parts: list[tuple[str, str]] = []

    def walk(obj: Any, path: str) -> None:
        if isinstance(obj, dict):
            for key, val in obj.items():
                walk(val, f"{path}[{key}]")
        elif isinstance(obj, list):
            for i, val in enumerate(obj):
                walk(val, f"{path}[{i}]")
        elif obj is None:
            return
        else:
            parts.append((path, "true" if obj is True else "false" if obj is False else str(obj)))

    for key, val in values.items():
        walk(val, f"{prefix}{key}" if prefix else key)
    return urlencode(parts)


def _item_price_id(item: dict) -> str:
    price = item.get("price")
    if isinstance(price, dict):
        return str(price.get("id") or "")
    return str(price or "")


def _lookup(item: dict) -> str:
    price = item.get("price")
    if isinstance(price, dict):
        return str(price.get("lookup_key") or "")
    return ""


class Billing:
    def __init__(self, client: StripeClient):
        self.client = client
        self._prices: dict[str, str] = {}

    def price_id(self, lookup: str) -> str:
        if lookup not in self._prices:
            found = self.client.request("GET", "/v1/prices", {"lookup_keys[]": lookup, "limit": 1})
            data = found.get("data") or []
            if not data:
                raise StripeError(f"Stripe price {lookup} is not set up", 503)
            self._prices[lookup] = data[0]["id"]
        return self._prices[lookup]

    def subscription_for_email(self, email: str) -> dict | None:
        email = email.strip().lower()
        if not email:
            return None
        found = self.client.request(
            "GET",
            "/v1/customers/search",
            {"query": f"email:'{email}'", "limit": 5},
        )
        for customer in found.get("data") or []:
            subs = self.client.request(
                "GET",
                "/v1/subscriptions",
                {
                    "customer": customer["id"],
                    "status": "all",
                    "limit": 10,
                    "expand[]": "data.items.data.price",
                },
            )
            for sub in subs.get("data") or []:
                if sub.get("status") in ("canceled", "incomplete_expired"):
                    continue
                items = (sub.get("items") or {}).get("data") or []
                if any(_lookup(item) == ACCOUNT_LOOKUP or _item_price_id(item) == self._safe_price(ACCOUNT_LOOKUP) for item in items):
                    sub["_customer"] = customer
                    return sub
                if (sub.get("metadata") or {}).get("glowops") == "1":
                    sub["_customer"] = customer
                    return sub
        return None

    def _safe_price(self, lookup: str) -> str:
        try:
            return self.price_id(lookup)
        except StripeError:
            return ""

    def summary(self, email: str, business_count: int, device_count: int) -> dict[str, Any]:
        if not self.client.key:
            return {"configured": False, "linked": False, "businessCount": business_count, "deviceCount": device_count}
        sub = self.subscription_for_email(email)
        if not sub:
            return {
                "configured": True,
                "linked": False,
                "businessCount": business_count,
                "deviceCount": device_count,
            }
        items = (sub.get("items") or {}).get("data") or []
        account = next((item for item in items if _lookup(item) == ACCOUNT_LOOKUP), None)
        device = next((item for item in items if _lookup(item) == DEVICE_LOOKUP), None)
        account_qty = int((account or {}).get("quantity") or 0)
        device_qty = int((device or {}).get("quantity") or 0)
        upcoming = self._upcoming(sub["id"])
        status = str(sub.get("status") or "")
        return {
            "configured": True,
            "linked": True,
            "status": status,
            "customerId": (sub.get("_customer") or {}).get("id") or sub.get("customer"),
            "subscriptionId": sub["id"],
            "accountQuantity": account_qty,
            "deviceQuantity": device_qty,
            "businessCount": business_count,
            "deviceCount": device_count,
            "canAddBusiness": status in OPEN_STATUSES,
            "trialEnd": sub.get("trial_end"),
            "nextAmount": upcoming.get("amount_due"),
            "nextInvoiceAt": upcoming.get("period_end") or sub.get("trial_end"),
            "cardFingerprint": self._fingerprint(sub),
        }

    def _upcoming(self, subscription_id: str) -> dict:
        try:
            return self.client.request(
                "POST",
                "/v1/invoices/create_preview",
                form={"subscription": subscription_id},
            )
        except StripeError:
            return {}

    def _fingerprint(self, sub: dict) -> str:
        pm = sub.get("default_payment_method")
        if isinstance(pm, dict):
            card = pm.get("card") or {}
            return str(card.get("fingerprint") or "")
        if isinstance(pm, str) and pm:
            try:
                loaded = self.client.request("GET", f"/v1/payment_methods/{pm}")
            except StripeError:
                return ""
            return str((loaded.get("card") or {}).get("fingerprint") or "")
        return ""

    def raise_accounts(self, subscription_id: str, quantity: int, end_trial: bool) -> dict:
        sub = self.client.request("GET", f"/v1/subscriptions/{subscription_id}")
        items = (sub.get("items") or {}).get("data") or []
        account = next((item for item in items if _lookup(item) == ACCOUNT_LOOKUP), None)
        if not account:
            raise StripeError("This subscription has no client-account price", 503)
        form: dict[str, Any] = {
            "items": [{"id": account["id"], "quantity": quantity}],
            "proration_behavior": "always_invoice",
            "payment_behavior": "error_if_incomplete",
        }
        if end_trial:
            form["trial_end"] = "now"
        return self.client.request("POST", f"/v1/subscriptions/{subscription_id}", form=form)

    def lower_accounts(self, subscription_id: str, quantity: int) -> dict:
        """Drop seats without a mid-cycle credit. Next invoice uses the new quantity."""
        sub = self.client.request("GET", f"/v1/subscriptions/{subscription_id}")
        items = (sub.get("items") or {}).get("data") or []
        account = next((item for item in items if _lookup(item) == ACCOUNT_LOOKUP), None)
        if not account:
            raise StripeError("This subscription has no client-account price", 503)
        if int(account.get("quantity") or 0) == quantity:
            return sub
        return self.client.request(
            "POST",
            f"/v1/subscriptions/{subscription_id}",
            form={
                "items": [{"id": account["id"], "quantity": quantity}],
                "proration_behavior": "none",
            },
        )

    def cancel_at_period_end(self, subscription_id: str) -> dict:
        """Stop the next renewal. No cancel fee; current period already paid stands."""
        return self.client.request(
            "POST",
            f"/v1/subscriptions/{subscription_id}",
            form={"cancel_at_period_end": True},
        )

    def hold_for_free_use(self, subscription_id: str) -> dict:
        """Keep one account usable past day 30. Stripe does not collect until release."""
        form: dict[str, Any] = {
            "proration_behavior": "none",
            "pause_collection": {"behavior": "void"},
        }
        sub = self.client.request("GET", f"/v1/subscriptions/{subscription_id}")
        if sub.get("status") == "trialing":
            form["trial_end"] = int(datetime.now(timezone.utc).timestamp()) + 730 * 24 * 3600
        try:
            return self.client.request("POST", f"/v1/subscriptions/{subscription_id}", form=form)
        except StripeError:
            form.pop("trial_end", None)
            return self.client.request("POST", f"/v1/subscriptions/{subscription_id}", form=form)

    def release_free_use(self, subscription_id: str) -> dict:
        """Real billing starts again. A still-open free trial ends and invoices now."""
        sub = self.client.request("GET", f"/v1/subscriptions/{subscription_id}")
        form: dict[str, Any] = {"pause_collection": "", "proration_behavior": "none"}
        if sub.get("status") == "trialing":
            form["trial_end"] = "now"
            form["proration_behavior"] = "always_invoice"
            form["payment_behavior"] = "error_if_incomplete"
        return self.client.request("POST", f"/v1/subscriptions/{subscription_id}", form=form)

    def set_devices(self, subscription_id: str, quantity: int, during_trial: bool) -> dict:
        sub = self.client.request("GET", f"/v1/subscriptions/{subscription_id}")
        items = (sub.get("items") or {}).get("data") or []
        device = next((item for item in items if _lookup(item) == DEVICE_LOOKUP), None)
        price = self.price_id(DEVICE_LOOKUP)
        if device and int(device.get("quantity") or 0) == quantity:
            return sub
        item: dict[str, Any] = {"quantity": quantity}
        if device:
            item["id"] = device["id"]
        else:
            item["price"] = price
        return self.client.request(
            "POST",
            f"/v1/subscriptions/{subscription_id}",
            form={
                "items": [item],
                "proration_behavior": "create_prorations" if during_trial else "always_invoice",
                "payment_behavior": "allow_incomplete" if during_trial else "error_if_incomplete",
            },
        )

    def portal(self, customer_id: str, return_url: str) -> str:
        session = self.client.request(
            "POST",
            "/v1/billing_portal/sessions",
            form={"customer": customer_id, "return_url": return_url},
        )
        return str(session.get("url") or "")

    def start_trial_checkout(self, email: str, success_url: str, cancel_url: str) -> str:
        """Card + 30-day trial for one client account. Same email as Clerk sign-in."""
        email = (email or "").strip().lower()
        if not email:
            raise StripeError("Sign-in email is required for checkout", 400)
        price = self.price_id(ACCOUNT_LOOKUP)
        session = self.client.request(
            "POST",
            "/v1/checkout/sessions",
            form={
                "mode": "subscription",
                "success_url": success_url,
                "cancel_url": cancel_url,
                "customer_email": email,
                "client_reference_id": email,
                "allow_promotion_codes": "true",
                "billing_address_collection": "required",
                "line_items": [{"price": price, "quantity": 1}],
                "subscription_data": {
                    "trial_period_days": 30,
                    "metadata": {"glowops": "1"},
                },
                "metadata": {"glowops": "1", "email": email},
            },
        )
        url = str(session.get("url") or "")
        if not url:
            raise StripeError("Stripe did not return a checkout URL", 503)
        return url

    def cancel(self, subscription_id: str) -> None:
        self.client.request("DELETE", f"/v1/subscriptions/{subscription_id}")


def _ensure_cards(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS billing_trial_cards (
          fingerprint TEXT PRIMARY KEY,
          customer_id TEXT NOT NULL,
          created_at TEXT NOT NULL
        )
        """
    )


def known_cards(conn: sqlite3.Connection) -> dict[str, str]:
    _ensure_cards(conn)
    rows = conn.execute("SELECT fingerprint, customer_id FROM billing_trial_cards").fetchall()
    return {str(r["fingerprint"] if isinstance(r, sqlite3.Row) else r[0]): str(r["customer_id"] if isinstance(r, sqlite3.Row) else r[1]) for r in rows}


def remember_card(conn: sqlite3.Connection, fingerprint: str, customer_id: str) -> None:
    if not fingerprint or not customer_id:
        return
    _ensure_cards(conn)
    conn.execute(
        """
        INSERT INTO billing_trial_cards (fingerprint, customer_id, created_at)
        VALUES (?, ?, ?)
        ON CONFLICT (fingerprint) DO NOTHING
        """,
        (fingerprint, customer_id, datetime.now(timezone.utc).isoformat()),
    )
    if hasattr(conn, "commit"):
        conn.commit()


def device_count(conn: sqlite3.Connection, business_ids: list[str]) -> int:
    if not business_ids:
        return 0
    marks = ",".join("?" for _ in business_ids)
    row = conn.execute(
        f"SELECT COUNT(*) AS n FROM devices WHERE tenant_id IN ({marks})",
        tuple(business_ids),
    ).fetchone()
    if row is None:
        return 0
    if isinstance(row, sqlite3.Row) or hasattr(row, "keys"):
        return int(row["n"])
    return int(row[0])


def ensure_billing_license(conn) -> None:
    try:
        conn.execute_native(
            "alter table public.partners add column if not exists billing_license text not null default 'stripe'"
        )
        conn.execute_native(
            "alter table public.partners add column if not exists platform_admin boolean not null default false"
        )
    except Exception as exc:
        print(f"billing license column: {exc}", flush=True)


def partner_platform_admin(conn, partner_id: str) -> bool:
    try:
        rows = conn.execute_native(
            "select platform_admin from public.partners where id = %s",
            (partner_id,),
        ).fetchall()
    except Exception as exc:
        if "platform_admin" in str(exc):
            return False
        raise
    if not rows:
        return False
    return bool(rows[0].get("platform_admin"))


def set_partner_platform_admin(conn, partner_id: str, enabled: bool) -> bool:
    ensure_billing_license(conn)
    conn.execute_native(
        "update public.partners set platform_admin = %s where id = %s",
        (bool(enabled), partner_id),
    )
    return bool(enabled)


def partner_license(conn, partner_id: str) -> str:
    try:
        rows = conn.execute_native(
            "select billing_license from public.partners where id = %s",
            (partner_id,),
        ).fetchall()
    except Exception as exc:
        if "billing_license" in str(exc):
            return "stripe"
        raise
    if not rows:
        return "stripe"
    return "free" if str(rows[0].get("billing_license") or "") == "free" else "stripe"


def set_partner_license(conn, partner_id: str, mode: str) -> str:
    mode = "free" if mode == "free" else "stripe"
    ensure_billing_license(conn)
    conn.execute_native(
        "update public.partners set billing_license = %s where id = %s",
        (mode, partner_id),
    )
    return mode


def partner_roster(conn) -> list[tuple[str, str]]:
    rows = conn.execute_native("select email, created_at from public.partners").fetchall()
    return [(str(row.get("email") or ""), str(row.get("created_at") or "")) for row in rows]


def partner_for_business(conn: sqlite3.Connection, business_id: str) -> str:
    row = conn.execute(
        "SELECT partner_id FROM partner_businesses WHERE business_id = ? LIMIT 1",
        (business_id,),
    ).fetchone()
    if not row:
        return ""
    if isinstance(row, sqlite3.Row) or hasattr(row, "keys"):
        return str(row["partner_id"])
    return str(row[0])
