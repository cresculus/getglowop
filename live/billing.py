"""Partner billing against the GlowOps Stripe subscription.

One subscription: $50/mo platform fee (qty always 1) that includes the first
5 enrolled devices, plus graduated device overage after that. Client
businesses are unlimited org folders — not sold as seats. Signup is a
14-day trial (card on file), capped at 5 devices. When the trial ends,
enrolled devices expire and stop reporting until the account is paid.
Closing the last business cancels at period end. A one-time 50% first-month
keep offer can be applied before cancel or when the trial ends. No contract,
no cancel fee.

Locked model: bill devices at the partner from enrolled fleet count. Do not
sell a device-seat pool or allocate seats per business. Stripe device qty is
always max(0, enrolled_across_partner - INCLUDED_DEVICES) after trial.
"""

from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

# Stripe lookup for the $50 platform fee (legacy key; qty is always 1).
ACCOUNT_LOOKUP = "glowops_client_account_monthly"
PLATFORM_LOOKUP = ACCOUNT_LOOKUP
DEVICE_LOOKUP = "glowops_device_monthly"
OPEN_STATUSES = ("trialing", "active")
TRIAL_DAYS = 14
TRIAL_DEVICE_LIMIT = 5
INCLUDED_DEVICES = 5
PLATFORM_FEE_CENTS = 5000
KEEP_OFFER_COUPON = "glowops_first_month_50"
KEEP_OFFER_META = "glowops_keep_offer"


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

# Production Clerk user ids for owners. Session JWTs often omit email; Backend
# email lookup needs a matching sk_live_. User-id match skips both.
OWNER_CLERK_USER_IDS = {"user_3Mw60mnIB0yCjIuZPZrDDYlNG5b"}


def owner_emails() -> set[str]:
    """Hard-coded owners plus optional GLOWOPS_OWNER_EMAILS comma list."""
    raw = os.environ.get("GLOWOPS_OWNER_EMAILS") or ""
    extra = {part.strip().lower() for part in raw.split(",") if part.strip()}
    return {addr.strip().lower() for addr in OWNER_EMAILS} | extra


def owner_clerk_user_ids() -> set[str]:
    """Hard-coded owner Clerk ids plus optional GLOWOPS_OWNER_CLERK_IDS list."""
    raw = os.environ.get("GLOWOPS_OWNER_CLERK_IDS") or ""
    extra = {part.strip() for part in raw.split(",") if part.strip()}
    return set(OWNER_CLERK_USER_IDS) | extra


def admin_portal_allowed(
    email: str,
    partner_id: str,
    clerk_user_id: str = "",
    flagged: bool = False,
) -> bool:
    """Admin and Demo portals: the owner, plus accounts they mark. No one else."""
    email = (email or "").strip().lower()
    clerk_user_id = (clerk_user_id or "").strip()
    if clerk_user_id and clerk_user_id in owner_clerk_user_ids():
        return True
    if not partner_id or partner_id == "partner_demo" or email in SYSTEM_EMAILS:
        return False
    if email and email in owner_emails():
        return True
    return bool(flagged)


def founding_email(roster: list[tuple[str, str]]) -> str:
    owners = owner_emails()
    for owner in owners:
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
    if email in owner_emails():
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
    if email in owner_emails() or email in operator_emails():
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
        "platformQuantity": stripe.get("accountQuantity") if linked else None,
        "deviceQuantity": stripe.get("deviceQuantity") if linked else None,
        "deviceCount": device_count,
        "includedDevices": INCLUDED_DEVICES,
        "billableDeviceCount": billable_device_count(
            device_count,
            status=status if linked else "",
            license_mode=license_mode,
        ),
        "nextAmount": stripe.get("nextAmount") if linked else None,
        "nextInvoiceAt": stripe.get("nextInvoiceAt") if linked else None,
        "paymentFailed": failed,
        "customerId": str(stripe.get("customerId") or ""),
        "trialEnd": stripe.get("trialEnd") if linked else None,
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
        "error": "Free use allows 1 business. Open Billing to switch to a paid plan before adding another.",
    }


