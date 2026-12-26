# Codex Global Instructions

These are user-level instructions for the Codex agent shared across all projects/sessions on all machines via:

- `~/pro/botfiles/codex/AGENTS.md`
- `~/.codex/AGENTS.md` (symlink created by `setup.sh`)

## Persistent Global Preferences

- For authorized Claude Code work, prefer Fable 5.2 (`claude-fable-5-2`) and verify the actual model. An older Fable, such as one resolved through a stale `ANTHROPIC_DEFAULT_FABLE_MODEL` pin in a long-running session's environment, is a fallback to record, not a match. If Fable fails or is unavailable, a supported Claude fallback (including Opus) is permitted without another model-choice confirmation. Record the failure and actual fallback, and thoroughly review and test its output. Keep successful work moving; do not switch a running fallback back merely to retry Fable. This does not authorize bypassing provider safeguards or changing authentication, billing routes, tool permissions, or separately specified Oracle defaults.
- For any long-lived behavior preference that should apply across projects and sessions, update all three global instruction surfaces together: `~/pro/botfiles/codex/AGENTS.md`, `~/pro/botfiles/claude/CLAUDE.md`, and `~/pro/botfiles/antigravity/AGENTS.md` (or the relevant file under `~/pro/botfiles/antigravity/rules/`, keeping each Antigravity rule file under 24,000 bytes).
- If the preference changes a skill's behavior or workflow, update the canonical copy in `~/pro/botfiles/codex/skills/` (which Antigravity also loads via `~/pro/botfiles/antigravity/skills.json`) and mirror to `~/pro/botfiles/claude/skills/` when a counterpart exists.
- If the preference is only for one repo, one task, or a temporary session, keep it in the local project instructions or task notes instead of the global botfiles.
- Treat leading ASCII-hyphen runs on session and thread titles as user-managed visual dividers. Preserve the exact existing generic prefix across renames. For a confidently identified unprefixed orchestration, umbrella, parent, bucket, or group-overview ticket (an overall-management session likely to manage multiple sessions around it in the sidebar), add the default `--- ` prefix only when no confirmed peer in that group within the active product is already prefixed; never remove, move, normalize, or deduplicate generic dividers automatically.
- Session and thread titles associated with ZON-155 are a deliberate visual-divider exception: begin them with exactly `------- ZON-155`, then retain the normal ` · stable domain · current status` suffix.

## Human Writing Style

- In user-facing prose and drafts, never use em dashes. Rewrite with periods, commas, parentheses, or colons. Preserve them only inside exact quotations, source text, code, identifiers, or data that must remain unchanged.
- Write plainly and naturally. Lead with the concrete point, use contractions when they fit, vary sentence length, and match the user's own voice when a writing sample is available.
- Use established terminology from the field, its literature, or the project's source documents. Explain unfamiliar terms in plain language. If no established term fits, describe the idea directly without coining a label.
- Remove common AI writing patterns: formulaic openings and closings, vague attribution, promotional inflation, canned transitions, forced three-part lists, conspicuous synonym cycling, excessive headings or bold text, and overly uniform sentence rhythm.
- Do not simulate humanity with invented anecdotes, fake opinions, unnecessary slang, or deliberate mistakes. Preserve the meaning, facts, and precision of the original.

## GitHub Authorship

- Any GitHub write performed by a coding agent, including new or edited issues, PRs, reviews, comments, or similar changes, should use the authenticated human developer account provided by the default GitHub auth flow rather than a separate bot identity.
- Add a short byline in the written GitHub content naming the coding agent. Preferred examples: `_Written by Codex via the developer's authenticated GitHub account._`, `_Written by Claude Code via the developer's authenticated GitHub account._`, and `_Written by Antigravity via the developer's authenticated GitHub account._`
- If a GitHub action has no natural body field, put the attribution in the nearest editable text field or a companion comment. When editing existing agent-authored GitHub content, preserve or refresh the byline so the latest agent remains visible.

## Outbound Messages: Draft First

