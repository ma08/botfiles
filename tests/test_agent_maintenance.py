"""Synthetic tests for the public agent-maintenance CLI."""

from __future__ import annotations

import importlib.machinery
import importlib.util
import io
import json
import os
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from pathlib import Path


SCRIPT = Path(__file__).parents[1] / "bin" / "agent-maintenance"
LOADER = importlib.machinery.SourceFileLoader("agent_maintenance", str(SCRIPT))
SPEC = importlib.util.spec_from_loader(LOADER.name, LOADER)
MODULE = importlib.util.module_from_spec(SPEC)
LOADER.exec_module(MODULE)


class AgentMaintenanceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        MODULE._KNOWN_SKILLS = None

    def tearDown(self) -> None:
        MODULE._KNOWN_SKILLS = None
        self.temp.cleanup()

    def event(
        self,
        summary: str = "A synthetic helper reported durable friction",
        harness: str = "codex",
    ) -> dict:
        redacted, hits = MODULE.redact(summary)
        fp = MODULE.fingerprint([harness, "public", "fixture", "tooling", redacted])
        return {
            "schema_version": 1,
            "event_id": "pc_" + fp[:16],
            "timestamp": "2026-08-24T00:00:00Z",
            "machine": "synthetic-machine",
            "harness": harness,
            "session_pointer": "synthetic-session",
            "repository_classification": "public",
            "component": "fixture",
            "category": "tooling",
            "severity": "minor",
            "summary": redacted,
            "evidence_pointer": "fixture:pointer",
            "fingerprint": fp,
            "triage_status": "open",
            "redactions": hits,
        }

    def test_redaction_covers_credentials_email_and_private_paths(self) -> None:
        private_path = "/" + "home/person/private/file"
        synthetic_email = "user" + "@example.invalid"
        value, hits = MODULE.redact(
            f"api_key=super-secret-value {synthetic_email} {private_path}"
        )
        self.assertNotIn("super-secret", value)
        self.assertNotIn(synthetic_email, value)
        self.assertNotIn(private_path, value)
        self.assertGreaterEqual(len(hits), 3)

    def test_validate_event_accepts_antigravity_and_rejects_unknown_harness(self) -> None:
        MODULE.validate_event(self.event(harness="antigravity"))
        bad = self.event()
        bad["harness"] = "unsupported-harness"
        with self.assertRaises(ValueError):
            MODULE.validate_event(bad)

    def test_append_is_locked_private_and_deduplicated(self) -> None:
        log_path = self.root / "state" / "papercuts.jsonl"
        event = self.event()
        results: list[bool] = []

        def append() -> None:
            results.append(MODULE.append_event(log_path, dict(event)))

        threads = [threading.Thread(target=append) for _ in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(sum(results), 1)
        self.assertEqual(len(log_path.read_text().splitlines()), 1)
        self.assertEqual(os.stat(log_path).st_mode & 0o777, 0o600)

    def test_codex_claude_and_antigravity_fixtures_scan_without_raw_text(self) -> None:
        fixtures = self.root / "fixtures"
        fixtures.mkdir()
        codex = fixtures / "codex-session.jsonl"
        claude = fixtures / "claude-session.jsonl"
        agy_dir = fixtures / "brain" / "conv-1" / ".system_generated" / "logs"
        agy_dir.mkdir(parents=True)
        antigravity = agy_dir / "transcript.jsonl"
        antigravity_full = agy_dir / "transcript_full.jsonl"

        codex_records = [
            {
                "type": "response_item",
                "payload": {
                    "type": "function_call",
                    "name": "exec_command",
                    "arguments": "private command",
                },
            },
            {
                "type": "response_item",
                "payload": {
                    "type": "function_call_output",
                    "output": "Error: synthetic failure",
                },
            },
            {
                "type": "event_msg",
                "payload": {
                    "type": "user_message",
                    "message": "Use $log-agent-papercut for this synthetic case",
                },
            },
        ]
        claude_records = [
            {
                "type": "user",
                "message": {"content": "Please run /review-agent-maintenance now"},
            },
            {
                "type": "assistant",
                "attributionSkill": "log-agent-papercut",
                "message": {
                    "content": [
                        {
                            "type": "tool_use",
                            "name": "exec_command",
                            "input": {"command": "private command"},
                        }
                    ]
                },
            },
            {
                "type": "user",
                "message": {
                    "content": [
                        {
                            "type": "tool_result",
                            "is_error": True,
                            "content": "synthetic failure",
                        }
                    ]
                },
            },
        ]
        agy_records = [
            {
                "step_index": 0,
                "source": "USER_EXPLICIT",
                "type": "USER_INPUT",
                "content": "<USER_REQUEST>\nRun /log-agent-papercut please\n</USER_REQUEST>",
            },
            {
                "step_index": 1,
                "source": "MODEL",
                "type": "PLANNER_RESPONSE",
                "tool_calls": [
                    {
                        "name": "read_file",
                        "args": {
                            "Path": "/synthetic/.gemini/config/botfiles-skills/review-agent-maintenance/SKILL.md"
                        },
                    },
                    {
                        "name": "run_command",
                        "args": {"CommandLine": "private command"},
                    },
                ],
            },
            {
                "step_index": 2,
                "source": "MODEL",
                "type": "GENERIC",
                "content": "Command exited with code 1.\nError: synthetic failure",
            },
        ]
        codex.write_text("\n".join(json.dumps(item) for item in codex_records) + "\n{malformed\n")
        claude.write_text("\n".join(json.dumps(item) for item in claude_records) + "\n")
        antigravity.write_text("\n".join(json.dumps(item) for item in agy_records) + "\n")
        antigravity_full.write_text("\n".join(json.dumps(item) for item in agy_records) + "\n")

        # Verify discover_files skips transcript_full.jsonl duplicates
        discovered_agy = MODULE.discover_files([str(fixtures / "brain")], lookback_days=14, max_files=50)
        self.assertEqual(discovered_agy, [antigravity])

        for path, harness in (
            (codex, "codex"),
            (claude, "claude"),
            (antigravity, "antigravity"),
        ):
            finding, offset = MODULE.scan_file(path, 0, harness)
            encoded = json.dumps(finding)
            self.assertGreater(offset, 0)
            self.assertEqual(finding["error_signals"], 1)
            self.assertIn("log-agent-papercut", finding["skill_counts"])
            self.assertNotIn("private command", encoded)
            self.assertNotIn("synthetic failure", encoded)

        claude_finding, _ = MODULE.scan_file(claude, 0, "claude")
        self.assertIn("review-agent-maintenance", claude_finding["skill_counts"])

        agy_finding, _ = MODULE.scan_file(antigravity, 0, "antigravity")
        self.assertIn("review-agent-maintenance", agy_finding["skill_counts"])
        self.assertEqual(agy_finding["tool_counts"]["read_file"], 1)
        self.assertEqual(agy_finding["tool_counts"]["run_command"], 1)

    def test_provenance_marks_unlisted_skills_unmanifested(self) -> None:
        manifest = self.root / "manifest.json"
        manifest.write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "skills": [
                        {
                            "skill": "manifested-skill",
                            "classification": "upstream-curated",
                            "source": "https://example.invalid/repo",
                            "license": "Apache-2.0",
                            "update_policy": "tracked",
                        }
                    ],
                }
            )
        )
        skills_dir = self.root / "skills"
        for name in ("manifested-skill", "mystery-skill"):
            (skills_dir / name).mkdir(parents=True)
            (skills_dir / name / "SKILL.md").write_text(f"---\nname: {name}\ndescription: test\n---\n")

        args = type("Args", (), {"manifest": str(manifest), "skill_root": [str(skills_dir)]})()
        captured = io.StringIO()
        with redirect_stdout(captured):
            self.assertEqual(MODULE.command_provenance(args), 0)
        by_name = {item["skill"]: item for item in json.loads(captured.getvalue())["skills"]}
        self.assertTrue(by_name["manifested-skill"]["manifested"])
        self.assertEqual(by_name["manifested-skill"]["license"], "Apache-2.0")
        self.assertFalse(by_name["mystery-skill"]["manifested"])
        self.assertEqual(by_name["mystery-skill"]["classification"], "unmanifested")
        self.assertEqual(by_name["mystery-skill"]["license"], "unverified")

    def test_large_head_tail_and_cursor_replay(self) -> None:
        path = self.root / "large.jsonl"
        with path.open("w") as handle:
            for index in range(2000):
                handle.write(
                    json.dumps({"type": "event_msg", "payload": {"type": "token_count", "index": index}})
                    + "\n"
                )
        first, first_offset = MODULE.scan_file(path, 0, "codex")
        self.assertEqual(first["records"], 2000)
        with path.open("a") as handle:
            handle.write(
                json.dumps(
                    {
                        "type": "response_item",
                        "payload": {
                            "type": "function_call_output",
                            "output": "Error: synthetic tail failure",
                        },
                    }
                )
                + "\n"
            )
        second, second_offset = MODULE.scan_file(path, first_offset, "codex")
        self.assertEqual(second["records"], 1)
        self.assertEqual(second["error_signals"], 1)
        self.assertGreater(second_offset, first_offset)

    def test_subagent_exclusion(self) -> None:
        self.assertTrue(MODULE.looks_like_subagent(Path("sessions/subagents/child.jsonl")))
        self.assertFalse(MODULE.looks_like_subagent(Path("sessions/parent.jsonl")))

    def test_incomplete_tail_is_replayed_after_completion(self) -> None:
        path = self.root / "active.jsonl"
        complete = json.dumps({"type": "event_msg", "payload": {"type": "token_count"}}) + "\n"
        partial = '{"type":"response_item","payload":{"type":"function_call_output"'
        path.write_text(complete + partial)
        first, first_offset = MODULE.scan_file(path, 0, "codex")
        self.assertEqual(first["records"], 1)
        self.assertEqual(first_offset, len(complete.encode()))
        with path.open("a") as handle:
            handle.write(',"output":"Error: completed later"}}\n')
        second, second_offset = MODULE.scan_file(path, first_offset, "codex")
        self.assertEqual(second["records"], 1)
        self.assertEqual(second["error_signals"], 1)
        self.assertGreater(second_offset, first_offset)

    def test_export_removes_machine_and_raw_pointer(self) -> None:
        event = self.event()
        private_path = "/" + "home/synthetic/private/transcript.jsonl"
        event["evidence_pointer"] = private_path
        MODULE.append_event(self.root / "papercuts.jsonl", event)
        args = type("Args", (), {"state_root": str(self.root), "output": None})()
        captured = io.StringIO()
        with redirect_stdout(captured):
            self.assertEqual(MODULE.command_export_papercuts(args), 0)
        payload = captured.getvalue()
        self.assertNotIn("synthetic-machine", payload)
        self.assertNotIn(private_path, payload)
        self.assertIn("evt:", payload)

    def test_output_write_preserves_existing_parent_dir_permissions(self) -> None:
        shared_dir = self.root / "shared-dir"
        shared_dir.mkdir(mode=0o755)
        os.chmod(shared_dir, 0o755)
        event = self.event()
        log_path = self.root / "state" / "papercuts.jsonl"
        MODULE.append_event(log_path, event)

        report_out = shared_dir / "review.md"
        args = type("Args", (), {"input": [str(log_path)], "output": str(report_out), "limit": 10})()
        self.assertEqual(MODULE.command_report(args), 0)
        self.assertEqual(os.stat(shared_dir).st_mode & 0o777, 0o755)
        self.assertEqual(os.stat(report_out).st_mode & 0o777, 0o600)

    def test_commit_cursor_advances_only_to_reviewed_snapshot_offsets(self) -> None:
        sessions = self.root / "sessions"
        sessions.mkdir()
        transcript = sessions / "codex-live.jsonl"
        transcript.write_text(
            json.dumps({"type": "event_msg", "payload": {"type": "token_count", "index": 0}}) + "\n"
        )
        findings_path = self.root / "findings.json"
        state_dir = self.root / "state"

        collect_args = type(
            "Args",
            (),
            {
                "harness": "codex",
                "transcript_root": [str(sessions)],
                "lookback_days": 14,
                "deep_review_limit": 10,
                "max_files": 50,
                "cursor_key": "codex-local",
                "state_root": str(state_dir),
                "output": str(findings_path),
                "commit_cursor": False,
            },
        )()
        self.assertEqual(MODULE.command_collect(collect_args), 0)

        # Simulate a new error arriving in the live transcript while the human reviews findings.json.
        with transcript.open("a", encoding="utf-8") as handle:
            handle.write(
                json.dumps(
                    {
                        "type": "response_item",
                        "payload": {"type": "function_call_output", "output": "Error: arrived during review"},
                    }
                )
                + "\n"
            )

        commit_args = type(
            "Args",
            (),
            {
                "cursor_key": "codex-local",
                "input": str(findings_path),
                "state_root": str(state_dir),
            },
        )()
        with redirect_stdout(io.StringIO()):
            self.assertEqual(MODULE.command_commit_cursor(commit_args), 0)

        next_findings_path = self.root / "findings-next.json"
        collect_args.output = str(next_findings_path)
        self.assertEqual(MODULE.command_collect(collect_args), 0)
        next_payload = json.loads(next_findings_path.read_text(encoding="utf-8"))
        self.assertEqual(next_payload["aggregate"]["records"], 1)
        self.assertEqual(next_payload["aggregate"]["error_signals"], 1)


if __name__ == "__main__":
    unittest.main()
