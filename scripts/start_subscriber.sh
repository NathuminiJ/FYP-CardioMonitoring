#!/usr/bin/env bash
# Start the MQTT ingestion subscriber (backend.mqtt_ingest): persists simulator/device
# telemetry and ECG windows into the backend database. No inference runs in MQTT callbacks.
#   scripts/start_subscriber.sh               # foreground (Ctrl+C to stop)
#   scripts/start_subscriber.sh --background  # detached; stop with scripts/stop_all.sh subscriber
source "$(dirname "$0")/lib/common.sh"

MODE="${1:---foreground}"
require_venv
cd "$PROJECT_ROOT"
port_in_use "$MQTT_PORT" || die "MQTT broker is not listening on $MQTT_HOST:$MQTT_PORT (run scripts/start_mqtt.sh --background)."

export MQTT_HOST MQTT_PORT
export MQTT_CLIENT_ID="${MQTT_CLIENT_ID:-cardiomon-live-subscriber}"  # distinct from the regression-test subscriber
case "$MODE" in
  --foreground) info "MQTT subscriber connected to $MQTT_HOST:$MQTT_PORT"; exec "$VENV_PYTHON" -m backend.mqtt_ingest ;;
  --background)
    start_background subscriber "$VENV_PYTHON" -m backend.mqtt_ingest
    sleep 2
    service_pid subscriber >/dev/null || die "Subscriber exited early; see logs/subscriber.log"
    ok "MQTT subscriber running (log: logs/subscriber.log)" ;;
  *) die "Usage: $0 [--foreground|--background]" ;;
esac
