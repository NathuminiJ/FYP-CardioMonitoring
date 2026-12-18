#!/usr/bin/env bash
# Inspect the development environment and report tool versions (read-only; safe to rerun).
#   scripts/verify_environment.sh                    # print the report
#   scripts/verify_environment.sh --report FILE.md   # also write a Markdown report
# Exit status: 0 when every required tool is present, 1 otherwise. Known Phase 1 blockers that
# need manual action (Xcode first launch, iOS runtime, ESP32 core) are reported as warnings.
ORIGINAL_PATH="$PATH"
source "$(dirname "$0")/lib/common.sh"
set +o errexit +o pipefail

REPORT=""
if [[ "${1:-}" == "--report" ]]; then
  REPORT="${2:?--report needs a file path}"
elif [[ -n "${1:-}" ]]; then
  die "Usage: $0 [--report FILE.md]"
fi

ARDUINO_CLI_BUNDLED="/Applications/Arduino IDE.app/Contents/Resources/app/lib/backend/resources/arduino-cli"
ROWS=()
missing=0
warnings=0

record() {
  local status="$1" name="$2" detail="$3"
  case "$status" in
    OK) ok "$(printf '%-28s %s' "$name" "$detail")" ;;
    WARN) warn "$(printf '%-28s %s' "$name" "$detail")"; warnings=$((warnings + 1)) ;;
    FAIL) printf '%s[FAIL]%s %-28s %s\n' "$C_RED" "$C_RESET" "$name" "$detail"; missing=$((missing + 1)) ;;
  esac
  ROWS+=("| $name | $status | ${detail//|/\\|} |")
}

# version_of <name> <required:yes|no> <command...>: first non-empty output line of the command.
version_of() {
  local name="$1" required="$2"; shift 2
  local output="" status=127
  if command -v "$1" >/dev/null 2>&1; then
    output="$("$@" 2>&1)"; status=$?
    output="$(printf '%s\n' "$output" | grep -v '^[[:space:]]*$' | head -n 1)"
  fi
  if [[ "$status" -eq 0 && -n "$output" ]]; then
    record OK "$name" "$output"
  elif [[ "$status" -ne 127 ]]; then
    record FAIL "$name" "present but '$*' failed (exit $status)"
  elif [[ "$required" == "yes" ]]; then
    record FAIL "$name" "not found (see documentation/user-guide/installation-guide.md)"
  else
    record WARN "$name" "not found"
  fi
}

mosquitto_version() { mosquitto -h 2>&1 | grep -m 1 '^mosquitto version'; }

info "System"
record OK "macOS" "$(sw_vers -productVersion) (build $(sw_vers -buildVersion))"
arch="$(uname -m)"
cpu="$(sysctl -n machdep.cpu.brand_string 2>/dev/null)"
if [[ "$arch" == "arm64" ]]; then record OK "CPU architecture" "$arch — Apple Silicon ($cpu)"; else record OK "CPU architecture" "$arch — Intel ($cpu)"; fi
record OK "Memory" "$(( $(sysctl -n hw.memsize) / 1073741824 )) GB"
record OK "Disk (project volume)" "$(df -h "$PROJECT_ROOT" | awk 'NR==2 {print $4 " free of " $2}')"

info "Apple developer tools"
xcode_version="$(xcodebuild -version 2>/dev/null | paste -sd ' ' -)"
if [[ -n "$xcode_version" ]]; then record OK "Xcode" "$xcode_version ($(xcode-select -p 2>/dev/null))"; else record WARN "Xcode" "not installed or not selected"; fi
clt="$(pkgutil --pkg-info=com.apple.pkg.CLTools_Executables 2>/dev/null | awk '/^version:/ {print $2}')"
if [[ -n "$clt" ]]; then record OK "Command Line Tools" "$clt"; else record WARN "Command Line Tools" "package receipt not found"; fi
if [[ -n "$xcode_version" ]]; then
  if xcodebuild -checkFirstLaunchStatus >/dev/null 2>&1; then
    record OK "Xcode first launch" "complete"
  else
    record WARN "Xcode first launch" "incomplete — run: sudo xcodebuild -runFirstLaunch"
  fi
  if [[ -d /Library/Developer/PrivateFrameworks/CoreSimulator.framework ]]; then
    runtimes="$(xcrun simctl list runtimes 2>/dev/null | grep -c '^iOS')"
    if [[ "$runtimes" -gt 0 ]]; then record OK "iOS Simulator runtimes" "$runtimes installed"; else record WARN "iOS Simulator runtimes" "none — run: xcodebuild -downloadPlatform iOS"; fi
  else
    record WARN "iOS Simulator" "CoreSimulator missing — run: sudo xcodebuild -runFirstLaunch"
  fi
fi
version_of "CocoaPods" no pod --version

