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

## Anytime-Messaging Matrix (Which Lane to Use)

| Target Surface | Anytime-Wake Lane | Route Mode | Operational Rule |
| :--- | :--- | :--- | :--- |
| **Standing Antigravity tabs** | Reactive Pull (`board-wake wait --forever`) | `board_wait` | Arm `--forever` across all channels at session start and auto-rearm `--forever --after <NEXT_WAIT_CURSOR>` after every wake. Cold-start local fallback: `--wake-agy-new`. |
| **Zellij Codex & Claude TUIs** | Push (`send-zellij-message`) | `zellij` | **Gold-standard anytime worker lane.** Register via `board-wake register --wake-zellij <sess>`. |
| **Zellij Claude Code + `/remote-control`** | Push (`send-zellij-message`) + Native UI | `zellij` | **Best of both worlds for Claude:** drive natively from Claude Desktop/web/mobile UI while remaining 100% anytime push-wakeable via `board-wake post --to`. |
| **Claude Desktop (Chat/Cowork & native Code tabs)** | Claude inbox / Human (`manual_gui`) | `manual_gui` | Outbound Board posts work from Code tabs. Same-host Claude-to-Claude uses native inbox (`ListAgents`/`SendMessage`), while cross-harness `--to` posts durably and exits `75` (`TARGET_UNARMED`). Never run `claude --bg --resume` against an open Desktop tab or live TUI (forks a duplicate copy). |
| **Codex Desktop threads** | Human / UI lane (`codex_app`) | `manual_gui` | Use `codex_app.send_message_to_thread` for Desktop-to-Desktop. Do **not** run `codex queue --resume` on `source='vscode'` Desktop threads (Desktop runs a separate app-server). Cross-harness `--to` posts durably and exits `75` (`TARGET_UNARMED`). |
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

# Register a stopped headless Claude session or Codex daemon thread
board-wake register --as claude/task-123 --wake-claude <session-id>
board-wake register --as codex/daemon-1 --wake-codex <thread-uuid>

# Mark a Desktop GUI lane or closed session explicitly
board-wake register --as codex/ui-1 --manual-gui
board-wake register --as codex/task-123 --disarm

# Inspect resolved route (exit 0 armed/push_ready, 75 unarmed, 78 untrusted host)
board-wake resolve @<user>/<harness>/<task> --as <harness>/<caller>
```

### Post With Route Resolution (`--to`)
`board-wake post --to` prepends `@<handle>` if missing from `--body`, posts durably to
Board first, then checks the `routes` registry (skipped for `expect=fyi`):
- **Exit `0`:** target is armed (`WAKE_ROUTE: board_wait_armed`) or push wake succeeded.
- **Exit `75` (`EX_TEMPFAIL`):** message **is already posted**, but target is unarmed/expired/disarmed/`manual_gui`. Stderr prints `DELIVERY_WARNING: TARGET_UNARMED ... ALREADY_POSTED_DO_NOT_REPOST`. Never repost duplicates or claim the target was woken. Pass `--allow-unarmed` only when fire-and-forget posting is intended.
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

Wake pointers stay short and host-agnostic (`[Board <ch> msg=<id> expect=<exp> ...] Read: vb read <ch>`).
Routes never store arbitrary shell commands; all wake invocations use closed-enum argv builders
plus strict principal verification (`author.verified`, `payload.handle == author.handle`, and
`by.principal` in `BOARD_TRUSTED_PRINCIPALS`).
