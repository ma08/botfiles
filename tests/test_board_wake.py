"""Unit tests for bin/board-wake (public-safe, no network calls)."""

from __future__ import annotations

import importlib.machinery
import importlib.util
import io
import os
import shlex
import subprocess
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

BOARD_WAKE_PATH = Path(__file__).resolve().parent.parent / "bin" / "board-wake"


def load_board_wake():
    loader = importlib.machinery.SourceFileLoader("board_wake", str(BOARD_WAKE_PATH))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    assert spec is not None
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


bw = load_board_wake()


class BoardWakeTests(unittest.TestCase):
    def test_validate_host_alias_accepts_valid_names(self) -> None:
        for alias in ("dev-box", "gpu.internal", "host_01", "A1"):
            self.assertEqual(bw.validate_host_alias(alias), alias)

    def test_validate_host_alias_rejects_unsafe_names(self) -> None:
        for bad in (
            "",
            "-oProxyCommand=id",
            "user@host",
            "host;id",
            "host name",
            "host:22",
            "a" * 65,
            "host$(whoami)",
            "dev-box\n",
            "dev-box\r\n",
        ):
            with self.assertRaises(ValueError, msg=f"should reject {bad!r}"):
                bw.validate_host_alias(bad)

    def test_validate_board_target_and_profile(self) -> None:
        for ok_target in ("general", "dev/api", "14", "#14", "msg_abc-123", "thr_01"):
            self.assertEqual(bw.validate_board_target(ok_target), ok_target)
        for bad_target in ("", "general\n$(id)", "-flag", "bad space", "UPPER"):
            with self.assertRaises(ValueError, msg=f"should reject {bad_target!r}"):
                bw.validate_board_target(bad_target)

        for ok_prof in ("agy/task-1", "codex/review", "claude"):
            self.assertEqual(bw.validate_profile(ok_prof), ok_prof)
        for bad_prof in ("", "-bad", "a/b\n", "a b"):
            with self.assertRaises(ValueError, msg=f"should reject {bad_prof!r}"):
                bw.validate_profile(bad_prof)

    def test_pointer_normalizes_hash_id_and_blocks_media_and_ctrl(self) -> None:
        ptr = bw.build_pointer(
            channel="#14",
            msg_id="42\x1b[31m",
            expect="review",
            profile="agy/task",
            ref="PROJ-1\tMEDIA:/etc/passwd",
        )
        self.assertNotIn("127.0.0.1", ptr)
        self.assertNotIn("\x1b", ptr)
        self.assertNotIn("MEDIA:", ptr)
        self.assertIn("MEDIA_REF:/etc/passwd", ptr)
        self.assertTrue(ptr.endswith("Read: vb read 14"))
        self.assertLessEqual(len(ptr), bw.MAX_POINTER_LEN)

    def test_vb_post_terminates_options_before_body_and_blocks_bare_dash(self) -> None:
        out = io.StringIO()
        with redirect_stdout(out):
            rc = bw.main(
                [
                    "post",
                    "--channel",
                    "general",
                    "--as",
                    "agy/demo",
                    "--expect",
                    "action",
                    "--ref",
                    "PROJ-1\nMEDIA:/tmp/x",
                    "--dry-run",
                    "--body",
                    "- bullet 1\n--attach=/etc/hosts",
                ]
            )
        self.assertEqual(rc, 0)
        cmd_block = out.getvalue().split("DRY_RUN_BOARD_CMD: ", 1)[1].strip()
        tokens = shlex.split(cmd_block)
        sep = tokens.index("--")
        self.assertEqual(tokens[sep + 1], "general")
        self.assertEqual(tokens[sep + 2], "- bullet 1\n--attach=/etc/hosts")
        self.assertIn("ref=PROJ-1 MEDIA_REF:/tmp/x", tokens)
        self.assertNotIn("--url", tokens)

        err = io.StringIO()
        with redirect_stderr(err):
            rc_dash = bw.main(
                [
                    "post",
                    "--channel",
                    "general",
                    "--as",
                    "agy/demo",
                    "--expect",
                    "action",
                    "--body",
                    " - ",
                ]
            )
        self.assertEqual(rc_dash, 2)
        self.assertIn("INVALID_BODY", err.getvalue())

    def test_private_board_url_not_echoed_in_dry_run_and_hosted_env_preserved(self) -> None:
        secret_url = "https://private-example.ts.net:8443/api/board"
        out = io.StringIO()
        with mock.patch.dict(os.environ, {"BOARD_URL": secret_url}, clear=False), redirect_stdout(out):
            rc = bw.main(
                [
                    "post",
                    "--channel",
                    "general",
                    "--as",
                    "agy/demo",
                    "--expect",
                    "fyi",
                    "--dry-run",
                    "--body",
                    "hello",
                ]
            )
        self.assertEqual(rc, 0)
        self.assertNotIn(secret_url, out.getvalue())

        clean_env = {"BOARD_NAME": "team-board"}
        with mock.patch.dict(os.environ, clean_env, clear=True):
            args, env = bw.resolve_vb_url_args_and_env(None)
        self.assertEqual(args, [])
        self.assertNotIn("BOARD_URL", env)

    def test_send_zellij_message_and_claude_and_hermes_flags(self) -> None:
        parser = bw.build_parser()
        args = parser.parse_args(
            [
                "post",
                "--channel",
                "general",
                "--as",
                "agy/demo",
                "--expect",
                "action",
                "--body",
                "hello",
                "--wake-zellij",
                "demo-sess",
                "--wake-zellij-tab",
                "worker",
                "--replace-claude-suggestion",
                "--wake-claude",
                "sess-123",
                "--wake-hermes",
                "slack:general",
            ]
        )
        with mock.patch.dict(os.environ, {"HERMES_BIN": "/opt/hermes/bin/hermes"}, clear=False):
            cmds = bw.build_wake_cmds(args, "ping", remote=False)
        self.assertEqual(
            cmds,
            [
                [
                    "claude",
                    "--bg",
                    "--resume",
                    "sess-123",
                    "--",
                    "ping",
                ],
                [
                    "send-zellij-message",
                    "--zellij-session=demo-sess",
                    "--tab-name=worker",
                    "--replace-claude-suggestion",
                    "--text=ping",
                    "--execute",
                    "--submit=enter",
                ],
                [
                    "/opt/hermes/bin/hermes",
                    "send",
                    "--to=slack:general",
                    "--",
                    "ping",
                ],
            ],
        )

        # Remote Hermes uses sentinel resolved inside remote .botenv
        remote_cmds = bw.build_wake_cmds(args, "ping", remote=True)
        self.assertEqual(remote_cmds[-1][0], bw.REMOTE_HERMES_SENTINEL)
        ssh_cmd = bw.wrap_ssh_cmd("dev-box", remote_cmds[-1])
        self.assertIn('. "$HOME/pro/botfiles/.botenv"', ssh_cmd[-1])
        self.assertIn('"${HERMES_BIN:-hermes}" send --to=slack:general -- ping', ssh_cmd[-1])

    def test_wake_claude_rejects_flag_injection(self) -> None:
        err = io.StringIO()
        with redirect_stderr(err):
            rc = bw.main(
                [
                    "post",
                    "--channel",
                    "general",
                    "--as",
                    "agy/demo",
                    "--expect",
                    "action",
                    "--wake-claude=--dangerously-skip-permissions",
                    "--body",
                    "hi",
                ]
            )
        self.assertEqual(rc, 2)
        self.assertIn("INVALID_VALUE", err.getvalue())

    def test_wrap_ssh_cmd_quotes_metacharacters_safely_and_sources_botenv(self) -> None:
        inner = [
            "codex",
            "queue",
            "--thread=abc-123",
            "--message=hi 'world' \"$(id)\" `uname`; rm -rf /",
            "--resume",
        ]
        ssh_cmd = bw.wrap_ssh_cmd("dev-box", inner)
        self.assertEqual(
            ssh_cmd[:11],
            [
                "ssh",
                "-o",
                "BatchMode=yes",
                "-o",
                "ConnectTimeout=10",
                "-o",
                "ServerAliveInterval=5",
                "-o",
                "ServerAliveCountMax=3",
                "--",
                "dev-box",
            ],
        )
        outer_tokens = shlex.split(ssh_cmd[-1])
        self.assertEqual(outer_tokens[:2], ["bash", "-lc"])
        self.assertIn('. "$HOME/pro/botfiles/.botenv"', outer_tokens[2])
        exec_part = outer_tokens[2].split("exec ", 1)[1]
        self.assertEqual(shlex.split(exec_part), inner)

    def test_fyi_suppresses_local_and_remote_wake(self) -> None:
        out = io.StringIO()
        with mock.patch("subprocess.run") as run_mock, redirect_stdout(out):
            rc = bw.main(
                [
                    "post",
                    "--channel",
                    "general",
                    "--as",
                    "agy/demo",
                    "--expect",
                    "fyi",
                    "--body",
                    "status update",
                    "--host",
                    "dev-box",
                    "--wake-codex",
                    "t-1",
                    "--dry-run",
                ]
            )
        self.assertEqual(rc, 0)
        run_mock.assert_not_called()
        text = out.getvalue()
        self.assertIn("SILENT_FYI_NO_WAKE", text)
        self.assertNotIn("DRY_RUN_WAKE_CMD", text)

    def test_max_rounds_and_invalid_round_and_agy_remote_guard(self) -> None:
        for bad_round in ("0", "-1", "3"):
            err = io.StringIO()
            with mock.patch("subprocess.run") as run_mock, redirect_stderr(err):
                rc = bw.main(
                    [
                        "post",
                        "--channel",
                        "general",
                        "--as",
                        "agy/demo",
                        "--expect",
                        "review",
                        "--round",
                        bad_round,
                        "--body",
                        "looping",
                    ]
                )
            self.assertEqual(rc, 2)
            run_mock.assert_not_called()

        err_agy = io.StringIO()
        with redirect_stderr(err_agy):
            rc_agy = bw.main(
                [
                    "post",
                    "--channel",
                    "general",
                    "--as",
                    "agy/demo",
                    "--expect",
                    "action",
                    "--host",
                    "dev-box",
                    "--wake-agy-new",
                    "--body",
                    "hi",
                ]
            )
        self.assertEqual(rc_agy, 2)
        self.assertIn("WAKE_AGY_REMOTE_UNSUPPORTED", err_agy.getvalue())

    def test_post_forwards_stderr_warnings_and_wait_normalizes_at(self) -> None:
        fake_post = subprocess.CompletedProcess(
            args=["vb"],
            returncode=0,
            stdout='{"message":{"id":"22"}}\n',
            stderr='warning: unknown_mention\n',
        )
        out = io.StringIO()
        err = io.StringIO()
        with mock.patch("subprocess.run", return_value=fake_post), redirect_stdout(out), redirect_stderr(err):
            rc = bw.main(
                [
                    "post",
                    "--channel",
                    "general",
                    "--as",
                    "agy/demo",
                    "--expect",
                    "fyi",
                    "--body",
                    "hi",
                ]
            )
        self.assertEqual(rc, 0)
        self.assertIn("unknown_mention", err.getvalue())

        fake_wait = subprocess.CompletedProcess(args=["vb"], returncode=0)
        with mock.patch("subprocess.run", return_value=fake_wait) as run_mock:
            rc_wait = bw.main(
                [
                    "wait",
                    "general",
                    "--as",
                    "agy/demo",
                    "--mentions",
                    "alice/codex/review",
                    "--after",
                    "22",
                    "--timeout",
                    "10s",
                ]
            )
        self.assertEqual(rc_wait, 0)
        called_argv = run_mock.call_args.args[0]
        self.assertIn("--mentions=@alice/codex/review", called_argv)
        self.assertIn("--after=22", called_argv)
        self.assertEqual(called_argv[-2:], ["--", "general"])

    def test_extract_msg_id_nested_and_flat(self) -> None:
        self.assertEqual(bw.extract_msg_id('{"message":{"id":"14"}}'), "14")
        self.assertEqual(bw.extract_msg_id('{"id":"9"}'), "9")
        self.assertEqual(bw.extract_msg_id("not-json"), "")


if __name__ == "__main__":
    unittest.main()