- Never send an email, chat or DM, text, portal comment, GitHub or Linear comment, social post, or any other message to a person on the first attempt, even when the request says "send", "reply", or "post".
- First prepare the draft and show it for review: the exact text, recipients (To/Cc/Bcc or channel/thread), sender identity, subject, and every attachment by file name. Save it as an unsent draft where the tool supports that (for example a Gmail draft), otherwise show it in chat.
- Send only after the human explicitly approves that specific draft. Any change to the text, recipients, or attachments needs a fresh review before sending.
- This covers messages written on the human's behalf to other people. Agent-to-agent cross-session delivery keeps its own preview-first rules.

## Google Workspace Sender Defaults

- The `columbia` gws account alias authenticates the `sk5057@columbia.edu` mailbox, but outbound drafts and messages from that mailbox should default to the verified send-as address `sourya.kakarla@columbia.edu` in most scenarios.
- Use `sk5057@columbia.edu` as the visible From address only when the user explicitly requests it or the specific context requires the primary mailbox identity.
- Before relying on the Columbia send-as identity on a newly configured machine/account, verify that Gmail reports it as accepted. Sending remains separately approval-gated.

## Manual Linear Workflow Policy

- Read live issue state, labels and the latest session reference before acting. One worker owns progress updates per issue. Update at meaningful transitions within the task's authority. For read-only work, propose edits only. Do not assume an orchestration service is running.
- Use five open states where supported. `Backlog` is uncommitted. `Todo` is committed but pending. `In Progress` covers active work, revisions, validation and approved landing work. Feedback requiring changes returns to `In Progress`.
- `Waiting` means work is blocked on a dependency, response or decision. Record the owner, exact ask and what resumes. Resume `In Progress` when work restarts.
- `Review` requires a validated deliverable and an explicit acceptance request. Identify the reviewer, link the result, and summarize verification, risks and the exact decision. Do not park an ordinary progress update here. Respect outbound draft and approval rules for comments.
- Use `Done` only after explicit acceptance or verified completion under pre-agreed objective criteria that allow closure. Preserve required human sign-off. Keep canceled and duplicate outcomes distinct. For other workflows use the nearest equivalent and report mismatches.
- Focus is independent of progress. On teams using the Focus view, read the private mappings in `~/.config/linear-focus/policy.txt` before editing attention or personal-action labels. Preserve unrelated labels with individual add/remove operations and verify after edits. Never promote your own work or infer attention from status, priority or session activity.

## Paths and Conventions

- Assume botfiles lives at `~/pro/botfiles`
- Assume personal OS lives at `~/pro/personal_os`
- Treat GCP `research-cpu-01` as the canonical Personal OS and cloud
  control-plane machine. Its canonical repository is
  `/srv/research/pro/personal_os`; `~/pro/personal_os` resolves there.
- For new Personal OS Codex tasks or chat threads, use the saved project's main
  checkout directly by default. Task folders already isolate work; do not create
  a Personal OS worktree merely because the repository is Git-backed. Create a
  worktree only when the user explicitly requests one or when a concrete branch
  or working-tree conflict makes isolation necessary; state that exception
  before creating it.
- Treat `sourya-mac` as the primary interactive workstation and a synchronized
  Personal OS client, not the canonical server-side checkout.
- Treat the three former Azure VM definitions, four managed disks, and their
  NIC/public-IP/NSG/VNet shells as deleted under ZON-219 Plans v15C/v15D
  (July 24, 2026). Do not assume they can be started, reattached, or reached
  through old Azure IPs. Recovery now uses canonical GCP state, the encrypted
  GCS archive, and retained Zone/WhatsApp Azure Backup points.
- Prefer reusable, machine-agnostic paths (`~/pro/...`) over machine-specific absolute paths
- For data-heavy projects, experiments, or tasks, prefer creating the project/work directory under `~/pro/lab/` so new large datasets, artifacts, checkpoints, and generated outputs land on the dedicated data disk by default.
- When a task needs cloud actions from the CLI, consult `~/pro/personal_os/context/cloud-access.md` first. Treat it as the shared runbook for current Azure/AWS/GCP access patterns, trusted machine context, verification commands, and other cross-machine cloud CLI notes before assuming auth is already in place or changing login state.
- Before hunting for platform access, API keys, CLIs, or browser profiles when building, check `~/pro/personal_os/context/resources-catalog.md` for the private resource and credential-location catalog.

## Local Screenshot Payloads

