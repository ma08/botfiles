---
name: birdclaw
description: Use Birdclaw (`v0.18.0`) and `channel-x` for standardized cache-first X/Twitter workflows across research-gpu-01, sourya-mac, and research-cpu-01, covering read posts/threads, discourse searches, own authored posts, bookmarks, followers/following, unfollowers, mutuals, leadgen lists, and cross-host cache sync. Prefer `channel-x` / `birdclaw` local SQLite + FTS5 cache reads before any live X transport; use direct `xurl` only for OAuth setup, unsupported raw X API v2 endpoints, or explicitly approved social write actions.
---

# Birdclaw & `channel-x` (Cache-First X/Twitter Access)

`channel-x` and `birdclaw` (`v0.18.0`) are the standardized interface for all X/Twitter research and social-graph analysis across `research-gpu-01`, `sourya-mac`, and `research-cpu-01`. Every fetched post, full conversation thread, search query, authored post, bookmark, and follow-graph snapshot is stored locally in Birdclaw's SQLite + FTS5 database and synced across machines via deterministic JSONL shards (`ma08/birdclaw-backup`).

## Core Rules

1. **Cache-first always:** Query local SQLite/FTS5 (`channel-x search`, `channel-x post`, `channel-x thread`, `channel-x bookmarks`, `channel-x authored`, `channel-x graph *`) before requesting a live fetch.
2. **Free browser-first live transport on GPU:** When a read misses local cache or `--live` / `--sync` / `--refresh` is required, `channel-x` and `birdclaw` use the persistent read-only GPU Chrome CDP service (`channel-gpu-x.service` on `127.0.0.1:9226`, `channel-x-bird` via `BIRDCLAW_BIRD_COMMAND`) first, falling back to official X API v2 (`xurl`) or opt-in public `--fxtwitter` only when needed.
3. **Do not pass `--refresh` by default:** Repeat `channel-x thread <id>` calls and repeat `channel-x search "<query>" --live` calls (within the 1-hour query TTL) return from local cache automatically unless `--refresh` is explicitly requested.
4. **Strict read-only & anti-bot guardrails:**
   - Default strictly to read-only commands. Ask for explicit user approval before any social write action (posting, replying, quoting, liking, bookmark mutation, following, unfollowing, blocking, muting, DMing, or media upload).
   - Never read, print, parse, or commit `~/.xurl`, browser cookies, tokens, or `~/pro/x_api_install/.env`. Never copy `~/.xurl` or browser profiles across machines.
   - Never attempt to solve, click through, or bypass CAPTCHAs or anti-bot gates. If `channel-x-bird` exits `78` (`needs_human_login_or_challenge`), pause and ask the user to complete sign-in or challenge manually in GPU Desktop (`:15`).

## Cross-Host Layout

| Host | Birdclaw Store (`~/.birdclaw`) | Private Shard Backup Repo (`ma08/birdclaw-backup`) | Live Transports |
| --- | --- | --- | --- |
| `research-gpu-01` | `~/pro/lab/birdclaw` (symlinked at `~/.birdclaw`) | `~/pro/lab/birdclaw-backup` | Primary: `channel-gpu-x.service` (`127.0.0.1:9226`, `~/pro/lab/zone-channel-ingest/x-web`); Fallback: `xurl` (`1.3.4`) + opt-in `--fxtwitter` |
| `sourya-mac` | `~/.birdclaw` | `~/.local/share/birdclaw-backup` | Remote GPU browser via SSH (`ZONE_X_REMOTE_BROWSER=1`), local `xurl` (`1.3.4`), or opt-in `--fxtwitter` |
| `research-cpu-01` | `~/.birdclaw` | `/srv/research/private/birdclaw-backup/repo` | Remote GPU browser via SSH (`ZONE_X_REMOTE_BROWSER=1`), local `xurl` (`1.3.4`), or opt-in `--fxtwitter` |

All three hosts expose `channel-x`, `birdclaw` (`0.18.0`, backed by isolated Node `26.x`), and `xurl` (`1.3.4`) directly on PATH in any shell sourcing `~/pro/botfiles/.botenv`.

## Primary Cache-First Workflows (`channel-x`)

### 1. Health & Cache Counts

```bash
channel-x health
```

### 2. Read a Post or Full Thread (Cache-First, Auto-Hydrates on Miss)

```bash
# Checks local SQLite first; fetches via GPU browser -> xurl -> fxtwitter only on miss:
channel-x post https://x.com/handle/status/1234567890
channel-x thread https://x.com/handle/status/1234567890 --limit 80

# Force live re-hydration of new replies only when current replies are needed:
channel-x thread https://x.com/handle/status/1234567890 --refresh
```

### 3. Search Posts & Frontier Discourse (FTS5 First + Query-TTL Cache)

```bash
# Instant offline FTS5 search across all cached tweets, threads, bookmarks, and authored posts:
channel-x search "mechanistic interpretability" --limit 20
channel-x search "agents" --author @karpathy --since 2026-01-01 --limit 20

# Live X search with 1-hour query-TTL protection (reuses local cache if same query ran recently):
channel-x search "mechanistic interpretability" --live --max-pages 2 --limit 25

# Force a fresh live search bypassing TTL:
channel-x search "mechanistic interpretability" --refresh --max-pages 2 --limit 25
```

### 4. Bookmarks & Own Authored Posts

```bash
# Query cached bookmarks offline:
channel-x bookmarks --limit 30
channel-x bookmarks --query "evals" --limit 20

# Incremental bookmark sync (stops paging automatically at first already-cached page):
channel-x bookmarks --sync --max-pages 3

# Query or incrementally sync own authored posts & replies (@curious_queue):
channel-x authored --limit 30
channel-x authored --sync --max-pages 2
```

### 5. Follow Graph & Unfollower Analysis

```bash
# Cache-only queries (zero network calls):
channel-x graph summary
channel-x graph top-followers --limit 50
channel-x graph non-mutual-following --sort followers --limit 100
channel-x graph mutuals --limit 100
channel-x graph events --direction followers --kind ended --limit 100

# Dry-run estimate before live full sync:
channel-x graph sync-followers
channel-x graph sync-following

# Explicit live follow-graph sync (only when requested):
birdclaw sync followers --account acct_curious_queue --yes --refresh --json
birdclaw sync following --account acct_curious_queue --yes --refresh --json
```

### 6. Sync Cached Knowledge Across GPU, Mac, and CPU

```bash
# Pulls remote shards from private ma08/birdclaw-backup, merge-imports into local SQLite,
# exports local union, commits, and pushes:
channel-x cache-sync
```

## GPU Browser Service Lifecycle (`research-gpu-01`)

```bash
channel-gpu-x status      # systemd + CDP + X login health
channel-gpu-x login       # ensure service is running and focus x.com/home on desktop :15
channel-gpu-x restart     # restart dedicated Chrome service (preserves session)
channel-x-bird whoami     # verify authenticated @handle and numeric user_id
```

Save task-specific CSV/Markdown exports under the active Personal OS task folder rather than inside `~/pro/botfiles` or the backup shard repo.