def apply_license(summary: dict[str, Any], mode: str) -> dict[str, Any]:
    """Free use licenses the account and leaves Stripe quantities alone."""
    mode = "free" if mode == "free" else "stripe"
    summary["license"] = mode
    limits = trial_limits(str(summary.get("status") or ""), mode)
    summary["trialDays"] = TRIAL_DAYS
    summary["trialDeviceLimit"] = limits["trialDeviceLimit"]
    summary["reportWatermark"] = limits["reportWatermark"]
    if mode != "free":
        return summary
    plan = free_use_plan(int(summary.get("businessCount") or 0))
    summary["licensed"] = True
    summary["freeUseLimit"] = plan["limit"]
    summary["canAddBusiness"] = bool(plan["ok"])
    summary["reportWatermark"] = False
    summary["trialDeviceLimit"] = None
    summary["keepOfferAvailable"] = False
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


def billable_device_count(
    enrolled: int,
    *,
    status: str = "",
    license_mode: str = "stripe",
) -> int:
    """Partner-fleet devices on the Stripe device line (past the platform include).

    ``enrolled`` is the partner total across businesses — not a per-business
    seat assignment and not a prepaid pool size.
    """
    enrolled = max(0, int(enrolled or 0))
    if license_mode == "free":
        return 0
    if str(status or "") == "trialing":
        return 0
    return max(0, enrolled - INCLUDED_DEVICES)


def addition_plan(status: str, account_qty: int, business_count: int) -> dict[str, Any]:
    """Paid/trial partners may add unlimited client businesses (org only).

    account_qty / business_count are kept for call-site compatibility; they no
    longer gate capacity or change Stripe platform quantity.
    """
    _ = (account_qty, business_count)
    if status not in OPEN_STATUSES:
        return {
            "ok": False,
            "error": "The subscription is not active. Open billing to update the card.",
            "raise_to": None,
            "end_trial": False,
        }
    return {"ok": True, "raise_to": None, "end_trial": False}


def operate_entitlement(summary: dict[str, Any] | None) -> dict[str, Any]:
    """Whether this partner may add businesses or mint join keys."""
    summary = summary or {}
    if summary.get("license") == "free":
        return {"ok": True, "reason": "free"}
    if summary.get("linked") and str(summary.get("status") or "") in OPEN_STATUSES:
        return {"ok": True, "reason": str(summary.get("status") or "active")}
    if not summary.get("linked"):
        return {
            "ok": False,
            "error": "Complete checkout first before adding businesses or minting join keys.",
        }
    status = str(summary.get("status") or "")
    if status in FAILED_PAYMENT:
        return {"ok": False, "error": "Update the card in Billing before adding businesses or minting keys."}
    if status == "canceled":
        return {"ok": False, "error": "This subscription is canceled. Restart billing before adding businesses or minting keys."}
    return {"ok": False, "error": "An active subscription is required before adding businesses or minting join keys."}


def seat_room(summary: dict[str, Any] | None) -> dict[str, Any]:
    """Whether another client business can be added (free-use still capped)."""
    summary = summary or {}
    businesses = int(summary.get("businessCount") or 0)
    if summary.get("license") == "free":
        plan = free_use_plan(businesses)
        return {
            "canAddBusiness": bool(plan.get("ok")),
            "seatLimit": int(plan.get("limit") or FREE_USE_ACCOUNTS),
            "seatsUsed": businesses,
            "error": None if plan.get("ok") else plan.get("error"),
        }
    if not (summary.get("linked") and str(summary.get("status") or "") in OPEN_STATUSES):
        return {
            "canAddBusiness": False,
            "seatLimit": 0,
            "seatsUsed": businesses,
            "error": operate_entitlement(summary).get("error"),
        }
    return {
        "canAddBusiness": True,
        "seatLimit": None,
        "seatsUsed": businesses,
        "error": None,
    }


def removal_plan(status: str, account_qty: int, business_count: int) -> dict[str, Any]:
    """Closing every business ends the subscription at period end.

    Platform fee stays qty 1 while any business remains — never lower it with
    client account count. account_qty kept for call-site compatibility.
    """
    _ = account_qty
    if status not in OPEN_STATUSES:
        return {"ok": True, "lower_to": None, "cancel": False}
    if business_count <= 0:
        return {"ok": True, "lower_to": None, "cancel": True}
    return {"ok": True, "lower_to": None, "cancel": False}


