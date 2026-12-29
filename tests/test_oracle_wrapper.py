#!/usr/bin/env python3
"""Verify Oracle wrapper routing without executing a provider, Node, or Chrome."""
import os
from pathlib import Path
import subprocess
import unittest

WRAPPER = Path(os.environ.get("ORACLE_WRAPPER_UNDER_TEST", Path(__file__).resolve().parents[1] / "shell/30-oracle.sh"))

class OracleWrapperTests(unittest.TestCase):
    def route(self, *args, ready=True):
        script = """
source "$1"
shift
_botfiles_oracle_resolve_command() { BOTFILES_ORACLE_RESOLVED_CMD=(oracle-stub); }
_botfiles_oracle_exec_node24() { printf '%s\\0' "$@"; }
_botfiles_oracle_local_remote_chrome_ready() { [ "$TEST_CHROME_READY" = 1 ]; }
oracle "$@"
"""
        env = {"PATH": os.environ["PATH"], "HOME": str(Path.home()), "DISPLAY": ":test",
               "TEST_CHROME_READY": "1" if ready else "0"}
        result = subprocess.run(["bash", "-c", script, "test", str(WRAPPER), *args],
                                env=env, check=True, capture_output=True)
        return result.stdout.decode().rstrip(chr(0)).split(chr(0))

    def value(self, args, option):
        return args[args.index(option) + 1]

    def test_default_uses_astra_pro_browser(self):
        args = self.route("-p", "hello")
        self.assertEqual(self.value(args, "--engine"), "browser")
        self.assertEqual(self.value(args, "--model"), "gpt-6-pro")
        self.assertEqual(self.value(args, "--browser-thinking-time"), "pro")
        self.assertEqual(self.value(args, "--browser-model-strategy"), "select")
        self.assertEqual(self.value(args, "--remote-chrome"), "127.0.0.1:9223")

    def test_manual_profile_when_endpoint_absent(self):
        args = self.route("-p", "hello", ready=False)
        self.assertIn("--browser-manual-login", args)
        self.assertNotIn("--remote-chrome", args)

    def test_explicit_astra_aliases_remain_browser(self):
        for form in [("--model", "gpt-6-pro"), ("--model=gpt-6-astra",), ("-mgpt-6-pro",),
                     ("--model", "GPT-6 Pro"), ("--model", "latest")]:
            with self.subTest(form=form):
                args = self.route(*form, "-p", "hello")
                self.assertEqual(self.value(args, "--engine"), "browser")
                self.assertEqual(self.value(args, "--browser-model-strategy"), "select")
                for part in form:
                    self.assertIn(part, args)

    def test_explicit_api_route_is_preserved(self):
        args = self.route("--engine", "api", "--model", "gpt-6-astra", "-p", "hello")
        self.assertEqual(args, ["oracle-stub", "--engine", "api", "--model", "gpt-6-astra", "-p", "hello"])

    def test_explicit_browser_and_gpt6_model_still_configures_chrome(self):
        ready_args = self.route("--engine", "browser", "--model", "gpt-6-pro", "-p", "hello", ready=True)
        self.assertEqual(self.value(ready_args, "--remote-chrome"), "127.0.0.1:9223")
        self.assertEqual(self.value(ready_args, "--browser-model-strategy"), "select")

        manual_args = self.route("--engine", "browser", "--model", "gpt-6-pro", "-p", "hello", ready=False)
        self.assertIn("--browser-manual-login", manual_args)
        self.assertNotIn("--remote-chrome", manual_args)

    def test_custom_model_and_multi_model_not_reinterpreted(self):
        for form in [("--model", "gpt-6-custom"), ("--models", "gpt-6-astra,gpt-5.6-sol")]:
            with self.subTest(form=form):
                args = self.route(*form, "-p", "hello")
                self.assertEqual(self.value(args, "--engine"), "api")
                self.assertNotIn("--browser-thinking-time", args)

    def test_explicit_effort_and_strategy_win(self):
        args = self.route("--browser-thinking-time", "extended", "--browser-model-strategy", "current", "-p", "hello")
        self.assertEqual(args.count("--browser-thinking-time"), 1)
        self.assertEqual(self.value(args, "--browser-thinking-time"), "extended")
        self.assertEqual(args.count("--browser-model-strategy"), 1)
        self.assertEqual(self.value(args, "--browser-model-strategy"), "current")

    def test_remote_host_does_not_gain_local_browser(self):
        args = self.route("--remote-host", "example.invalid:9473", "-p", "hello")
        self.assertNotIn("--remote-chrome", args)
        self.assertNotIn("--browser-manual-login", args)
        self.assertEqual(self.value(args, "--model"), "gpt-6-pro")

    def test_attach_running_is_preserved(self):
        args = self.route("--engine", "browser", "--browser-attach-running", "-p", "hello")
        self.assertNotIn("--remote-chrome", args)
        self.assertNotIn("--browser-manual-login", args)

    def test_session_subcommands_do_not_gain_run_defaults(self):
        for command in [("session", "example-slug", "--harvest"), ("status", "--hours", "2")]:
            with self.subTest(command=command):
                self.assertEqual(self.route(*command), ["oracle-stub", *command])

    def test_pinned_source_and_npm_are_same_release(self):
        script = """
source "$1"
ORACLE_SOURCE_MAIN=0
_botfiles_oracle_resolve_command oracle
printf '%s\\0' "${BOTFILES_ORACLE_RESOLVED_CMD[@]}"
"""
        result = subprocess.run(["bash", "-c", script, "test", str(WRAPPER)],
                                check=True, capture_output=True, text=True)
        self.assertIn("@steipete/oracle@0.21.4", result.stdout)
        self.assertNotIn("@latest", result.stdout)

if __name__ == "__main__":
    unittest.main()
