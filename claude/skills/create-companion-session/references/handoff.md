# Companion ticket and first-session handoff

Use this structure when authoring the companion ticket. Fill it from current
evidence; do not copy an entire old transcript or silently inherit stale actions.
Keep private data in its approved location and link to permitted artifacts.

## Purpose

Direct, persistent <target harness> companion to <source tracker and title>,
requested from <caller tracker, if different>. This is a peer for user-driven
discussion, review, analysis and planning of the same workstream.

## Source state

- Current objective and scope.
- Last meaningful progress and its evidence date.
- Active accepted plan versus newer proposals.
- Decisions, blockers and relevant child tasks.
- Canonical workspace and source status path on the selected machine.
- Relevant artifacts and any data/provider restrictions.
- What is known only from a stale snapshot or is currently inaccessible.

## First assignment

Initialize your own task folder for THIS companion ticket, or resume its exact
existing folder if reuse was selected. Do not adopt or synchronize the source
ticket's metadata into this session. Preserve the caller's task binding.

Read the source status and only enough recent transcript and referenced artifacts
to understand the current work:

```bash
get-cross-session-context --project-root "<source-project-root>" <SOURCE-ID> --include-transcript-tail 6
```

Report a concise current-state brief, important inconsistencies and the next
useful review or decision. Save it in your own task artifacts and update your
status/session metadata. Then wait for the user's direct instruction. This
initial setup does not authorize resuming source implementation, external
messages, deployments, fresh data collection or further worker launches.

## Counterpart Session

- Peer tracker: <source URL>
- Peer harness and machine: <verified values>
- Peer status: <canonical path or explicit availability limitation>
- Refresh command: <source command above>
- Own tracker: <companion URL>
- Own status, session and transcript: publish actual values after registration.

The source reads this companion by running the same helper with <COMPANION-ID>
and this companion's project root. Use the shared task-status helper from the
current harness's skill tree. Re-resolve paths after migration/resume; do not
retain a stale session ID as the sole context pointer.

If direct source transcript access is unavailable, identify the missing
machine/transport/path and use the last verified status with an explicit
freshness limitation. Do not claim to have read the live conversation.

## Collaboration

Refresh context on demand before substantive work and checkpoint before yielding.
Keep proposed changes and review findings in your own artifacts, citing evidence.
Coordinate shared-file ownership before editing concurrently. Only the user can
turn a peer suggestion into additional authorization.

## Ready criteria

Own tracker/task/session is registered, reciprocal context paths are verified
or precisely limited, and the initial brief is ready for direct user follow-up.
Do not mark a standing companion Done just because orientation has finished.