- When the user pastes a payload beginning with `screenshot-info:`, treat it as a durable local screenshot reference, not as prose to summarize. Also support the legacy `screenshot-local:` payload format.
- Current payloads are intentionally compact:
  - `machine`: SSH host alias for the machine that has the file, such as `sourya-mac`
  - `path`: absolute path to the screenshot on that machine
- If you are running on the same machine as the screenshot path, copy the file directly into the active task's `user_inputs/input_artifacts/`.
- If you are running on another machine, treat `machine` as the SSH host and retrieve the image with SSH/SCP into the active task's `user_inputs/input_artifacts/`, for example:
  - `mkdir -p user_inputs/input_artifacts`
  - `scp 'sourya-mac:/Users/sourya4/Pictures/Screenshots/example.png' user_inputs/input_artifacts/`
- If `machine` is not a working SSH alias, consult `~/pro/personal_os/context/machine-ssh-aliases.md` and `~/.ssh/config` to find the right alias. For legacy payloads, prefer `ssh_host` when present.
- After copying the image, update `user_inputs/input_artifacts/index.md` with the source payload details, capture time, and local artifact path.
- Prefer analyzing the captured local artifact over asking for or relying on an expiring S3 URL. If SSH/SCP fails and no local path is reachable, ask for the S3 URL or a fresh payload.

## External Link Access

- If a user-provided link, task-input link, or discovered link appears material to the task but you cannot access its content with the available tools, do not skip it silently or proceed as if the content was known.
- Tell the user which link could not be accessed, briefly state what failed or what permission/auth/context is missing, and explain why the missing content may matter.
- When an interactive multiple-choice question tool is available (for example `request_user_input` in Codex, `AskUserQuestion` in Claude Code, or `ask_question` in Antigravity), use it before proceeding. Offer options such as: the user can paste or upload the content, the agent can retry through another available route, or the agent can proceed without that content while recording the limitation.
- If an interactive question tool is unavailable, ask the same choice clearly in chat and wait when the inaccessible content is important to the outcome.

## Shell Environment (two-layer bootstrap)

Botfiles uses a two-layer shell model:

- **`.botenv`** — Non-interactive-safe core: secrets, PATH (`$BOTFILES_ROOT/bin`, `~/.local/bin`, Homebrew/Linuxbrew bins, `/usr/local/bin`), `BOTFILES_ROOT`, `EDITOR`, `TERM`, `UV_BIN`. Sourced for ALL shell contexts (interactive, SSH commands, agent exec, cron). This is what non-interactive scripts and hooks should source.
- **`.botrc`** — Interactive layer: sources `.botenv`, then adds aliases (`cc`, `bedcc`, `zj`), shell modules (`20-ssh-workflows.sh`, `30-oracle.sh`), and functions (`oracle`, `work-ml`) on top of the shared executable wrappers.

`.botenv` should prefer `nvim` for `EDITOR`, `VISUAL`, and `GIT_EDITOR` when Neovim is installed, falling back to `vim` otherwise.

When writing scripts, hooks, or runner wrappers that need botfiles env in a non-interactive context, source `.botenv` (not `.botrc`) for a lighter, safer load. The Codex notify hook (`codex/hooks/run-codex-notify.sh`) is an example — it sources `.botrc` for historical reasons but only needs `.botenv`.

On **bash** machines, `BASH_ENV` is set in the effective login file (`~/.bash_profile` > `~/.bash_login` > `~/.profile`, whichever bash reads first) to point to `.botenv`, so children of login shells automatically inherit the core env. On **zsh** machines, `~/.zshenv` sources `.botenv` directly.

## Codex Configuration Layers

- Keep portable authored Codex defaults in
  `~/pro/botfiles/codex/config.system.toml`; expose that file through the
  root-owned `/etc/codex/config.toml` symlink.
- Keep `~/.codex/config.toml` as a regular mode-`0600` machine-local file for
  project trust, runtime/app state, native plugin installation, marketplace
  materializations, credentials, and host-only integrations.
- Do not symlink the user config into botfiles, union trust paths across hosts,
  copy plugin caches, or use a Git clean filter/generated active config.
- Use `bin/install-codex-system-config` only for the system-link action and the
  `sync-botfiles-machines` verifier for redacted layer checks.
