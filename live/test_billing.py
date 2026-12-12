import sqlite3
import unittest
from datetime import datetime, timezone
from unittest.mock import MagicMock

from billing import (
    INCLUDED_DEVICES,
    OWNER_CLERK_USER_IDS,
    OWNER_EMAILS,
    Billing,
    StripeError,
    TRIAL_DAYS,
    TRIAL_DEVICE_LIMIT,
    addition_plan,
    admin_account,
    apply_license,
    billable_device_count,
    dashboard_access,
    free_use_plan,
    admin_portal_allowed,
    is_platform_admin,
    keep_offer_available,
    may_grant_free_use,
    operate_entitlement,
    owner_clerk_user_ids,
    owner_emails,
    removal_plan,
    seat_room,
    trial_card_verdict,
    join_ttl_hours,
    reporting_deadline,
    trial_limits,
)


class PlanTests(unittest.TestCase):
    def test_businesses_unlimited_during_trial(self):
        plan = addition_plan("trialing", 1, 0)
        self.assertTrue(plan["ok"])
        self.assertIsNone(plan["raise_to"])
        self.assertFalse(plan["end_trial"])
        second = addition_plan("trialing", 1, 5)
        self.assertTrue(second["ok"])
        self.assertIsNone(second["raise_to"])
        self.assertFalse(second["end_trial"])

    def test_paid_businesses_unlimited_without_raising_platform(self):
        plan = addition_plan("active", 1, 20)
        self.assertTrue(plan["ok"])
        self.assertIsNone(plan["raise_to"])

    def test_canceled_subscription_cannot_add(self):
        plan = addition_plan("canceled", 1, 0)
        self.assertFalse(plan["ok"])

    def test_no_subscription_cannot_operate(self):
        blocked = operate_entitlement({"linked": False, "license": "stripe"})
        self.assertFalse(blocked["ok"])
        self.assertIn("checkout", blocked["error"].lower())
        room = seat_room({"linked": False, "license": "stripe", "businessCount": 2})
        self.assertFalse(room["canAddBusiness"])

    def test_paid_seat_room_allows_unlimited_businesses(self):
        room = seat_room(
            {"linked": True, "license": "stripe", "status": "active", "accountQuantity": 1, "businessCount": 50}
        )
        self.assertTrue(room["canAddBusiness"])
        self.assertIsNone(room["seatLimit"])

    def test_remove_does_not_lower_platform_fee(self):
        plan = removal_plan("active", 3, 1)
        self.assertIsNone(plan["lower_to"])
        self.assertFalse(plan["cancel"])

    def test_remove_last_business_cancels_at_period_end(self):
        plan = removal_plan("active", 1, 0)
        self.assertTrue(plan["cancel"])
        self.assertIsNone(plan["lower_to"])

    def test_billable_devices_subtract_included(self):
        self.assertEqual(INCLUDED_DEVICES, 5)
        self.assertEqual(billable_device_count(0, status="active"), 0)
        self.assertEqual(billable_device_count(5, status="active"), 0)
        self.assertEqual(billable_device_count(12, status="active"), 7)
        self.assertEqual(billable_device_count(100, status="trialing"), 0)
        self.assertEqual(billable_device_count(100, status="active", license_mode="free"), 0)

    def test_trial_is_fourteen_days_with_five_device_cap(self):
        self.assertEqual(TRIAL_DAYS, 14)
        self.assertEqual(TRIAL_DEVICE_LIMIT, 5)
        limits = trial_limits("trialing", "stripe")
        self.assertTrue(limits["reportWatermark"])
        self.assertEqual(limits["trialDeviceLimit"], 5)
        free = trial_limits("trialing", "free")
        self.assertFalse(free["reportWatermark"])
        self.assertIsNone(free["trialDeviceLimit"])

    def test_trial_end_stops_reporting_and_paid_extends_it(self):
        end = 1_800_000_000
        trial = reporting_deadline({"status": "trialing", "trialEnd": end, "license": "stripe"})
        self.assertEqual(int(trial.timestamp()), end)
        paid = reporting_deadline({"status": "active", "license": "stripe"})
        self.assertGreater(paid.timestamp(), trial.timestamp())
        self.assertIsNone(reporting_deadline({"status": "canceled", "license": "stripe", "linked": True}))
        self.assertIsNone(reporting_deadline({"status": "past_due", "license": "stripe"}))
        free = reporting_deadline({"license": "free", "status": "trialing"})
        self.assertGreater(free.timestamp(), trial.timestamp())

    def test_trial_join_key_lasts_until_the_trial_ends(self):
        soon = datetime.now(timezone.utc).timestamp() + 10 * 24 * 3600
        hours = join_ttl_hours({"status": "trialing", "trialEnd": soon, "license": "stripe"}, 24 * 30)
        self.assertGreater(hours, 24)
        self.assertLess(hours, 24 * 11)
        self.assertEqual(join_ttl_hours({"status": "active", "license": "stripe"}, 48), 48)

    def test_keep_offer_is_one_time(self):
        self.assertTrue(keep_offer_available("trialing", False, ""))
        self.assertTrue(keep_offer_available("active", True, ""))
        self.assertFalse(keep_offer_available("trialing", False, "redeemed"))
        self.assertFalse(keep_offer_available("active", False, ""))

    def test_same_card_cannot_trial_twice(self):
        known = {"fp_1": "cus_old"}
        self.assertEqual(trial_card_verdict("fp_1", known, "cus_new"), "reuse")
        self.assertEqual(trial_card_verdict("fp_1", known, "cus_old"), "allow")
        self.assertEqual(trial_card_verdict("fp_2", known, "cus_new"), "allow")


