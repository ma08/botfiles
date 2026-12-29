# Repository Guidelines

## Project Structure & Module Organization
- `claude/` holds the Claude Code configuration that gets symlinked into `~/.claude/`.
- `claude/agents/` contains source-controlled custom Claude Code subagents that sync into `~/.claude/agents/`.
- `bin/` contains repo-managed executable wrappers that must work in non-interactive shells.
- `claude/hooks/` contains Python notification hooks plus `pyproject.toml` and `uv.lock` for dependencies.
- `claude/skills/` and `codex/skills/` hold active source-controlled skills; top-level `backup_skills/` stores archived reference skills not symlinked by `setup.sh`.
- `codex/` stores the portable Codex system base, explicit profile overrides,
  custom agents, synced skills, and global instructions
  (`config.system.toml`, `*.config.toml`, `agents/`, `skills/`, `AGENTS.md`).
- `antigravity/` stores global Google Antigravity instructions (`AGENTS.md`),
  modular `rules/*.md` (`model_decision` playbooks), `skills.json` (exposing
  shared `codex/skills` with exclusions), and `hooks.json`/`hooks/` for shared
  turn-completion and `ask_question` notifications (`~/.gemini/config/`).
- `secrets/` contains centralized secret templates (`templates/`) and local runtime secret files (`local/`, git-ignored).
- `codex/skills/.system/` is machine-managed and git-ignored (may vary by OS/Codex version).
- `.botrc` sources centralized secrets from `secrets/local/*.rc` for your shell.
- `setup.sh` bootstraps the symlinks and installs hook dependencies.

## Build, Test, and Development Commands
- `./setup.sh` creates ordinary Claude/Codex symlinks without rewriting the
  machine-local Codex user config, then runs `uv sync` for hook dependencies.
- `bin/install-codex-system-config --apply` performs the only elevated action:
  install the root-owned `/etc/codex/config.toml` symlink.
- `uv tool install zotero-mcp-server==0.6.0` installs the runtime behind the
  shared Zotero route; Linux also requires `secrets/local/zotero.rc`.
- `codex plugin add sites@openai-curated-remote --json` (or legacy `sites@openai-bundled`) and
  `codex plugin add visualize@openai-bundled --json` install the supported
  shared plugin subset into machine-local runtime state.
- `cd claude/hooks && uv sync` refreshes Python dependencies after updates.
- `mkdir -p secrets/local` ensures the centralized local secret directory exists.
- `cp secrets/templates/claude-hooks.rc.example secrets/local/claude-hooks.rc` sets up WhatsApp notification secrets.
- `cp secrets/templates/codex-azure.rc.example secrets/local/codex-azure.rc` sets up Codex Azure credentials.
- `cp secrets/templates/linear.rc.example secrets/local/linear.rc` sets up the default `LINEAR_API_KEY` export for shells, hooks, and tracker tooling.
- `cd claude/hooks && uv run python test_whatsapp.py` sends a manual WhatsApp test message.
- `cd claude/hooks && uv run python ~/pro/botfiles/codex/hooks/codex_notification.py '{"type":"agent-turn-complete","last-assistant-message":"Codex test message"}'` sends a Codex-style test notification.
- `~/pro/botfiles/codex/hooks/run-codex-notify.sh '{"type":"agent-turn-complete","last-assistant-message":"Codex test message"}'` tests the same notify wrapper used by `codex/config.system.toml`.
- `printf '%s\n' '{"hookEventName":"Stop","terminationReason":"NO_TOOL_CALL","fullyIdle":true,"conversationId":"test-conv-1234"}' | ~/pro/botfiles/antigravity/hooks/run-antigravity-notify.sh --sync` tests the Antigravity notification hook wrapper used by `antigravity/hooks.json`.
- `source ~/pro/botfiles/.botrc` loads shared Claude/Codex environment variables.

## Coding Style & Naming Conventions
- Python: 4-space indents, `snake_case` functions/modules, small single-purpose scripts.
- Shell: bash scripts with explicit quoting and clear error handling (see `setup.sh`).
- Files: `snake_case.py` for Python, `kebab-case.sh` for shell utilities, uppercase for env vars.

## Testing Guidelines
- Run the automated unit and contract test suite from the repo root:
  `python3 -m unittest discover -s tests -p 'test_*.py' -v`
- Use `cd claude/hooks && uv run python test_whatsapp.py` for manual end-to-end WhatsApp notification verification.
- If you add new hooks, wrappers, or contracts, add unit coverage under `tests/` and document a quick manual smoke check in `README.md` or this file.

## Commit & Pull Request Guidelines
- Commit messages follow imperative sentence case (e.g., "Add custom Notion skill...").
- PRs should describe changes, mention any new dependencies, and note required config steps.
- This is a public repository; before every commit, verify no secrets or sensitive PII are being committed.
- Never commit files under `secrets/local/`; update templates in `secrets/templates/` if new variables are needed.

## Security & Configuration Tips
- Keep secrets in `secrets/local/*.rc` only; all runtime secret files must remain untracked.
- Keep the Linear API key in `secrets/local/linear.rc`; do not read it out of another repo's `.env` at runtime.
- `.botrc` uses strict cutover and only loads provider/hook secrets from `secrets/local/`.
- Keep `/etc/codex/config.toml` linked to `codex/config.system.toml` and
  `~/.codex/config.toml` as a regular mode-`0600` local overlay; validate paths
  before setup or migration.
- Keep native plugin installation and marketplace materializations in the
  machine-local user layer; never copy plugin caches between hosts.

## Multiple Machine Support
One of the primary use cases for this repository is to support multiple machines.
Here are some relevant files that provide context about the different machines:
- `~/pro/personal_os/context/projects.md`
- `~/pro/personal_os/README.md`

## Design & Architecture Reuse
- When making design or architecture decisions, prefer approaches that are easy for other users to reuse on their own machines with different local setups.