info "Package managers and runtimes"
shellenv_hint='add eval "$(/opt/homebrew/bin/brew shellenv)" to ~/.zprofile'
if command -v brew >/dev/null 2>&1; then
  record OK "Homebrew" "$(brew --version | head -n 1) at $(brew --prefix)"
  brew_prefix="$(brew --prefix)"
  if ! PATH="$ORIGINAL_PATH" command -v brew >/dev/null 2>&1; then
    record WARN "Homebrew bin on PATH" "no — $shellenv_hint (project scripts add it automatically)"
  fi
  if [[ ":$ORIGINAL_PATH:" != *":$brew_prefix/sbin:"* ]]; then
    record WARN "Homebrew sbin on PATH" "no — the mosquitto broker lives there; $shellenv_hint (project scripts add it automatically)"
  fi
else
  record FAIL "Homebrew" "not installed — see https://brew.sh"
fi
version_of "Git" yes git --version
version_of "Python 3.11" yes python3.11 --version
version_of "System python3" no /usr/bin/python3 --version
if [[ -x "$VENV_PYTHON" ]]; then
  record OK "Project .venv" "$("$VENV_PYTHON" --version 2>&1) at .venv"
else
  record FAIL "Project .venv" "missing — run scripts/install_dependencies.sh"
fi
version_of "Node.js" yes node --version
version_of "npm" yes npm --version
version_of "PHP" yes php -r 'echo "PHP ", PHP_VERSION, PHP_EOL;'
version_of "Composer" yes composer --version --no-ansi
if [[ -f "$CARDIO_TRACK_DIR/artisan" && -d "$CARDIO_TRACK_DIR/vendor" ]]; then
  version_of "Laravel (cardio-track)" yes php "$CARDIO_TRACK_DIR/artisan" --version --no-ansi
fi
version_of "Flutter" yes flutter --version
version_of "Dart" yes dart --version
if command -v mosquitto >/dev/null 2>&1; then version_of "Mosquitto" yes mosquitto_version; else record FAIL "Mosquitto" "not found — run: brew install mosquitto"; fi
if brew list --versions libomp >/dev/null 2>&1; then record OK "libomp (XGBoost OpenMP)" "$(brew list --versions libomp)"; else record WARN "libomp (XGBoost OpenMP)" "not installed — run: brew install libomp"; fi
chrome_plist="/Applications/Google Chrome.app/Contents/Info.plist"
if [[ -f "$chrome_plist" ]]; then record OK "Google Chrome" "$(defaults read "${chrome_plist%.plist}" CFBundleShortVersionString 2>/dev/null)"; else record WARN "Google Chrome" "not found (Flutter Web debugging)"; fi

info "Embedded tooling"
arduino_cli="$(command -v arduino-cli || true)"
[[ -z "$arduino_cli" && -x "$ARDUINO_CLI_BUNDLED" ]] && arduino_cli="$ARDUINO_CLI_BUNDLED"
if [[ -n "$arduino_cli" ]]; then
  record OK "Arduino CLI" "$("$arduino_cli" version 2>/dev/null | head -n 1)"
  if "$arduino_cli" core list 2>/dev/null | grep -q '^esp32:esp32'; then
    record OK "ESP32 Arduino core" "$("$arduino_cli" core list | awk '/^esp32:esp32/ {print $1 " " $2}')"
  else
    record WARN "ESP32 Arduino core" "not installed (planned for the firmware phase)"
  fi
else
  record WARN "Arduino CLI" "not found (install Arduino IDE 2 or arduino-cli)"
fi

info "Local service ports"
for entry in "MQTT broker:$MQTT_PORT" "Backend API:$BACKEND_PORT" "Cardio Track:$DASHBOARD_PORT" "Heart Guard web:$HEART_GUARD_WEB_PORT"; do
  label="${entry%%:*}"; port="${entry##*:}"
  if port_in_use "$port"; then record OK "Port $port ($label)" "in use by $(port_owner "$port")"; else record OK "Port $port ($label)" "free"; fi
done

echo
if [[ "$missing" -eq 0 ]]; then ok "All required tools present ($warnings warning(s))."; else printf '%s[FAIL]%s %s required tool(s) missing; %s warning(s).\n' "$C_RED" "$C_RESET" "$missing" "$warnings"; fi

if [[ -n "$REPORT" ]]; then
  mkdir -p "$(dirname "$REPORT")"
  {
    echo "# Development environment report"
    echo
    echo "Generated $(date -u +%Y-%m-%dT%H:%M:%SZ) by \`scripts/verify_environment.sh\` (read-only inspection)."
    echo
    echo "| Item | Status | Detail |"
    echo "|---|---|---|"
    printf '%s\n' "${ROWS[@]}"
    echo
    echo "Required tools missing: $missing. Warnings: $warnings."
  } | sed "s|$HOME|~|g" >"$REPORT"
  info "Report written to ${REPORT#"$PROJECT_ROOT"/}"
fi

[[ "$missing" -eq 0 ]]