class FreeLicenseTests(unittest.TestCase):
    def test_operator_is_the_earliest_partner(self):
        roster = [("later@example.com", "2026-12-02"), ("owner@example.com", "2026-01-01")]
        self.assertTrue(may_grant_free_use("owner@example.com", roster))
        self.assertFalse(may_grant_free_use("later@example.com", roster))

    def test_demo_partner_does_not_hide_the_real_account(self):
        roster = [
            ("partner@getglowop.com", "2025-01-01"),
            ("owner@example.com", "2026-01-01"),
        ]
        self.assertTrue(may_grant_free_use("owner@example.com", roster))
        self.assertFalse(may_grant_free_use("partner@getglowop.com", roster))

    def test_marked_account_is_an_admin_and_a_customer_is_not(self):
        roster = [("owner@example.com", "2026-01-01"), ("client@example.com", "2026-06-01")]
        self.assertTrue(is_platform_admin("owner@example.com", "p1", roster, False))
        self.assertFalse(is_platform_admin("client@example.com", "p2", roster, False))
        self.assertTrue(is_platform_admin("client@example.com", "p2", roster, True))
        self.assertFalse(is_platform_admin("partner@getglowop.com", "partner_demo", roster, True))

    def test_hard_coded_owner_email_is_always_admin(self):
        owner = next(iter(OWNER_EMAILS))
        roster = [("client@example.com", "2026-01-01")]
        self.assertIn(owner, owner_emails())
        self.assertTrue(is_platform_admin(owner, "clerk_user_abc", roster, False))
        self.assertTrue(may_grant_free_use(owner, roster))

    def test_admin_portal_is_owner_or_added_only(self):
        owner = next(iter(OWNER_EMAILS))
        uid = next(iter(OWNER_CLERK_USER_IDS))
        self.assertFalse(admin_portal_allowed("client@example.com", "p2", "", False))
        self.assertTrue(admin_portal_allowed("client@example.com", "p2", "", True))
        self.assertTrue(admin_portal_allowed(owner, "clerk_user_abc", "", False))
        self.assertTrue(admin_portal_allowed("other@example.com", "clerk_user_abc", uid, False))
        self.assertFalse(admin_portal_allowed("partner@getglowop.com", "partner_demo", "", True))

    def test_hard_coded_owner_clerk_user_id_is_listed(self):
        uid = next(iter(OWNER_CLERK_USER_IDS))
        self.assertIn(uid, owner_clerk_user_ids())
        self.assertTrue(uid.startswith("user_"))

    def test_free_use_allows_one_business_only(self):
        self.assertTrue(free_use_plan(0)["ok"])
        blocked = free_use_plan(1)
        self.assertFalse(blocked["ok"])
        summary = apply_license({"businessCount": 1, "error": "no card"}, "free")
        self.assertFalse(summary["canAddBusiness"])
        self.assertIn("1 business", summary["error"])

    def test_free_use_does_not_keep_a_billing_error(self):
        summary = apply_license({"linked": False, "error": "no card", "canAddBusiness": False}, "free")
        self.assertEqual(summary["license"], "free")
        self.assertTrue(summary["canAddBusiness"])
        self.assertNotIn("error", summary)

    def test_dashboard_requires_trial_paid_or_free_use(self):
        self.assertFalse(dashboard_access({"linked": False})["ok"])
        self.assertEqual(dashboard_access({"linked": False})["reason"], "unpaid")
        self.assertTrue(dashboard_access({"linked": True, "status": "trialing"})["ok"])
        self.assertTrue(dashboard_access({"linked": True, "status": "active"})["ok"])
        self.assertTrue(dashboard_access({"license": "free", "linked": False})["ok"])
        self.assertFalse(dashboard_access({"linked": True, "status": "past_due"})["ok"])
        self.assertTrue(dashboard_access(None, operator=True)["ok"])

    def test_admin_row_flags_a_failed_payment_and_keeps_stripe_facts(self):
        row = admin_account(
            partner_id="p1",
            email="owner@example.com",
            name="Owner",
            businesses=[{"business_id": "biz_a", "business_name": "Harbor"}, {"business_id": "demo", "business_name": "Demo"}],
            device_count=12,
            license_mode="free",
            stripe={
                "configured": True,
                "linked": True,
                "status": "past_due",
                "accountQuantity": 1,
                "deviceQuantity": 0,
                "nextAmount": 11000,
                "nextInvoiceAt": 1_700_000_000,
                "customerId": "cus_1",
            },
        )
        self.assertEqual(row["license"], "free")
        self.assertEqual(row["businessCount"], 1)
        self.assertTrue(row["paymentFailed"])
        self.assertEqual(row["accountQuantity"], 1)
        self.assertEqual(row["billableDeviceCount"], 0)
        self.assertEqual(row["includedDevices"], 5)
        self.assertEqual(row["customerId"], "cus_1")

    def test_admin_row_billable_devices_on_paid(self):
        row = admin_account(
            partner_id="p3",
            email="paid@example.com",
            name="Paid",
            businesses=[{"business_id": "biz_a", "business_name": "A"}],
            device_count=12,
            license_mode="stripe",
            stripe={
                "configured": True,
                "linked": True,
                "status": "active",
                "accountQuantity": 1,
                "deviceQuantity": 7,
                "customerId": "cus_2",
            },
        )
        self.assertEqual(row["billableDeviceCount"], 7)

    def test_admin_row_without_a_subscription(self):
        row = admin_account(
            partner_id="p2",
            email="new@example.com",
            name="New",
            businesses=[],
            device_count=0,
            license_mode="stripe",
            stripe={"configured": True, "linked": False},
        )
        self.assertEqual(row["status"], "none")
        self.assertFalse(row["paymentFailed"])
        self.assertIsNone(row["nextAmount"])

    def test_stripe_mode_leaves_the_summary_alone(self):
        summary = apply_license({"linked": True, "status": "active"}, "stripe")
        self.assertEqual(summary["license"], "stripe")
        self.assertEqual(summary["status"], "active")


