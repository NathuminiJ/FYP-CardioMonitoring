#!/usr/bin/env bash
# Shared helpers for FYP-CardioMonitoring scripts. Source this file; do not execute it.
# shellcheck disable=SC2034

set -o errexit -o nounset -o pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
RUN_DIR="$PROJECT_ROOT/.run"
LOG_DIR="$PROJECT_ROOT/logs"
VENV_DIR="$PROJECT_ROOT/.venv"
VENV_PYTHON="$VENV_DIR/bin/python"
CARDIO_TRACK_DIR="$PROJECT_ROOT/cardio-track"
HEART_GUARD_DIR="$PROJECT_ROOT/heart_guard"

BACKEND_HOST="${BACKEND_HOST:-127.0.0.1}"
BACKEND_PORT="${BACKEND_PORT:-5001}"
DASHBOARD_HOST="${DASHBOARD_HOST:-127.0.0.1}"
DASHBOARD_PORT="${DASHBOARD_PORT:-8000}"
HEART_GUARD_WEB_PORT="${HEART_GUARD_WEB_PORT:-3000}"
MQTT_HOST="${MQTT_BROKER_HOST:-127.0.0.1}"
MQTT_PORT="${MQTT_BROKER_PORT:-1883}"

# Homebrew is not on PATH for non-login shells (e.g. VS Code tasks) unless ~/.zprofile configures it.
for brew_dir in /opt/homebrew/sbin /opt/homebrew/bin; do
  if [[ -d "$brew_dir" && ":$PATH:" != *":$brew_dir:"* ]]; then
    PATH="$brew_dir:$PATH"
  fi
done
export PATH

if [[ -t 1 ]]; then
  C_RESET=$'\033[0m'; C_RED=$'\033[31m'; C_GREEN=$'\033[32m'; C_YELLOW=$'\033[33m'; C_BLUE=$'\033[34m'
else
  C_RESET=""; C_RED=""; C_GREEN=""; C_YELLOW=""; C_BLUE=""
fi

info() { printf '%s[INFO]%s %s\n' "$C_BLUE" "$C_RESET" "$*"; }
ok()   { printf '%s[ OK ]%s %s\n' "$C_GREEN" "$C_RESET" "$*"; }
warn() { printf '%s[WARN]%s %s\n' "$C_YELLOW" "$C_RESET" "$*" >&2; }
die()  { printf '%s[FAIL]%s %s\n' "$C_RED" "$C_RESET" "$*" >&2; exit 1; }

require_cmd() {
  local cmd="$1" hint="${2:-}"
  command -v "$cmd" >/dev/null 2>&1 || die "'$cmd' was not found on PATH. ${hint}"
}

require_venv() {
  [[ -x "$VENV_PYTHON" ]] || die "Python virtual environment missing. Run: scripts/install_dependencies.sh"
}

port_in_use() {
  lsof -nP -iTCP:"$1" -sTCP:LISTEN >/dev/null 2>&1
}

port_owner() {
  lsof -nP -iTCP:"$1" -sTCP:LISTEN 2>/dev/null | awk 'NR==2 {print $1" (PID "$2")"}'
}

# Readiness helpers use wall-clock timeouts (SECONDS) and a per-attempt limit, so a connection
# attempt that hangs cannot stretch the overall wait beyond the requested timeout.
wait_for_port() {
  local host="$1" port="$2" deadline=$((SECONDS + ${3:-20}))
  until nc -z -G 1 -w 1 "$host" "$port" >/dev/null 2>&1; do
    [[ "$SECONDS" -ge "$deadline" ]] && return 1
    sleep 1
  done
  return 0
}

wait_for_http() {
  local url="$1" deadline=$((SECONDS + ${2:-30}))
  until curl -fsS -o /dev/null --connect-timeout 1 --max-time 2 "$url" 2>/dev/null; do
    [[ "$SECONDS" -ge "$deadline" ]] && return 1
    sleep 1
  done
  return 0
}

pid_file() { printf '%s/%s.pid' "$RUN_DIR" "$1"; }

service_pid() {
  local file; file="$(pid_file "$1")"
  [[ -f "$file" ]] || return 1
  local pid; pid="$(cat "$file")"
  if [[ "$pid" =~ ^[0-9]+$ ]] && kill -0 "$pid" 2>/dev/null; then
    printf '%s' "$pid"
    return 0
  fi
  rm -f "$file"
  return 1
}

# start_background <name> <command...>: run detached from the terminal, logging to logs/<name>.log.
start_background() {
  local name="$1"; shift
  mkdir -p "$RUN_DIR" "$LOG_DIR"
  local existing
  if existing="$(service_pid "$name")"; then
    ok "$name already running (PID $existing)"
    return 0
  fi
  printf '\n===== %s starting at %s =====\n' "$name" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" >>"$LOG_DIR/$name.log"
  nohup "$@" >>"$LOG_DIR/$name.log" 2>&1 </dev/null &
  echo "$!" >"$(pid_file "$name")"
  info "$name started (PID $!, log: logs/$name.log)"
}

_kill_tree() {
  local pid="$1" signal="$2" child
  for child in $(pgrep -P "$pid" 2>/dev/null || true); do
    _kill_tree "$child" "$signal"
  done
  kill "-$signal" "$pid" 2>/dev/null || true
}

stop_service() {
  local name="$1" pid waited=0
  if ! pid="$(service_pid "$name")"; then
    info "$name is not running"
    return 0
  fi
  _kill_tree "$pid" TERM
  while kill -0 "$pid" 2>/dev/null; do
    sleep 1; waited=$((waited + 1))
    if [[ "$waited" -ge 10 ]]; then
      warn "$name (PID $pid) did not stop after 10 s; sending SIGKILL"
      _kill_tree "$pid" KILL
      break
    fi
  done
  rm -f "$(pid_file "$name")"
  ok "$name stopped"
}
