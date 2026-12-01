import unittest

from agent_checkin import HEARTBEAT_SECONDS, HEARTBEAT_SPREAD, interval_seconds, mint_token, token_hash
from pgstore import transaction_pooler_url


class CheckinTests(unittest.TestCase):
    def test_interval_stays_inside_the_window(self):
        for i in range(40):
            seconds = interval_seconds(f"dev-{i}", HEARTBEAT_SECONDS, HEARTBEAT_SPREAD)
            self.assertGreaterEqual(seconds, HEARTBEAT_SECONDS - HEARTBEAT_SPREAD)
            self.assertLess(seconds, HEARTBEAT_SECONDS + HEARTBEAT_SPREAD)

    def test_interval_is_stable_per_device(self):
        self.assertEqual(interval_seconds("same", 900, 180), interval_seconds("same", 900, 180))

    def test_devices_do_not_all_land_on_one_second(self):
        values = {interval_seconds(f"pc-{i}", HEARTBEAT_SECONDS, HEARTBEAT_SPREAD) for i in range(30)}
        self.assertGreater(len(values), 5)

    def test_token_is_stored_as_a_hash(self):
        token = mint_token()
        digest = token_hash(token)
        self.assertNotEqual(digest, token)
        self.assertEqual(len(digest), 64)
        self.assertEqual(digest, token_hash(token))

    def test_supabase_session_port_becomes_the_transaction_port(self):
        url = "postgresql://postgres.abc:s3cret@aws-0-us-east-2.pooler.supabase.com:5432/postgres?sslmode=require"
        out = transaction_pooler_url(url)
        self.assertIn("@aws-0-us-east-2.pooler.supabase.com:6543/", out)
        self.assertIn("postgres.abc", out)
        self.assertNotIn(":5432", out)

    def test_other_hosts_keep_their_port(self):
        url = "postgresql://postgres:pw@db.example.com:5432/postgres"
        self.assertEqual(transaction_pooler_url(url), url)


if __name__ == "__main__":
    unittest.main()
