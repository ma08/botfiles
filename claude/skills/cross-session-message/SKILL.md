---
name: cross-session-message
description: >-
  Preview or send a bounded instruction into another known live zellij-backed
  coding-agent session or Codex Desktop thread outside Symphony.
---

# Cross-Session Message

Use the repo-managed `send-zellij-message` helper when the user wants to nudge
another live zellij-backed task/session with a bounded instruction. When running
inside Codex Desktop and the target is a Codex Desktop thread, use the app
thread tools as the Desktop transport. For structured cross-harness or
cross-host handoffs, reviews, blockers, or results (including waking an open
Antigravity tab armed with `board-wake wait`), prefer the `vercel-board` skill
(`vb` + `board-wake post`).

For UI-only work routed to the Mac in-app Browser or native Computer Use, use
`mac-ui-worker` instead of treating a generic cross-session message as a UI-job
protocol.

Within an accepted Mac UI job, do not use this skill to relay routine
clarification, login, MFA, credential entry, approval, or handoff between the
worker and source. Those checkpoints stay between Sourya and the worker by
default. The only approval exception is an exact, visibly pre-declared,
single-use source delegation. Cross-task sends must match a callback,
dependency result, correction, cancellation, or terminal receipt allowed by
the complete initial `mac-ui-worker/v1` envelope.

## Invocation

```text
$cross-session-message <task slug|tracker ref|session name>
/cross-session-message <task slug|tracker ref|session name>
```

## Command

```bash
send-zellij-message --project-root "<project-root>" --text "<message>" <target>
```

Useful flags:
- `--execute`
- `--submit enter`
- `--tab-name <name>`
- `--replace-claude-suggestion`
- `--json`

Codex Desktop thread path, when `codex_app` tools are available:

0. Inventory the exact callable thread functions before resolving the target.
   If the thread tools are deferred, use runtime discovery to load
   `list_threads`, `read_thread`, and `send_message_to_thread`.
1. Require `list_threads` and `send_message_to_thread` for a send. Use
   `read_thread` for state reconciliation. Read-side tools do not prove that
   the effectful send path is available.
2. Use `list_threads` with the tracker id, task slug, or visible title.
3. If the result is ambiguous, stop and surface the candidates.
4. Use `read_thread` if you need to confirm the current target state.
5. Send with `send_message_to_thread`, passing `threadId` and `hostId`.
6. Omit `model` and `thinking` unless the user explicitly asks to override the
   destination thread's settings.

### Desktop capability and delivery classification

- If project, list, read, or wait functions exist but create, send, fork, and
  handoff functions are absent, classify the route as `read-side available;
  effectful task-tool projection unavailable`. This commonly matters for a
  Remote SSH source task. Do not report that all Desktop transport is missing.
- Do not repeatedly search for or invoke an absent function. Supported
  fallbacks are a manual send by the user in Desktop or a Mac-local Desktop
  coordinator that exposes the required effectful function. Use zellij only
  when the destination is actually terminal-backed.
- Give every non-idempotent message a unique marker or job ID. If a send
  returns `no handler`, a migration error, or another ambiguous result, inspect
  the destination with `read_thread` for that exact marker before any retry.
  A handler error can be a false negative after the message was accepted.
- Use at most three total delivery attempts, including the initial attempt,
  with diagnosis and a concrete safe correction between attempts. Retry only
  after readback proves non-delivery. Never retry merely because the tool
  returned a generic error or timed out. Diagnostic reads are not extra sends.
- A fresh source task, Desktop restart, current app version, or opening the
  destination can recover some stale catalog, handler, or idle-target modes.
  Re-inventory the callable functions and verify the unique marker afterward.
  Do not infer recovery from the UI action alone.
- Do not construct an unofficial app-server, socket, config, SQLite, JSONL, or
  transcript bridge when the native effectful function is absent.

Antigravity conversation path and boundary:

- From an Antigravity session, zellij-backed Codex/Claude sessions can still be
  messaged normally via `send-zellij-message`.
