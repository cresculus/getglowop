import unittest
from datetime import datetime, timezone

from trial_reminders import format_trial_date, reminder_kind, reminder_mail, send_manual_reminder


class ReminderKindTests(unittest.TestCase):
    def test_too_early(self):
        now = datetime(2026, 12, 12, tzinfo=timezone.utc).timestamp()
        end = now + 6 * 86400
        self.assertIsNone(reminder_kind(end, now))

    def test_day_ten_window(self):
        now = datetime(2026, 12, 12, tzinfo=timezone.utc).timestamp()
        self.assertEqual(reminder_kind(now + 4 * 86400, now), "day10")
        self.assertEqual(reminder_kind(now + 2 * 86400, now), "day10")

    def test_final_day(self):
        now = datetime(2026, 12, 12, tzinfo=timezone.utc).timestamp()
        self.assertEqual(reminder_kind(now + 3600, now), "final")

    def test_already_ended(self):
        now = datetime(2026, 12, 12, tzinfo=timezone.utc).timestamp()
        self.assertIsNone(reminder_kind(now - 10, now))

    def test_mail_copy(self):
        end = datetime(2026, 12, 16, tzinfo=timezone.utc).timestamp()
        subject, body = reminder_mail("day10", end, "https://getglowop.com")
        self.assertIn("4 days", subject)
        self.assertIn("December 16, 2026", body)
        self.assertIn("/partner/?view=billing", body)
        final_subject, final_body = reminder_mail("final", end, "https://getglowop.com")
        self.assertIn("today", final_subject)
        self.assertIn("last day", final_body)
        self.assertEqual(format_trial_date(end), "December 16, 2026")

    def test_manual_send_rejects_paid_account(self):
        with self.assertRaises(ValueError):
            send_manual_reminder(
                None,
                {"id": "p1", "email": "pat@example.com"},
                {"status": "active", "trialEnd": 1, "license": "stripe"},
                "day10",
                send_email=lambda *args, **kwargs: "ok",
            )


if __name__ == "__main__":
    unittest.main()
