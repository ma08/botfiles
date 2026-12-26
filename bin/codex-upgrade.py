#!/usr/bin/env python3
"""Coordinate explicit Codex CLI/daemon upgrades and verify the running version."""

from __future__ import annotations

import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys


class UpgradeError(RuntimeError):
    pass


def cli_path() -> str:
    # Retain the visible path, since native update replaces its symlink target.
    path = shutil.which("codex")
    if not path:
        raise UpgradeError("codex is not on PATH")
    return path


def captured(path: str, *args: str, timeout: int = 180) -> str:
    try:
        result = subprocess.run(
            [path, *args], capture_output=True, text=True, timeout=timeout
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise UpgradeError(f"codex {' '.join(args)}: {exc}") from exc
    if result.returncode:
        detail = (result.stderr or result.stdout).strip()[-1600:]
        raise UpgradeError(f"codex {' '.join(args)} failed ({result.returncode}): {detail}")
    return result.stdout


def cli_version(path: str) -> str:
    output = captured(path, "--version", timeout=20).strip()
    match = re.fullmatch(r"codex-cli (\S+)", output)
    if not match:
        raise UpgradeError(f"Unrecognized CLI version response: {output[:150]}")
    return match.group(1)


def release_order(version: str) -> tuple:
    match = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?(?:\+[^ ]+)?", version)
    if not match:
        raise UpgradeError(f"Cannot compare CLI release {version!r}")
    prerelease = match.group(4)
    parts = tuple((0, int(part)) if part.isdigit() else (1, part)
                  for part in (prerelease or "").split("."))
    return (*map(int, match.group(1, 2, 3)), prerelease is None, parts)


def daemon_status(path: str) -> dict:
    output = captured(path, "app-server", "daemon", "version", timeout=30)
    try:
        data = json.loads(output)
    except ValueError as exc:
        raise UpgradeError("Daemon version response was not valid JSON") from exc
    if not isinstance(data, dict):
        raise UpgradeError("Daemon version response was not a JSON object")
    return data


def matching(version: str, data: dict) -> bool:
    return (
        data.get("status") == "running"
        and data.get("backend") == "pid"
        and data.get("cliVersion") == version
        and data.get("managedCodexVersion") == version
        and data.get("appServerVersion") == version
    )


def show_status(version: str, data: dict) -> None:
    print(f"CLI: {version}")
    print(f"Managed daemon: {data.get('managedCodexVersion') or 'not installed'}")
    print(f"Running daemon: {data.get('appServerVersion') or 'not running'}")


def synchronize(path: str) -> None:
    status = daemon_status(path)
    # Initial start selects a complete package; update --from-cli requires one.
    if not status.get("managedCodexVersion"):
        captured(path, "app-server", "daemon", "start")
    captured(path, "app-server", "daemon", "update", "--from-cli", "--yes")
    # update restarts an existing managed daemon but leaves a stopped one stopped.
    captured(path, "app-server", "daemon", "start")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Update Codex CLI and managed daemon together; active daemon turns may be interrupted."
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="Read versions only; fail if they differ")
    mode.add_argument("--dry-run", action="store_true", help="Read versions and print planned commands")
    mode.add_argument("--sync-daemon", action="store_true", help="Synchronize to the installed CLI without upgrading it")
    args = parser.parse_args(argv)
    stage = "preflight"
    try:
        path = cli_path()
        version = cli_version(path)
        status = daemon_status(path)
        if args.check or args.dry_run:
            show_status(version, status)
            if args.dry_run:
                print("Plan: codex update; re-resolve CLI; daemon start if needed;")
                print("      codex app-server daemon update --from-cli --yes;")
                print("      codex app-server daemon start; verify all versions.")
                print("Synchronization will select this CLI package and pause independent daemon updates until the next explicit upgrade.")
                return 0
            if not matching(version, status):
                raise UpgradeError("CLI, installed daemon and running daemon do not match")
            print("All versions match.")
            return 0

        if status.get("appServerVersion") and not status.get("backend"):
            raise UpgradeError("An unmanaged app-server owns the socket; repair its lifecycle before upgrading")

        home = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")).expanduser()
        home.mkdir(parents=True, exist_ok=True)
        # The lock is held by Python only and released by the OS on any exit.
        with (home / "codex-upgrade.lock").open("a", encoding="utf-8") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise UpgradeError("Another codex-upgrade is already running") from exc
            if not args.sync_daemon:
                stage = "CLI update"
                before_version = version
                before_order = release_order(before_version)
                print("Updating CLI using its native installation method...", flush=True)
                result = subprocess.run([path, "update"], timeout=900)
                if result.returncode:
                    raise UpgradeError(f"CLI update failed ({result.returncode}); daemon synchronization was not attempted")
                path = cli_path()
                version = cli_version(path)
                if release_order(version) < before_order:
                    raise UpgradeError(f"Native updater selected older CLI {version} (previously {before_version}); refusing to downgrade the daemon. Inspect the CLI installation before retrying.")
            stage = "daemon synchronization"
            print(f"Synchronizing managed daemon to CLI {version} (active turns may stop)...", flush=True)
            synchronize(path)
            stage = "final verification"
            version = cli_version(path)
            status = daemon_status(path)
            show_status(version, status)
            if not matching(version, status):
                raise UpgradeError("Version mismatch after synchronization; upgrade is incomplete")
            print("Upgrade verified. CLI, installed daemon and running daemon match.")
        return 0
    except (UpgradeError, OSError, subprocess.TimeoutExpired) as exc:
        print(f"codex-upgrade failed during {stage}: {exc}", file=sys.stderr)
        if stage in {"daemon synchronization", "final verification"}:
            print("The CLI may already be updated. Inspect `codex app-server daemon version`; retry `codex-upgrade --sync-daemon` after resolving the failure.", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("codex-upgrade interrupted; inspect `codex app-server daemon version` before retrying.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
