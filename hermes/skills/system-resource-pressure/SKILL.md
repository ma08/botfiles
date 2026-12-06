---
name: system-resource-pressure
description: Diagnose high memory pressure, RAM, swap, CPU, or sluggishness on macOS and Linux. Collect a short read-only baseline, rank ways to improve responsiveness, and verify the effect of any approved intervention.
---

# System Resource Pressure

Run `python3 scripts/collect.py` from this skill directory on the affected host. Report the host, OS, and sampling window. A remote chat can be running on a different machine from the laggy desktop. Resolve that distinction before sampling. Use an existing approved connection for remote checks. Never install tooling just to collect a baseline. If Python or a metric is unavailable, use native read-only tools and identify the gap.

## Interpret the sample

- **macOS:** Use the OS pressure level, compressor footprint, and swap I/O deltas together. Swap used measures allocated space and can stay elevated after recovery. Compare CPU idle across samples. A large idle process footprint is a candidate to investigate, not proof of a leak.
- **Linux:** Use available memory, memory PSI and swap rates together. Use CPU idle, I/O wait and CPU/I/O PSI to distinguish compute saturation from tasks waiting on storage. Check effective CPU and memory limits before attributing host-level headroom to a container. A missing PSI counter is unknown. A worker deliberately using its allocation can be healthy.
- Use the process lists to locate candidates and verify PID, owner, parent, role and live work before proposing a change. Process CPU estimates are historical or tool-dependent. Resident memory can include shared pages, so do not sum RSS as unique RAM. For a GPU workload, optionally run a bounded local `nvidia-smi` query to distinguish device memory from host RAM.
- Collect twice if pressure is changing quickly, and avoid heavy scans on a struggling host. Prefer targeted process metadata over full arguments or environments.

## Propose and verify

Lead with the bottleneck, supporting measurements, and up to three options ranked by benefit and interruption. Give the exact app, job or unit, what might be interrupted, and how to recover. If pressure is normal, explain what was measured and avoid cleanup for its own sake.

On a Mac, a graceful quit of one confirmed idle app is a useful first test. Save browser drafts and session state first. On a shared VM, check job ownership, checkpoints, notebooks, containers, and reservations. Prefer workload-native throttling, queuing, or a graceful stop of a confirmed restartable job. Treat production, remote access, session managers, and other users' workloads as protected.

Run diagnostics and propose actions automatically when invoked. Get the user's authorization for the exact disruptive action unless already given. Do not force-kill, reboot, purge caches, disable swap, or restart shared services as incidental cleanup. Stop at prompts about unsaved work or if the target changed. After the chosen action, repeat the same sample after settling and report pressure, swap activity, and CPU before and after. Escalate only if the evidence warrants it.
