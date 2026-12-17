---
name: rename-current-session
description: Rename the current interactive session or thread to match the shared naming convention (`tracker id · stable domain · current status`) and its latest material status. Works across Antigravity, Codex, Claude Code, and other agent products by using native rename hooks when available or printing a copy-pasteable title when manual rename is required.
---

# Rename Current Session

Update the current conversation or thread title to reflect its resolved tracker, stable task domain, and latest material status.

## Naming Contract

Use this three-part format:

```text
<tracker id> · <stable domain> · <current status>
```

- **Tracker ID**: Use the human-facing Linear ID (e.g., `ZON-492`) or GitHub issue reference (`owner/repo#123`); never use raw tracker UUIDs. Use `[no ticker]` when no tracker exists.
- **Visual-divider prefixes**:
  - Inspect the current session title first. Treat any leading run of ASCII hyphens (`-`) before the tracker as a user-managed visual-divider prefix and preserve it verbatim on rename. Never shorten, lengthen, remove, or relocate an existing generic prefix.
  - If this session is confidently identified as an unprefixed orchestration, umbrella, parent, bucket, index, or group-overview ticket (an overall-management session likely to coordinate or organize multiple sessions around it in the sidebar), add the default `--- ` prefix (three ASCII hyphens followed by a space) unless another session in the same confirmed group within the active product already has a visual divider.
  - Deliberate override: any thread associated with `ZON-155` must begin with exactly `------- ZON-155`, followed by ` · <stable domain> · <current status>`. Normalize any other leading-hyphen count to exactly seven for `ZON-155`.
- **Stable domain** (~2 to 4 words): Capture the enduring task objective. If the current title already follows the three-part contract, preserve its middle segment unless it is clearly inaccurate.
- **Current status** (~2 to 5 words): Reflect the latest material state (for example `Planning`, `Awaiting approval`, `Implementing`, `Testing`, `Blocked`, `Ready for review`, or `Completed`). Do not rename solely for stylistic rephrasing when the tracker and material state already match.
- **Length**: Aim for a soft target of ~70 characters without truncating useful status information.

## Step 1: Resolve Context and Target Title

1. Check the active conversation and local task context (such as `get-task-details`, `status.md` metadata, explicit Linear/GitHub tracker references, and the current session title).
2. Extract any existing leading ASCII-hyphen prefix from the current title before parsing the three-part base title. When no leading hyphen prefix exists and the session is confidently an orchestration or overall-management umbrella likely to manage multiple sessions, apply `--- ` (or `------- ` for `ZON-155`).
3. Construct `<prefix><tracker id> · <stable domain> · <current status>`.
4. If the current title already matches the resolved tracker, domain, prefix rules, and current material status, leave it unchanged and report why.

## Step 2: Apply Rename for the Active Product

Detect the current agent product and prefer its native rename mechanism. Never mutate another product's sessions from this skill.

- **Antigravity** (`ANTIGRAVITY_LS_ADDRESS`, `ANTIGRAVITY_CSRF_TOKEN`, and `ANTIGRAVITY_CONVERSATION_ID` are set):
  1. Inspect current metadata with `antigravity-conversation get --json` (so any existing `annotations.title` prefix is preserved).
  2. Rename the current conversation:
     ```bash
     antigravity-conversation rename --title "<new title>"
     ```
- **Codex Desktop** (`codex_app.set_thread_title` is available):
  1. Call `codex_app.set_thread_title` with `threadId` omitted (targets the calling thread) and the computed title.
  2. Do not edit Codex SQLite/JSONL files or ask the user to refresh the UI.
- **Claude Code and other agent products**:
  1. Check whether the active harness exposes a safe, documented native self-rename tool or command in your current environment.
  2. If a reliable native self-rename capability exists, use it directly.
  3. Otherwise (for example in Claude Code CLI/Desktop where `/rename` is user-interactive, or Codex CLI without `codex_app`), do **not** hack internal JSONL/SQLite/session files. Instead, report that automatic self-rename is unavailable here and output a clean, ready-to-paste title block (including `/rename <new title>` when running in Claude Code).

## Output

Return a compact summary:
- `old title -> new title` (or `unchanged: <current title>`);
- if manual rename is required, the exact copy-paste string on its own line (and `/rename <new title>` if applicable).
