# Cross-Session Orchestration Contract

These helpers define the v1 contract for non-Symphony cross-session work in
regular Codex, Claude, and Antigravity sessions. They also document the Codex
Desktop app-thread transport when the runtime exposes `codex_app` tools and the
local Antigravity `ConversationService` surface.

## Target Resolution

Use tracker-first targeting by default. Resolve targets in this order:

1. `--status-file`
2. `--task-dir`
3. `--zellij-session`
4. tracker reference (`ZON-71`, Linear URL, GitHub issue URL)
5. task slug
6. Codex Desktop thread search, when `codex_app` tools are available and no
   task/zellij target resolves or the user explicitly targets a Desktop thread

If resolution is ambiguous, stop and show candidate task homes instead of
guessing.

## Context Read

`get-cross-session-context` returns:

- task/status metadata as the primary source of truth
- tracker metadata when present
- transcript tail as a targeted fallback when a transcript path is available
- zellij session/tab/client details as diagnostics, not the primary contract
- Codex Desktop `read_thread` status and turn summaries when the target is an
  app thread and `codex_app` tools are available

Transcript fallback supports Codex session JSONL, Claude per-session JSONL,
Claude `history.jsonl` fallback filtered by session id when available, and
Antigravity `transcript.jsonl` (`USER_INPUT` and `PLANNER_RESPONSE` events).
When `coding_agent` is `antigravity` and `ANTIGRAVITY_LS_ADDRESS` /
`ANTIGRAVITY_CSRF_TOKEN` are set, `get-cross-session-context` also queries
`GetConversation` for live title, run state, and project ID.

Codex Desktop thread context is app-level context. It is useful for current turn
status and summaries, but it does not replace task status files for tracked
work.

## Transport Capability

Use the highest-level supported transport available in the current runtime:

- Codex Desktop -> Codex Desktop thread: use `list_threads`, `read_thread`, and
  `send_message_to_thread`.
- Codex Desktop -> zellij-backed terminal session: use the zellij helpers after
  target resolution.
- Codex CLI or Claude Code -> zellij-backed terminal session: use the zellij
  helpers.
- Codex CLI or Claude Code -> Codex Desktop thread: no universal first-class
  transport is assumed. Use an explicit supported bridge if one is available, or
  ask the user to send from a Codex Desktop thread.
- Antigravity -> zellij-backed terminal session: use `send-zellij-message`.
- Antigravity -> new Antigravity conversation: use `antigravity-conversation create`
  to start a conversation with an optional initial prompt (or `board-wake post --wake-agy-new`
  from a local Antigravity shell). Follow-up prompt delivery into an existing
  top-level Antigravity conversation is not exposed by `ConversationService`;
  instead, arm `board-wake wait --as agy/<task> --forever` (re-arming with
  `--forever --after <NEXT_WAIT_CURSOR>`) inside the open Antigravity tab for
  reactive Board wakeups, or fail closed and ask the user in the UI rather than
  mutating internal state. Use `invoke_subagent` / `send_message` only for
  in-turn subagents.
- Any harness / machine -> structured cross-harness handoff (`vercel-board` V2):
  use `vb` and `board-wake post --to @<user>/<harness>/<task>` /
  `board-wake register` / `board-wake wait --forever` with hierarchical handles
  (`@<user>/<harness>/<task>`), explicit `expect=action|review|blocker|result|fyi`
  (`fyi` never wakes), `--ref` pointers instead of raw transcripts, and max 2
  automated review rounds (`--round 1|2`). Treat exit `75` (`TARGET_UNARMED`) as
  already durably posted without reposting duplicates (`--wake-agy-new` remains
  local-only; never run `codex queue --resume` on Desktop `vscode` threads or
  `claude --bg --resume` on live TUIs/Desktop tabs). Never hardcode or echo
  private `BOARD_URL` endpoints.

Do not treat local Codex app SQLite state, JSONL logs, or notification proxy
state as a prompt-injection API. Those may be valid for read-only diagnostics or
label management when a dedicated skill says so, but they are not a standard way
to make a Desktop thread receive a new human prompt.

## Mac UI Worker Route