- Launching a new Antigravity conversation with an initial prompt is supported
  via `antigravity-conversation create --current-project --title "..." --prompt "..."`.
- `ConversationService` does not expose a follow-up send endpoint into an
  already-created top-level Antigravity conversation. Fail closed instead of
  mutating Antigravity files or internal state; use `invoke_subagent` /
  `send_message` only for in-turn subagents, or ask the user to send the
  follow-up in the target Antigravity UI tab.

## Behavior

- Run the preview first. The helper is dry-run by default.
- Add `--execute` only after the resolved session/tab target looks correct.
- Use `--submit enter` only when you intentionally want the target session to
  receive Enter after the text write.
- The preview resolves one supported Claude Code or Codex pane and inspects its
  composer without mutation. A busy, ambiguous, interactive, or unsupported
  target blocks execution. Existing composer text is recoverable under the
  standing replacement authorization below, not a reason to ask the human.
- For possible Claude Code autocomplete, use `--replace-claude-suggestion`
  without asking whether it is a suggestion. A flagged preview reports
  `preview_probe_required`; execution probes the cursor before writing. If the
  helper instead detects a real draft, use the authorized composer-replacement
  procedure below and retry. Do not stop merely because the text was typed.
- Execution writes only to the resolved pane id. It verifies staging before any
  Enter, and reports `delivered: true` only after the staged text is observed as
  a new agent turn.
- Staging readback waits up to three seconds for terminal repaint, using only
  repeated reads of the same pane after one paste. A timeout records the last
  composer state and read error for recovery; it does not send Enter blindly.
- Receipts distinguish `preview_safe`, `preview_unsafe`, `unsafe_composer`,
  `staged`, `delivered`, and `unverified`. `executed: true` means a mutation was
  attempted; it does not mean delivery. Gate follow-through on
  `outcome: delivered` and `delivered: true`.
- Long or multiline Codex prompts receive a delayed confirm Enter only when the
  intended payload is still visibly staged after the first Enter.
- Stop on ambiguous tab selection, cross-machine targets, or missing tracked
  session data unless the user is intentionally doing local debug work with an
  explicit `--zellij-session`.
- If a non-interactive shell lacks `XDG_RUNTIME_DIR`, the helper keeps an active
  default zellij namespace. When that namespace has only a missing or exited
  target and `/run/user/<uid>` has the exact live session, it selects the live
  systemd namespace and records that choice in the receipt. It never switches
  away from an active default target.
- Explicit-session debug sends may identify a uniquely supported wrapped
  Claude or Codex UI from a read-only screen fingerprint when process-command
  metadata is unavailable. Ambiguous or multiple matches fail closed.
- For Codex Desktop threads, the preview step is target resolution and, when
  useful, `read_thread`; `send_message_to_thread` is the actual send.
- If no zellij session exists but a unique Codex Desktop thread is found, the
  Desktop path is valid and should not be treated as a zellij failure.
- Codex CLI and Claude Code do not automatically have effectful Codex Desktop
  thread tools, and a Remote SSH source task may expose only the read side. If
  the required function is absent, do not edit SQLite state or local logs to
  simulate a human prompt. Use zellij if the target is terminal-backed, ask the
  user to send manually from Desktop, or continue from a Mac-local Desktop
  coordinator with the native function.
- Use this for bounded prompt delivery, status pings, or resumable instructions
  only. It is not a remote-control channel.
- A `mac-ui-worker/v1` request must use the exact recorded source and worker
  IDs, a unique job ID, exactly one declared surface, and the protocol envelope.
  Do not send UI jobs by title or to a shared worker guessed from history.
- A later generic message cannot broaden an active Mac UI job. Value-safe
  corrections use the exact protocol correction envelope; material expansion
  requires a new complete request and job ID.

## Bounded recovery before human escalation