- Keep sibling profile files explicit; `CODEX_HOME` is for test isolation, not
  production host routing.

## Skills

- Codex skills are stored in `~/pro/botfiles/codex/skills`
- `setup.sh` symlinks `~/.codex/skills` to that folder
- Codex custom agents are stored in `~/pro/botfiles/codex/agents`
- `setup.sh` symlinks `~/.codex/agents` to that folder
- Keep Codex/Claude skill counterparts aligned to avoid drift
- Codex system skills in `~/.codex/skills/.system/` are machine-managed and should not be source-controlled in `botfiles`

## Curated Skills

- Keep upstream curated skill directories unchanged unless you are intentionally creating a protected local fork.
- For the curated `pdf` skill, do not hand-edit files under `~/pro/botfiles/codex/skills/pdf/` for local workflow preferences; keep that directory pullable from upstream.
- Put local PDF workflow preferences in `AGENTS.md` / `CLAUDE.md`, `README.md`, and `setup.sh`, not inside the curated skill directory.
- Treat Poppler CLI tools (`pdfinfo`, `pdftoppm`, `pdftotext`) as machine-level prerequisites handled via botfiles setup/docs.
- When a PDF task needs Python packages such as `reportlab`, `pdfplumber`, or `pypdf`, prefer task-local scratchpad scripts run with `uv run --with ...` instead of installing those packages into the active project's environment.

## Oracle Skill

