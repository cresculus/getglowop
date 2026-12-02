"""Regression tests for agent CPU / update bottlenecks."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import agent_policy
import agent_release


class AgentUpdateOfferTests(unittest.TestCase):
    def setUp(self):
        agent_release.clear_offer_cache()

    def tearDown(self):
        agent_release.clear_offer_cache()

    def test_same_version_does_not_offer_update(self):
        answer = {"policy": {"autoUpdate": True}}
        offer = {
            "version": "0.4.1",
            "url": "https://getglowop.com/download/GlowOpsAgent.exe",
            "sha256": "a" * 64,
        }
        agent_release.attach_agent_update(answer, {"version": "0.4.1"}, offer=offer)
        self.assertNotIn("update", answer["policy"])

    def test_older_agent_gets_update_when_auto_update_on(self):
        answer = {"policy": {"autoUpdate": True}}
        offer = {
            "version": "0.4.1",
            "url": "https://getglowop.com/download/GlowOpsAgent.exe",
            "sha256": "b" * 64,
        }
        agent_release.attach_agent_update(answer, {"version": "0.3.0"}, offer=offer)
        self.assertEqual(answer["policy"]["update"], offer)

    def test_auto_update_off_never_offers(self):
        answer = {"policy": {"autoUpdate": False}}
        offer = {
            "version": "9.9.9",
            "url": "https://getglowop.com/download/GlowOpsAgent.exe",
            "sha256": "c" * 64,
        }
        agent_release.attach_agent_update(answer, {"version": "0.1.0"}, offer=offer)
        self.assertNotIn("update", answer["policy"])

    def test_newer_version_compare(self):
        self.assertTrue(agent_release.newer_version("0.4.1", "0.4.0"))
        self.assertTrue(agent_release.newer_version("0.4.0", "0.3.0"))
        self.assertFalse(agent_release.newer_version("0.4.1", "0.4.1"))
        self.assertFalse(agent_release.newer_version("0.3.0", "0.4.1"))

    def test_offer_reads_version_and_sha_sidecars(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "VERSION").write_text("0.4.1\n", encoding="utf-8")
            (root / "SHA256").write_text("d" * 64 + "\n", encoding="utf-8")
            offer = agent_release.agent_update_offer(root)
        self.assertEqual(offer["version"], "0.4.1")
        self.assertEqual(offer["sha256"], "d" * 64)
        self.assertTrue(offer["url"].endswith("/download/GlowOpsAgent.exe"))

    def test_offer_cache_invalidates_when_sidecars_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Point the module cache at this temp tree via monkeypatch of AGENT_DIR.
            old_dir = agent_release.AGENT_DIR
            agent_release.AGENT_DIR = root
            try:
                (root / "VERSION").write_text("0.4.1\n", encoding="utf-8")
                (root / "SHA256").write_text("e" * 64 + "\n", encoding="utf-8")
                first = agent_release.agent_update_offer()
                self.assertEqual(first["version"], "0.4.1")
                import time
                time.sleep(0.05)
                (root / "VERSION").write_text("0.4.2\n", encoding="utf-8")
                second = agent_release.agent_update_offer()
                self.assertEqual(second["version"], "0.4.2")
            finally:
                agent_release.AGENT_DIR = old_dir
                agent_release.clear_offer_cache()

    def test_uninstall_stops_staged_update_artifacts(self):
        text = (Path(__file__).resolve().parent / "agent" / "Uninstall.ps1").read_text(encoding="utf-8")
        self.assertIn("apply-update.cmd", text)
        self.assertIn("GlowOpsAgent.new.exe", text)


class AgentPackagingTests(unittest.TestCase):
    def test_published_version_matches_python_agent(self):
        root = Path(__file__).resolve().parent
        version = (root / "agent" / "VERSION").read_text(encoding="utf-8").strip()
        agent_py = (root / "agent" / "agent.py").read_text(encoding="utf-8")
        self.assertIn(f'VERSION = "{version}"', agent_py)

    def test_register_script_forces_single_instance_and_time_limits(self):
        text = (Path(__file__).resolve().parent / "agent" / "Register-GlowOpsTasks.ps1").read_text(encoding="utf-8")
        self.assertIn("MultipleInstances IgnoreNew", text)
        self.assertIn("-Hidden", text)
        self.assertIn("ExecutionTimeLimit (New-TimeSpan -Minutes 5)", text)
        self.assertIn("ExecutionTimeLimit (New-TimeSpan -Minutes 20)", text)
        self.assertIn("Run-Hidden.vbs", text)

    def test_uninstall_script_removes_both_tasks(self):
        text = (Path(__file__).resolve().parent / "agent" / "Uninstall.ps1").read_text(encoding="utf-8")
        self.assertIn("GlowOpsHeartbeat", text)
        self.assertIn("GlowOpsInventory", text)
        self.assertIn("ProgramData", text)

    def test_exe_reports_matching_file_version(self):
        exe = Path(__file__).resolve().parent / "agent" / "GlowOpsAgent.exe"
        version = (Path(__file__).resolve().parent / "agent" / "VERSION").read_text(encoding="utf-8").strip()
        self.assertTrue(exe.is_file(), "GlowOpsAgent.exe missing")
        # Product version is embedded as UTF-16 in the version resource.
        blob = exe.read_bytes()
        needle = version.encode("utf-16-le")
        self.assertIn(needle, blob, f"EXE should embed product version {version}")


class AgentPolicyHeartbeatTests(unittest.TestCase):
    def test_heartbeat_policy_exposes_auto_update_flag(self):
        reply = agent_policy.heartbeat_reply(None, "biz", {}, [])
        self.assertIn("autoUpdate", reply["policy"])
        self.assertIs(reply["policy"]["autoUpdate"], False)
        self.assertEqual(reply["jobs"], [])


if __name__ == "__main__":
    unittest.main()
