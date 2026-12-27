# SSH aliases for the three interactive workstations. Override in machine.rc.
: "${BOT_CPU_HOST:=work-cpu}"
: "${BOT_GPU_HOST:=work-gpu}"
: "${BOT_MAC_HOST:=work-mac}"
# Drop retired defaults when reloading an existing shell.
case "${BOT_ML_HOST_PRIMARY:-}" in
  ""|ladduu-dev-ml-vm*) BOT_ML_HOST_PRIMARY="$BOT_GPU_HOST" ;;
esac
case "${BOT_ML_HOST_FALLBACK:-}" in
  ""|ladduu-dev-ml-vm*) BOT_ML_HOST_FALLBACK="" ;;
esac
case "${BOT_CURSOR_ML_HOST_PRIMARY:-}" in
  ""|ladduu-dev-ml-vm*) BOT_CURSOR_ML_HOST_PRIMARY="$BOT_ML_HOST_PRIMARY" ;;
esac
case "${BOT_CURSOR_ML_HOST_FALLBACK:-}" in
  ""|ladduu-dev-ml-vm*) BOT_CURSOR_ML_HOST_FALLBACK="$BOT_ML_HOST_FALLBACK" ;;
esac
unset -f work-arya work-arya-ssh work-arya-mosh work-agent work-agent-ssh work-agent-mosh marya magent 2>/dev/null || :
: "${BOT_CURSOR_ML_PATH:=/srv/research/pro}"
# Keep mosh usable in Ghostty by default.
# --no-init avoids sending smcup/rmcup (alternate-screen init), which can make
# touchpad scroll behave like Up/Down keys in some Ghostty + mosh sessions.
# References:
# - https://github.com/ghostty-org/ghostty/discussions/4617
# - https://www.manpagez.com/man/1/mosh/ (see --no-init)
: "${BOT_MOSH_NO_INIT:=1}"

_bot_mosh_connect() {
  local host="$1"
  shift

  if [ "${BOT_MOSH_NO_INIT}" = "1" ]; then
    mosh --no-init "$host" "$@"
  else
    mosh "$host" "$@"
  fi
}

_bot_ssh_validate_session_name() {
  case "${1:-}" in
    "")
      return 1
      ;;
    *[!A-Za-z0-9._:-]*)
      return 1
      ;;
    *)
      return 0
      ;;
  esac
}

_bot_ssh_pick_reachable_host() {
  local host
  for host in "$@"; do
    [ -n "$host" ] || continue
    if ssh -o BatchMode=yes -o ConnectTimeout=5 "$host" "exit" >/dev/null 2>&1; then
      printf "%s\n" "$host"
      return 0
    fi
  done
  return 1
}

_bot_zellij_workflow_script() {
  printf "%s\n" "${BOTFILES_ROOT:-$HOME/pro/botfiles}/shell/work-zellij"
}

_bot_run_zellij_workflow() {
  local workflow_script
  workflow_script="$(_bot_zellij_workflow_script)"

  if [ ! -x "$workflow_script" ]; then
    echo "work-zellij helper not found or not executable: $workflow_script"
    return 1
  fi

  "$workflow_script" "$@"
}

# Resolve self locally even on machines without a self SSH alias.
_bot_work_target() {
  local host fallback=""
  case "$1" in
    cpu) host="$BOT_CPU_HOST" ;;
    gpu) host="$BOT_GPU_HOST" ;;
    mac) host="$BOT_MAC_HOST" ;;
    ml) host="$BOT_ML_HOST_PRIMARY"; fallback="$BOT_ML_HOST_FALLBACK" ;;
    *) return 1 ;;
  esac
  if [ "$host" = "${BOT_MACHINE_SSH_ALIAS:-}" ]; then
    printf '%s\n' local
  else
    [ "$fallback" != "$host" ] || fallback=""
    _bot_ssh_pick_reachable_host "$host" "$fallback"
  fi
}

_bot_work_connect() {
  local host
  host="$(_bot_work_target "$1")" || {
    echo "Cannot reach $1 over SSH. Check Tailscale and the SSH alias." >&2
    return 1
  }
  if [ "$host" = local ]; then
    work-here "${3:-}"
  elif [ -n "${3:-}" ]; then
    _bot_run_zellij_workflow connect --mode remote --transport "$2" --host "$host" --session "$3"
  else
    _bot_run_zellij_workflow connect --mode remote --transport "$2" --host "$host"
  fi
}

work-cpu() { _bot_work_connect cpu ssh "$@"; }
work-gpu() { _bot_work_connect gpu ssh "$@"; }
work-mac() { _bot_work_connect mac ssh "$@"; }
work-ml() { _bot_work_connect ml mosh "$@"; }
work-ml-ssh() { _bot_work_connect ml ssh "$@"; }

work-here() {
  if [ -n "${1:-}" ]; then
    _bot_run_zellij_workflow connect --mode local --transport local --session "$1"
    return $?
  fi

  _bot_run_zellij_workflow connect --mode local --transport local
}

# Raw shell shortcuts (no zellij attach), useful for quick ad-hoc sessions.
mml() {
  local host
  host="$(_bot_ssh_pick_reachable_host "$BOT_ML_HOST_PRIMARY" "$BOT_ML_HOST_FALLBACK")" || {
    echo "No reachable host found in candidates: $BOT_ML_HOST_PRIMARY $BOT_ML_HOST_FALLBACK"
    return 1
  }

  if command -v mosh >/dev/null 2>&1; then
    if _bot_mosh_connect "$host"; then
      return 0
    fi
    echo "mosh failed for ${host}; falling back to ssh."
  else
    echo "mosh is not installed; falling back to ssh."
  fi

  ssh "$host"
}

# Cursor Remote-SSH shortcut for the ML VM (SSH transport, not mosh transport).
cursor-ml() {
  local host
  local remote_path
  local remote_uri

  if ! command -v cursor >/dev/null 2>&1; then
    echo "cursor CLI is not installed or not in PATH."
    return 1
  fi

  host="$(_bot_ssh_pick_reachable_host "$BOT_CURSOR_ML_HOST_PRIMARY" "$BOT_CURSOR_ML_HOST_FALLBACK")" || {
    echo "No reachable host found in candidates: $BOT_CURSOR_ML_HOST_PRIMARY $BOT_CURSOR_ML_HOST_FALLBACK"
    return 1
  }

  remote_path="${1:-$BOT_CURSOR_ML_PATH}"
  remote_uri="vscode-remote://ssh-remote+${host}${remote_path}"
  cursor --reuse-window --folder-uri "$remote_uri"
}
