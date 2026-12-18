#!/usr/bin/env bash
# Serve the Heart Guard Flutter Web build on http://localhost:3000 (demonstration fallback for iOS).
#   scripts/start_heart_guard_web.sh                         # build (if needed) and serve in the foreground
#   scripts/start_heart_guard_web.sh --background            # detached; stop with scripts/stop_all.sh
#   scripts/start_heart_guard_web.sh --rebuild [--background] # force a fresh release build first
#   scripts/start_heart_guard_web.sh --dev                   # flutter run -d web-server with hot reload
# The backend URL is compiled in; override with HEART_GUARD_API_BASE_URL (default http://127.0.0.1:5001/api/v1).
# Builds use --no-web-resources-cdn so CanvasKit and the Roboto font are served locally: the current screens
# make no third-party requests and work without internet access. Glyphs outside Roboto (e.g. emoji) would
# still fetch Google fallback fonts at runtime (TDR-016).
source "$(dirname "$0")/lib/common.sh"

MODE="--foreground"
REBUILD=0
for arg in "$@"; do
  case "$arg" in
    --foreground|--background|--dev) MODE="$arg" ;;
    --rebuild) REBUILD=1 ;;
    *) die "Usage: $0 [--rebuild] [--foreground|--background|--dev]" ;;
  esac
done

require_cmd flutter "Install with: brew install --cask flutter"
[[ -f "$HEART_GUARD_DIR/pubspec.yaml" ]] || die "heart_guard/ is not a Flutter project."
cd "$HEART_GUARD_DIR"

if port_in_use "$HEART_GUARD_WEB_PORT"; then
  if service_pid heart_guard_web >/dev/null; then ok "Heart Guard web already running on http://localhost:$HEART_GUARD_WEB_PORT"; exit 0; fi
  die "Port $HEART_GUARD_WEB_PORT is in use by $(port_owner "$HEART_GUARD_WEB_PORT")."
fi

DEFINES=()
if [[ -n "${HEART_GUARD_API_BASE_URL:-}" ]]; then
  DEFINES=(--dart-define="API_BASE_URL=$HEART_GUARD_API_BASE_URL")
fi

if [[ "$MODE" == "--dev" ]]; then
  info "flutter run (web-server) on http://localhost:$HEART_GUARD_WEB_PORT — press r to hot reload, q to quit"
  exec flutter run -d web-server --web-hostname localhost --web-port "$HEART_GUARD_WEB_PORT" ${DEFINES[@]+"${DEFINES[@]}"}
fi

if [[ "$REBUILD" -eq 1 || ! -f build/web/index.html ]]; then
  info "Building Flutter Web release bundle..."
  flutter build web --release --no-web-resources-cdn ${DEFINES[@]+"${DEFINES[@]}"}
fi

PYTHON_BIN="$VENV_PYTHON"
[[ -x "$PYTHON_BIN" ]] || PYTHON_BIN="$(command -v python3)" || die "python3 not found."
SERVE=("$PYTHON_BIN" "$PROJECT_ROOT/scripts/serve_static.py" "$HEART_GUARD_DIR/build/web" --host 127.0.0.1 --port "$HEART_GUARD_WEB_PORT")
case "$MODE" in
  --foreground) info "Heart Guard (web) on http://localhost:$HEART_GUARD_WEB_PORT"; exec "${SERVE[@]}" ;;
  --background)
    start_background heart_guard_web "${SERVE[@]}"
    wait_for_http "http://localhost:$HEART_GUARD_WEB_PORT/" 15 || die "Web server did not respond; see logs/heart_guard_web.log"
    ok "Heart Guard (web) running on http://localhost:$HEART_GUARD_WEB_PORT" ;;
esac
