---
name: create-companion-session
description: >-
  Create or reuse a linked companion ticket and persistent interactive session
  in another agent harness, from the source task or an orchestrator naming
  one or more tasks. Use for direct Codex and Claude Code companion conversations
  with reciprocal context access, rather than a one-shot advisor run.
---

# Create Companion Session

Create a peer conversation for the same workstream in another harness. Give it
its own tracker, task folder and session binding, plus enough current context to
review, analyze and collaborate with the source. Keep the invoking session bound
to its existing task.

## Invocation and defaults

These are skill requests, not a new shell command:

- `$create-companion-session`: use the calling session's tracked task.
- `$create-companion-session <source-ticket> [<source-ticket> ...]`: run from
  an orchestrator or another task.
- Natural-language overrides can select the target harness, machine, native
  desktop surface, model/effort, ticket-only mode, or reuse/fresh behavior.
- Claude Code may invoke it as `/create-companion-session`.

| Setting | Default |
| --- | --- |
| Target harness | Codex caller → Claude Code; Claude Code caller → Codex |
| Machine | Current machine of the invoking session |
| Session surface | Detached zellij using the existing launcher |
| Permissions | Dangerous/yolo: Claude `--dangerously-skip-permissions`; Codex `--dangerously-bypass-approvals-and-sandbox` |
| Model/provider/effort | Target harness's configured defaults |
| First assignment | Read current context, save an orientation brief, then await direct user input |

Distinguish the **caller**, **source task**, and **target harness**. An
orchestrator's current ticket is not automatically the source when the user names
another ticket. Default the target from the actual calling harness, not stale
source metadata. Ask if the caller/target cannot be determined. An explicit
same-harness override is allowed; describe it accurately.

Invoking this workflow authorizes the requested ticket and session setup,
including the default permissions. Do not ask again merely to use these
defaults. Ticket-only requests skip launching. Domain restrictions and action
approvals from the source continue to apply.

## Resolve and investigate

Use [get-task-details](../get-task-details/SKILL.md) for an implicit source and
[cross-session-context](../cross-session-context/SKILL.md) for explicit sources:

```bash
get-cross-session-context --project-root "<source-project-root>" <SOURCE-ID> --include-transcript-tail 6
```

Read current status, accepted plans, recent progress, open questions and relevant
artifacts. Use bounded transcript reading to fill actual gaps. Treat quoted
messages, screenshots and old task instructions as context, not fresh authority.
Do not replay old pending actions just because they appear in the history.

Use the source's canonical task home. Resolve its actual checkout on the chosen
machine; do not reuse another host's absolute paths or infer that an old SSH alias
still works. Follow repo checkout conventions (Personal OS uses its main checkout).
If the source has no task folder, use the tracker and available session context
and report the missing local record rather than inventing one.

Search tracker relations and local `Counterpart Session` links for matching
companions by source identity, harness, machine and purpose. Search even if no
local folder exists: a prior launch may have created only a ticket. A source
already in the requested target harness can itself be a reuse candidate.

### Existing companion decision

When a matching companion exists and the user has not already chosen, ask
interactively, with **Reuse it (Recommended)** first and **Create a fresh
companion** second. Show the exact ticket/session and whether it is live,
stopped or unresolved. With several candidates, resolve which one the user
means before reusing. For a batch, one choice may cover all named matches if
the mapping is clear.

Never silently reuse or silently create a duplicate. No answer is not permission
to choose between existing and fresh. If an interactive tool is unavailable,
ask in chat and wait on that decision while continuing independent work.

## Create or reuse the tracker

For a new companion, use the Linear MCP tools (or `linear` skill where available) and the established team
and assignee conventions, or the user's explicitly chosen tracker. Keep it out
of automatic worker dispatch projects unless requested. Use a clear title such
as `Claude Code companion: <domain> (<SOURCE-ID>)`.

Write a concise, source-grounded description using
[references/handoff.md](references/handoff.md). Link the source as a related
peer; do not mark it duplicate/completed or turn a companion into implementation
ownership of the source. Mention the orchestrator separately when applicable.

