"""Unit tests for unified board-wake relay scanner and host relay dispatchers."""

from __future__ import annotations

import importlib.machinery
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent


def _load(name: str, rel_path: str):
    path = REPO / rel_path
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_loader(name, loader)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    loader.exec_module(mod)
    return mod


bw = _load("board_wake_relay_test", "bin/board-wake")
ragy = _load("board_relay_agy_test", "bin/board-relay-agy")
rclaude = _load("board_relay_claude_test", "bin/board-relay-claude")


class BoardRelaysTests(unittest.TestCase):
    def test_word_bounded_ticket_matching_and_duplicate_ambiguity(self) -> None:
        sessions = [
            {"sessionId": "63e09d66-1", "name": "PROJ-462 session lookup", "cwd": "/work/personal_os"},
            {"sessionId": "db8a683f-2", "name": "PROJ-462 GPU VM - ClientA Orch", "cwd": "/work/personal_os"},
            {"sessionId": "aaaa1111-3", "name": "PROJ-46 unrelated", "cwd": "/work/personal_os"},
        ]
        # Duplicate PROJ-462 must fail closed with 2 matches.
        self.assertEqual(len(rclaude.match_sessions("proj-462", sessions)), 2)
        # Narrowed slug uniquely selects the second tab.
        narrow = rclaude.match_sessions("proj-462-clienta-orch", sessions)
        self.assertEqual([s["sessionId"] for s in narrow], ["db8a683f-2"])
        # PROJ-46 must NOT match PROJ-462.
        short = rclaude.match_sessions("proj-46", sessions)
        self.assertEqual([s["sessionId"] for s in short], ["aaaa1111-3"])

    def test_agy_match_skips_archived_conversations(self) -> None:
        convs = [
            {"id": "1", "annotations": {"title": "PROJ-518 active", "archived": False}},
            {"id": "2", "annotations": {"title": "PROJ-518 old", "archived": True}},
        ]
        hits = ragy.match_conversations("proj-518", convs)
        self.assertEqual([c["id"] for c in hits], ["1"])

    def test_asymmetric_channel_quarantine(self) -> None:
        env = {"BOARD_QUARANTINE_CHANNELS": "clienta", "BOARD_SHARED_HUB_REPOS": "personal_os"}
        with mock.patch.dict(os.environ, env, clear=False):
            # clienta repo accepts clienta only
            self.assertTrue(rclaude.is_channel_allowed("clienta", "/home/u/pro/clienta"))
            self.assertFalse(rclaude.is_channel_allowed("zone", "/home/u/pro/clienta"))
            # clienta post blocks unrelated repo, allows personal_os hub
            self.assertFalse(rclaude.is_channel_allowed("clienta", "/home/u/pro/zone"))
            self.assertTrue(rclaude.is_channel_allowed("clienta", "/home/u/pro/personal_os"))

    def test_relay_poll_harness_claude_channels_and_defer_retry(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            st = str(Path(td) / "claude-relay.json")
            Path(st).write_text(json.dumps({"cursor": "100", "delivered": [], "pending": {}}))
            env = {
                "BOARD_URL": "http://127.0.0.1:4100",
                "BOARD_TRUSTED_PRINCIPALS": "local:user:alice",
            }
            msgs = {
                "cursor": "103",
                "threads": [
                    {
                        "message": {
                            "id": "101", "channel": "personal",
                            "text": "@alice/claude/proj-518 ping",
                            "labels": {"expect": "action"},
                            "author": {"handle": "alice/agy/coord", "verified": True},
                            "by": {"principal": "local:user:alice", "profile": "agy/coord"},
                        },
                        "replies": 0,
                    },
                    {
                        "message": {
                            "id": "102", "channel": "other",
                            "text": "@alice/claude/proj-518 filtered out",
                            "labels": {"expect": "action"},
                            "author": {"handle": "alice/agy/coord", "verified": True},
                            "by": {"principal": "local:user:alice", "profile": "agy/coord"},
                        },
                        "replies": 0,
                    },
                    {
                        "message": {
                            "id": "103", "channel": "personal",
                            "text": "@alice/codex/proj-518 wrong harness",
                            "labels": {"expect": "action"},
                            "author": {"handle": "alice/agy/coord", "verified": True},
                            "by": {"principal": "local:user:alice", "profile": "agy/coord"},
                        },
                        "replies": 0,
                    },
                ],
            }
            out = io.StringIO()
            with (
                mock.patch.dict(os.environ, env, clear=False),
                mock.patch("subprocess.run") as run_mock,
                redirect_stdout(out),
            ):
                run_mock.side_effect = [
                    subprocess.CompletedProcess(
                        ["vb"], 0, json.dumps({"handle": "alice/claude/desktop-relay", "principal": "local:user:alice"}), ""
                    ),
                    subprocess.CompletedProcess(["vb"], 0, json.dumps({"threads": []}), ""),
                    subprocess.CompletedProcess(["vb"], 0, json.dumps(msgs), ""),
                ]
                rc = bw.main([
                    "relay-poll", "--harness", "claude", "--channels", "personal",
                    "--as", "claude/desktop-relay", "--state-file", st, "--no-heartbeat", "--max-age", "0",
                ])
            self.assertEqual(rc, 0)
            pdata = json.loads(out.getvalue())
            self.assertEqual(len(pdata["deliveries"]), 1)
            d = pdata["deliveries"][0]
            self.assertEqual(d["target_handle"], "alice/claude/proj-518")

            # Defer advances cursor immediately while queuing pending retry.
            rc_ack = bw.main([
                "relay-ack", "--state-file", st, "--cursor", pdata["cursor"],
                "--defer-json", json.dumps(d), "--reason", "busy",
            ])
            self.assertEqual(rc_ack, 0)
            saved = json.loads(Path(st).read_text())
            self.assertEqual(saved["cursor"], "103")
            self.assertIn(d["dedupe_key"], saved["pending"])
            self.assertEqual(saved["pending"][d["dedupe_key"]]["attempts"], 1)

            # Terminal removes from pending and records in delivered.
            rc_term = bw.main(["relay-ack", "--state-file", st, "--terminal", d["dedupe_key"]])
            self.assertEqual(rc_term, 0)
            saved2 = json.loads(Path(st).read_text())
            self.assertEqual(saved2["pending"], {})
            self.assertIn(d["dedupe_key"], saved2["delivered"])

    def test_relay_poll_max_age_skips_stale_messages(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            st = str(Path(td) / "agy-relay.json")
            Path(st).write_text(json.dumps({"cursor": "10", "delivered": [], "pending": {}}))
            env = {"BOARD_URL": "http://127.0.0.1:4100", "BOARD_TRUSTED_PRINCIPALS": "local:user:alice"}
            old_msg = {
                "cursor": "11",
                "threads": [{
                    "message": {
                        "id": "11", "channel": "personal",
                        "createdAt": "2020-01-01T00:00:00Z",
                        "text": "@alice/agy/proj-1 stale",
                        "labels": {"expect": "action"},
                        "author": {"handle": "alice/codex/a", "verified": True},
                        "by": {"principal": "local:user:alice", "profile": "codex/a"},
                    },
                    "replies": 0,
                }],
            }
            out = io.StringIO()
            with (
                mock.patch.dict(os.environ, env, clear=False),
                mock.patch("subprocess.run") as run_mock,
                redirect_stdout(out),
            ):
                run_mock.side_effect = [
                    subprocess.CompletedProcess(["vb"], 0, json.dumps({"handle": "alice/agy/desktop-relay", "principal": "local:user:alice"}), ""),
                    subprocess.CompletedProcess(["vb"], 0, json.dumps({"threads": []}), ""),
                    subprocess.CompletedProcess(["vb"], 0, json.dumps(old_msg), ""),
                ]
                rc = bw.main([
                    "relay-poll", "--harness", "agy", "--as", "agy/desktop-relay",
                    "--state-file", st, "--no-heartbeat", "--max-age", "3600",
                ])
            self.assertEqual(rc, 0)
            self.assertEqual(json.loads(out.getvalue())["status"], "idle")


if __name__ == "__main__":
    unittest.main()
