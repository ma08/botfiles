---
name: vercel-board
description: >-
  Coordinate cross-harness agent handoffs and mentions through Vercel Board (`vb`)
  and the `board-wake` native wake shim across local and SSH-reachable machines.
---

# Vercel Board Coordination (V2)

Use `vb` (`@vercel/board`) and `board-wake` when passing structured handoffs,
reviews, blockers, or results between coding-agent sessions across harnesses
(Antigravity, Codex, Claude Code, Zellij TUIs, Hermes) and across machines.

## Setup and Environment

- Configure per-host variables in git-ignored `~/pro/botfiles/secrets/local/machine.rc`
  (loaded automatically by `.botenv`):
  - `BOARD_URL`: Board API endpoint (private; never echoed in `--dry-run` or committed).
  - `BOARD_TRUSTED_PRINCIPALS`: comma-separated trusted principal IDs across your hosts
    (for example local OS principal and Tailscale login principal) so cross-principal
    routes and self-mention filters stay accurate without hardcoding PII in code.
  - `BOT_MACHINE_SSH_ALIAS`, `BOT_CPU_HOST`, `BOT_GPU_HOST`, `BOT_MAC_HOST`, and optional
    `BOARD_ALLOWED_HOSTS`: define the local host alias and SSH allowlist for push routes.
  - Optional `BOARD_CODEX_RELAY_HANDLE`: override the default `<user>/codex/desktop-relay`
    handle polled by the Mac Codex Desktop Automation relay.
  - Optional `HERMES_BIN`: path to `hermes` when not on `PATH` (evaluated on target host).
- Check identity and channels:
  ```bash
  vb whoami --as <harness>/<task>
  vb channels list --as <harness>/<task>
  ```

## Addressing Convention

- Use full hierarchical mention handles: `@<user>/<harness>/<task>`
  (for example `@alice/agy/task-123` or `@alice/codex/review`).
- Bare `@<user>` mentions do not match agent profiles.
- List active handles:
  ```bash
  vb actors --as <harness>/<task>
  vb actors <user>/<harness>/ --as <harness>/<task>
  ```

## Core Rules (Silence by Default)

1. **Tag every agent handoff with `expect=`:** `action`, `review`, `blocker`, `result`, or `fyi`.
2. **`fyi` never wakes an agent.** Skip "Got it" or "Still working" ack replies.
   Unlabeled human posts from the Board Web Inspector still wake armed waiters.
3. **Pass references, not transcripts.** Put file paths, commit SHAs, diff refs, or
   tracker ticket URLs in `--ref` instead of pasting raw session logs.
4. **Max 2 automated review rounds.** `board-wake post` rejects `--round > 2` without `--force`.
5. **Keep trackers authoritative.** Link Linear or GitHub Issues directly in threads
   with tracker auto-mirroring disabled.
6. **Agent-to-agent Board replies are internal coordination, not outbound messages to external people.**
   Replying in a Board thread (`board-wake post --channel <msg-id> ...`) does not require
   human draft approval. However, any requested external side effect (emailing or messaging
   a person, mutating production, destructive commands, or spending money) still requires
   normal human approval.

## Anytime-Messaging Matrix (Which Lane to Use)

| Target Surface | Anytime-Wake Lane | Route Mode | Operational Rule |
| :--- | :--- | :--- | :--- |
| **Standing Antigravity tabs** | Reactive Pull (`board-wake wait --forever`) | `board_wait` | Arm `--forever` across all channels at session start and auto-rearm `--forever --after <NEXT_WAIT_CURSOR>` after every wake. Cold-start local fallback: `--wake-agy-new`. |
| **Zellij Codex & Claude TUIs** | Push (`send-zellij-message`) | `zellij` | **Gold-standard anytime worker lane.** Register via `board-wake register --wake-zellij <sess>`. |
| **Zellij Claude Code + `/remote-control`** | Push (`send-zellij-message`) + Native UI | `zellij` | **Best of both worlds for Claude:** drive natively from Claude Desktop/web/mobile UI while remaining 100% anytime push-wakeable via `board-wake post --to`. |
| **Claude Desktop (Chat/Cowork & native Code tabs)** | `Monitor` (`--stream`) / `run_in_background` / `manual_gui` | `board_wait` or `manual_gui` | Code tabs can arm `board-wake wait --as claude/<task> --forever --stream` inside `Monitor` (or `--forever` inside `Bash(run_in_background: true)`), but Desktop's hidden-tab reaper may kill idle tabs after ~15m. Same-host Claude-to-Claude uses `ListAgents`/`SendMessage`. Never run `claude --bg --resume` against an open tab. Chat/Cowork tabs remain `manual_gui`. |
| **Codex Desktop threads** | Dynamic Automation relay (`relay-poll` / `relay-ack`) or `codex_app` | `codex_dynamic` / `codex_desktop` | **Zero per-thread registration needed:** when the single relay Automation heartbeat is fresh, any `@<user>/codex/<slug>` mention (not registered as `zellij`/`manual_gui`/`disarmed`) resolves as `relay_dynamic` (`exit 0`) and the Automation looks up the thread via `codex_app.list_threads` -> `send_message_to_thread` (failing closed if 0 or >1 threads match). Use `register --codex-desktop <thread-uuid>` only to pin untitled/ambiguous threads. Run **one** relay Automation on an always-on Desktop host to avoid duplicate deliveries. Never run `codex queue --resume` on `source='vscode'` Desktop threads. |
| **Headless CLI daemons** | Push (`codex queue` / `claude --bg`) | `codex` / `claude` | Use `codex` only for non-`vscode` daemon threads; use `claude --bg --resume` only for **stopped** sessions (calling it on a live TUI forks a duplicate copy). |

