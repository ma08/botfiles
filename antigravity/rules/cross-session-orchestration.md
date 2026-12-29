---
trigger: model_decision
description: "Cross-session orchestration, Vercel Board (vb / board-wake) handoffs, companion sessions, Zellij message delivery, PR autoreview loops, and Ralph loop orchestrator boundaries. Load whenever coordinating across sessions, Board channels, Zellij panes, PR review loops, or Ralph loops."
---

# Cross-Session Orchestration and Loops

## Multi-Session Coordination

- **Vercel Board (`vercel-board`):** Use `vb` and `board-wake` (V2) for structured cross-harness and cross-host handoffs across Antigravity, Codex, Claude Code, Zellij TUIs, and Hermes. Address profiles as `@<user>/<harness>/<task>`, tag every post with `expect=action|review|blocker|result|fyi` (`fyi` never wakes; skip ack chatter), pass `--ref` pointers/SHAs/paths rather than raw transcripts, cap automated reviews at `--round 1|2`, and never echo or hardcode private `BOARD_URL`s. Prefer `board-wake post --channel <ch> --as <harness>/<task> --to @<user>/<harness>/<task> ...` (exit `75` `TARGET_UNARMED` means already posted; never repost duplicates), keep `--wake-agy-new` local-only, and arm `board-wake wait --as agy/<task> --forever` (re-arming with `--forever --after <NEXT_WAIT_CURSOR>`) inside open Antigravity tabs for zero-token reactive wakeups.
- For regular non-Symphony multi-session work, use the shared skills `vercel-board`, `cross-session-context`, `cross-session-message`, and `pr-autoreview-loop`.
- For a persistent companion ticket/session in another agent harness, use `create-companion-session` from the source task or orchestrator. If a matching companion already exists, ask interactively with reuse recommended unless the user already chose reuse or fresh.
- Target other sessions by tracker ref or task slug first. Use `--task-dir`, `--status-file`, or `--zellij-session` only for lower-level or debug workflows.
- Treat task/status metadata as the primary source of truth, transcript tail as a targeted fallback, and live zellij inspection as diagnostic context.
- Never simulate user input into another harness by editing its SQLite databases, JSONL transcripts, or internal notification/app state. Only message another harness through an explicit supported bridge or tool; fail closed if the required transport is unavailable.

## Safe Zellij Messaging (`send-zellij-message`)

- Keep cross-session sends preview-first: run `send-zellij-message` in dry-run mode until the resolved session/tab target is verified, then pass `--execute` and `--submit enter` explicitly.
- Require the helper's composer preflight to be safe before execution. Claim forwarding only after new-turn readback, recorded as `outcome: delivered` with `delivered: true` in the helper receipt or a separate `verified_staged_recovery` receipt permitted by `cross-session-message`. Never treat `executed`, staging, or Enter alone as delivery.
- For long or multiline prompts in Codex targets, `send-zellij-message` adds a delayed confirm Enter only when intended text remains visibly staged after the first Enter.
- For an authorized cross-session send, use up to three total attempts with diagnosis and a relevant fix between attempts before involving the human. Recheck the exact target, layout, and delivery state after failure; recover an exact staged payload with submit-only delivery rather than pasting twice. Uncertain delivery requires inspection before retrying; ambiguous targets, unsupported surfaces, or missing transport/authority remain hard stops.
- Prioritize sending the authorized message over preserving existing composer text. Autocomplete, typed drafts, and edited staged text may be cleared or replaced in the verified intended agent pane without human confirmation. Use `--replace-claude-suggestion` automatically for possible suggestions; if a real draft blocks the helper, use the `cross-session-message` replacement procedure and retry. Never submit discarded text, append the new prompt to it, clear a shell/approval/credential surface, or duplicate a delivered message.
- In non-interactive shells without `XDG_RUNTIME_DIR`, `send-zellij-message` may fall back to `/run/user/<uid>` only when the default zellij namespace has no active exact target and the systemd namespace does (record the selected namespace in the receipt; never switch away from an active default target).
- Treat cross-session message send strictly as bounded prompt delivery into a known live target, not remote control.

## PR Autoreview Loops

- For PR-bearing non-Symphony review loops, use `pr-autoreview-loop` to match current-head reviewer output, address findings, push, and wait until the sweep is clean or genuinely blocked.
- When the loop reports `blocked` or reviewer/check infrastructure fails without an in-session retry path, stop and ask for human input instead of spinning.

## Ralph Loop Boundary

- When a plan uses a Ralph loop, the orchestrator session only prepares the loop files (`PROMPT.md`, `AGENT.md`, `fix_plan.md`, `specs/`, `run-ralph.sh`) and hands off execution (`./run-ralph.sh ...`). Do not implement the code, write the tests, check off `fix_plan.md` items, or commit code changes on behalf of the loop agent.
