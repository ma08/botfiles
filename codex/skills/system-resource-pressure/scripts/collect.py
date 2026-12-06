#!/usr/bin/env python3
"""Print a bounded, read-only local resource sample as JSON."""

import argparse
import json
import os
from pathlib import Path
import platform
import re
import socket
import subprocess
import sys
import time


def command(*args):
    try:
        return subprocess.run(
            args, check=True, capture_output=True, text=True, errors="replace", timeout=10,
            env={**os.environ, "LC_ALL": "C"},
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None


def read(path):
    try:
        return Path(path).read_text()
    except OSError:
        return None


def fields(text, pattern):
    return {key: int(value) for key, value in re.findall(pattern, text or "", re.M)}


def rate(first, last, key, elapsed, scale=1):
    if key not in first or key not in last or last[key] < first[key]:
        return None
    return round((last[key] - first[key]) * scale / elapsed, 2)


def processes():
    rows = []
    for line in (command("ps", "-axo", "pid=,ppid=,uid=,rss=,pcpu=,comm=") or "").splitlines():
        parts = line.split(maxsplit=5)
        if len(parts) != 6:
            continue
        pid, parent, uid, rss, cpu, name = parts
        rows.append({
            "pid": int(pid), "parent_pid": int(parent), "uid": int(uid),
            "rss_mib": round(int(rss) / 1024, 2), "cpu_estimate_pct": float(cpu),
            "command": Path(name.strip("()")).name,
        })
    return {
        "by_rss": sorted(rows, key=lambda row: row["rss_mib"], reverse=True)[:10],
        "by_cpu_estimate": sorted(rows, key=lambda row: row["cpu_estimate_pct"], reverse=True)[:10],
    } if rows else None


def mac_sample(seconds):
    vm_pattern = r'^"?([^\n":]+)"?:\s+(\d+)\.'
    start = time.monotonic()
    first = fields(command("vm_stat"), vm_pattern)
    cpu = command("top", "-l", "2", "-s", str(seconds), "-n", "0")
    last = fields(command("vm_stat"), vm_pattern)
    elapsed = time.monotonic() - start
    cpu_rows = re.findall(r"CPU usage: (.+)", cpu or "")
    page_size = os.sysconf("SC_PAGE_SIZE")
    pages = last.get("Pages occupied by compressor")
    return {
        "sample_seconds": round(elapsed, 2),
        "memory_bytes": command("sysctl", "-n", "hw.memsize"),
        "pressure_level": command("sysctl", "-n", "kern.memorystatus_vm_pressure_level"),
        "compressed_mib": round(pages * page_size / 2**20, 2) if pages is not None else None,
        "swap_allocation": command("sysctl", "-n", "vm.swapusage"),
        "swap_in_mib_s": rate(first, last, "Swapins", elapsed, page_size / 2**20),
        "swap_out_mib_s": rate(first, last, "Swapouts", elapsed, page_size / 2**20),
        "cpu": cpu_rows[-1] if len(cpu_rows) >= 2 else None,
    }


def linux_cgroup():
    root = Path("/sys/fs/cgroup")
    group = next((line[3:] for line in (read("/proc/self/cgroup") or "").splitlines()
                  if line.startswith("0::")), None)
    if group is None:
        return None
    leaf = root / group.lstrip("/")
    if not leaf.is_dir():
        return None
    hierarchy = [node for node in (leaf, *leaf.parents) if node == root or root in node.parents]
    memory_limits = []
    cpu_limits = []
    for node in hierarchy:
        limit = (read(node / "memory.max") or "").strip()
        if limit.isdigit():
            memory_limits.append(int(limit))
        quota = (read(node / "cpu.max") or "").split()
        if len(quota) == 2 and all(value.isdigit() for value in quota) and int(quota[1]):
            cpu_limits.append(int(quota[0]) / int(quota[1]))
    usage = (read(leaf / "memory.current") or "").strip()
    stats = fields(read(leaf / "cpu.stat"), r"^(nr_throttled|throttled_usec) (\d+)$")
    return {
        "memory_limit_bytes": min(memory_limits, default=None),
        "memory_current_bytes": int(usage) if usage.isdigit() else None,
        "cpu_quota_logical_cores": min(cpu_limits, default=None),
        "cpu_affinity_logical_cores": len(os.sched_getaffinity(0)),
        "cpu_throttling_cumulative": stats or None,
    }


def linux_cpu():
    line = (read("/proc/stat") or "").splitlines()
    return list(map(int, line[0].split()[1:9])) if line and line[0].startswith("cpu ") else []


def linux_sample(seconds):
    vm_pattern = r"^(pswpin|pswpout) (\d+)$"
    start = time.monotonic()
    first = fields(read("/proc/vmstat"), vm_pattern)
    before_cpu = linux_cpu()
    time.sleep(seconds)
    last = fields(read("/proc/vmstat"), vm_pattern)
    after_cpu = linux_cpu()
    elapsed = time.monotonic() - start
    ticks = [b - a for a, b in zip(before_cpu, after_cpu)]
    total = sum(ticks)
    cpu = None
    if len(ticks) == 8 and total > 0 and min(ticks) >= 0:
        cpu = {key: round(100 * ticks[index] / total, 2)
               for key, index in (("idle_pct", 3), ("io_wait_pct", 4), ("steal_pct", 7))}
    mem = fields(read("/proc/meminfo"), r"^(MemTotal|MemAvailable|SwapTotal|SwapFree):\s+(\d+) kB$")
    page_size = os.sysconf("SC_PAGE_SIZE")
    return {
        "sample_seconds": round(elapsed, 2), "memory_kib": mem or None, "cpu": cpu,
        "swap_in_mib_s": rate(first, last, "pswpin", elapsed, page_size / 2**20),
        "swap_out_mib_s": rate(first, last, "pswpout", elapsed, page_size / 2**20),
        "psi": {name: read("/proc/pressure/" + name) for name in ("cpu", "memory", "io")},
        "cgroup_v2": linux_cgroup(),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=int, choices=range(1, 6), default=3)
    args = parser.parse_args()
    system = platform.system()
    sample = {"Darwin": mac_sample, "Linux": linux_sample}.get(system)
    result = {"host": socket.gethostname(), "os": system, "logical_cores": os.cpu_count()}
    if sample is None:
        result["error"] = "No collector for this operating system"
    else:
        result.update(sample(args.seconds))
        result["process_candidates"] = processes()
    print(json.dumps(result, indent=2))
    return 0 if sample else 2


if __name__ == "__main__":
    sys.exit(main())