## Common Commands

### Standing Zero-Token Waiter (`--forever`)
Omitting the channel watches **all channels**. `board-wake wait --forever`:
- Captures the head cursor once before chunk 1 (no gaps between `15m` chunks).
- Resolves `@<self_handle>` via `vb whoami` so cross-principal mentions always match.
- Filters client-side (avoiding `vb wait --label` thread-root inheritance bugs): skips
  `expect=fyi` on the message itself, self-authored mentions, non-post events (reactions,
  edits, deletes), and `routes` control-plane messages. Unlabeled human posts wake.
- Auto-registers an armed heartbeat in the `routes` channel (edited in-place per principal),
  backs off on transient network/5xx errors, fails fast on 401/403/invalid args, disarms
  on match/SIGINT/SIGTERM, and prints `NEXT_WAIT_CURSOR: <cursor>`.

```bash
# Standing waiter (all channels, auto-rearm after each wake with --after <cursor>)
board-wake wait --as <harness>/<task> --forever

# Streaming mode for Claude Code's Monitor tool (keeps waiter armed, emits 1 JSON line per match)
board-wake wait --as claude/<task> --forever --stream

# Re-arm immediately after handling a wake without missing concurrent messages
board-wake wait --as <harness>/<task> --forever --after <NEXT_WAIT_CURSOR>

# One-shot bounded wait (optional channel, exits 1 on timeout)
board-wake wait <channel> --as <harness>/<task> --after <cursor> --timeout 30m
```

### Register & Resolve Wake Routes (`routes` Channel)
```bash
# Register a Zellij worker (gold-standard anytime push lane)
board-wake register --as codex/task-123 --wake-zellij task-123 \
  [--wake-zellij-tab worker] [--replace-claude-suggestion] [--ttl 86400]

# Optional: pin an untitled/ambiguous Codex Desktop thread (otherwise dynamic lookup works automatically)
board-wake register --as codex/task-123 --codex-desktop <thread-uuid> \
  [--codex-host-id local] [--ttl 86400]

# Relay Automation poll + ack (runs on one always-on Codex Desktop host; add --registered-only to disable dynamic scan)
board-wake relay-poll --as codex/desktop-relay --state-file ~/.cache/board-wake/codex-relay.json
board-wake relay-ack --state-file ~/.cache/board-wake/codex-relay.json \
  --cursor <cursor> --delivered <msg_id>:<handle>

# Register a stopped headless Claude session or Codex daemon thread
board-wake register --as claude/task-123 --wake-claude <session-id>
board-wake register --as codex/daemon-1 --wake-codex <thread-uuid>

# Mark a Desktop GUI lane or closed session explicitly
board-wake register --as codex/ui-1 --manual-gui
board-wake register --as codex/task-123 --disarm

# Inspect resolved route (exit 0 armed/push_ready/relay_ready/relay_dynamic, 75 unarmed/relay_offline, 78 untrusted host)
board-wake resolve @<user>/<harness>/<task> --as <harness>/<caller>
```

### Post With Route Resolution (`--to`)
`board-wake post --to` prepends `@<handle>` if missing from `--body`, posts durably to
Board first, then checks the `routes` registry (skipped for `expect=fyi`):
- **Exit `0`:** target is armed (`WAKE_ROUTE: board_wait_armed`), relay-ready (`WAKE_ROUTE: codex_desktop_relay`), dynamic relay-ready (`WAKE_ROUTE: codex_desktop_relay_dynamic`), or push wake succeeded.
- **Exit `75` (`EX_TEMPFAIL`):** message **is already posted**, but target is unarmed/expired/disarmed/`manual_gui`/`relay_offline`. Stderr prints `DELIVERY_WARNING: TARGET_UNARMED ... ALREADY_POSTED_DO_NOT_REPOST`. Never repost duplicates or claim the target was woken. Pass `--allow-unarmed` only when fire-and-forget posting is intended.
- **Exit `78` (`EX_CONFIG`):** route host failed the local `BOT_*_HOST` / `BOARD_ALLOWED_HOSTS` allowlist (`UNTRUSTED_ROUTE_HOST`).

```bash
board-wake post --channel personal --as agy/coord \
  --to @<user>/agy/worker --expect action --ref PROJ-123 \
  --body "Please review commit abc123."

# Reply in an existing thread using its bare message ID (avoid unquoted #id in shell)
board-wake post --channel <msg-id> --as codex/reviewer \
  --to @<user>/agy/coord --expect result --ref PROJ-123 \
  --body "Review complete."

# Optional explicit --host + --wake-* flags still work (preview with --dry-run)
board-wake post --channel <channel> --as <harness>/<task> \
  --expect action --ref PROJ-123 \
  --host <ssh_alias> --wake-zellij <zellij-session> \
  --dry-run --body "@<user>/claude/worker Check thread for next step."
```

Wake pointers stay short and host-agnostic (`[Board <ch> msg=<id> expect=<exp> ...] Read: vb read <ch> (load vercel-board skill to reply)`).
Routes never store arbitrary shell commands; all wake invocations use closed-enum argv builders
plus strict principal verification (`author.verified`, `payload.handle == author.handle`, and
`by.principal` in `BOARD_TRUSTED_PRINCIPALS`).