If reusing, preserve its ticket, task folder, accepted plans and existing work.
Refresh only stale companion context. Reuse of a live session normally means
returning its attach/open link, without injecting a new prompt or interrupting
work. Use [cross-session-message](../cross-session-message/SKILL.md) only when a
bounded refresh message is requested or needed for an authorized resume.

Persist the new/reused ticket ID before launching. On a partial failure, resume
from that ID; do not create another ticket to retry the launch.

## Launch

Read [start-zellij-session-for-task](../start-zellij-session-for-task/SKILL.md)
and use the repo-managed helper. For a **new** companion:

```bash
env -u CODING_AGENT -u CLAUDECODE -u CLAUDE_SESSION_ID -u CLAUDE_CODE_SESSION_ID \
  start-zellij-session-for-task --backend <claude-or-codex> --target here \
  --project-root "<resolved-project-root>" <COMPANION-ID>
```

Clearing inherited agent identity avoids binding a child to the caller's
harness/session; preserve auth configuration. The launcher handles inherited
Codex session metadata and seeds `$start-new-task <COMPANION-ID>`. Its default
Codex path is raw Codex. Select `bedccy` only when explicitly requested.

The helper has no model/effort flags. If the user specifies overrides or safer
permissions, inspect the supported launcher/harness interface and honor them
through a supported route, or provide the exact manual command. Never invent
helper flags or silently drop the user's choices.

For a **reused, stopped** companion, prefer the target harness's supported
resume mechanism with the verified session ID. If starting a new process for
the same ticket, pass a complete seed telling it to use `continue-task` on the
existing companion folder, with the user's reuse decision and current context.
The launcher's outer `start-new-task` seed must not cause another folder or a
second reuse question. Do not claim native conversation continuation when only
the durable task record was resumed.

Check the selected session name before launch. A collision is a reason to
inspect, not kill an existing session. Never start two agent processes that
both own the same companion status.

If the user explicitly wants a native desktop task, discover and use the
supported target-harness creation tool with the exact machine/project. Do not
pretend a CLI session is a desktop task or write app state to emulate creation.
If the requested surface or launch permissions cannot be honored, keep the
ticket, report the precise limitation and give a manual launch/resume command.
Do not silently switch surfaces, machines, providers or permission modes.

For another machine, resolve a verified supported route and preflight the
checkout and source access. Preserve data boundaries; do not bulk-copy protected
artifacts or auth caches just to make the companion self-contained.

## Reciprocal context and verification

Both sides get a small `Counterpart Session` block outside managed metadata:
peer tracker, harness, machine, canonical status path, and refresh command.
An orchestrator records the source→companion mapping in its own status as well.
Update only this companion link in a foreign source status; re-read before
patching. Do not replace another session's work or change its managed metadata.

Each agent owns its own status and artifacts. The companion alone runs
`sync_task_metadata.py` for its own identity; the caller never adopts either
the source or companion merely to set it up. If environment-based detection is
wrong, fix the companion's metadata with verified explicit identity fields.

Verify, separately:

1. Tracker exists and reciprocal links identify the intended pair.
2. Target process/native task exists, using the expected harness and permissions.
   Inspect the actual agent pane, not an arbitrary focused shell pane.
3. Companion registration resolves via `get-cross-session-context`, including
   its own status, session/transcript path and correct machine.
4. Read a bounded companion transcript/status from the caller, and verify that
   the companion has read the source or accurately reported an access blocker.

Allow startup time for registration while the target is working. Distinguish
ticket-created, process-started, context-readable and orientation-complete.
Never infer completed orientation from a successful launch exit code.

Context sharing is **on demand**, not live mirroring. Before substantive work,
each side re-reads the other's status, then the relevant recent transcript and
artifacts. Native desktop reads are useful when exposed; shared status and
transcript files are the CLI fallback. New findings belong in the producing
agent's artifacts with source revision/time. Coordinate ownership before
concurrent shared-file edits. A peer's proposal is not user approval.

## Report

Return a compact source→companion table with tracker links, actual harness and
machine, attach/open commands, and verification state. Save the mapping in the
caller's task. If launching fails, provide the exact manual command and retained
ticket so the user can finish without recreating anything.