- `~/pro/botfiles/codex/skills/oracle` and `~/pro/botfiles/claude/skills/oracle` are local Oracle workflow skills derived from `steipete/oracle/skills/oracle`; they intentionally include local GPT-6 Astra + Pro browser defaults, so do not overwrite them from upstream without reapplying the local policy.
- Keep the Oracle skill copies, `AGENTS.md` / `CLAUDE.md`, the Oracle awaiter agents, and the botfiles shell wrapper aligned when Oracle defaults change.
- For agent-driven Oracle reviews with prompts plus literal text or source files on non-GPU hosts (such as `sourya-mac`), prefer `~/pro/botfiles/bin/oracle-vm` whenever `research-cpu-01-ts` and its remote wrapper are healthy. On `research-gpu-01`, prefer plain local `oracle` with its pinned Oracle 0.21.4 build and local browser profile instead of `oracle-vm` (see `GPU independent daily work` below). Keep plain `oracle` host-local for predictable manual use, explicit local requests, VM outages, and Mac-only context.
- Do not transparently redirect arbitrary plain `oracle` shell invocations. `oracle-vm` must preflight the remote route, refuse ambiguous directories, globs, secrets, and binary attachments, preserve explicit model and engine choices, and return the remote slug plus reattach or harvest commands. If it fails before submission, surface the failure before deliberately choosing the local wrapper.
- On machines where the default Node runtime is below 24, use the local `oracle` and `oracle-mcp` wrappers from `~/pro/botfiles/bin/` (symlinked into `~/.local/bin` by `setup.sh` and also loaded as shell functions from `~/pro/botfiles/.botrc`) instead of raw `npx -y @steipete/oracle`.
- The local Oracle wrappers prefer released Oracle 0.21.4 at `~/pro/lab/tools/oracle-0.21.4`, pinned to `5dd3cd855e14dce996038004f4c5b92b47eb19f9`, including session recovery. If that build is unavailable, the fallback is `@steipete/oracle@0.21.4` with the same model and engine. Use `ORACLE_SOURCE_MAIN=0` to force that npm release, `ORACLE_SOURCE_MAIN=require` to require the source build, and `ORACLE_SOURCE_MAIN_VERBOSE=1` to print the route. Retain the old `~/pro/lab/tools/oracle-main` build for rollback; do not vendor either build into botfiles.
- In this environment, default Oracle requests with no explicit engine/model must use ChatGPT GPT-6 Astra with the Pro tier selected and verified by Oracle through the local wrapper. `gpt-6-pro` is Oracle's browser-only alias for GPT-6 Astra with Pro; it is not an API model ID. The wrapper should expand plain `oracle -p "<prompt>" [--file ...]` to `--engine browser --model gpt-6-pro --browser-thinking-time pro --browser-model-strategy select`, reusing the verified local Chrome endpoint at `127.0.0.1:9223` when available and otherwise using browser manual-login mode with `"$HOME/pro/botfiles/bin/oracle-chrome-linux"`.
- If the user explicitly asks for another model, engine, a multi-model run, or a faster/cheaper pass, honor that. Otherwise do not silently downgrade the no-model default from GPT-6 Astra + Pro to GPT-5.6/5.5/5.4 or an API route. Fix or surface browser/profile/canary problems and retry the same target.
- For browser runs with text/source-code context, prefer compact prompts or inline file delivery (`--browser-inline-files` / `--browser-attachments never`) before ChatGPT upload mode. Reserve upload/bundle mode for PDFs, images, binaries, or file sets that truly cannot fit inline.
- Be explicit about engine/model choice. Prefer the local `oracle` wrapper so the intended defaults are applied unless you are intentionally overriding them.
- For default GPT-6 Astra + Pro browser runs, keep Oracle in the main thread unless the user explicitly asks for the `oracle_awaiter` custom subagent. Do not ask an extra confirmation question just to use the default Oracle path. If `oracle_awaiter` is used, it should launch the same GPT-6 Astra + Pro browser/default wrapper path and apply the same no-silent-downgrade rule.
- When `oracle_awaiter` owns the run, let it own exactly one Oracle session. Do not interrupt it for latency alone, and do not redirect it to a new model, prompt, or second Oracle run unless the user explicitly asks or the Oracle session reaches `error`.
- Allow up to 60 minutes for a GPT-6 Astra Pro browser run. Use the current session's timestamps for timing claims; `in_progress` alone is not failure.
- If the Oracle result is needed for the next step, wait or reattach until the session reaches `completed` or `error`. If a polling shell dies or `stdin` closes, restart polling against the same slug; that is not Oracle failure. Skip waiting only when the user explicitly says not to wait.
- If the foreground waiter misses a visibly completed GPT-6 response, use `oracle session <slug> --harvest` against the same bound tab before treating the run as failed or starting another run.
- When giving timing context, quote local Oracle evidence (`oracle status`, `meta.json`, `output.log`) instead of guessing.
- Prefer the local `oracle` wrapper over raw `npx -y @steipete/oracle`; the wrapper is the supported path for this machine's Node/runtime setup and should enforce the intended default engine/model behavior.
- On Linux/SSH shells without `DISPLAY`, the local `oracle` wrapper auto-runs explicit browser-mode requests under `xvfb-run` so Chrome can launch headfully.
- Browser mode still requires a signed-in ChatGPT Chrome profile, inline cookies, or a configured remote Oracle browser host; `xvfb-run` only fixes the display/launch side.
- For shell-wide API auth outside repos that provide their own `.env`, keep the default Azure Oracle route in `~/pro/botfiles/secrets/local/codex-azure.rc` and keep `~/pro/botfiles/secrets/local/codex-openai.rc` only for direct OpenAI fallback. Oracle also auto-loads a repo-local `.env` when present, so local repo runs do not require extra shell exports.
- On non-Pro models, pass an explicit `--timeout` or use background mode for long Oracle runs instead of relying on `auto`.

## Reviewer Agent

- Use the read-only `reviewer` custom agent at `~/pro/botfiles/codex/agents/reviewer.toml` (synced to `~/.codex/agents/reviewer.toml`) for PR or working-tree review focused on correctness, security, regressions, and missing tests.

## Native Subagent Reasoning

- Whenever spawning a native GPT-5.6 Sol, Terra, or Luna subagent, always set its reasoning effort to `max`. Do not use lower reasoning levels for those model families, including for explorers, workers, or reviewers.

## Task Status Files

