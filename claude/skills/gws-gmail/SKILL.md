---
name: gws-gmail
description: "Gmail: Send, read, and manage email."
metadata:
  openclaw:
    category: "productivity"
    requires:
      bins:
        - gws
    cliHelp: "gws gmail --help"
---

# gmail (v1)

> **PREREQUISITE:** Read `../gws-shared/SKILL.md` for auth, global flags, and security rules. If missing, run `gws generate-skills` to create it.

```bash
gws gmail <resource> <method> [flags]
```

## Helper Commands

| Command | Description |
|---------|-------------|
| [`+triage`](#triage-unread-inbox-summary) | Show unread inbox summary (sender, subject, date) |
| [`+read`](#read-message-body-and-headers) | Read a message and extract its body or headers |
| [`gws-gmail-draft`](../gws-gmail-draft/SKILL.md) | Create an unsent Gmail draft through a named account alias |

### `+triage` (Unread Inbox Summary)

Read-only helper that prints an unread inbox summary (`table` by default, or `json` with `--format json`).

```bash
gws-account <alias> gmail +triage [--max 20] [--query 'is:unread'] [--labels] [--format table|json]
```

| Flag | Required | Default | Description |
|------|----------|---------|-------------|
| `--max` | No | `20` | Maximum messages to show |
| `--query` | No | `is:unread` | Gmail search query (for example `'from:boss'`) |
| `--labels` | No | Off | Include label names in output |
| `--format` | No | `table` | Output format (`table`, `json`, `yaml`, `csv`) |

```bash
gws-account work gmail +triage --max 5 --query 'from:boss'
gws-account work gmail +triage --format json | jq '.[].subject'
```

### `+read` (Message Body and Headers)

Extracts a message body (converting HTML-only or multipart messages to plain text by default) and optional headers.

```bash
gws-account <alias> gmail +read --id <ID> [--headers] [--format text|json] [--html] [--dry-run]
```

| Flag | Required | Default | Description |
|------|----------|---------|-------------|
| `--id` | Yes | None | Gmail message ID to read |
| `--headers` | No | Off | Include `From`, `To`, `Subject`, and `Date` headers |
| `--format` | No | `text` | Output format (`text` or `json`) |
| `--html` | No | Off | Return raw HTML body instead of plain text |
| `--dry-run` | No | Off | Validate locally without calling the API |

```bash
gws-account work gmail +read --id 18f1a2b3c4d --headers
gws-account work gmail +read --id 18f1a2b3c4d --format json | jq '.body'
```

For sending, replying, forwarding, or watch setup, inspect the raw Gmail CLI
resources below with `gws schema` and use `gws gmail <resource> <method>`.
Draft creation must use `gws-gmail-draft`; do not substitute a send helper.

## API Resources

### users

  - `getProfile` — Gets the current user's Gmail profile.
  - `stop` — Stop receiving push notifications for the given user mailbox.
  - `watch` — Set up or update a push notification watch on the given user mailbox.
  - `drafts` — Operations on the 'drafts' resource
  - `history` — Operations on the 'history' resource
  - `labels` — Operations on the 'labels' resource
  - `messages` — Operations on the 'messages' resource
  - `settings` — Operations on the 'settings' resource
  - `threads` — Operations on the 'threads' resource

## Discovering Commands

Before calling any API method, inspect it:

```bash
# Browse resources and methods
gws gmail --help

# Inspect a method's required params, types, and defaults
gws schema gmail.<resource>.<method>
```

Use `gws schema` output to build your `--params` and `--json` flags.
