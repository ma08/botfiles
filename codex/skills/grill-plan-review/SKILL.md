---
name: grill-plan-review
description: Review a long or cognitively heavy plan through a concise, one-decision-at-a-time interview, recommend each choice with rationale, and turn the user's answers into a persisted accepted plan and execution authorization when requested. Use when the user cannot or does not want to read a plan document, asks for a grill-me-style plan review, or wants interactive confirmation before implementation.
---

# Grill Plan Review

Replace document reading with a decision interview while preserving a precise
approval trail.

1. Read the complete proposed plan, task status, and material evidence first.
   Resolve discoverable facts yourself instead of asking the user.
2. Extract only decisions that materially change scope, safety, cost,
   reversibility, sequencing, validation, or stopping conditions.
3. Never float the plan-review interview or final confirmation blind. On the
   opening turn (right above Decision 1) and again on the final pre-execution
   confirmation turn, always surface:
   - a compact inline summary in chat (goal, numbered high-level steps, and key
     tradeoffs/risks scannable in ~30 seconds without opening another file);
   - a clickable `file://` link directly to the exact plan section and line
     range in `status.md` (for example `[status.md](file:///abs/path/to/status.md#L45-L95)`
     plus the repo-relative path for terminal SSH sessions, or to the reviewed
     standalone plan file `#L..` if no task folder exists yet);
   - for substantial or multi-step plans automatically (or whenever requested),
     a self-contained `context-explainer` regular-mode HTML review artifact at
     `task-progress-artifacts/<slug>-plan-review.html` (high-level visual/table
     scan visible on load plus expandable `<details>` sections for deeper
     details), linked via clickable `file://` URL alongside `status.md` (on a
     remote VM, also copy the HTML to the local Mac via `context-explainer`'s
     `scripts/copy_explainer_to_mac.py` when reachable and report both links;
     tiny 2 to 3 step plans only need the inline summary plus the `status.md#L..`
     link).
4. Use the active harness's interactive multiple-choice question tool
   (`ask_question` in Antigravity, `request_user_input` in Codex, or
   `AskUserQuestion` in Claude Code) for one focused decision at a time with 2-3
   concrete, jargon-free options. Put the recommended option first, label it
   `(Recommended)`, and keep each option to one short sentence covering rationale
   and tradeoff. Always emit the interactive question tool call in the same turn
   as any brief plain-English setup text; never stop after a prose lead-in
   without invoking the widget.
5. After every answer, state the locked implication in one or two sentences,
   then ask the next unresolved decision. Keep an explicit decision ledger.
6. Before the final confirmation, if interview answers changed the proposed
   plan, update `## Proposed Plan` in `status.md` (and refresh
   `task-progress-artifacts/<slug>-plan-review.html` plus its Mac copy when
   applicable) so the linked files reflect every locked decision rather than the
   opening draft. Then summarize the accumulated safeguards and locked plan
   concisely (including the refreshed clickable `file://` link to the exact
   updated plan section in `status.md#L..` and the HTML review artifact link
   when applicable), and ask whether to save only or save and execute unless the
   user has already made the intended post-review action unambiguous.
7. Treat the answers as review/confirmation only when the user explicitly said
   they should count that way. Preserve the exact answers as immutable task
   input.
8. If the final selection authorizes execution:
   - persist the full accepted plan in the canonical task status file before
     implementation;
   - include timestamp, accepted signal, supersedes value, revision summary,
     full plan, acceptance criteria, and hard boundaries;
   - create or update the requested goal;
   - execute without another redundant approval prompt.
9. Stop for clarification instead of inferring approval when the interview
   exposes a new action outside the reviewed scope.

Keep the interaction easy to scan: lead with the current decision, avoid
repeating the long source document, and make costs and failure behavior
concrete.