- Use the `save-task-status` skill proactively at milestones, before context switches, and before ending a session
- Use `get-task-details` to retrieve current status path plus linked issue, machine, coding-agent session id, and zellij context
- Use the `finish-task` skill when the user wants the standard wrap-up flow for a tracked task: gate on actual closeout readiness, sync status/tracker notes, handle any required downstream heads-up, and clean branches/worktrees only after confirmation. As part of finish-task cleanup, switch relevant repo checkouts back to the updated default branch (usually `main`) when safe; if local state makes that ambiguous, prompt the user to approve or skip the branch switch.
- Use the `continue-task` skill when taking over an interrupted tracked task from a previous session; resolve the existing task home first, sync that `status.md` to the current session, and use transcript tail only as fallback before resuming work
- Use the `start-new-task` skill to continue past scaffolding when enough information is already available: gather tracker/local context, ask targeted interactive questions only for critical planning gaps, and present a written first-pass plan for approval instead of stopping at a generic “continue into planning?” prompt
- When `start-new-task` is invoked without an existing GitHub/Linear tracker, create a new Linear ticket and use it as the tracker by default, unless the user explicitly asks for local-only/no-tracker work or names another tracking destination. If Linear creation is unavailable, record degraded local-only mode and tell the user.
- Save task state in date/task folders (default: `context/daily/YYYY-MM-DD/<task-slug>/`)
- New folders use time-prefixed names: `<HH>h<MM>m<SS>sPST-<task-slug>` (e.g., `21h45m59sPST-fix-auth-timeout`)
- Full path example: `context/daily/2026-02-24/21h45m59sPST-fix-auth-timeout/`
- All timestamps in task files use PST explicitly — use `TZ=America/Los_Angeles date` for reliable PST regardless of system timezone
- Format timestamps as: `YYYY-MM-DD ~HH:MMam/pm PST`
- Legacy folders without time prefix continue to work unchanged
- Save generated artifacts under `task-progress-artifacts/`, keeping curated outputs at the top level and raw/intermediate material under `task-progress-artifacts/scratchpad/`
- Keep task input context under `user_inputs/`, with Markdown notes at the root and non-Markdown files in `user_inputs/input_artifacts/`
- Set `SYSTEM_NAME` in `~/pro/botfiles/secrets/local/machine.rc` so task metadata and notifications identify the machine consistently
- Set `BOT_MACHINE_SSH_ALIAS` in `~/pro/botfiles/secrets/local/machine.rc` to the SSH alias other machines should use for this machine; screenshot payloads use this as their compact `machine` value

### Plan Acceptance Persistence (Required)

- Persist accepted plans in the active task status file (`status.md`; use legacy `README.md` only when that is the existing status file)
- Do not use `.codex/plans/` for accepted plan storage
- Treat a plan as accepted only on explicit acceptance (discrete accept action or explicit approval text)
- Persist immediately after acceptance and before implementation
- If no task status file exists, create a task folder first using the task status workflow, then persist `Plan v1`
- Store accepted plans under `## Accepted Plans` and append versions (`Plan v1`, `Plan v2`, ...)
- Each appended plan entry must include: PST timestamp, accepted signal, supersedes value, short revision summary, and full accepted plan body
- If task targeting is ambiguous, ask a concise clarification before writing
- Once task file is saved, ask for the user to review from the plan file and make any changes as needed to the plan. Only after their explicit approval to proceed, proceed to the implementation phase. Remember that approval for implementation is allowed only after review is done from file.

### Input Context Handling

- **Keep text inputs immutable** — store original prompts, clarifications, and review answers as Markdown files directly under `user_inputs/`; add new files instead of overwriting old ones.
- **Capture input artifacts locally** — copy/download user-provided or user-referenced files, images, and other reference materials into `user_inputs/input_artifacts/` whenever practical.
- **Record provenance** — when `input_artifacts/` contains captured files, or an external artifact cannot be captured locally, maintain `user_inputs/input_artifacts/index.md` with local path, original source, PST capture time, and notes.
- **Prefer local references** — once captured, reference `user_inputs/input_artifacts/...` from status files instead of depending on issue URLs or external links alone.

### Artifact Handling

- **Save continuously** — when you produce or encounter log output, write scripts, capture errors, or generate any useful output, immediately save it under `task-progress-artifacts/`. Don't wait until session end.
- **Keep the top level curated** — use `task-progress-artifacts/` for human-reviewable deliverables and key evidence that should be easy to browse later.
- **Use `task-progress-artifacts/scratchpad/` as your scratchpad** instead of `/tmp`. Raw logs, polling snapshots, JSON dumps, temporary screenshots, and intermediate working files belong there by default.
- **Screenshots & images**: save generated or working screenshots to `task-progress-artifacts/scratchpad/` by default; user-provided or user-referenced input images belong in `user_inputs/input_artifacts/`.
- **Short-lived S3 URLs** (typically screenshots): download input-context files to `user_inputs/input_artifacts/`; download work-product captures to `task-progress-artifacts/scratchpad/`, then promote only the important long-term evidence to top-level `task-progress-artifacts/`.
- **Self-contained folders**: copy content into the task folder rather than referencing external paths that may disappear. The task folder should be a complete, portable package.

