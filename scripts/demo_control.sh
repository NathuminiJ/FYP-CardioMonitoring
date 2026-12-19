#!/usr/bin/env bash
# One-command demonstration control for the CardioMonitoring research prototype.
# Reuses the existing service scripts, seeder and wearable simulator.
#
#   ./scripts/demo_control.sh start|stop|status|seed|reset|stable|elevated|poor-signal|disconnect|restore
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if [[ ! -x .venv/bin/python ]]; then
  echo "Python 3.11 virtual environment .venv not found." >&2
  exit 1
fi
if [[ -f .env ]]; then
  set -a
  # shellcheck disable=SC1091
  . ./.env
  set +a
fi
export PYTHONPATH="$ROOT"
PY=.venv/bin/python

case "${1:-}" in
  start) ./scripts/start_all.sh ;;
  stop) ./scripts/stop_all.sh ;;
  status) ./scripts/status.sh ;;
  seed) "$PY" -m backend.cli.seed_demo ;;
  reset) "$PY" -m backend.cli.seed_demo --reset ;;
  stable | elevated | poor-signal | disconnect | restore) "$PY" scripts/demo_scenario.py "$1" ;;
  *)
    cat <<USAGE
Usage: ./scripts/demo_control.sh <command>
  start        Start Mosquitto, Flask API, MQTT subscriber, Cardio Track and Heart Guard web
  stop         Stop all services started by start
  status       Show service status
  seed         Create fictional demonstration users/patients/devices (idempotent)
  reset        Wipe and re-create the fictional demonstration data
  stable       Simulated stable telemetry + real PTB-XL ECG 3 -> inference, SHAP, contextual review
  elevated     Real PTB-XL ECG 17 replay -> above-threshold classification, SHAP, contextual alert
  poor-signal  Simulated high motion / poor signal quality -> contextual review
  disconnect   Publish device offline status -> contextual review
  restore      Stable simulated telemetry (device back online) -> contextual review
USAGE
    exit 2
    ;;
esac
