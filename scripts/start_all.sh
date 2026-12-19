#!/usr/bin/env bash
# Start every local service in the background:
#   MQTT broker (127.0.0.1:1883) → Flask backend (127.0.0.1:5001) → MQTT subscriber
#   → Cardio Track (127.0.0.1:8000) → Heart Guard web (localhost:3000)
# Components that are not installed yet are skipped with a warning.
# Stop everything with scripts/stop_all.sh; check with scripts/status.sh.
source "$(dirname "$0")/lib/common.sh"

failures=0
run_step() {
  local label="$1"; shift
  if ! "$@"; then
    warn "$label failed to start (see logs/)."
    failures=$((failures + 1))
  fi
}

run_step "MQTT broker" "$PROJECT_ROOT/scripts/start_mqtt.sh" --background
run_step "Backend" "$PROJECT_ROOT/scripts/start_backend.sh" --background
run_step "MQTT subscriber" "$PROJECT_ROOT/scripts/start_subscriber.sh" --background

if [[ -d "$CARDIO_TRACK_DIR/vendor" ]]; then
  run_step "Cardio Track" "$PROJECT_ROOT/scripts/start_dashboard.sh" --background
else
  warn "Skipping Cardio Track: run scripts/install_dependencies.sh first."
fi

if [[ -f "$HEART_GUARD_DIR/build/web/index.html" ]]; then
  run_step "Heart Guard web" "$PROJECT_ROOT/scripts/start_heart_guard_web.sh" --background
else
  warn "Skipping Heart Guard web: build it first with scripts/start_heart_guard_web.sh --rebuild"
fi

"$PROJECT_ROOT/scripts/status.sh" || true
[[ "$failures" -eq 0 ]] || die "$failures service(s) failed to start."