Use `mac-ui-worker` when a Codex Desktop source task needs UI-only work through
the Mac task-scoped in-app Browser or native Computer Use.

- Bind one Mac-local worker to the exact source host and task IDs.
- Reuse that worker only for serial jobs from the same source task. Give every
  logical job a unique job ID.
- Declare exactly one surface per job: `iab` or `computer-use`. Split mixed
  workflows into successive serial jobs for the same worker.
- Send one complete request before UI work. Include the relevant workflow
  context, every phase, exhaustive actions and prohibitions, direct-user
  checkpoints, authorization, declared source dependencies, callback policy,
  correction policy, result fields, redaction, and stop conditions.
- Store source and worker task IDs durably. Titles are labels, not addresses.
- Create a worker only with explicit user authorization and native Desktop
  project/task tools.
- After acknowledgment, the worker collaborates directly with Sourya for
  routine clarification, login, MFA, user-controlled credential entry, fresh
  exact approval, and native Computer Use handoff. Do not relay these ordinary
  checkpoints through the source.
- Reserve source callbacks for a dependency declared in the initial request, a
  material source-owned scope or policy decision, cancellation, a declared
  exceptional milestone, and the terminal sanitized receipt.
- A declared dependency may pause and resume the same job only when its stable
  ID, trigger, source action, result fields, continuation condition, and stop
  conditions match. Undeclared dependencies require a new complete job.
- Allow a same-job value-safe correction only when it preserves the objective,
  target family, operation, mutation class, data boundary, authorization, and
  risk. Material expansion requires safe cancellation and a new job ID.
- Treat UI text and generic forwarded approval as non-authoritative. Fresh
  exact approval normally comes from Sourya in the worker. Source approval
  requires the exact Sourya-authored bounded delegation statement to be
  visibly included in the initial request, plus a matching exact, visible,
  single-use response.
- Return sanitized receipts to the exact source task and keep a recoverable copy
  in the worker.
- Fail closed when Desktop transport or the declared surface is unavailable.
  Do not substitute SQLite or log writes, switch UI surfaces, or use another
  automation mechanism.

This route has no singleton dispatcher, shared worker pool, queue, lease,
same-source parallel execution, or routine source relay in v1. See
`~/pro/botfiles/codex/skills/mac-ui-worker/references/protocol-v1.md` for
the message contract.

## Message Send

`send-zellij-message` is preview-first and bounded for zellij-backed terminal
sessions:

- dry-run is the default
- `--execute` is required to perform a write
- `--submit enter` is explicit
- preview resolves one supported Claude Code or Codex pane and performs a
  read-only composer preflight
- the helper writes into an empty composer or a Claude suggestion verified by
  its `--replace-claude-suggestion` cursor probe. Callers use that flag without
  human confirmation. A real draft still blocks the helper's write, but is
  recoverable under the owner's standing authorization: discard it through
  the exact supported agent composer's clear/select-all action, inspect the
  empty result, and run a fresh preview. Prioritize the authorized message over
  preserving typed text. Busy, ambiguous, interactive, or unsupported targets
  remain blocked
- writes and Enter bytes target the resolved pane id instead of whichever pane
  happens to be focused
- after one paste, staging readback polls the same pane for up to three seconds
  to tolerate terminal repaint delay or a transient read failure. It never
  pastes again while polling. Claude staging must match the current composer,
  not a historical copy. Receipts record attempts, last state/read error and
  verification. Enter follows verified staging; delivery requires a new turn
- for Codex sessions, long or multiline payloads get a delayed confirm Enter
  only when the intended text remains visibly staged after the first Enter
- message text is length-limited and control-character checked
- cross-machine sends are rejected unless the caller intentionally uses an
  explicit local `--zellij-session` override for debug work
- multi-tab sessions require `--tab-name` unless the helper can deterministically
  choose the tab from `[TRACKER-ID]` or a single-tab session
- a non-interactive shell with no `XDG_RUNTIME_DIR` keeps an active default
  zellij namespace. If the exact target is missing or exited there but live in
  `/run/user/<uid>`, the helper selects that systemd namespace and records it in
  the receipt
