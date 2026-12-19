#!/usr/bin/env bash
# Show the status of local services and query the backend health endpoint.
source "$(dirname "$0")/lib/common.sh"
set +o errexit

check() {
  local name="$1" host="$2" port="$3" url="$4" pid owner
  if port_in_use "$port"; then
    owner="$(port_owner "$port")"
    pid="$(service_pid "$name" || echo "external")"
    ok "$(printf '%-16s %-28s listening (%s; managed PID: %s)' "$name" "$url" "$owner" "$pid")"
  else
    warn "$(printf '%-16s %-28s not running' "$name" "$url")"
  fi
}

check mqtt            "$MQTT_HOST"      "$MQTT_PORT"            "mqtt://$MQTT_HOST:$MQTT_PORT"
check backend         "$BACKEND_HOST"   "$BACKEND_PORT"         "http://$BACKEND_HOST:$BACKEND_PORT"
check dashboard       "$DASHBOARD_HOST" "$DASHBOARD_PORT"       "http://$DASHBOARD_HOST:$DASHBOARD_PORT"
check heart_guard_web "127.0.0.1"       "$HEART_GUARD_WEB_PORT" "http://localhost:$HEART_GUARD_WEB_PORT"

if pid="$(service_pid subscriber)"; then
  ok "$(printf '%-16s %-28s running (managed PID: %s)' subscriber "mqtt ingest -> database" "$pid")"
else
  warn "$(printf '%-16s %-28s not running' subscriber "mqtt ingest -> database")"
fi

if port_in_use "$BACKEND_PORT"; then
  info "Backend health:"
  curl -sS --max-time 5 "http://$BACKEND_HOST:$BACKEND_PORT/api/v1/health" | "${VENV_PYTHON:-python3}" -m json.tool 2>/dev/null \
    || warn "Health endpoint did not return JSON."
fi
