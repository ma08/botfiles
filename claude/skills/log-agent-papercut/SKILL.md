---
name: log-agent-papercut
description: Record durable coding-agent workflow friction in a private append-only local log. Use when Codex, Claude Code, or Antigravity encounters a repeated dead end, misleading instruction, broken helper, skill gap, privacy hazard, or other concrete papercut worth improving later. Do not use for every ordinary command error.
---

# Log Agent Papercut

Record one concise, sanitized event, then continue the current task.

## Decide whether to log

Log only durable friction that could improve an instruction, skill, tool, environment, or workflow. Good signals include repeated workarounds, a misleading documented path, a missing deterministic helper, or an avoidable privacy risk.

Do not log routine command errors, raw output, secrets, customer data, private messages, transcript excerpts, credentials, tokens, or personal identifiers. Never weaken the current task's safety boundary to gather evidence.

## Log the event

Use the public helper on `PATH`:

```bash
agent-maintenance log \
  --harness codex \
  --repository-classification private \
  --component "task-status metadata" \
  --category workflow \
  --severity minor \
  --summary "The metadata helper required an undocumented interpreter fallback"
```

Choose `codex`, `claude`, `antigravity`, or `other` for `--harness`. Use `minor`, `major`, or `blocker` for `--severity`. Add `--session-pointer` or `--evidence-pointer` only when the value is already safe and local.

The helper validates and redacts the event, fingerprints it deterministically, locks the log, deduplicates repeated fingerprints, and writes mode-0600 state under `~/.local/state/agent-maintenance/` by default.

## Handle rejection

If the helper rejects a summary, rewrite it more generically. Do not bypass validation or paste the sensitive value into another field. A logging failure must not block the active user task unless the papercut itself is a safety blocker.

Read [`references/event-contract.md`](references/event-contract.md) only when you need field definitions or state behavior.