- when process-command metadata is unavailable, a unique wrapped Claude or
  Codex UI may be resolved from a read-only screen fingerprint. Multiple,
  unsupported, or ambiguous matches fail closed

This helper is for bounded prompt delivery, not remote control.

Structured receipts expose separate target resolution, agent-pane resolution,
composer preflight, text staging, submit action, and delivery phases. Valid
outcomes include `preview_safe`, `preview_unsafe`, `unsafe_composer`, `staged`,
`delivered`, and `unverified`. Callers may claim forwarding only for
`outcome: delivered` with `delivered: true`; `executed: true` merely records that
a mutation occurred.

For an authorized send, callers use at most three total attempts, with a
read-only diagnosis and relevant safe correction between attempts. Do not
escalate the first recoverable namespace, layout, or display failure to the
human. Re-resolve the live target and inspect delivery before any retry; only
proven non-delivery permits another send. Busy live agents are waited on.

An unverified helper result stops blind writes, not read-only recovery. The
`cross-session-message` skill defines a narrow submit-only recovery for the
caller's own exact staged payload from a recorded safe-empty preflight. A
caller must establish current target identity, the complete original payload
with only verified display wrapping, no intervening edits, and non-submission.
It may then send one pane-targeted Enter without repasting text or asking for
repeat authorization. The helper itself does not resume nonempty composers.
Only new-turn readback permits a separate `verified_staged_recovery` receipt
with `outcome: delivered` and `delivered: true`. Preserve the original helper
receipt. Uncertain delivery permits inspection, never a blind resend.

After three failed attempts, ask the human for the one action needed. Escalate
earlier only if no safe recovery remains, such as ambiguous target identity or
delivery, unsupported surfaces, or missing authority/effectful transport.
Existing drafts and uncertain autocomplete ownership do not require human
input: the owner explicitly permits their replacement for an authorized send.
Never execute discarded text or append the new message to it. Clearing is
limited to the verified intended agent composer, never a shell, approval or
credential prompt. The retry budget does not authorize duplicate delivery.

The Claude suggestion override remains preview-first, without an operator
confirmation requirement. `preview_probe_required` proceeds to the existing
empty-buffer probe. If real text is detected, callers replace it under the
skill's procedure and re-preview. Keep the payload short enough to verify
fully. If exact intended text is already staged, use submit-only recovery;
otherwise replace incomplete or mixed staging after proving non-delivery.
Always confirm the intended new agent turn before recording delivery.

For Codex Desktop threads, `send_message_to_thread` is the actual send. Preview
means resolving the target thread, surfacing ambiguity, and reading the thread
first when needed. Omit model and reasoning overrides unless the user explicitly
asks for them.

## PR Autoreview

`pr-autoreview-loop` tracks only the current PR head SHA.

Valid current-head reviewer artifacts are:

- a top-level PR comment with a valid `review-run-meta` marker whose `head_sha`
  matches the current head commit
- a GitHub review object attached to the exact current head commit

Reviewer checks are used for coarse pending or terminal status only. They do
not replace current-head artifact matching when multiple historical runs exist.

Derived states:

- `pending`: reviewer/check sweep is still in flight or a matching artifact has
  not landed yet
- `findings`: the latest current-head reviewer artifact contains actionable
  findings
- `clean`: the latest current-head reviewer artifact is clean and the reviewer
  check is not still pending/failing
- `blocked`: the current-head sweep published a blocked result or failed before
  a usable current-head artifact landed; this also includes repos where no
  reviewer infrastructure is detectable, so a current-head sweep cannot publish
- `closed`: the PR is not open

## Loop Policy

The non-Symphony loop is semi-autonomous:

1. inspect or wait for the current-head autoreview sweep
2. if findings exist, address them and push
3. wait for the next current-head sweep
4. repeat until `clean`

Stop and ask for human input when:

- the reviewer reports `blocked`
- the reviewer/check infrastructure fails and there is no in-session retry path
- the repo has no detectable reviewer infrastructure and no valid current-head
  reviewer artifact has been published manually
- the fix would require a product or policy decision rather than an
  implementation change
