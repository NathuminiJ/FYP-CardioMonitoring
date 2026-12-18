#!/usr/bin/env bash
# Start the Cardio Track Laravel dashboard on http://127.0.0.1:8000.
#   scripts/start_dashboard.sh               # foreground (Ctrl+C to stop)
#   scripts/start_dashboard.sh --background  # detached; stop with scripts/stop_all.sh
# Front-end assets are served from the Vite production build (public/build).
# For hot reloading run `npm run dev` inside cardio-track/ in another terminal.
source "$(dirname "$0")/lib/common.sh"

MODE="${1:---foreground}"
require_cmd php "Install with: brew install php"
[[ -f "$CARDIO_TRACK_DIR/artisan" ]] || die "cardio-track/ is not a Laravel application."
[[ -d "$CARDIO_TRACK_DIR/vendor" ]] || die "Composer dependencies missing. Run: scripts/install_dependencies.sh"
[[ -f "$CARDIO_TRACK_DIR/.env" ]] || die "cardio-track/.env missing. Run: scripts/install_dependencies.sh"
[[ -f "$CARDIO_TRACK_DIR/public/build/manifest.json" ]] || warn "Vite build missing; run 'npm run build' in cardio-track/."

if port_in_use "$DASHBOARD_PORT"; then
  if service_pid dashboard >/dev/null; then ok "Dashboard already running on http://$DASHBOARD_HOST:$DASHBOARD_PORT"; exit 0; fi
  die "Port $DASHBOARD_PORT is in use by $(port_owner "$DASHBOARD_PORT")."
fi

cd "$CARDIO_TRACK_DIR"
SERVE=(php artisan serve --host="$DASHBOARD_HOST" --port="$DASHBOARD_PORT" --no-reload)
case "$MODE" in
  --foreground) info "Cardio Track on http://$DASHBOARD_HOST:$DASHBOARD_PORT"; exec "${SERVE[@]}" ;;
  --background)
    start_background dashboard "${SERVE[@]}"
    wait_for_http "http://$DASHBOARD_HOST:$DASHBOARD_PORT" 30 || die "Dashboard did not respond; see logs/dashboard.log"
    ok "Cardio Track running on http://$DASHBOARD_HOST:$DASHBOARD_PORT" ;;
  *) die "Usage: $0 [--foreground|--background]" ;;
esac
