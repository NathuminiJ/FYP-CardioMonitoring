#!/usr/bin/env bash
# Run the automated checks for each component and print a PASS/FAIL/SKIP summary.
#
#   scripts/run_tests.sh                      # python dashboard flutter integration
#   scripts/run_tests.sh python flutter       # selected components only
#
# Components
#   python       ruff lint and format check (all Python code), pytest with branch coverage of backend and ml_engine
#   dashboard    Laravel Pint style check, php artisan test (Cardio Track)
#   flutter      flutter analyze, flutter test (Heart Guard)
#   integration  live checks against running local services: backend health, Cardio Track page,
#                Heart Guard web bundle and an MQTT publish-subscribe round trip. A service that is
#                not running is reported as SKIP (never as PASS); start services with scripts/start_all.sh.
#
# Output of every check is also written to logs/tests/<component>.log. Exit status is 1 if any check fails.
source "$(dirname "$0")/lib/common.sh"
set +o errexit

ALL_COMPONENTS=(python dashboard flutter integration)
COMPONENTS=()
for arg in "$@"; do
  case "$arg" in
    python|dashboard|flutter|integration) COMPONENTS+=("$arg") ;;
    -h|--help) sed -n '2,15p' "$0"; exit 0 ;;
    *) die "Unknown component '$arg'. Choose from: ${ALL_COMPONENTS[*]}" ;;
  esac