class StripeFormTests(unittest.TestCase):
    def test_ensure_platform_normalizes_qty_to_one(self):
        client = MagicMock()
        client.key = "sk_test"
        client.request.side_effect = [
            {"items": {"data": [{"id": "si_acct", "quantity": 3, "price": {"lookup_key": "glowops_client_account_monthly"}}]}},
            {"id": "sub_1"},
        ]
        Billing(client).ensure_platform("sub_1")
        form = client.request.call_args_list[1].kwargs["form"]
        self.assertEqual(form["proration_behavior"], "none")
        self.assertEqual(form["items"][0]["quantity"], 1)

    def test_raise_accounts_only_ensures_platform(self):
        client = MagicMock()
        client.key = "sk_test"
        client.request.side_effect = [
            {"items": {"data": [{"id": "si_acct", "quantity": 1, "price": {"lookup_key": "glowops_client_account_monthly"}}]}},
        ]
        out = Billing(client).raise_accounts("sub_1", 9, False)
        self.assertEqual(client.request.call_count, 1)
        self.assertEqual(out["items"]["data"][0]["quantity"], 1)

    def test_lower_accounts_ensures_platform(self):
        client = MagicMock()
        client.key = "sk_test"
        client.request.side_effect = [
            {"items": {"data": [{"id": "si_acct", "quantity": 1, "price": {"lookup_key": "glowops_client_account_monthly"}}]}},
        ]
        Billing(client).lower_accounts("sub_1", 1)
        self.assertEqual(client.request.call_count, 1)

    def test_cancel_at_period_end(self):
        client = MagicMock()
        client.request.return_value = {"id": "sub_1", "cancel_at_period_end": True}
        Billing(client).cancel_at_period_end("sub_1")
        form = client.request.call_args.kwargs["form"]
        self.assertTrue(form["cancel_at_period_end"])

    def test_trial_checkout_uses_fourteen_days(self):
        client = MagicMock()
        client.request.side_effect = [
            {"data": [{"id": "price_acct"}]},
            {"url": "https://checkout.stripe.com/c/test"},
        ]
        url = Billing(client).start_trial_checkout(
            "owner@example.com",
            "https://getglowop.com/ok",
            "https://getglowop.com/cancel",
        )
        self.assertTrue(url.startswith("https://checkout.stripe.com"))
        form = client.request.call_args_list[1].kwargs["form"]
        self.assertEqual(form["subscription_data"]["trial_period_days"], 14)
        self.assertEqual(form["line_items"][0]["quantity"], 1)

    def test_set_devices_zero_during_trial(self):
        client = MagicMock()
        client.request.side_effect = [
            {"items": {"data": [{"id": "si_dev", "quantity": 2, "price": {"lookup_key": "glowops_device_monthly"}}]}},
            {"id": "sub_1"},
        ]
        Billing(client).set_devices("sub_1", 12, True)
        form = client.request.call_args_list[-1].kwargs["form"]
        self.assertEqual(form["items"][0]["quantity"], 0)

    def test_set_devices_billable_when_paid(self):
        client = MagicMock()
        client.request.side_effect = [
            {"items": {"data": [{"id": "si_dev", "quantity": 2, "price": {"lookup_key": "glowops_device_monthly"}}]}},
            {"id": "sub_1"},
        ]
        Billing(client).set_devices("sub_1", 7, False)
        form = client.request.call_args_list[-1].kwargs["form"]
        self.assertEqual(form["items"][0]["quantity"], 7)

    def test_apply_keep_offer_attaches_once_coupon(self):
        client = MagicMock()
        client.request.side_effect = [
            {"id": "glowops_first_month_50"},
            {"id": "sub_1"},
        ]
        Billing(client).apply_keep_offer("sub_1")
        form = client.request.call_args.kwargs["form"]
        self.assertEqual(form["discounts"][0]["coupon"], "glowops_first_month_50")
        self.assertFalse(form["cancel_at_period_end"])
        self.assertEqual(form["metadata"]["glowops_keep_offer"], "redeemed")

    def test_free_use_holds_a_trial_and_does_not_collect(self):
        client = MagicMock()
        client.request.side_effect = [
            {"id": "sub_1", "status": "trialing"},
            {"id": "sub_1", "status": "trialing"},
        ]
        Billing(client).hold_for_free_use("sub_1")
        form = client.request.call_args.kwargs["form"]
        self.assertEqual(form["pause_collection"]["behavior"], "void")
        self.assertEqual(form["proration_behavior"], "none")
        self.assertGreater(form["trial_end"], 1_700_000_000)

    def test_real_billing_ends_the_free_trial_and_invoices(self):
        client = MagicMock()
        client.request.side_effect = [
            {"id": "sub_1", "status": "trialing"},
            {"id": "sub_1"},
        ]
        Billing(client).release_free_use("sub_1")
        form = client.request.call_args.kwargs["form"]
        self.assertEqual(form["pause_collection"], "")
        self.assertEqual(form["trial_end"], "now")
        self.assertEqual(form["proration_behavior"], "always_invoice")

    def test_missing_price_is_an_error(self):
        client = MagicMock()
        client.request.return_value = {"data": []}
        with self.assertRaises(StripeError):
            Billing(client).price_id("glowops_client_account_monthly")


class CardTableTests(unittest.TestCase):
    def test_fingerprint_is_remembered_once(self):
        from billing import known_cards, remember_card

        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        remember_card(conn, "fp_1", "cus_a")
        remember_card(conn, "fp_1", "cus_b")
        self.assertEqual(known_cards(conn), {"fp_1": "cus_a"})


if __name__ == "__main__":
    unittest.main()