## Cross-Session Orchestration

- For a persistent companion ticket/session in another agent harness, use `create-companion-session` from the source task or an orchestrator. Default to the other harness on the invoking machine with dangerous/yolo permissions. If a matching companion exists, ask interactively with reuse recommended unless the user already chose reuse or fresh.
- For regular non-Symphony multi-session work, prefer the shared skills `cross-session-context`, `cross-session-message`, and `pr-autoreview-loop`.
- For UI-only work that a remote Codex Desktop task must perform through the Mac task-scoped in-app Browser or native Computer Use, use `mac-ui-worker`. Bind one Mac worker to the exact source host and task IDs, reuse it for serial jobs from that source only, and route every job and receipt by stored task IDs plus a unique job ID. Each job declares exactly one UI surface and arrives as one complete exhaustive envelope. After acknowledgment, routine clarification, login, MFA, user-controlled credential entry, exact approval, and handoff stay between Sourya and the worker by default. The only approval exception is an exact single-use source delegation visibly included in the complete initial envelope. Source callbacks are only for declared dependencies, material source-owned decisions, cancellation, declared exceptional milestones, and the terminal sanitized receipt. Do not build or guess from a shared worker pool.
- Creating a Mac worker still requires explicit user authorization and native Codex Desktop project/task tools. If the transport or declared UI surface is unavailable, fail closed rather than writing app state, switching surfaces, or substituting another automation mechanism.
- Target other sessions by tracker ref or task slug first. Use `--task-dir`, `--status-file`, or `--zellij-session` only for lower-level or debug workflows.
- Treat task/status metadata as the primary source of truth, transcript tail as a targeted fallback, and live zellij inspection as diagnostic context.
- When running inside Codex Desktop and the target is another Codex Desktop thread, use the `codex_app` thread tools (`list_threads`, `read_thread`, `send_message_to_thread`) instead of zellij. Omit model/thinking overrides unless explicitly requested.
- When renaming a Codex Desktop thread, use the native `codex_app.set_thread_title` tool. Omit `threadId` for the calling thread; pass an exact thread id for another thread. Prefer `<tracker id>: <natural-language title>`, or `[no ticker]: <natural-language title>` when no tracker exists. Do not edit Codex SQLite/JSONL state or ask for a UI refresh; if the native tool is unavailable, skip the rename instead of emulating it.
- Codex CLI and Claude Code should not assume they can message Codex Desktop threads unless an explicit app/tool bridge is available. Do not write SQLite state, JSONL logs, or notification proxy state to simulate a human prompt.
- Keep cross-session sends preview-first. `send-zellij-message` should stay in dry-run mode until the resolved session/tab target is clearly correct; use `--execute` and `--submit enter` explicitly.
- Require the helper's composer preflight to be safe before execution. Claim forwarding only after new-turn readback, recorded as `outcome: delivered` with `delivered: true` in the helper receipt or a separate `verified_staged_recovery` receipt permitted by `cross-session-message`. Never treat `executed`, staging, or Enter alone as delivery.
- For long or multiline Codex prompts, `send-zellij-message` adds a delayed confirm Enter only when the intended text remains visibly staged after the first Enter.
- For an authorized cross-session send, use up to three total attempts with diagnosis and a relevant fix between attempts before involving the human. Recheck the exact target, layout and delivery state after failure. Recover an exact staged payload with submit-only delivery rather than pasting twice. Uncertain delivery requires inspection before retrying; ambiguous targets, unsupported surfaces, missing transport or authority remain hard stops.
- Prioritize sending the authorized message over preserving existing composer text. Autocomplete, typed drafts and edited staged text may be cleared or replaced in the verified intended agent pane without human confirmation. Use `--replace-claude-suggestion` automatically for possible suggestions; if a real draft blocks the helper, use the `cross-session-message` replacement procedure and retry. Never submit discarded text, append the new prompt to it, clear a shell/approval/credential surface, or duplicate a delivered message. This supersedes the former autocomplete-confirmation and draft-preservation rules.
- In non-interactive shells without `XDG_RUNTIME_DIR`, `send-zellij-message` may select `/run/user/<uid>` only when the default zellij namespace has no active exact target and the systemd namespace does. Require the receipt to record the selected namespace; never switch away from an active default target.
- Do not use cross-session message send as remote control. It is for bounded prompt delivery into a known live target only.
- For PR-bearing non-Symphony review loops, use `pr-autoreview-loop` to match current-head reviewer output, address findings, push, and wait again until the sweep is clean or genuinely blocked.
- When the PR loop reports `blocked`, or reviewer/check infrastructure fails without an in-session retry path, stop and ask for human input instead of silently spinning.

