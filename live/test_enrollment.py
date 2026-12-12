import sqlite3
import unittest
from datetime import datetime, timedelta, timezone

from enrollment import align_reporting, mint_enrollment_key, verify_enrollment


def _conn() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    return conn


class EnrollmentExpiryTests(unittest.TestCase):
    def setUp(self):
        self.conn = _conn()
        self.minted = mint_enrollment_key(
            self.conn,
            partner_id="partner_test",
            business_id="biz_test",
            ttl_hours=24,
        )

    def test_expired_key_cannot_report(self):
        past = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
        self.conn.execute(
            "UPDATE enrollment_keys SET expires_at = ? WHERE id = ?",
            (past, self.minted["id"]),
        )
        self.conn.commit()
        found = verify_enrollment(
            self.conn,
            join_key=self.minted["joinKey"],
            join_password=self.minted["joinPassword"],
            allow_expired_refresh=True,
        )
        self.assertIsNone(found)

    def test_trial_cap_pins_the_key_to_the_trial_end(self):
        end = datetime.now(timezone.utc) + timedelta(days=10)
        align_reporting(self.conn, "partner_test", end, cap=True)
        found = verify_enrollment(
            self.conn,
            join_key=self.minted["joinKey"],
            join_password=self.minted["joinPassword"],
        )
        self.assertIsNotNone(found)
        self.assertAlmostEqual(
            datetime.fromisoformat(found["expiresAt"]).timestamp(),
            end.timestamp(),
            delta=2,
        )

    def test_closed_account_expires_the_key(self):
        align_reporting(self.conn, "partner_test", None, cap=False)
        found = verify_enrollment(
            self.conn,
            join_key=self.minted["joinKey"],
            join_password=self.minted["joinPassword"],
        )
        self.assertIsNone(found)

    def test_paid_account_extends_a_short_key(self):
        past = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
        self.conn.execute(
            "UPDATE enrollment_keys SET expires_at = ? WHERE id = ?",
            (past, self.minted["id"]),
        )
        self.conn.commit()
        until = datetime.now(timezone.utc) + timedelta(days=366)
        align_reporting(self.conn, "partner_test", until, cap=False)
        found = verify_enrollment(
            self.conn,
            join_key=self.minted["joinKey"],
            join_password=self.minted["joinPassword"],
        )
        self.assertIsNotNone(found)


if __name__ == "__main__":
    unittest.main()
