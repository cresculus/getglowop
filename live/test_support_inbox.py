import unittest

from support_inbox import (
    TOPICS,
    build_support_mail,
    normalize_topic,
    validate_message,
    validate_reply_email,
)


class SupportInboxTests(unittest.TestCase):
    def test_topics(self):
        self.assertEqual(normalize_topic("feature"), "feature")
        self.assertEqual(normalize_topic("nope"), "support")
        self.assertIn("Feature request", TOPICS["feature"])

    def test_message_bounds(self):
        with self.assertRaises(ValueError):
            validate_message("too short")
        self.assertTrue(validate_message("Please help me enroll Windows devices."))

    def test_reply_email(self):
        self.assertEqual(validate_reply_email("ops@example.com"), "ops@example.com")
        with self.assertRaises(ValueError):
            validate_reply_email("partner+x@getglowop.internal")

    def test_mail_body(self):
        subject, body = build_support_mail(
            partner={"id": "clerk_user_abc", "name": "Augmatic", "email": "ops@example.com"},
            topic="feature",
            message="Add bulk deploy for Intune packs please.",
            reply_email="ops@example.com",
            page="Deploy",
            partner_code="ABC",
        )
        self.assertIn("Feature request", subject)
        self.assertIn("Partner ID: ABC", body)
        self.assertIn("Page: Deploy", body)


if __name__ == "__main__":
    unittest.main()
