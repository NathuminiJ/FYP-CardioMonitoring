#!/usr/bin/env bash
# Start the local-development Mosquitto broker (127.0.0.1:1883, loopback only).
#   scripts/start_mqtt.sh               # foreground (Ctrl+C to stop)
#   scripts/start_mqtt.sh --background  # detached; stop with scripts/stop_all.sh
source "$(dirname "$0")/lib/common.sh"

MODE="${1:---foreground}"
CONFIG="infrastructure/mqtt/mosquitto.dev.conf"
MOSQUITTO="$(command -v mosquitto || true)"
[[ -n "$MOSQUITTO" ]] || die "mosquitto not found. Install it with: brew install mosquitto"

cd "$PROJECT_ROOT"
mkdir -p infrastructure/mqtt/data
"$MOSQUITTO" --test-config -c "$CONFIG" >/dev/null 2>&1 || die "Invalid broker config: $CONFIG (run: mosquitto --test-config -c $CONFIG)"

if port_in_use "$MQTT_PORT"; then
  if service_pid mqtt >/dev/null; then ok "MQTT broker already running on $MQTT_HOST:$MQTT_PORT"; exit 0; fi
  die "Port $MQTT_PORT is in use by $(port_owner "$MQTT_PORT"). Stop it first (e.g. 'brew services stop mosquitto')."
fi

case "$MODE" in
  --foreground) info "MQTT broker on $MQTT_HOST:$MQTT_PORT (Ctrl+C to stop)"; exec "$MOSQUITTO" -c "$CONFIG" ;;
  --background)
    start_background mqtt "$MOSQUITTO" -c "$CONFIG"
    wait_for_port "$MQTT_HOST" "$MQTT_PORT" 10 || die "Broker did not start; see logs/mqtt.log"
    ok "MQTT broker listening on $MQTT_HOST:$MQTT_PORT" ;;
  *) die "Usage: $0 [--foreground|--background]" ;;
esac
