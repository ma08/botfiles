---
name: review-agent-maintenance
description: Collect and review privacy-safe agent maintenance signals from local Codex, Claude Code, and Antigravity JSONL sessions, explicit papercut logs, skill provenance, and instruction drift. Use for bounded baseline audits, incremental daily maintenance reports, or report-only scheduled review loops. Never apply proposed repository or tracker changes automatically.
---

# Review Agent Maintenance

Produce evidence-backed proposals from sanitized local signals. Keep raw transcripts on their source machine.

## Collect locally

Run one collector per harness (`codex`, `claude`, or `antigravity`) and source machine. For the initial baseline, use a 14-day lookback and cap representative parent sessions at 30 in aggregate. Exclude subagents and Antigravity `transcript_full.jsonl` duplicates by default, and include every explicit papercut log.

```bash
agent-maintenance collect \
  --harness codex \
  --transcript-root "<local-codex-session-root>" \
  --lookback-days 14 \
  --deep-review-limit 15 \
  --cursor-key codex-local \
  --output "<private-sanitized-findings.json>"
```

For Antigravity conversations, pass `~/.gemini/antigravity/brain` as `--transcript-root` with `--harness antigravity`.

After reviewing and accepting a collected packet, advance the cursor to the exact byte offsets recorded in that accepted packet (never rerun `collect --commit-cursor`, which would rescan live transcripts and skip records appended during review):

```bash
agent-maintenance commit-cursor \
  --cursor-key codex-local \
  --input "<private-sanitized-findings.json>"
```

Partial or failed collections are refused by `commit-cursor` so the prior cursor is preserved. Pass `--commit-cursor` directly to `collect` only when no post-collection review gate separates scanning from cursor advancement. Cross-machine calls may return only sanitized structured findings, aggregate metrics, and opaque source pointers.

## Inventory provenance

Run the deterministic inventory against the central manifest:

```bash
agent-maintenance provenance \
  --manifest ~/pro/botfiles/skill-upstreams.json \
  --skill-root ~/pro/botfiles/codex/skills
```

Treat missing entries as `unmanifested` (`license: unverified`) until reviewed and added to `skill-upstreams.json`. Never update an upstream skill automatically.

## Render the packet

Pass sanitized collector outputs and the local papercut log to `agent-maintenance report`. Keep the report private when it includes private repository classifications or local evidence pointers.

Every proposal must state its evidence pointer, confidence, ownership (`public botfiles`, `private project`, `machine-local`, or `dedicated ticket`), proposed change, validation plan, and rollback considerations.

## Enforce scheduled authority

Scheduled mode is report-and-propose only. It must not edit files, commit, push, create tickets, message tasks, or mutate instructions. Emit a truthful no-change, partial-run, or failure receipt every run.

Read [`references/review-contract.md`](references/review-contract.md) before installing or changing a schedule.
