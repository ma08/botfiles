"""Exercise coordinated upgrade behavior through a fake Codex executable."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


RUNNER = Path(__file__).resolve().parents[1] / "bin/codex-upgrade.py"
FAKE = '''#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
root = Path(os.environ["FAKE_ROOT"])
state = json.loads((root / "state.json").read_text())
args = sys.argv[1:]
with (root / "calls.jsonl").open("a") as f:
    f.write(json.dumps(args) + "\\n")
failure = os.environ.get("FAKE_FAILURE", "")
if args == ["--version"]:
    print("codex-cli " + state["cli"])
elif args == ["update"]:
    if failure == "cli": sys.exit(8)
    state["cli"] = "0.165.0" if failure == "downgrade" else "0.167.0"
elif args[-1:] == ["version"]:
    if failure == "json":
        print("invalid JSON")
        sys.exit(0)
    print(json.dumps({"status": "running" if state["running"] else "stopped",
        "backend": None if failure == "unmanaged" else "pid",
        "cliVersion": state["cli"], "managedCodexVersion": state["managed"],
        "appServerVersion": state["running"]}))
elif args[-3:] == ["update", "--from-cli", "--yes"]:
    if failure == "daemon": sys.exit(9)
    state["managed"] = state["cli"]
    state["running"] = "0.100.0" if failure == "mismatch" else state["cli"]
elif args[-1:] == ["start"]:
    state["managed"] = state["managed"] or state["cli"]
    state["running"] = state["managed"] if failure != "mismatch" else "0.100.0"
else:
    print("Unexpected arguments: " + str(args), file=sys.stderr)
    sys.exit(10)
(root / "state.json").write_text(json.dumps(state))
'''


class UpgradeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        fake = self.root / "codex"
        fake.write_text(FAKE)
        fake.chmod(0o755)
        self.state = self.root / "state.json"
        self.state.write_text(json.dumps({"cli": "0.166.0", "managed": "0.166.0", "running": "0.166.0"}))
        self.env = {**os.environ, "PATH": str(self.root) + os.pathsep + os.environ["PATH"],
                    "FAKE_ROOT": str(self.root), "CODEX_HOME": str(self.root / "home")}

    def tearDown(self):
        self.tmp.cleanup()

    def run_helper(self, *args, failure=""):
        return subprocess.run([sys.executable, str(RUNNER), *args],
                              env={**self.env, "FAKE_FAILURE": failure}, capture_output=True, text=True)

    def calls(self):
        return [json.loads(line) for line in (self.root / "calls.jsonl").read_text().splitlines()]

    def test_upgrade_advances_cli_and_running_daemon(self):
        p = self.run_helper()
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("Upgrade verified", p.stdout)
        self.assertEqual(set(json.loads(self.state.read_text()).values()), {"0.167.0"})

    def test_cli_failure_does_not_touch_daemon(self):
        p = self.run_helper(failure="cli")
        self.assertNotEqual(p.returncode, 0)
        self.assertFalse(any("--from-cli" in args or "start" in args for args in self.calls()))

    def test_daemon_failure_reports_partial_upgrade(self):
        p = self.run_helper(failure="daemon")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("CLI may already be updated", p.stderr)
        self.assertEqual(json.loads(self.state.read_text())["running"], "0.166.0")

    def test_native_cli_downgrade_is_reported_without_downgrading_daemon(self):
        p = self.run_helper(failure="downgrade")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("refusing to downgrade the daemon", p.stderr)
        self.assertFalse(any("--from-cli" in args for args in self.calls()))

    def test_version_mismatch_is_not_success(self):
        p = self.run_helper(failure="mismatch")
        self.assertNotEqual(p.returncode, 0)
        self.assertNotIn("Upgrade verified", p.stdout)

    def test_read_only_modes_do_not_mutate_or_create_lock(self):
        before = self.state.read_text()
        for flag in ["--check", "--dry-run"]:
            p = self.run_helper(flag)
            self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.state.read_text(), before)
        self.assertTrue(all(args == ["--version"] or args[-1] == "version" for args in self.calls()))
        self.assertFalse((self.root / "home").exists())

    def test_sync_does_not_download_cli_update(self):
        p = self.run_helper("--sync-daemon")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertNotIn(["update"], self.calls())

    def test_unmanaged_server_is_rejected_before_cli_update(self):
        p = self.run_helper(failure="unmanaged")
        self.assertNotEqual(p.returncode, 0)
        self.assertNotIn(["update"], self.calls())

    def test_stopped_missing_daemon_can_be_installed(self):
        self.state.write_text(json.dumps({"cli": "0.166.0", "managed": None, "running": None}))
        p = self.run_helper("--sync-daemon")
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_invalid_version_json_fails_without_mutation(self):
        p = self.run_helper(failure="json")
        self.assertNotEqual(p.returncode, 0)
        self.assertNotIn(["update"], self.calls())

    def test_concurrent_upgrade_is_rejected(self):
        import fcntl
        home = self.root / "home"
        home.mkdir()
        with (home / "codex-upgrade.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            p = self.run_helper("--sync-daemon")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("already running", p.stderr)
        self.assertFalse(any("--from-cli" in args for args in self.calls()))


if __name__ == "__main__":
    unittest.main()