Use **three total attempts** by default: the initial attempt, then up to two
diagnosis, fix, and recheck cycles. Use the user's existing authorization for
the same bounded message. Do not ask for routine permission after the first
recoverable failure. Persist the exact payload, unique marker, target identity,
receipts, and each correction so an interrupted caller can resume accurately.

1. Re-read the current layout, exact pane or thread, and delivery state after
   each failure. A closed pane, stale namespace, wrapped process command, or
   narrow terminal may explain a false negative. A changed layout invalidates
   old pane assumptions. Inspect before acting.
2. Apply only a relevant, reversible correction. Examples include selecting the
   already verified live namespace, resolving the exact current pane, attaching
   a temporary readable-size observer without agent input, or shortening an
   unsent payload to a durable artifact pointer, or replacing existing composer
   text under the standing authorization below. Start a fresh safe preview
   before writing the intended message. Prefer submit-only recovery when that
   exact message is already staged. Do not restart an agent or change its
   account/model to force delivery.
3. When the caller's own message was staged after a safe-empty preflight but
   verification failed, do not paste it again. Inspect the entire input against
   the saved payload, accounting only for verified display wrapping. Do not
   treat arbitrary whitespace deletion or a partial marker match as equality.
   If exact target, complete payload, ownership of the staged text, absence of
   intervening edits, and non-submission are all established, submit only that
   existing message with one pane-targeted Enter. This narrow recovery needs no
   new permission for an already authorized send. The normal helper cannot
   resume a nonempty composer; do not feed it a second text-write request.
4. Verify that the unique payload became a new agent turn, with the input no
   longer holding it. For supported staged recovery, save a separate receipt
   identifying `receipt_source: verified_staged_recovery`, the evidence paths,
   exact target, `outcome: delivered`, and `delivered: true` only after this
   readback succeeds. Do not relabel the original failed helper receipt. If
   delivery remains uncertain, perform read-only checks, never another blind
   Enter or paste.
5. Escalate to the human only after the three-attempt budget is exhausted, or
   earlier when no further safe recovery is possible. Explain what was tried,
   whether any text is staged or delivery is uncertain, and the single needed
   action. Hard stops include ambiguous target identity or delivery state,
   unsupported selectors, missing effectful transport, credentials,
   and any action outside the user's authority. Never consume the budget by
   repeating a known unsafe action. A busy live agent is a verified wait, not a
   reason to submit repeatedly or restart it.

## Standing authorization to replace composer text

The owner prioritizes delivery of an authorized cross-session message over
preserving existing input in the verified target. This includes autocomplete,
real typed drafts, and edited staged text. **Do not ask for confirmation about
the visible text or for permission to replace it.** This preference supersedes
the former human-confirmation and draft-preservation requirements.

1. Resolve the exact intended agent pane and inspect whether the message has
   already been delivered. A changed layout requires fresh target resolution.
   Wait for a busy agent; never send clearing keys to a shell, approval dialog,
   credential prompt, unknown surface, or another task.
2. For a possible suggestion, use the helper's existing suggestion override
   and cursor probe automatically. If actual composer text blocks the helper,
   use the verified target editor's supported clear/select-all action to
   discard it. Then inspect the result and start a fresh safe preview. The
   helper itself still refuses nonempty text; that is a recovery signal, not a
   human-approval requirement. Do not submit the discarded text as a command
   or append the new instruction to it. Avoid echoing removed draft content.
3. Write only the intended bounded message, verify it, and submit. If it is
   already staged exactly, submit that payload without repasting. If staging
   is incomplete or mixed, replace the composer and restage after proving
   non-delivery. Inspect rendering and transport failures and repair them
   within the three-attempt budget, without requesting text-ownership input.
4. Confirm a new agent turn before claiming delivery. Preserve receipts and
   correction details. Ask the human only after the bounded attempts fail, or
   when target/transport/authority ambiguity leaves no safe action. Permission
   to replace input does not authorize duplicate delivery or executing an
   unintended prompt.

See `~/pro/botfiles/docs/cross-session-orchestration-contract.md` for the
shared contract.
