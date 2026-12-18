#!/usr/bin/env bash
# Start the Flask backend API on http://127.0.0.1:5001 (development server).
#   scripts/start_backend.sh               # foreground (Ctrl+C to stop)
#   scripts/start_backend.sh --background  # detached; stop with scripts/stop_all.sh
source "$(dirname "$0")/lib/common.sh"

MODE="${1:---foreground}"
require_venv
cd "$PROJECT_ROOT"
[[ -f .env ]] || warn ".env not found: using ephemeral development secrets (run scripts/install_dependencies.sh)."

if port_in_use "$BACKEND_PORT"; then
  if service_pid backend >/dev/null; then ok "Backend already running on http://$BACKEND_HOST:$BACKEND_PORT"; exit 0; fi
  die "Port $BACKEND_PORT is in use by $(port_owner "$BACKEND_PORT")."
fi

HEALTH_URL="http://$BACKEND_HOST:$BACKEND_PORT/api/v1/health"
case "$MODE" in
  --foreground) info "Backend on http://$BACKEND_HOST:$BACKEND_PORT (health: $HEALTH_URL)"; exec "$VENV_PYTHON" -m backend ;;
  --background)
    start_background backend "$VENV_PYTHON" -m backend
    wait_for_http "$HEALTH_URL" 60 || die "Backend did not become healthy within 60 s; see logs/backend.log"
    ok "Backend healthy: $HEALTH_URL" ;;
  *) die "Usage: $0 [--foreground|--background]" ;;
esac