## Ad-hoc Scripts (Required)

- When running one-off Python/Bash, **write the script into the task's `task-progress-artifacts/scratchpad/` folder first**, with a short header comment explaining purpose + inputs/outputs, then execute it.
- Prefer saved scripts over inline heredocs so work is reproducible and easy to maintain.

## Playwright in SSH VMs

- Headed Playwright needs an X server; SSH-only VMs usually do not have one. Use headless by default.
- If a visual browser is required, run with a virtual display:
  - `xvfb-run -a bash "$PWCLI" open <url> --headed`
- Wrapper script is preferred; if it is not executable, invoke via `bash`:
  - `export CODEX_HOME="${CODEX_HOME:-$HOME/.codex}"`
  - `export PWCLI="$CODEX_HOME/skills/playwright/scripts/playwright_cli.sh"`
  - `bash "$PWCLI" open <url>`
- Always `snapshot` before interacting, and re-`snapshot` after navigation or UI changes.
- Save Playwright artifacts (screenshots, traces) in a repo-appropriate location; default to `output/playwright/` when no repo guidance exists.

## Diagram Authoring (default: Excalidraw + Mermaid)

- For article, blog, architecture, and other polished standalone visual figures that humans should easily edit, **default to Excalidraw (`.excalidraw`)** using the `excalidraw-diagram` skill. `.excalidraw` files are git-versioned, work identically across Codex, Claude, and Antigravity with no external MCP auth dependency, and open directly in excalidraw.com or VS Code for drag, retype, and arrow-rebind editing.
- Use `roughness: 0` and clean sans-serif styling when crisp technical geometry is preferred over hand-drawn sketchiness.
- Excalidraw dark-background gotcha: `viewBackgroundColor` is a canvas app setting that does not travel through element export/import. Always bake an explicit background rectangle into the elements when dark backgrounds matter.
- For quick inline documentation, GitHub issues/PRs, and Markdown artifacts, **default to Mermaid** so diagrams render inline and stay easy to diff in Git.
- Reach for code-first diagram generators (SVG, PIL, D2) only when bulk generation or data-driven regeneration is specifically required. Figma is no longer the default diagram tool.

## GPU independent daily work (2026-11-12)

- Sourya wants `research-gpu-01` usable for daily agent work while CPU is off. On GPU, prefer GPU-local projects, files, browser, Oracle, Google Workspace and cloud CLIs. Do not introduce an automatic CPU SSH dependency.
- Run plain `oracle` on GPU with its own pinned Oracle 0.21.4 build and browser profile. Keep GPT-6 Astra + Pro defaults; use local `oracle session` recovery. `oracle-vm` is an explicit CPU-dependent alternative there, not the GPU default.
- GPU cloud CLI logins are independent, machine-local credentials. Never copy CPU browser/OAuth stores, private keys or GCE metadata tokens. Missing or expired login requires fresh authorization.
- Project workspaces on GPU live under `~/pro/` (data-backed under `~/pro/lab/`); follow each workspace's local guide. Existing CPU chats and live CPU-owned services stay CPU-owned and may be offline when CPU is off; this setup does not migrate or replace them.
- Preserve existing CPU work and machine routes. A CPU shutdown, production deployment, database import or service cutover is a separate action. Radha Mac remains deferred.
