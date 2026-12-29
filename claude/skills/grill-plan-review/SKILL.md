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
     range in `status.md` (or to the reviewed standalone plan `.md` file `#L..`
     when no task folder exists yet). On a local host (or inside a Remote-SSH
     IDE workspace connected to the VM), link `[status.md](file:///abs/path/to/status.md#L45-L95)`
      directly. When a remote Linux VM session is being reviewed from a Mac
     client (where `file:///srv/...` or `file:///home/<user>/...` would fail on the
     Mac filesystem), `scp` a review copy of `status.md` (or the standalone
     plan `.md`) to the Mac when `$BOT_MAC_HOST` (or the configured Mac SSH
     alias) is reachable (for example `scp <plan-or-status.md> "$BOT_MAC_HOST:/tmp/<slug>-plan.md"`),
     link that Mac-local `file://` URL with `#L..`, and list the canonical
     remote path as plain code (`<remote-host>:<abs-path>#L..`);
   - for substantial or multi-step plans automatically (or whenever requested),
     a self-contained `context-explainer` regular-mode HTML review artifact at
     `task-progress-artifacts/<slug>-plan-review.html` (or a sibling
     `<slug>-plan-review.html` beside a standalone plan file when no task
     folder exists yet), with a high-level visual/table scan visible on load
     plus expandable `<details>` sections for deeper details. On a local host,
     link its local `file://` URL; on a remote VM reviewed from a Mac, copy the
     HTML to the Mac via `context-explainer`'s `scripts/copy_explainer_to_mac.py`
     when reachable (`copy_explainer_to_mac.py` accepts `.html`/`.htm`/`.tex`/`.pdf`,
     whereas Markdown uses `scp`), link the Mac-local `file://` URL, and list
     the canonical remote artifact path as plain code (tiny 2 to 3 step plans
     only need the inline summary plus the Markdown `#L..` link).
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
   plan, update `## Proposed Plan` in `status.md` when an active task folder
   exists, or write a sibling revised preview file (`<slug>-revised-plan.md`)
   when reviewing a standalone plan without a task folder so the original
   standalone plan file is not mutated before the user confirms saving (and
   without creating an unrequested task folder). Refresh the HTML review
   artifact plus any Mac review copies (`scp` for the Markdown file,
   `copy_explainer_to_mac.py` for the HTML artifact) so every linked file
   reflects the locked decisions rather than the opening draft. Then summarize
   the accumulated safeguards and locked plan concisely, include the refreshed
   clickable `file://` link to the exact updated plan section `#L..` (in
   `status.md`, `<slug>-revised-plan.md`, or the refreshed Mac review copy)
   plus the HTML review artifact link when applicable, and ask whether to save
   only or save and execute unless the user has already made the intended
   post-review action unambiguous (write back to the original standalone plan
   file only after the user confirms saving).
7. Treat the answers as review/confirmation only when the user explicitly said
   they should count that way. Preserve the exact answers as immutable task
   input.
8. If the final selection authorizes execution:
   - persist the full accepted plan in the canonical task status file before
     implementation (creating the task folder first if reviewing a standalone
     plan that had no task folder yet);
   - include timestamp, accepted signal, supersedes value, revision summary,
     full plan, acceptance criteria, and hard boundaries;
   - create or update the requested goal;
   - execute without another redundant approval prompt.
9. Stop for clarification instead of inferring approval when the interview
   exposes a new action outside the reviewed scope.

Keep the interaction easy to scan: lead with the current decision, avoid
repeating the long source document, and make costs and failure behavior
concrete.
