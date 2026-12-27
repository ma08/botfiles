---
name: message-developer
description: Send contextual WhatsApp messages to the developer during monitoring, blockers, milestones, or explicit questions. Use proactively when the developer may be away.
---

# Message Developer Skill

Send proactive WhatsApp self-notifications to the developer's own preconfigured `NOTIFY_PHONE_NUMBER` (`~/pro/botfiles/secrets/local/claude-hooks.rc`) from Codex, Claude Code, or Antigravity when the developer is away from the terminal during long-running autonomous work.

## Scope and Outbound-Draft Boundary

- This helper sends strictly to the developer's own configured `NOTIFY_PHONE_NUMBER` (the same owner self-notification channel used by automatic turn-complete and question hooks). It never accepts an external recipient, phone number, email, or shared thread target.
- Messages written on the human's behalf or addressed to any other person, collaborator, portal, social feed, or shared GitHub/Linear thread remain strictly governed by `Outbound Messages: Draft First` and must never be sent without explicit draft approval in chat.

## When to Use

- Monitoring completion: a long-running background process finishes or fails
- Blocker discovered: human intervention is needed (auth, secrets, permissions, approvals)
- Milestone reached: meaningful progress in a multi-step autonomous task
- Error pattern: repeated failures that are not self-recoverable
- Decision needed: the agent needs a clear choice before a high-impact action while autonomous work is running
- Session ending with pending work: important pending state the developer should know immediately

## When NOT to Use

- Routine progress chatter (persist routine updates in `status.md` instead)
- Every iteration of a monitoring or polling loop (notify only on state changes or significant events)
- Active back-and-forth conversation where the developer is already present in chat (normal turn-complete and question hooks handle this)
- Non-actionable messages without clear task context or an explicit ask

## How to Invoke

From any harness (Codex, Claude Code, or Antigravity), prefer the shared sender wrapper:

```bash
# Simple message
~/pro/botfiles/codex/hooks/run-codex-send.sh "Ralph loop complete: 12/12 tasks passed."

# With a category/title
~/pro/botfiles/codex/hooks/run-codex-send.sh --title "BLOCKER" "Need AWS prod role to continue deploy validation."

# Notify about an unattended decision blocker (ask in the active harness chat first!)
~/pro/botfiles/codex/hooks/run-codex-send.sh --title "QUESTION" "ZON-493 blocked on migration choice; options posted in chat."

# Pipe from stdin
echo "Integration tests failed on macOS only; Linux is green." | \
  ~/pro/botfiles/codex/hooks/run-codex-send.sh --title "Error Alert"
```

Inside Claude Code, the symlinked hook entrypoint accepts the same flags:

```bash
cd ~/.claude/hooks && uv run python send.py --title "Monitoring Complete" "Ralph finished 12/12 tasks, all tiers passed"
```

## Unattended Decision Blocker Pattern

When autonomous work hits a decision that requires developer input:

1. **Ask in the active harness chat first** using `ask_question`, `request_user_input`, or `AskUserQuestion` (or plain chat when no interactive widget exists). In interactive sessions, the harness hook automatically notifies the developer, so do not send a duplicate manual WhatsApp ping.
2. Only during an **unattended background/autonomous run** where the developer is away and no automatic question hook fired, send one concise owner self-notification to `NOTIFY_PHONE_NUMBER` summarizing the blocker and pointing back to the chat/task.
3. Continue only with safe, reversible work while waiting. Never treat an unanswered WhatsApp ping as approval for a high-risk action or external outbound message.
4. Record the pending question and outcome in `status.md`.

## Message Guidelines

- Keep messages short (target under 500 characters for phone readability)
- Lead with the status or action needed
- Include task/tracker and project context
- For blockers, state the exact input or approval needed to unblock
- For milestones, summarize the verified result and next immediate step

## Proactive Monitoring Pattern

When monitoring a long-running process:

1. Check status at bounded intervals.
2. Send WhatsApp notifications only on meaningful state changes, completions, failures, or blockers.
3. Persist durable details in `status.md` (WhatsApp notifications are ephemeral).

## Infrastructure

This skill shares the `botfiles` WhatsApp notification stack across harnesses:

- Shared sender wrapper: `~/pro/botfiles/codex/hooks/run-codex-send.sh` (`~/pro/botfiles/codex/hooks/send.py`)
- Claude Code sender CLI: `~/.claude/hooks/send.py` (`~/pro/botfiles/claude/hooks/whatsapp.py`)
- Shared notification utility: `~/pro/botfiles/utils/notify_utils.py`
- Turn-complete hooks: `~/pro/botfiles/codex/hooks/run-codex-notify.sh`, `~/.claude/hooks/`, and `~/pro/botfiles/antigravity/hooks/run-antigravity-notify.sh`
- Secrets config: `~/pro/botfiles/secrets/local/claude-hooks.rc` (`WHATSAPP_ENABLED`, `WHATSAPP_TOKEN`, `PHONE_NUMBER_ID`, `NOTIFY_PHONE_NUMBER`, `SYSTEM_NAME`)
- Python environment: `uv` project at `~/pro/botfiles/claude/hooks`
