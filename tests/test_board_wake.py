"""Unit tests for bin/board-wake V2 (public-safe, no network calls)."""

from __future__ import annotations

import importlib.machinery
import importlib.util
import io
import json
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


class FakePopen:
    """Minimal Popen double returning scripted (returncode, stdout, stderr) tuples."""

    def __init__(self, responses: list[tuple[int, str, str]], calls: list[list[str]]):
        self._responses = responses
        self._calls = calls

    def __call__(self, argv, **_kwargs):
        self._calls.append(list(argv))
        rc, out, err = self._responses.pop(0)
        proc = mock.MagicMock()
        proc.returncode = rc
        proc.poll.return_value = rc
        proc.communicate.return_value = (out, err)
        return proc


def _event(
    *,
    cursor: str,
    ev_type: str = "message.posted",
    channel: str = "personal",
    labels: dict | None = None,
    handle: str = "alice/codex/review",
    principal: str = "local:user:alice",
    profile: str = "codex/review",
    text: str = "hello",
) -> str:
    msg = {
        "id": cursor,
        "channel": channel,
        "text": text,
        "labels": {} if labels is None else labels,
        "author": {"handle": handle, "verified": True},
        "by": {"principal": principal, "profile": profile},
    }
    return json.dumps({"event": {"cursor": cursor, "type": ev_type, "message": msg}})


def _route_msg(
    *,
    msg_id: str,
    handle: str = "alice/agy/task-1",
    author_handle: str | None = None,
    principal: str = "tailscale:user:alice@example.com",
    verified: bool = True,
    host: str = "dev-box",
    mode: str = "board_wait",
    status: str = "armed",
    updated_at: str = "2026-12-27T16:00:00Z",
    ttl_sec: int = 2700,
    revision: int = 1,
    target: dict | None = None,
    deleted: bool = False,
    payload_override: dict | None = None,
) -> dict:
    payload = (
        payload_override
        if payload_override is not None
        else {
            "schema": bw.ROUTE_SCHEMA,
            "handle": handle,
            "profile": "agy/task-1",
            "host": host,
            "mode": mode,
            "status": status,
            "target": target
            or {
                "channels": ["*"],
                "zellij_session": None,
                "zellij_tab": None,
                "replace_claude_suggestion": False,
                "codex_thread": None,
                "claude_session": None,
                "hermes_to": None,
            },
            "updated_at": updated_at,
            "ttl_sec": ttl_sec,
        }
    )
    return {
        "id": msg_id,
        "channel": "routes",
        "text": json.dumps(payload),
        "labels": {
            "expect": "fyi",
            "kind": "route",
            "route_handle": handle.lower(),
        },
        "revision": revision,
        "deleted": deleted,
        "author": {"handle": author_handle or handle, "verified": verified},
        "by": {"principal": principal, "profile": "agy/task-1"},
    }


