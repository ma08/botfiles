# Event contract

The canonical schema is `~/pro/botfiles/agent-maintenance-schema.json`.

Machine-local events include a schema version, stable event ID, timestamp, local machine identity, harness (`codex`, `claude`, `antigravity`, or `other`), optional session pointer, repository classification, component, category, severity, sanitized one-line summary, optional local evidence pointer, fingerprint, triage state, and applied redaction markers.

The default state root is `~/.local/state/agent-maintenance/`. Override it only with `AGENT_MAINTENANCE_STATE` or `--state-root` for tests and reviewed machine-local configuration. Directories use mode 0700. Logs, locks, cursors, and generated receipts use mode 0600.

The log is append-only. Duplicate fingerprints return a successful no-change receipt. Do not edit or truncate the log to resolve an item. Resolution belongs in a later reviewed proposal or a separate append-only triage layer.