done
[[ ${#COMPONENTS[@]} -gt 0 ]] || COMPONENTS=("${ALL_COMPONENTS[@]}")

TEST_LOG_DIR="$LOG_DIR/tests"
mkdir -p "$TEST_LOG_DIR"
SUMMARY_NAMES=(); SUMMARY_RESULTS=(); SUMMARY_SECONDS=()

add_result() { SUMMARY_NAMES+=("$1"); SUMMARY_RESULTS+=("$2"); SUMMARY_SECONDS+=("$3"); }

# check <label> <log> <command...>: run a command, stream and log its output, record PASS/FAIL.
check() {
  local label="$1" log="$2"; shift 2
  local started=$SECONDS status
  printf '\n%s==> %s%s\n' "$C_BLUE" "$label" "$C_RESET"
  printf '\n===== %s | %s =====\n$ %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$label" "$*" >>"$log"
  "$@" 2>&1 | tee -a "$log"
  status=${PIPESTATUS[0]}
  if [[ "$status" -eq 0 ]]; then add_result "$label" PASS $((SECONDS - started)); else add_result "$label" "FAIL (exit $status)" $((SECONDS - started)); fi
}

skip() {
  local label="$1" reason="$2" log="$3"
  printf '\n%s==> %s: SKIP (%s)%s\n' "$C_YELLOW" "$label" "$reason" "$C_RESET"
  printf '\n===== %s | %s: SKIP (%s) =====\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$label" "$reason" >>"$log"
  add_result "$label" "SKIP ($reason)" 0
}

# ---------------------------------------------------------------- components
run_python() {
  local log="$TEST_LOG_DIR/python.log"
  if [[ ! -x "$VENV_PYTHON" ]]; then
    add_result "python" "FAIL (.venv missing; run scripts/install_dependencies.sh)" 0
    return
  fi
  check "python: ruff check" "$log" "$VENV_PYTHON" -m ruff check .
  check "python: ruff format --check" "$log" "$VENV_PYTHON" -m ruff format --check .
  check "python: pytest + coverage" "$log" "$VENV_PYTHON" -m pytest --cov --cov-report=term
}

run_dashboard() {
  local log="$TEST_LOG_DIR/dashboard.log"
  if ! command -v php >/dev/null 2>&1 || [[ ! -d "$CARDIO_TRACK_DIR/vendor" ]]; then
    add_result "dashboard" "FAIL (php or cardio-track/vendor missing; run scripts/install_dependencies.sh)" 0
    return
  fi
  cd "$CARDIO_TRACK_DIR" || return
  check "dashboard: pint --test" "$log" vendor/bin/pint --test
  check "dashboard: php artisan test" "$log" php artisan test --no-ansi
  cd "$PROJECT_ROOT" || return
}

run_flutter() {
  local log="$TEST_LOG_DIR/flutter.log"
  if ! command -v flutter >/dev/null 2>&1; then
    add_result "flutter" "FAIL (flutter not found; brew install --cask flutter)" 0
    return
  fi
  cd "$HEART_GUARD_DIR" || return
  check "flutter: analyze" "$log" flutter analyze --no-pub
  check "flutter: test" "$log" flutter test --no-pub
  cd "$PROJECT_ROOT" || return
}

backend_health_ok() {
  curl -fsS --max-time 5 "http://$BACKEND_HOST:$BACKEND_PORT/api/v1/health" | "$VENV_PYTHON" -c '
import json, sys
body = json.load(sys.stdin)
data = body["data"]
print(json.dumps({"status": data["status"], "version": data["version"], "checks": data["checks"]}, indent=2))
sys.exit(0 if body["success"] and data["status"] == "healthy" else 1)'
}

heart_guard_web_ok() {
  local path code
  for path in / /main.dart.js /flutter_bootstrap.js /canvaskit/canvaskit.wasm; do
    code="$(curl -s -o /dev/null -w '%{http_code}' --max-time 5 "http://127.0.0.1:$HEART_GUARD_WEB_PORT$path")"
    echo "GET $path -> $code"
    [[ "$code" == "200" ]] || return 1
  done
}

dashboard_page_ok() {
  local html
  html="$(curl -fsSL --max-time 10 "http://$DASHBOARD_HOST:$DASHBOARD_PORT/")" || return 1
  echo "GET / -> 200 ($(printf '%s' "$html" | wc -c | tr -d ' ') bytes)"
  printf '%s' "$html" | grep -q "Cardio Track" || { echo "page does not contain 'Cardio Track'"; return 1; }
}

run_integration() {
  local log="$TEST_LOG_DIR/integration.log"
  if port_in_use "$BACKEND_PORT"; then check "integration: backend GET /api/v1/health" "$log" backend_health_ok
  else skip "integration: backend GET /api/v1/health" "backend not running on $BACKEND_PORT" "$log"; fi
  if port_in_use "$DASHBOARD_PORT"; then check "integration: Cardio Track GET /" "$log" dashboard_page_ok
  else skip "integration: Cardio Track GET /" "dashboard not running on $DASHBOARD_PORT" "$log"; fi
  if port_in_use "$HEART_GUARD_WEB_PORT"; then check "integration: Heart Guard web assets" "$log" heart_guard_web_ok
  else skip "integration: Heart Guard web assets" "web app not running on $HEART_GUARD_WEB_PORT" "$log"; fi
  if port_in_use "$MQTT_PORT"; then check "integration: MQTT publish-subscribe" "$log" "$VENV_PYTHON" scripts/mqtt_pubsub_test.py --count 10 --qos 1
  else skip "integration: MQTT publish-subscribe" "broker not running on $MQTT_PORT" "$log"; fi
}

cd "$PROJECT_ROOT" || exit 1
for component in "${COMPONENTS[@]}"; do "run_$component"; done

# ---------------------------------------------------------------- summary
printf '\n%s\n' "Test summary ($(date '+%Y-%m-%d %H:%M:%S %Z'))"
failed=0
for ((i = 0; i < ${#SUMMARY_NAMES[@]}; i++)); do
  result="${SUMMARY_RESULTS[$i]}"
  case "$result" in
    PASS) colour="$C_GREEN" ;;
    SKIP*) colour="$C_YELLOW" ;;
    *) colour="$C_RED"; failed=$((failed + 1)) ;;
  esac
  printf '  %s%-6s%s %-45s %4ss  %s\n' "$colour" "${result%% *}" "$C_RESET" "${SUMMARY_NAMES[$i]}" "${SUMMARY_SECONDS[$i]}" "$([[ "$result" == *" "* ]] && echo "${result#* }")"
done
printf 'Logs: %s\n' "${TEST_LOG_DIR#"$PROJECT_ROOT"/}"
if [[ "$failed" -gt 0 ]]; then printf '%s%s check(s) failed.%s\n' "$C_RED" "$failed" "$C_RESET"; exit 1; fi
ok "All executed checks passed."