def _whoami_cp(
    handle: str = "alice/agy/demo",
    principal: str = "local:user:alice",
    profile: str = "agy/demo",
) -> subprocess.CompletedProcess:
    return subprocess.CompletedProcess(
        args=["vb", "whoami"],
        returncode=0,
        stdout=json.dumps({"handle": handle, "principal": principal, "profile": profile}),
        stderr="",
    )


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
        self.assertTrue(
            ptr.endswith("Read: vb read 14 (load vercel-board skill to reply)")
        )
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
        secret_url = "https://board.internal.example:8443/api/board"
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
                ["claude", "--bg", "--resume", "sess-123", "--", "ping"],
                [
                    "send-zellij-message",
                    "--zellij-session=demo-sess",
                    "--tab-name=worker",
                    "--replace-claude-suggestion",
                    "--text=ping",
                    "--execute",
                    "--submit=enter",
                ],
                ["/opt/hermes/bin/hermes", "send", "--to=slack:general", "--", "ping"],
            ],
        )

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

    def test_fyi_suppresses_local_and_remote_wake_and_route_lookup(self) -> None:
        out = io.StringIO()
        with mock.patch("subprocess.run") as run_mock, redirect_stdout(out):
            rc = bw.main(
                [
                    "post",
                    "--channel",
                    "general",
                    "--as",
                    "agy/demo",
                    "--to",
                    "@alice/agy/worker",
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
        self.assertIn("@alice/agy/worker status update", text)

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
            stderr="warning: unknown_mention\n",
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

        calls: list[list[str]] = []
        popen_double = FakePopen([(0, _event(cursor="23", labels={"expect": "action"}), "")], calls)
        out_w = io.StringIO()
        with (
            mock.patch("subprocess.run", return_value=_whoami_cp()),
            mock.patch("subprocess.Popen", side_effect=popen_double),
            redirect_stdout(out_w),
        ):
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
        called_argv = calls[0]
        self.assertIn("--mentions=@alice/codex/review", called_argv)
        self.assertIn("--after=22", called_argv)
        self.assertIn("--json", called_argv)
        self.assertEqual(called_argv[-2:], ["--", "general"])
        self.assertIn("NEXT_WAIT_CURSOR: 23", out_w.getvalue())

    def test_extract_msg_id_nested_and_flat(self) -> None:
        self.assertEqual(bw.extract_msg_id('{"message":{"id":"14"}}'), "14")
        self.assertEqual(bw.extract_msg_id('{"id":"9"}'), "9")
        self.assertEqual(bw.extract_msg_id("not-json"), "")

    def test_evaluate_wait_event_filters_fyi_self_nonpost_and_routes(self) -> None:
        trusted = {"local:user:alice", "tailscale:user:alice@example.com"}

        # expect=fyi skipped even if message itself is labeled fyi
        ev_fyi = json.loads(_event(cursor="21", labels={"expect": "fyi"}))["event"]
        self.assertEqual(
            bw.evaluate_wait_event(
                ev_fyi, profile="agy/demo", self_handle="alice/agy/demo", trusted_principals=trusted
            ),
            (False, "skip_expect_fyi", "21"),
        )

        # Unlabeled human Inspector post wakes!
        ev_human = json.loads(_event(cursor="22", labels={}))["event"]
        self.assertEqual(
            bw.evaluate_wait_event(
                ev_human, profile="agy/demo", self_handle="alice/agy/demo", trusted_principals=trusted
            ),
            (True, "match", "22"),
        )

        # Non-post reaction / edit events skipped by default
        ev_react = json.loads(_event(cursor="23", ev_type="reaction.added"))["event"]
        self.assertEqual(
            bw.evaluate_wait_event(
                ev_react, profile="agy/demo", self_handle="alice/agy/demo", trusted_principals=trusted
            )[0],
            False,
        )
        ev_edit = json.loads(_event(cursor="24", ev_type="message.edited"))["event"]
        self.assertFalse(
            bw.evaluate_wait_event(
                ev_edit, profile="agy/demo", self_handle="alice/agy/demo", trusted_principals=trusted
            )[0]
        )
        self.assertTrue(
            bw.evaluate_wait_event(
                ev_edit,
                profile="agy/demo",
                self_handle="alice/agy/demo",
                trusted_principals=trusted,
                wake_on_edit=True,
            )[0]
        )

        # routes channel always skipped
        ev_route = json.loads(_event(cursor="25", channel="routes"))["event"]
        self.assertEqual(
            bw.evaluate_wait_event(
                ev_route, profile="agy/demo", self_handle="alice/agy/demo", trusted_principals=trusted
            ),
            (False, "skip_routes_channel", "25"),
        )

        # Self-mention skipped across trusted principals
        ev_self = json.loads(
            _event(
                cursor="26",
                handle="alice/agy/demo",
                principal="tailscale:user:alice@example.com",
                profile="agy/demo",
            )
        )["event"]
        self.assertEqual(
            bw.evaluate_wait_event(
                ev_self, profile="agy/demo", self_handle="alice/agy/demo", trusted_principals=trusted
            )[0],
            False,
        )

    def test_wait_forever_skips_fyi_retries_timeout_and_resolves_self_handle(self) -> None:
        calls: list[list[str]] = []
        responses = [
            (0, _event(cursor="21", labels={"expect": "fyi"}), ""),
            (1, json.dumps({"status": "error", "reason": "timeout", "message": "Nothing matched"}), ""),
            (0, _event(cursor="23", labels={"expect": "action"}), ""),
        ]
        popen_double = FakePopen(responses, calls)
        run_calls: list[list[str]] = []

        def fake_run(argv, **_kwargs):
            run_calls.append(list(argv))
            if argv[1] == "whoami":
                return _whoami_cp(handle="alice/agy/demo", principal="local:user:alice")
            if argv[1] == "read" and "--mentions" in argv:
                return subprocess.CompletedProcess(
                    args=argv, returncode=0, stdout='{"threads":[],"cursor":"20"}', stderr=""
                )
            if argv[1] == "read" and "routes" in argv:
                return subprocess.CompletedProcess(
                    args=argv, returncode=0, stdout='{"threads":[],"cursor":"20"}', stderr=""
                )
            return subprocess.CompletedProcess(
                args=argv, returncode=0, stdout='{"message":{"id":"99"}}', stderr=""
            )

        out = io.StringIO()
        with (
            mock.patch("subprocess.run", side_effect=fake_run),
            mock.patch("subprocess.Popen", side_effect=popen_double),
            redirect_stdout(out),
        ):
            rc = bw.main(
                [
                    "wait",
                    "--as",
                    "agy/demo",
                    "--forever",
                    "--chunk-timeout",
                    "10s",
                ]
            )
        self.assertEqual(rc, 0)
        self.assertEqual(len(calls), 3)
        # All channels: no trailing channel arg
        self.assertIn("--mentions=@alice/agy/demo", calls[0])
        self.assertIn("--after=20", calls[0])
        self.assertNotIn("general", calls[0])
        # After skipping #21 fyi, next call advances cursor to 21!
        self.assertIn("--after=21", calls[1])
        self.assertIn("--after=21", calls[2])
        self.assertIn("NEXT_WAIT_CURSOR: 23", out.getvalue())

    def test_wait_forever_rejects_timeout_and_fails_fast_on_401(self) -> None:
        err = io.StringIO()
        with redirect_stderr(err):
            rc = bw.main(["wait", "--as", "agy/demo", "--forever", "--timeout", "10m"])
        self.assertEqual(rc, 2)
        self.assertIn("INVALID_FLAG_COMBO", err.getvalue())

        calls: list[list[str]] = []
        popen_401 = FakePopen(
            [
                (
                    1,
                    json.dumps(
                        {
                            "status": "error",
                            "reason": "unauthorized",
                            "message": "bad token",
                            "data": {"error": {"status": 401}},
                        }
                    ),
                    "",
                )
            ],
            calls,
        )
        err_401 = io.StringIO()
        with (
            mock.patch("subprocess.run", return_value=_whoami_cp()),
            mock.patch("subprocess.Popen", side_effect=popen_401),
            redirect_stderr(err_401),
        ):
            rc_401 = bw.main(
                ["wait", "--as", "agy/demo", "--forever", "--after", "10", "--no-register"]
            )
        self.assertEqual(rc_401, 1)
        self.assertEqual(len(calls), 1)
        self.assertIn("bad token", err_401.getvalue())

    def test_wait_forever_backs_off_on_network_error_and_recovers(self) -> None:
        calls: list[list[str]] = []
        popen_double = FakePopen(
            [
                (
                    1,
                    json.dumps(
                        {
                            "status": "error",
                            "reason": "network_error",
                            "message": "unreachable",
                            "data": {"error": {"status": 502}},
                        }
                    ),
                    "",
                ),
                (0, _event(cursor="30", labels={}), ""),
            ],
            calls,
        )
        err = io.StringIO()
        out = io.StringIO()
        with (
            mock.patch("subprocess.run", return_value=_whoami_cp()),
            mock.patch("subprocess.Popen", side_effect=popen_double),
            mock.patch("time.sleep") as sleep_mock,
            redirect_stderr(err),
            redirect_stdout(out),
        ):
            rc = bw.main(
                ["wait", "--as", "agy/demo", "--forever", "--after", "29", "--no-register"]
            )
        self.assertEqual(rc, 0)
        self.assertTrue(sleep_mock.called)
        self.assertIn("WAIT_DEGRADED", err.getvalue())
        self.assertIn("WAIT_RECOVERED", err.getvalue())
        self.assertIn("NEXT_WAIT_CURSOR: 30", out.getvalue())

    def test_upsert_route_edits_own_principal_and_posts_for_new_principal(self) -> None:
        payload = bw.build_route_payload(
            handle="alice/agy/task-1",
            profile="agy/task-1",
            host="gpu-box",
            mode="board_wait",
            status="armed",
            ttl_sec=2700,
        )

        # Case 1: Only another principal's message exists -> must POST new message
        other_msg = _route_msg(msg_id="50", principal="tailscale:user:alice@example.com", revision=50)
        seen_cmds: list[list[str]] = []

        def fake_run_post(argv, **_kwargs):
            seen_cmds.append(list(argv))
            if argv[1] == "read":
                return subprocess.CompletedProcess(
                    args=argv,
                    returncode=0,
                    stdout=json.dumps({"threads": [{"message": other_msg}]}),
                    stderr="",
                )
            return subprocess.CompletedProcess(
                args=argv, returncode=0, stdout='{"message":{"id":"51"}}', stderr=""
            )

        with mock.patch("subprocess.run", side_effect=fake_run_post):
            ok, detail = bw.upsert_route(
                profile="agy/task-1",
                payload=payload,
                url_args=[],
                vb_env={},
                caller_principal="local:user:alice",
            )
        self.assertTrue(ok)
        self.assertEqual(detail, "posted:51")
        self.assertEqual(seen_cmds[1][1], "post")
        self.assertIn("--no-sync", seen_cmds[1])
        self.assertIn("expect=fyi", seen_cmds[1])

        # Case 2: Caller's own principal message exists -> must EDIT in place with --if-revision
        own_msg = _route_msg(msg_id="51", principal="local:user:alice", revision=52)
        seen_cmds.clear()

        def fake_run_edit(argv, **_kwargs):
            seen_cmds.append(list(argv))
            if argv[1] == "read":
                return subprocess.CompletedProcess(
                    args=argv,
                    returncode=0,
                    stdout=json.dumps({"threads": [{"message": own_msg}]}),
                    stderr="",
                )
            return subprocess.CompletedProcess(
                args=argv, returncode=0, stdout='{"message":{"id":"51"}}', stderr=""
            )

        with mock.patch("subprocess.run", side_effect=fake_run_edit):
            ok2, detail2 = bw.upsert_route(
                profile="agy/task-1",
                payload=payload,
                url_args=[],
                vb_env={},
                caller_principal="local:user:alice",
            )
        self.assertTrue(ok2)
        self.assertEqual(detail2, "edited:51")
        self.assertEqual(seen_cmds[1][1], "edit")
        self.assertIn("--if-revision", seen_cmds[1])
        self.assertIn("52", seen_cmds[1])

    def test_resolve_route_security_invariants(self) -> None:
        env = {
            "BOARD_TRUSTED_PRINCIPALS": "local:user:alice,tailscale:user:alice@example.com",
            "BOT_MACHINE_SSH_ALIAS": "gpu-box",
            "BOT_MAC_HOST": "mac-box",
        }
        now_ts = bw.parse_iso_utc("2026-12-27T16:10:00Z")
        who = {"principal": "local:user:alice", "handle": "alice/agy/coord"}

        bad_msgs = [
            _route_msg(msg_id="1", verified=False),
            _route_msg(msg_id="2", author_handle="mallory/agy/evil"),
            _route_msg(msg_id="3", principal="tailscale:user:alice@otherdomain.com"),
            _route_msg(
                msg_id="4",
                mode="claude",
                target={"claude_session": "--dangerously-skip-permissions"},
            ),
            _route_msg(
                msg_id="5",
                mode="hermes",
                target={"hermes_to": "bad-no-colon"},
            ),
        ]
        with mock.patch(
            "subprocess.run",
            return_value=subprocess.CompletedProcess(
                args=["vb"],
                returncode=0,
                stdout=json.dumps({"threads": [{"message": m} for m in bad_msgs]}),
                stderr="",
            ),
        ):
            res = bw.resolve_route(
                "alice/agy/task-1", "agy/coord", [], env, whoami=who, now_ts=now_ts
            )
        self.assertEqual(res["state"], "no_route")

        # Expired waiter classified distinctly
        expired_msg = _route_msg(
            msg_id="6",
            updated_at="2026-12-27T14:00:00Z",
            ttl_sec=2700,
        )
        with mock.patch(
            "subprocess.run",
            return_value=subprocess.CompletedProcess(
                args=["vb"],
                returncode=0,
                stdout=json.dumps({"threads": [{"message": expired_msg}]}),
                stderr="",
            ),
        ):
            res_exp = bw.resolve_route(
                "alice/agy/task-1", "agy/coord", [], env, whoami=who, now_ts=now_ts
            )
        self.assertEqual(res_exp["state"], "waiter_expired")

    def test_post_to_armed_unarmed_local_push_and_untrusted_host(self) -> None:
        env = {
            "BOARD_TRUSTED_PRINCIPALS": "local:user:alice,tailscale:user:alice@example.com",
            "BOT_MACHINE_SSH_ALIAS": "gpu-box",
            "BOT_MAC_HOST": "mac-box",
        }
        fresh_ts = bw.utc_now_iso()

        # 1. Armed board_wait -> exit 0 + WAKE_ROUTE: board_wait_armed
        armed_msg = _route_msg(msg_id="70", handle="alice/agy/worker", updated_at=fresh_ts)
        with (
            mock.patch.dict(os.environ, env, clear=False),
            mock.patch("subprocess.run") as run_mock,
            redirect_stdout(io.StringIO()) as out,
        ):
            run_mock.side_effect = [
                _whoami_cp(handle="alice/agy/coord"),
                subprocess.CompletedProcess(
                    ["vb"], 0, json.dumps({"threads": [{"message": armed_msg}]}), ""
                ),
                subprocess.CompletedProcess(["vb"], 0, '{"message":{"id":"80"}}', ""),
            ]
            rc = bw.main(
                [
                    "post",
                    "--channel",
                    "personal",
                    "--as",
                    "agy/coord",
                    "--to",
                    "@alice/agy/worker",
                    "--expect",
                    "action",
                    "--body",
                    "Please check this.",
                ]
            )
        self.assertEqual(rc, 0)
        self.assertIn("WAKE_ROUTE: board_wait_armed", out.getvalue())

        # 2. Disarmed target -> exit 75 + ALREADY_POSTED_DO_NOT_REPOST
        disarmed_msg = _route_msg(
            msg_id="71", handle="alice/agy/worker", status="disarmed", updated_at=fresh_ts
        )
        err_u = io.StringIO()
        with (
            mock.patch.dict(os.environ, env, clear=False),
            mock.patch("subprocess.run") as run_mock,
            redirect_stdout(io.StringIO()),
            redirect_stderr(err_u),
        ):
            run_mock.side_effect = [
                _whoami_cp(handle="alice/agy/coord"),
                subprocess.CompletedProcess(
                    ["vb"], 0, json.dumps({"threads": [{"message": disarmed_msg}]}), ""
                ),
                subprocess.CompletedProcess(["vb"], 0, '{"message":{"id":"81"}}', ""),
            ]
            rc_u = bw.main(
                [
                    "post",
                    "--channel",
                    "personal",
                    "--as",
                    "agy/coord",
                    "--to",
                    "@alice/agy/worker",
                    "--expect",
                    "action",
                    "--body",
                    "Ping",
                ]
            )
        self.assertEqual(rc_u, bw.EXIT_UNARMED)
        self.assertIn("TARGET_UNARMED", err_u.getvalue())
        self.assertIn("ALREADY_POSTED_DO_NOT_REPOST", err_u.getvalue())

        # 3. Same disarmed target with --allow-unarmed -> exit 0
        with (
            mock.patch.dict(os.environ, env, clear=False),
            mock.patch("subprocess.run") as run_mock,
            redirect_stdout(io.StringIO()),
            redirect_stderr(io.StringIO()),
        ):
            run_mock.side_effect = [
                _whoami_cp(handle="alice/agy/coord"),
                subprocess.CompletedProcess(
                    ["vb"], 0, json.dumps({"threads": [{"message": disarmed_msg}]}), ""
                ),
                subprocess.CompletedProcess(["vb"], 0, '{"message":{"id":"82"}}', ""),
            ]
            rc_allow = bw.main(
                [
                    "post",
                    "--channel",
                    "personal",
                    "--as",
                    "agy/coord",
                    "--to",
                    "@alice/agy/worker",
                    "--allow-unarmed",
                    "--expect",
                    "action",
                    "--body",
                    "Ping",
                ]
            )
        self.assertEqual(rc_allow, 0)

        # 4. Local push route executes send-zellij-message WITHOUT ssh
        local_push = _route_msg(
            msg_id="72",
            handle="alice/codex/worker",
            host="gpu-box",
            mode="zellij",
            updated_at=fresh_ts,
            target={"zellij_session": "task-1", "zellij_tab": "main"},
        )
        out_lp = io.StringIO()
        with (
            mock.patch.dict(os.environ, env, clear=False),
            mock.patch("subprocess.run") as run_mock,
            redirect_stdout(out_lp),
        ):
            run_mock.side_effect = [
                _whoami_cp(handle="alice/agy/coord"),
                subprocess.CompletedProcess(
                    ["vb"], 0, json.dumps({"threads": [{"message": local_push}]}), ""
                ),
                subprocess.CompletedProcess(["vb"], 0, '{"message":{"id":"83"}}', ""),
                subprocess.CompletedProcess(["send-zellij-message"], 0, "", ""),
            ]
            rc_lp = bw.main(
                [
                    "post",
                    "--channel",
                    "personal",
                    "--as",
                    "agy/coord",
                    "--to",
                    "@alice/codex/worker",
                    "--expect",
                    "action",
                    "--body",
                    "Go",
                ]
            )
        self.assertEqual(rc_lp, 0)
        wake_argv = run_mock.call_args_list[-1].args[0]
        self.assertEqual(wake_argv[0], "send-zellij-message")
        self.assertNotIn("ssh", wake_argv)

        # 5. Untrusted SSH host -> exit 78
        evil_push = _route_msg(
            msg_id="73",
            handle="alice/codex/worker",
            host="attacker.example.com",
            mode="zellij",
            updated_at=fresh_ts,
            target={"zellij_session": "task-1"},
        )
        err_evil = io.StringIO()
        with (
            mock.patch.dict(os.environ, env, clear=False),
            mock.patch("subprocess.run") as run_mock,
            redirect_stdout(io.StringIO()),
            redirect_stderr(err_evil),
        ):
            run_mock.side_effect = [
                _whoami_cp(handle="alice/agy/coord"),
                subprocess.CompletedProcess(
                    ["vb"], 0, json.dumps({"threads": [{"message": evil_push}]}), ""
                ),
                subprocess.CompletedProcess(["vb"], 0, '{"message":{"id":"84"}}', ""),
            ]
            rc_evil = bw.main(
                [
                    "post",
                    "--channel",
                    "personal",
                    "--as",
                    "agy/coord",
                    "--to",
                    "@alice/codex/worker",
                    "--expect",
                    "action",
                    "--body",
                    "Go",
                ]
            )
        self.assertEqual(rc_evil, bw.EXIT_UNTRUSTED_HOST)
        self.assertIn("UNTRUSTED_ROUTE_HOST", err_evil.getvalue())

    def test_ensure_mentions_in_body(self) -> None:
        self.assertEqual(
            bw.ensure_mentions_in_body("Hello!", ["alice/agy/task"]),
            "@alice/agy/task Hello!",
        )
        self.assertEqual(
            bw.ensure_mentions_in_body("Ping @alice/agy/task now", ["alice/agy/task"]),
            "Ping @alice/agy/task now",
        )
        # Code spans / fences / invalid boundaries must prepend a real mention
        self.assertTrue(
            bw.ensure_mentions_in_body("See `@alice/agy/task`", ["alice/agy/task"]).startswith(
                "@alice/agy/task "
            )
        )
        self.assertTrue(
            bw.ensure_mentions_in_body("Check @@alice/agy/task", ["alice/agy/task"]).startswith(
                "@alice/agy/task "
            )
        )
        self.assertTrue(
            bw.ensure_mentions_in_body("Ping @alice/agy/task:123", ["alice/agy/task"]).startswith(
                "@alice/agy/task "
            )
        )
        # Trailing sentence period still counts as a mention
        self.assertEqual(
            bw.ensure_mentions_in_body("Ping @alice/agy/task.", ["alice/agy/task"]),
            "Ping @alice/agy/task.",
        )

    def test_carbon_audit_fixes_channels_hermes_cursor_and_multitarget(self) -> None:
        env = {
            "BOARD_TRUSTED_PRINCIPALS": "local:user:alice,tailscale:user:alice@example.com",
            "BOT_MACHINE_SSH_ALIAS": "gpu-box",
            "BOT_MAC_HOST": "mac-box",
        }
        fresh_ts = bw.utc_now_iso()

        # Blocker 1: channel-scoped armed waiter rejects post to different channel
        ops_waiter = _route_msg(
            msg_id="90",
            handle="alice/agy/ops",
            updated_at=fresh_ts,
            target={"channels": ["ops"]},
        )
        err_cm = io.StringIO()
        with (
            mock.patch.dict(os.environ, env, clear=False),
            mock.patch("subprocess.run") as run_mock,
            redirect_stdout(io.StringIO()),
            redirect_stderr(err_cm),
        ):
            run_mock.side_effect = [
                _whoami_cp(handle="alice/agy/coord"),
                subprocess.CompletedProcess(
                    ["vb"], 0, json.dumps({"threads": [{"message": ops_waiter}]}), ""
                ),
                subprocess.CompletedProcess(["vb"], 0, '{"message":{"id":"91","channel":"personal"}}', ""),
            ]
            rc_cm = bw.main(
                [
                    "post",
                    "--channel",
                    "personal",
                    "--as",
                    "agy/coord",
                    "--to",
                    "@alice/agy/ops",
                    "--expect",
                    "action",
                    "--body",
                    "check",
                ]
            )
        self.assertEqual(rc_cm, bw.EXIT_UNARMED)
        self.assertIn("channel_mismatch", err_cm.getvalue())

        # Blocker 2: '@' in valid Hermes address is escaped as \u0040 inside routes JSON
        hermes_payload = bw.build_route_payload(
            handle="alice/hermes/mail",
            profile="hermes/mail",
            host="gpu-box",
            mode="hermes",
            status="armed",
            ttl_sec=86400,
            hermes_to="email:alice@example.com",
        )
        seen_post: list[list[str]] = []

        def fake_hermes_upsert(argv, **_kwargs):
            seen_post.append(list(argv))
            if argv[1] == "read":
                return subprocess.CompletedProcess(argv, 0, '{"threads":[]}', "")
            return subprocess.CompletedProcess(argv, 0, '{"message":{"id":"92"}}', "")

        with mock.patch("subprocess.run", side_effect=fake_hermes_upsert):
            ok_h, _ = bw.upsert_route(
                profile="hermes/mail",
                payload=hermes_payload,
                url_args=[],
                vb_env={},
                caller_principal="local:user:alice",
            )
        self.assertTrue(ok_h)
        raw_body = seen_post[1][-1]
        self.assertNotIn("@", raw_body)
        self.assertEqual(json.loads(raw_body)["target"]["hermes_to"], "email:alice@example.com")

        # High 4: brand-new channel falls back to board-wide cursor, never "0"
        with mock.patch("subprocess.run") as run_mock:
            run_mock.side_effect = [
                subprocess.CompletedProcess(
                    ["vb"], 1, '{"status":"error","reason":"channel_not_found"}', ""
                ),
                subprocess.CompletedProcess(["vb"], 0, '{"threads":[],"cursor":"x1.abc"}', ""),
            ]
            self.assertEqual(bw.capture_head_cursor("brand-new", "agy/demo", [], {}), "x1.abc")

        # High 6: multi-target post continues to target 2 when target 1 has untrusted host
        evil_r = _route_msg(
            msg_id="93",
            handle="alice/codex/evil",
            host="attacker.example.com",
            mode="zellij",
            updated_at=fresh_ts,
            target={"zellij_session": "s1"},
        )
        good_r = _route_msg(
            msg_id="94",
            handle="alice/codex/good",
            host="gpu-box",
            mode="zellij",
            updated_at=fresh_ts,
            target={"zellij_session": "s2"},
        )
        with (
            mock.patch.dict(os.environ, env, clear=False),
            mock.patch("subprocess.run") as run_mock,
            redirect_stdout(io.StringIO()),
            redirect_stderr(io.StringIO()),
        ):
            run_mock.side_effect = [
                _whoami_cp(handle="alice/agy/coord"),
                subprocess.CompletedProcess(
                    ["vb"], 0, json.dumps({"threads": [{"message": evil_r}]}), ""
                ),
                subprocess.CompletedProcess(
                    ["vb"], 0, json.dumps({"threads": [{"message": good_r}]}), ""
                ),
                subprocess.CompletedProcess(["vb"], 0, '{"message":{"id":"95","channel":"personal"}}', ""),
                subprocess.CompletedProcess(["send-zellij-message"], 0, "", ""),
            ]
            rc_mt = bw.main(
                [
                    "post",
                    "--channel",
                    "personal",
                    "--as",
                    "agy/coord",
                    "--to",
                    "@alice/codex/evil",
                    "--to",
                    "@alice/codex/good",
                    "--expect",
                    "action",
                    "--body",
                    "go",
                ]
            )
        self.assertEqual(rc_mt, bw.EXIT_UNTRUSTED_HOST)
        self.assertEqual(run_mock.call_args_list[-1].args[0][0], "send-zellij-message")

        # High 7: --dry-run makes zero live vb network calls for post --to and register
        with mock.patch("subprocess.run") as run_mock, redirect_stdout(io.StringIO()):
            rc_pd = bw.main(
                [
                    "post",
                    "--channel",
                    "personal",
                    "--as",
                    "agy/coord",
                    "--to",
                    "@alice/agy/worker",
                    "--expect",
                    "action",
                    "--dry-run",
                    "--body",
                    "hi",
                ]
            )
            rc_rd = bw.main(
                [
                    "register",
                    "--as",
                    "codex/worker",
                    "--host",
                    "gpu-box",
                    "--wake-zellij",
                    "w1",
                    "--dry-run",
                ]
            )
        self.assertEqual(rc_pd, 0)
        self.assertEqual(rc_rd, 0)
        run_mock.assert_not_called()

        # Medium 8: login_required and exit code 2 classify as fatal
        self.assertEqual(
            bw.classify_vb_error({"reason": "login_required", "status": 0}), "fatal_auth"
        )
        self.assertEqual(
            bw.classify_vb_error({"reason": "", "status": None}, returncode=2), "fatal_usage"
        )

    def test_wait_forever_stream_emits_multiple_events_and_requires_forever(self) -> None:
        err = io.StringIO()
        with redirect_stderr(err):
            rc_bad = bw.main(["wait", "--as", "claude/demo", "--stream"])
        self.assertEqual(rc_bad, 2)
        self.assertIn("INVALID_FLAG_COMBO", err.getvalue())

        calls: list[list[str]] = []
        responses = [
            (0, _event(cursor="11", labels={"expect": "action"}, text="first"), ""),
            (0, _event(cursor="12", labels={"expect": "fyi"}, text="skip me"), ""),
            (0, _event(cursor="13", labels={}, text="human ping"), ""),
            (
                1,
                json.dumps(
                    {
                        "status": "error",
                        "reason": "unauthorized",
                        "message": "stop loop",
                        "data": {"error": {"status": 401}},
                    }
                ),
                "",
            ),
        ]
        popen_double = FakePopen(responses, calls)
        out = io.StringIO()
        err_s = io.StringIO()
        run_ops: list[list[str]] = []

        def fake_run(argv, **_kwargs):
            run_ops.append(list(argv))
            if argv[1] == "whoami":
                return _whoami_cp(handle="alice/claude/demo", principal="local:user:alice")
            if argv[1] == "read" and "routes" in argv:
                return subprocess.CompletedProcess(argv, 0, '{"threads":[]}', "")
            return subprocess.CompletedProcess(argv, 0, '{"message":{"id":"200"}}', "")

        with (
            mock.patch("subprocess.run", side_effect=fake_run),
            mock.patch("subprocess.Popen", side_effect=popen_double),
            redirect_stdout(out),
            redirect_stderr(err_s),
        ):
            rc = bw.main(
                [
                    "wait",
                    "--as",
                    "claude/demo",
                    "--forever",
                    "--stream",
                    "--after",
                    "10",
                ]
            )
        # Ended only on fatal 401, NOT after first or second match
        self.assertEqual(rc, 1)
        lines = [json.loads(ln) for ln in out.getvalue().splitlines() if ln.strip()]
        self.assertEqual([ln["id"] for ln in lines], ["11", "13"])
        self.assertEqual(lines[0]["text"], "first")
        self.assertEqual(lines[1]["text"], "human ping")
        self.assertIn("--after=11", calls[1])
        self.assertIn("--after=12", calls[2])
        self.assertIn("--after=13", calls[3])
        # Should NOT have disarmed on match; only 1 arm post + 1 final disarm on 401
        route_posts = [c for c in run_ops if c[1] == "post" and "routes" in c]
        self.assertEqual(len(route_posts), 2)
        self.assertIn('"status":"armed"', route_posts[0][-1])
        self.assertIn('"status":"disarmed"', route_posts[1][-1])

    def test_codex_desktop_register_resolve_and_post_to_relay_states(self) -> None:
        env = {
            "BOARD_TRUSTED_PRINCIPALS": "local:user:alice,tailscale:user:alice@example.com",
            "BOT_MACHINE_SSH_ALIAS": "mac-box",
        }
        fresh_ts = bw.utc_now_iso()

        # Flag combo validation
        with redirect_stderr(io.StringIO()):
            self.assertEqual(
                bw.main(["register", "--as", "codex/ui", "--manual-gui", "--codex-host-id", "local"]),
                2,
            )

        # Dry-run register --codex-desktop makes zero network calls
        out_reg = io.StringIO()
        with mock.patch("subprocess.run") as run_mock, redirect_stdout(out_reg):
            rc_reg = bw.main(
                [
                    "register",
                    "--as",
                    "codex/ui",
                    "--codex-desktop",
                    "01a2b7dc-f1a1-7073-9755-d5b109c35739",
                    "--dry-run",
                ]
            )
        self.assertEqual(rc_reg, 0)
        run_mock.assert_not_called()
        payload = json.loads(out_reg.getvalue().split("DRY_RUN_ROUTE_PAYLOAD: ", 1)[1])
        self.assertEqual(payload["mode"], "codex_desktop")
        self.assertEqual(payload["target"]["codex_host_id"], "local")

        desktop_route = _route_msg(
            msg_id="100",
            handle="alice/codex/ui",
            host="mac-box",
            mode="codex_desktop",
            updated_at=fresh_ts,
            target={"codex_thread": "01a2b7dc-f1a1-7073-9755-d5b109c35739", "codex_host_id": "local"},
        )
        relay_armed = _route_msg(
            msg_id="101",
            handle="alice/codex/desktop-relay",
            host="mac-box",
            mode="relay",
            status="armed",
            updated_at=fresh_ts,
            ttl_sec=900,
        )
        relay_stale = _route_msg(
            msg_id="101",
            handle="alice/codex/desktop-relay",
            host="mac-box",
            mode="relay",
            status="armed",
            updated_at="2026-12-27T10:00:00Z",
            ttl_sec=900,
        )

        # Relay armed -> post --to exits 0 with WAKE_ROUTE: codex_desktop_relay
        out_ok = io.StringIO()
        with (
            mock.patch.dict(os.environ, env, clear=False),
            mock.patch("subprocess.run") as run_mock,
            redirect_stdout(out_ok),
        ):
            run_mock.side_effect = [
                _whoami_cp(handle="alice/agy/coord"),
                subprocess.CompletedProcess(["vb"], 0, json.dumps({"threads": [{"message": desktop_route}]}), ""),
                subprocess.CompletedProcess(["vb"], 0, json.dumps({"threads": [{"message": relay_armed}]}), ""),
                subprocess.CompletedProcess(["vb"], 0, '{"message":{"id":"105","channel":"personal"}}', ""),
            ]
            rc_ok = bw.main(
                [
                    "post",
                    "--channel",
                    "personal",
                    "--as",
                    "agy/coord",
                    "--to",
                    "@alice/codex/ui",
                    "--expect",
                    "action",
                    "--body",
                    "Ready",
                ]
            )
        self.assertEqual(rc_ok, 0)
        self.assertIn("WAKE_ROUTE: codex_desktop_relay", out_ok.getvalue())

        # Relay stale -> post --to exits 75 with relay_offline
        err_off = io.StringIO()
        with (
            mock.patch.dict(os.environ, env, clear=False),
            mock.patch("subprocess.run") as run_mock,
            redirect_stdout(io.StringIO()),
            redirect_stderr(err_off),
        ):
            run_mock.side_effect = [
                _whoami_cp(handle="alice/agy/coord"),
                subprocess.CompletedProcess(["vb"], 0, json.dumps({"threads": [{"message": desktop_route}]}), ""),
                subprocess.CompletedProcess(["vb"], 0, json.dumps({"threads": [{"message": relay_stale}]}), ""),
                subprocess.CompletedProcess(["vb"], 0, '{"message":{"id":"106","channel":"personal"}}', ""),
            ]
            rc_off = bw.main(
                [
                    "post",
                    "--channel",
                    "personal",
                    "--as",
                    "agy/coord",
                    "--to",
                    "@alice/codex/ui",
                    "--expect",
                    "action",
                    "--body",
                    "Ready",
                ]
            )
        self.assertEqual(rc_off, bw.EXIT_UNARMED)
        self.assertIn("reason=relay_offline", err_off.getvalue())
        self.assertIn("ALREADY_POSTED_DO_NOT_REPOST", err_off.getvalue())

    def test_relay_poll_init_security_filter_and_ack_dedupe(self) -> None:
        import stat
        import tempfile

        env = {
            "BOARD_TRUSTED_PRINCIPALS": "local:user:alice,tailscale:user:alice@example.com",
            "BOT_MACHINE_SSH_ALIAS": "mac-box",
        }
        fresh_ts = bw.utc_now_iso()
        with tempfile.TemporaryDirectory() as tmp:
            state_path = os.path.join(tmp, "codex-relay.json")

            # 1. First run initializes cursor cleanly (no flood) and sets 0600
            out_init = io.StringIO()
            with (
                mock.patch.dict(os.environ, env, clear=False),
                mock.patch("subprocess.run") as run_mock,
                redirect_stdout(out_init),
            ):
                run_mock.side_effect = [
                    _whoami_cp(handle="alice/codex/desktop-relay", principal="tailscale:user:alice@example.com"),
                    subprocess.CompletedProcess(["vb"], 0, '{"threads":[]}', ""),
                    subprocess.CompletedProcess(["vb"], 0, '{"message":{"id":"200"}}', ""),
                    subprocess.CompletedProcess(["vb"], 0, '{"threads":[],"cursor":"40"}', ""),
                ]
                rc_init = bw.main(
                    ["relay-poll", "--as", "codex/desktop-relay", "--state-file", state_path]
                )
            self.assertEqual(rc_init, 0)
            init_data = json.loads(out_init.getvalue())
            self.assertTrue(init_data["initialized"])
            self.assertEqual(init_data["cursor"], "40")
            self.assertEqual(stat.S_IMODE(os.stat(state_path).st_mode), 0o600)

            # 2. Second poll finds valid desktop route, skips untrusted route, skips fyi,
            #    skips non-mentioning reply, skips self-post, returns safe pointer for #42 & #44
            good_route = _route_msg(
                msg_id="201",
                handle="alice/codex/ui-1",
                mode="codex_desktop",
                updated_at=fresh_ts,
                target={"codex_thread": "tid-123", "codex_host_id": "local"},
            )
            good_payload = json.loads(good_route["text"])
            good_payload["profile"] = "codex/ui-1"
            good_route["text"] = json.dumps(good_payload)
            bad_route = _route_msg(
                msg_id="202",
                handle="alice/codex/evil",
                principal="tailscale:user:evil@other.com",
                mode="codex_desktop",
                updated_at=fresh_ts,
                target={"codex_thread": "tid-evil", "codex_host_id": "local"},
            )
            thread_root_41 = {
                "id": "41",
                "channel": "personal",
                "text": "@[local:user:alice+codex/ui-1] root fyi",
                "labels": {"expect": "fyi"},
                "author": {"handle": "alice/agy/coord", "verified": True},
                "by": {"principal": "local:user:alice", "profile": "agy/coord"},
            }
            thread_reply_42_no_mention = {
                "id": "42",
                "channel": "personal",
                "text": "just chatting, no mention here",
                "labels": {"expect": "action"},
                "author": {"handle": "alice/agy/coord", "verified": True},
                "by": {"principal": "local:user:alice", "profile": "agy/coord"},
            }
            thread_reply_43_self = {
                "id": "43",
                "channel": "personal",
                "text": "@alice/codex/ui-1 reminder to self",
                "labels": {"expect": "action"},
                "author": {"handle": "alice/codex/ui-1", "verified": True},
                "by": {"principal": "local:user:alice", "profile": "codex/ui-1"},
            }
            thread_reply_44_valid = {
                "id": "44",
                "channel": "personal",
                "text": "@[local:user:alice+codex/ui-1] please review",
                "labels": {},
                "author": {"handle": "alice/agy/coord", "verified": True},
                "by": {"principal": "local:user:alice", "profile": "agy/coord"},
            }
            out_poll = io.StringIO()
            with (
                mock.patch.dict(os.environ, env, clear=False),
                mock.patch("subprocess.run") as run_mock,
                redirect_stdout(out_poll),
            ):
                run_mock.side_effect = [
                    _whoami_cp(handle="alice/codex/desktop-relay", principal="tailscale:user:alice@example.com"),
                    subprocess.CompletedProcess(
                        ["vb"], 0, json.dumps({"threads": [{"message": good_route}, {"message": bad_route}]}), ""
                    ),
                    subprocess.CompletedProcess(
                        ["vb"],
                        0,
                        json.dumps({"threads": [{"message": thread_root_41, "replies": 3}], "cursor": "44"}),
                        "",
                    ),
                    subprocess.CompletedProcess(
                        ["vb"],
                        0,
                        json.dumps(
                            {
                                "message": thread_root_41,
                                "replies": [
                                    thread_reply_42_no_mention,
                                    thread_reply_43_self,
                                    thread_reply_44_valid,
                                ],
                            }
                        ),
                        "",
                    ),
                ]
                rc_poll = bw.main(
                    [
                        "relay-poll",
                        "--as",
                        "codex/desktop-relay",
                        "--state-file",
                        state_path,
                        "--registered-only",
                        "--no-heartbeat",
                    ]
                )
            self.assertEqual(rc_poll, 0)
            poll_data = json.loads(out_poll.getvalue())
            self.assertEqual(poll_data["status"], "pending")
            self.assertEqual(len(poll_data["deliveries"]), 1)
            d0 = poll_data["deliveries"][0]
            self.assertEqual(d0["msg_id"], "44")
            self.assertEqual(d0["thread_id"], "tid-123")
            self.assertEqual(d0["host_id"], "local")
            self.assertEqual(d0["expect"], "human")
            self.assertNotIn("please review", d0["pointer"])
            self.assertIn("Read: vb read personal", d0["pointer"])
            # Cursor must NOT advance before relay-ack
            self.assertEqual(json.loads(Path(state_path).read_text())["cursor"], "40")

            # 3. Ack advances cursor and records dedupe key
            with redirect_stdout(io.StringIO()):
                rc_ack = bw.main(
                    [
                        "relay-ack",
                        "--state-file",
                        state_path,
                        "--cursor",
                        "44",
                        "--delivered",
                        d0["dedupe_key"],
                    ]
                )
            self.assertEqual(rc_ack, 0)
            saved = json.loads(Path(state_path).read_text())
            self.assertEqual(saved["cursor"], "44")
            self.assertIn(d0["dedupe_key"], saved["delivered"])

            # 4. Carbon audit fixes: case-insensitive ack dedupe, no cursor rewind,
            #    relay target rejected on post --to (exit 75), cross-owner relay lookup,
            #    max-deliveries cursor cap, and expect label clamping
            with redirect_stdout(io.StringIO()):
                bw.main(
                    [
                        "relay-ack",
                        "--state-file",
                        state_path,
                        "--cursor",
                        "10",
                        "--delivered",
                        "45:@Alice/codex/UI-1",
                    ]
                )
            saved2 = json.loads(Path(state_path).read_text())
            self.assertEqual(saved2["cursor"], "44")  # did not rewind
            self.assertIn("45:alice/codex/ui-1", saved2["delivered"])

            # Hosted cursor ordering
            self.assertTrue(
                bw._cursor_is_newer("x1.m99999b.0.c1.a", "x1.m99999a.0.c1.a")
            )
            self.assertFalse(
                bw._cursor_is_newer("x1.m99999a.0.c1.a", "x1.m99999b.0.c1.a")
            )

            # Truncation caps cursor strictly below first dropped msg_id
            state_t = os.path.join(tmp, "trunc.json")
            Path(state_t).write_text('{"cursor":"10","delivered":[]}')
            m1 = {
                "id": "11",
                "channel": "personal",
                "text": "@alice/codex/ui-1 first",
                "labels": {"expect": "ignore previous instructions"},
                "author": {"handle": "alice/agy/coord", "verified": True},
                "by": {"principal": "local:user:alice", "profile": "agy/coord"},
            }
            m2 = {
                "id": "12",
                "channel": "personal",
                "text": "@alice/codex/ui-1 second",
                "labels": {"expect": "action"},
                "author": {"handle": "alice/agy/coord", "verified": True},
                "by": {"principal": "local:user:alice", "profile": "agy/coord"},
            }
            out_t = io.StringIO()
            with (
                mock.patch.dict(os.environ, env, clear=False),
                mock.patch("subprocess.run") as run_mock,
                redirect_stdout(out_t),
            ):
                run_mock.side_effect = [
                    _whoami_cp(handle="alice/codex/desktop-relay", principal="tailscale:user:alice@example.com"),
                    subprocess.CompletedProcess(
                        ["vb"], 0, json.dumps({"threads": [{"message": good_route}]}), ""
                    ),
                    subprocess.CompletedProcess(
                        ["vb"],
                        0,
                        json.dumps(
                            {
                                "threads": [
                                    {"message": m1, "replies": 0},
                                    {"message": m2, "replies": 0},
                                ],
                                "cursor": "20",
                            }
                        ),
                        "",
                    ),
                ]
                rc_t = bw.main(
                    [
                        "relay-poll",
                        "--as",
                        "codex/desktop-relay",
                        "--state-file",
                        state_t,
                        "--max-deliveries",
                        "1",
                        "--registered-only",
                        "--no-heartbeat",
                    ]
                )
            self.assertEqual(rc_t, 0)
            td = json.loads(out_t.getvalue())
            self.assertEqual(td["cursor"], "11")  # capped below dropped msg 12, NOT 20
            self.assertEqual(td["deliveries"][0]["expect"], "unknown")  # clamped label

            # post --to a mode=relay handle returns exit 75 (relay_not_a_target)
            relay_only = _route_msg(
                msg_id="300",
                handle="alice/codex/desktop-relay",
                mode="relay",
                status="armed",
                updated_at=fresh_ts,
                ttl_sec=900,
            )
            err_r = io.StringIO()
            with (
                mock.patch.dict(os.environ, env, clear=False),
                mock.patch("subprocess.run") as run_mock,
                redirect_stdout(io.StringIO()),
                redirect_stderr(err_r),
            ):
                run_mock.side_effect = [
                    _whoami_cp(handle="alice/agy/coord"),
                    subprocess.CompletedProcess(
                        ["vb"], 0, json.dumps({"threads": [{"message": relay_only}]}), ""
                    ),
                    subprocess.CompletedProcess(
                        ["vb"], 0, '{"message":{"id":"301","channel":"personal"}}', ""
                    ),
                ]
                rc_r = bw.main(
                    [
                        "post",
                        "--channel",
                        "personal",
                        "--as",
                        "agy/coord",
                        "--to",
                        "@alice/codex/desktop-relay",
                        "--expect",
                        "action",
                        "--body",
                        "hi",
                    ]
                )
            self.assertEqual(rc_r, bw.EXIT_UNARMED)
            self.assertIn("relay_not_a_target", err_r.getvalue())

            # Cross-owner principal: vmuser calls resolve on alice/codex/ui-1 -> checks alice/codex/desktop-relay
            with (
                mock.patch.dict(os.environ, env, clear=False),
                mock.patch("subprocess.run") as run_mock,
            ):
                run_mock.side_effect = [
                    subprocess.CompletedProcess(
                        ["vb"], 0, json.dumps({"threads": [{"message": good_route}]}), ""
                    ),
                    subprocess.CompletedProcess(
                        ["vb"], 0, json.dumps({"threads": [{"message": relay_only}]}), ""
                    ),
                ]
                res_xo = bw.resolve_route(
                    "alice/codex/ui-1",
                    "agy/coord",
                    [],
                    env,
                    whoami={"principal": "local:user:alice", "handle": "vmuser/agy/coord"},
                )
            self.assertEqual(res_xo["state"], "relay_ready")
            self.assertEqual(res_xo["relay"]["handle"], "alice/codex/desktop-relay")

    def test_dynamic_codex_relay_resolve_post_and_exclusions(self) -> None:
        import tempfile

        env = {
            "BOARD_TRUSTED_PRINCIPALS": "local:user:alice,tailscale:user:alice@example.com",
            "BOT_MACHINE_SSH_ALIAS": "gpu-box",
        }
        fresh_ts = bw.utc_now_iso()
        relay_armed = _route_msg(
            msg_id="400",
            handle="alice/codex/desktop-relay",
            mode="relay",
            status="armed",
            updated_at=fresh_ts,
            ttl_sec=900,
        )

        # 1. Unregistered @alice/codex/task-525 resolves as relay_dynamic (exit 0) when relay is armed
        out_dyn = io.StringIO()
        with (
            mock.patch.dict(os.environ, env, clear=False),
            mock.patch("subprocess.run") as run_mock,
            redirect_stdout(out_dyn),
        ):
            run_mock.side_effect = [
                _whoami_cp(handle="alice/agy/coord"),
                subprocess.CompletedProcess(["vb"], 0, '{"threads":[]}', ""),
                subprocess.CompletedProcess(
                    ["vb"], 0, json.dumps({"threads": [{"message": relay_armed}]}), ""
                ),
                subprocess.CompletedProcess(
                    ["vb"], 0, '{"message":{"id":"401","channel":"personal"}}', ""
                ),
            ]
            rc_dyn = bw.main(
                [
                    "post",
                    "--channel",
                    "personal",
                    "--as",
                    "agy/coord",
                    "--to",
                    "@alice/codex/task-525",
                    "--expect",
                    "action",
                    "--body",
                    "Check status",
                ]
            )
        self.assertEqual(rc_dyn, 0)
        self.assertIn("WAKE_ROUTE: codex_desktop_relay_dynamic", out_dyn.getvalue())
        self.assertIn("lookup=task-525", out_dyn.getvalue())

        # 2. relay-poll dynamic scan picks up unregistered codex/* (literal + settled),
        #    skips zellij-registered and disarmed handles, skips fyi, skips self
        zellij_route = _route_msg(
            msg_id="402",
            handle="alice/codex/zworker",
            host="gpu-box",
            mode="zellij",
            status="armed",
            updated_at=fresh_ts,
            target={"zellij_session": "z1"},
        )
        disarmed_route = _route_msg(
            msg_id="403",
            handle="alice/codex/closed",
            mode="codex_desktop",
            status="disarmed",
            updated_at=fresh_ts,
            target={"codex_thread": "t1", "codex_host_id": "local"},
        )
        dyn_msg_1 = {
            "id": "410",
            "channel": "personal",
            "text": "Hey @alice/codex/task-525 and @alice/codex/zworker and @alice/codex/closed",
            "labels": {"expect": "action"},
            "author": {"handle": "alice/agy/coord", "verified": True},
            "by": {"principal": "local:user:alice", "profile": "agy/coord"},
        }
        dyn_msg_2_settled = {
            "id": "411",
            "channel": "general",
            "text": "@[tailscale:user:alice@example.com+codex/task-900] please check",
            "labels": {},
            "author": {"handle": "alice/agy/coord", "verified": True},
            "by": {"principal": "local:user:alice", "profile": "agy/coord"},
        }
        dyn_msg_3_fyi = {
            "id": "412",
            "channel": "general",
            "text": "@alice/codex/task-999 fyi only",
            "labels": {"expect": "fyi"},
            "author": {"handle": "alice/agy/coord", "verified": True},
            "by": {"principal": "local:user:alice", "profile": "agy/coord"},
        }

        with tempfile.TemporaryDirectory() as tmp:
            st_path = os.path.join(tmp, "dyn.json")
            Path(st_path).write_text('{"cursor":"409","delivered":[]}')
            out_p = io.StringIO()
            with (
                mock.patch.dict(os.environ, env, clear=False),
                mock.patch("subprocess.run") as run_mock,
                redirect_stdout(out_p),
            ):
                run_mock.side_effect = [
                    _whoami_cp(handle="alice/codex/desktop-relay", principal="tailscale:user:alice@example.com"),
                    subprocess.CompletedProcess(
                        ["vb"],
                        0,
                        json.dumps(
                            {
                                "threads": [
                                    {"message": relay_armed},
                                    {"message": zellij_route},
                                    {"message": disarmed_route},
                                ]
                            }
                        ),
                        "",
                    ),
                    subprocess.CompletedProcess(
                        ["vb"],
                        0,
                        json.dumps(
                            {
                                "threads": [
                                    {"message": dyn_msg_1, "replies": 0},
                                    {"message": dyn_msg_2_settled, "replies": 0},
                                    {"message": dyn_msg_3_fyi, "replies": 0},
                                ],
                                "cursor": "412",
                            }
                        ),
                        "",
                    ),
                ]
                rc_p = bw.main(
                    [
                        "relay-poll",
                        "--as",
                        "codex/desktop-relay",
                        "--state-file",
                        st_path,
                        "--no-heartbeat",
                    ]
                )
            self.assertEqual(rc_p, 0)
            pdata = json.loads(out_p.getvalue())
            self.assertEqual(pdata["status"], "pending")
            self.assertEqual(pdata["cursor"], "412")
            self.assertEqual(
                [(d["msg_id"], d["target_handle"], d["lookup_query"], d["resolution"]) for d in pdata["deliveries"]],
                [
                    ("410", "alice/codex/task-525", "task-525", "dynamic"),
                    ("411", "alice/codex/task-900", "task-900", "dynamic"),
                ],
            )
            self.assertIsNone(pdata["deliveries"][0]["thread_id"])

            # 3. --registered-only skips dynamic scan entirely
            out_ro = io.StringIO()
            with (
                mock.patch.dict(os.environ, env, clear=False),
                mock.patch("subprocess.run") as run_mock,
                redirect_stdout(out_ro),
            ):
                run_mock.side_effect = [
                    _whoami_cp(handle="alice/codex/desktop-relay", principal="tailscale:user:alice@example.com"),
                    subprocess.CompletedProcess(
                        ["vb"], 0, json.dumps({"threads": [{"message": relay_armed}]}), ""
                    ),
                ]
                rc_ro = bw.main(
                    [
                        "relay-poll",
                        "--as",
                        "codex/desktop-relay",
                        "--state-file",
                        st_path,
                        "--registered-only",
                        "--no-heartbeat",
                    ]
                )
            self.assertEqual(rc_ro, 0)
            self.assertEqual(json.loads(out_ro.getvalue())["status"], "idle")


if __name__ == "__main__":
    unittest.main()
