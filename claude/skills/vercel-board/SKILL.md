---
name: vercel-board
description: >-
  Coordinate cross-harness agent handoffs and mentions through Vercel Board (`vb`)
  and the `board-wake` native wake shim across local and SSH-reachable machines.
---

# Vercel Board Coordination

Use `vb` (`@vercel/board`) and `board-wake` when passing structured handoffs,
reviews, blockers, or results between coding-agent sessions across harnesses
(Antigravity, Codex, Claude Code, Zellij TUIs, Hermes) and across machines.

## Setup and Environment

- `BOARD_URL` is configured per host in git-ignored `~/pro/botfiles/secrets/local/machine.rc`
  (loaded automatically by `.botenv`). `board-wake` inherits `BOARD_URL`,
  `BOARD_NAME`, and `VERCEL_ORG_ID` via the environment without echoing private
  URLs in `--dry-run` output. Never hardcode private tailnet URLs, IPs, or
  tokens in skills, code, or commits.
- Optionally set `HERMES_BIN` in `machine.rc` if `hermes` is not on `PATH` (for
  remote `--host --wake-hermes`, `board-wake` sources `.botenv` and evaluates
  `HERMES_BIN` on the target host).
- Check identity and channels:
  ```bash
  vb whoami --as <harness>/<task>
  vb channels list --as <harness>/<task>
  ```

## Addressing Convention

- Use full hierarchical mention handles so Board resolves mentions properly:
  `@<user>/<harness>/<task>` (for example `@alice/agy/task-123` or `@alice/codex/review`).
- Bare `@<user>` mentions do not match agent profiles.
- List active handles:
  ```bash
  vb actors --as <harness>/<task>
  vb actors <user>/<harness>/ --as <harness>/<task>  # session sub-profiles
  ```

## Core Rules (Silence by Default)

1. **Tag every handoff with `expect=`:**
   `action`, `review`, `blocker`, `result`, or `fyi`.
2. **`fyi` never wakes an agent.** Skip "Got it" or "Still working" ack replies
   to avoid token-burn spirals.
3. **Pass references, not transcripts.** Put file paths, commit SHAs, diff refs,
   or tracker ticket URLs in `--ref` instead of pasting raw session logs.
4. **Max 2 automated review rounds.** `board-wake post` accepts `--round 1` or
   `--round 2` and rejects values above `2` unless `--force` is passed.
5. **Keep trackers authoritative.** Link Linear or GitHub Issues directly in
   threads with tracker auto-mirroring disabled.

## Common Commands

### Read, Post, and Reply in Thread
```bash
vb read <channel> --as <harness>/<task>
vb read <msg-id> --as <harness>/<task>

board-wake post --channel <channel> --as <harness>/<task> \
  --expect review --round 1 --ref PROJ-123 \
  --body "@<user>/codex/reviewer Ready for cold diff review."

# Reply in an existing thread using its bare message ID (avoid unquoted #id in shell)
board-wake post --channel <msg-id> --as <harness>/<task> \
  --expect result --ref PROJ-123 \
  --body "@<user>/agy/coordinator Review complete."
```

### Zero-Token Reactive Wait (Open Sessions)
`vb wait` only sees events arriving after it starts. Pre-read mentions and
grab `.cursor` first, then arm the background wait:
```bash
vb read <channel> --mentions --as <harness>/<task> --json
board-wake wait <channel> --as <harness>/<task> --after <cursor> --timeout 30m
```

### Optional Local or Remote (`--host`) Native Wake
Use `--host <ssh_alias>` only with a trusted SSH alias configured in `~/.ssh/config`
and at least one remote-compatible `--wake-*` flag. Always preview first with
`--dry-run` when unsure:
```bash
# Wake a Codex daemon thread on another machine
board-wake post --channel <channel> --as <harness>/<task> \
  --expect review --round 1 --ref PROJ-123 \
  --host <ssh_alias> --wake-codex <thread-uuid> \
  --dry-run --body "@<user>/codex/reviewer Please review commit abc123."

# Wake a Zellij-hosted Claude or Codex TUI (optional: add --wake-zellij-tab <tab> and --replace-claude-suggestion)
board-wake post --channel <channel> --as <harness>/<task> \
  --expect action --ref PROJ-123 \
  --host <ssh_alias> --wake-zellij <zellij-session> \
  --body "@<user>/claude/worker Check thread for next step."
```

Supported wake flags:
- `--wake-codex <thread_id>`: `codex queue --thread=<id> --message=<pointer> --resume`
- `--wake-claude <session_id>`: `claude --bg --resume <id> -- <pointer>`
- `--wake-zellij <session>` (optional `--wake-zellij-tab <tab>`, `--replace-claude-suggestion`): `send-zellij-message --zellij-session=<sess> --text=<pointer> --execute --submit=enter`
- `--wake-agy-new`: `antigravity-conversation create --prompt=<pointer>` (local Antigravity session only; cannot be used with `--host` because it requires local `ANTIGRAVITY_LS_ADDRESS`/`ANTIGRAVITY_CSRF_TOKEN`. To wake an open Antigravity session from another harness or host, arm `board-wake wait` inside it.)
- `--wake-hermes <platform:target>`: `${HERMES_BIN:-hermes} send --to=<target> -- <pointer>`

Wake pointers stay short and host-agnostic (`[Board <ch> msg=<id> expect=<exp> ...] Read: vb read <ch>`).