def reporting_deadline(summary: dict[str, Any] | None) -> datetime | None:
    """When enrolled devices may still report. None means stop now."""
    summary = summary or {}
    if summary.get("license") == "free" or str(summary.get("status") or "") == "active":
        return datetime.now(timezone.utc) + timedelta(days=366)
    if str(summary.get("status") or "") == "trialing":
        try:
            stamp = float(summary.get("trialEnd") or 0)
        except (TypeError, ValueError):
            stamp = 0
        if stamp > 0:
            return datetime.fromtimestamp(stamp, timezone.utc)
        return datetime.now(timezone.utc) + timedelta(days=TRIAL_DAYS)
    return None


def join_ttl_hours(summary: dict[str, Any] | None, requested: int) -> int:
    """Trial join keys last until the trial ends. Paid keys keep the requested ttl."""
    requested = max(1, int(requested or 1))
    summary = summary or {}
    if summary.get("license") == "free" or str(summary.get("status") or "") != "trialing":
        return requested
    deadline = reporting_deadline(summary)
    if not deadline:
        return requested
    seconds = (deadline - datetime.now(timezone.utc)).total_seconds()
    if seconds <= 0:
        return 1
    return max(1, int(seconds // 3600) or 1)


def trial_limits(status: str, license_mode: str = "stripe") -> dict[str, Any]:
    """Device cap and report mark while the paid trial is open."""
    trialing = license_mode != "free" and status == "trialing"
    return {
        "trialing": trialing,
        "trialDays": TRIAL_DAYS,
        "trialDeviceLimit": TRIAL_DEVICE_LIMIT if trialing else None,
        "reportWatermark": trialing,
    }


def keep_offer_available(status: str, cancel_at_period_end: bool, offer_state: str) -> bool:
    """One-time 50% first-month deal — during trial or when they try to leave."""
    if offer_state in ("redeemed", "declined"):
        return False
    if status == "trialing":
        return True
    if status == "active" and cancel_at_period_end:
        return True
    return False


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
            return {
                "configured": False,
                "linked": False,
                "businessCount": business_count,
                "deviceCount": device_count,
                "canAddBusiness": False,
                "seatLimit": 0,
            }
        sub = self.subscription_for_email(email)
        if not sub:
            return {
                "configured": True,
                "linked": False,
                "businessCount": business_count,
                "deviceCount": device_count,
                "canAddBusiness": False,
                "seatLimit": 0,
            }
        items = (sub.get("items") or {}).get("data") or []
        account = next((item for item in items if _lookup(item) == ACCOUNT_LOOKUP), None)
        device = next((item for item in items if _lookup(item) == DEVICE_LOOKUP), None)
        account_qty = int((account or {}).get("quantity") or 0)
        device_qty = int((device or {}).get("quantity") or 0)
        upcoming = self._upcoming(sub["id"])
        status = str(sub.get("status") or "")
        meta = sub.get("metadata") or {}
        offer_state = str(meta.get(KEEP_OFFER_META) or "")
        cancel_at_period_end = bool(sub.get("cancel_at_period_end"))
        limits = trial_limits(status, "stripe")
        billable = billable_device_count(device_count, status=status, license_mode="stripe")
        base = {
            "configured": True,
            "linked": True,
            "status": status,
            "customerId": (sub.get("_customer") or {}).get("id") or sub.get("customer"),
            "subscriptionId": sub["id"],
            "accountQuantity": account_qty,
            "platformQuantity": account_qty,
            "deviceQuantity": device_qty,
            "businessCount": business_count,
            "deviceCount": device_count,
            "includedDevices": INCLUDED_DEVICES,
            "billableDeviceCount": billable,
            "platformFeeCents": PLATFORM_FEE_CENTS,
            "trialEnd": sub.get("trial_end"),
            "trialDays": TRIAL_DAYS,
            "trialDeviceLimit": limits["trialDeviceLimit"],
            "reportWatermark": limits["reportWatermark"],
            "cancelAtPeriodEnd": cancel_at_period_end,
            "keepOfferAvailable": keep_offer_available(status, cancel_at_period_end, offer_state),
            "keepOfferState": offer_state or None,
            "nextAmount": upcoming.get("amount_due"),
            "nextInvoiceAt": upcoming.get("period_end") or sub.get("trial_end"),
            "cardFingerprint": self._fingerprint(sub),
        }
        room = seat_room(base)
        base["canAddBusiness"] = bool(room.get("canAddBusiness"))
        base["seatLimit"] = room.get("seatLimit")
        if room.get("error") and not base.get("error"):
            base["seatError"] = room["error"]
        return base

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

    def ensure_platform(self, subscription_id: str) -> dict:
        """Platform fee line is always quantity 1 (legacy multi-seat → normalize)."""
        sub = self.client.request("GET", f"/v1/subscriptions/{subscription_id}")
        items = (sub.get("items") or {}).get("data") or []
        account = next((item for item in items if _lookup(item) == ACCOUNT_LOOKUP), None)
        if not account:
            price = self.price_id(PLATFORM_LOOKUP)
            return self.client.request(
                "POST",
                f"/v1/subscriptions/{subscription_id}",
                form={
                    "items": [{"price": price, "quantity": 1}],
                    "proration_behavior": "none",
                },
            )
        if int(account.get("quantity") or 0) == 1:
            return sub
        return self.client.request(
            "POST",
            f"/v1/subscriptions/{subscription_id}",
            form={
                "items": [{"id": account["id"], "quantity": 1}],
                "proration_behavior": "none",
            },
        )

    def raise_accounts(self, subscription_id: str, quantity: int, end_trial: bool) -> dict:
        """Deprecated: platform fee is fixed at qty 1. Prefer ensure_platform."""
        _ = quantity
        sub = self.ensure_platform(subscription_id)
        if end_trial and sub.get("status") == "trialing":
            return self.client.request(
                "POST",
                f"/v1/subscriptions/{subscription_id}",
                form={
                    "trial_end": "now",
                    "proration_behavior": "always_invoice",
                    "payment_behavior": "error_if_incomplete",
                },
            )
        return sub

    def lower_accounts(self, subscription_id: str, quantity: int) -> dict:
        """Deprecated: keep platform qty at 1. quantity ignored unless forcing ensure."""
        _ = quantity
        return self.ensure_platform(subscription_id)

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
        """Sync Stripe device line to billable overage (0 during trial / included)."""
        quantity = max(0, int(quantity or 0))
        if during_trial:
            quantity = 0
        sub = self.client.request("GET", f"/v1/subscriptions/{subscription_id}")
        items = (sub.get("items") or {}).get("data") or []
        device = next((item for item in items if _lookup(item) == DEVICE_LOOKUP), None)
        if quantity == 0 and not device:
            return sub
        if device and int(device.get("quantity") or 0) == quantity:
            return sub
        item: dict[str, Any] = {"quantity": quantity}
        if device:
            item["id"] = device["id"]
        else:
            item["price"] = self.price_id(DEVICE_LOOKUP)
        return self.client.request(
            "POST",
            f"/v1/subscriptions/{subscription_id}",
            form={
                "items": [item],
                "proration_behavior": "create_prorations" if during_trial else "always_invoice",
                "payment_behavior": "allow_incomplete" if during_trial else "error_if_incomplete",
            },
        )

    def ensure_keep_coupon(self) -> str:
        """50% off the first paid invoice only. Idempotent create by id."""
        try:
            self.client.request("GET", f"/v1/coupons/{KEEP_OFFER_COUPON}")
            return KEEP_OFFER_COUPON
        except StripeError:
            pass
        self.client.request(
            "POST",
            "/v1/coupons",
            form={
                "id": KEEP_OFFER_COUPON,
                "percent_off": 50,
                "duration": "once",
                "name": "GlowOps first month 50% off",
                "metadata": {"glowops": "1"},
            },
        )
        return KEEP_OFFER_COUPON

    def apply_keep_offer(self, subscription_id: str) -> dict:
        """Accept the one-time first-month deal and keep the subscription open."""
        coupon = self.ensure_keep_coupon()
        return self.client.request(
            "POST",
            f"/v1/subscriptions/{subscription_id}",
            form={
                "cancel_at_period_end": False,
                "discounts": [{"coupon": coupon}],
                "metadata": {KEEP_OFFER_META: "redeemed"},
                "proration_behavior": "none",
            },
        )

    def decline_keep_offer(self, subscription_id: str, *, cancel: bool) -> dict:
        """Record a declined keep offer. Optionally schedule cancel at period end."""
        form: dict[str, Any] = {
            "metadata": {KEEP_OFFER_META: "declined"},
            "proration_behavior": "none",
        }
        if cancel:
            form["cancel_at_period_end"] = True
        return self.client.request("POST", f"/v1/subscriptions/{subscription_id}", form=form)

    def portal(self, customer_id: str, return_url: str) -> str:
        session = self.client.request(
            "POST",
            "/v1/billing_portal/sessions",
            form={"customer": customer_id, "return_url": return_url},
        )
        return str(session.get("url") or "")

    def start_trial_checkout(self, email: str, success_url: str, cancel_url: str) -> str:
        """Card + 14-day trial for the $50 platform fee (includes 5 devices)."""
        email = (email or "").strip().lower()
        if not email:
            raise StripeError("Sign-in email is required for checkout", 400)
        price = self.price_id(PLATFORM_LOOKUP)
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
                    "trial_period_days": TRIAL_DAYS,
                    "metadata": {
                        "glowops": "1",
                        "trial_device_limit": str(TRIAL_DEVICE_LIMIT),
                        "included_devices": str(INCLUDED_DEVICES),
                    },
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


def trial_device_room(conn, business_id: str, *, existing_device_id: str = "") -> dict[str, Any]:
    """Allow rejoin of an existing machine; block new joins past the trial cap."""
    from partners import list_partner_businesses

    business_id = (business_id or "").strip()
    if not business_id or business_id == "demo":
        return {"ok": True, "limit": None, "count": 0}
    partner_id = partner_for_business(conn, business_id)
    if not partner_id or partner_id == "partner_demo":
        return {"ok": True, "limit": None, "count": 0}
    if partner_license(conn, partner_id) == "free":
        return {"ok": True, "limit": None, "count": 0}
    email = ""
    try:
        rows = conn.execute(
            "SELECT email FROM partners WHERE id = ? LIMIT 1",
            (partner_id,),
        ).fetchall()
        if rows:
            row = rows[0]
            email = str(row["email"] if isinstance(row, sqlite3.Row) or hasattr(row, "keys") else row[0] or "")
    except Exception:
        email = ""
    businesses = list_partner_businesses(conn, partner_id)
    ids = [str(b.get("business_id") or "") for b in businesses if b.get("business_id") and b.get("business_id") != "demo"]
    counted = device_count(conn, ids)
    if existing_device_id:
        # Rejoining a machine already on the books does not consume a new seat.
        try:
            hit = conn.execute(
                "SELECT 1 FROM devices WHERE id = ? AND tenant_id = ? LIMIT 1",
                (existing_device_id, business_id),
            ).fetchone()
            if hit:
                return {"ok": True, "limit": TRIAL_DEVICE_LIMIT, "count": counted, "status": "trialing"}
        except Exception:
            pass
        try:
            hit = conn.execute_native(
                "select 1 from public.devices where id = %s and business_id = %s limit 1",
                (existing_device_id, business_id),
            ).fetchone()
            if hit:
                return {"ok": True, "limit": TRIAL_DEVICE_LIMIT, "count": counted, "status": "trialing"}
        except Exception:
            pass
    key = stripe_key()
    if not key or not email:
        return {"ok": True, "limit": None, "count": counted}
    try:
        summary = Billing(StripeClient(key)).summary(email, len(ids), counted)
    except Exception as exc:
        print(f"trial device room lookup failed: {exc}", flush=True)
        return {"ok": True, "limit": None, "count": counted}
    if str(summary.get("status") or "") != "trialing":
        return {"ok": True, "limit": None, "count": counted, "status": summary.get("status")}
    if counted >= TRIAL_DEVICE_LIMIT:
        return {
            "ok": False,
            "limit": TRIAL_DEVICE_LIMIT,
            "count": counted,
            "status": "trialing",
            "error": f"Trial includes {TRIAL_DEVICE_LIMIT} devices. Remove one or start paid billing to enroll more.",
        }
    return {"ok": True, "limit": TRIAL_DEVICE_LIMIT, "count": counted, "status": "trialing"}
