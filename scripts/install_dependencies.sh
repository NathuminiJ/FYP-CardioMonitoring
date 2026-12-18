#!/usr/bin/env bash
# Install or repair project dependencies. Safe to rerun: completed steps are detected and skipped.
#
#   scripts/install_dependencies.sh                 # project-local dependencies only
#   scripts/install_dependencies.sh --with-brew     # also install missing Homebrew packages
#   scripts/install_dependencies.sh --only python   # one component: python | dashboard | flutter
#
# What it does (all inside the workspace unless --with-brew is given):
#   python    .venv (Python 3.11), pinned packages from requirements-lock.txt, pip check, root .env
#   dashboard composer install, cardio-track/.env + APP_KEY, SQLite file + migrations, npm ci, Vite build
#   flutter   flutter pub get for heart_guard
# It never uses sudo. Xcode first-launch steps need an administrator and are printed, not run.
source "$(dirname "$0")/lib/common.sh"

WITH_BREW=0
ONLY=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --with-brew) WITH_BREW=1 ;;
    --only) ONLY="${2:?--only needs python, dashboard or flutter}"; shift ;;
    -h|--help) sed -n '2,12p' "$0"; exit 0 ;;
    *) die "Unknown option '$1'. Usage: $0 [--with-brew] [--only python|dashboard|flutter]" ;;
  esac
  shift
done
case "$ONLY" in ""|python|dashboard|flutter) ;; *) die "--only must be python, dashboard or flutter" ;; esac
wants() { [[ -z "$ONLY" || "$ONLY" == "$1" ]]; }

cd "$PROJECT_ROOT"

# ---------------------------------------------------------------- Homebrew packages
BREW_FORMULAE=(python@3.11 php composer mosquitto libomp cocoapods)
BREW_CASKS=(flutter)
command -v brew >/dev/null 2>&1 || die "Homebrew is required (https://brew.sh). It was not found at /opt/homebrew/bin/brew."
missing_formulae=(); missing_casks=()
for formula in "${BREW_FORMULAE[@]}"; do brew list --versions "$formula" >/dev/null 2>&1 || missing_formulae+=("$formula"); done
for cask in "${BREW_CASKS[@]}"; do brew list --cask --versions "$cask" >/dev/null 2>&1 || command -v flutter >/dev/null 2>&1 || missing_casks+=("$cask"); done
if [[ ${#missing_formulae[@]} -eq 0 && ${#missing_casks[@]} -eq 0 ]]; then
  ok "Homebrew packages present: ${BREW_FORMULAE[*]} ${BREW_CASKS[*]}"
elif [[ "$WITH_BREW" -eq 1 ]]; then
  if [[ ${#missing_formulae[@]} -gt 0 ]]; then
    info "brew install ${missing_formulae[*]}"
    brew install "${missing_formulae[@]}"
  fi
  if [[ ${#missing_casks[@]} -gt 0 ]]; then
    info "brew install --cask ${missing_casks[*]}"
    brew install --cask "${missing_casks[@]}"
  fi
else
  die "Missing Homebrew packages: ${missing_formulae[*]:-} ${missing_casks[*]:-}. Rerun with --with-brew, or install them manually."
fi
command -v node >/dev/null 2>&1 || die "Node.js was not found. Install Node.js 20+ (https://nodejs.org) and rerun."

# ---------------------------------------------------------------- Python
if wants python; then
  PY311="$(command -v python3.11 || true)"
  [[ -n "$PY311" ]] || die "python3.11 not found. Run: brew install python@3.11"
  if [[ -x "$VENV_PYTHON" ]] && ! "$VENV_PYTHON" -c 'import sys; sys.exit(sys.version_info[:2] != (3, 11))' 2>/dev/null; then
    die ".venv exists but is not Python 3.11. Remove it manually (rm -rf .venv) and rerun."
  fi
  if [[ ! -x "$VENV_PYTHON" ]]; then
    info "Creating .venv with $("$PY311" --version)"
    "$PY311" -m venv "$VENV_DIR"
  fi
  "$VENV_PYTHON" -m pip install --quiet --upgrade pip
  info "Installing pinned Python packages from requirements-lock.txt"
  "$VENV_PYTHON" -m pip install --quiet --require-virtualenv -r requirements-lock.txt
  "$VENV_PYTHON" -m pip check || die "pip check reported dependency conflicts"
  "$VENV_PYTHON" scripts/create_env.py
  ok "Python environment ready ($("$VENV_PYTHON" --version))"
fi

# ---------------------------------------------------------------- Cardio Track (Laravel)
if wants dashboard; then
  require_cmd php "Run: brew install php"
  require_cmd composer "Run: brew install composer"
  cd "$CARDIO_TRACK_DIR"
  info "composer install (cardio-track)"
  composer install --no-interaction --no-progress --quiet
  if [[ ! -f .env ]]; then
    cp .env.example .env
    info "Created cardio-track/.env from .env.example"
  fi
  chmod 600 .env
  if ! grep -qE '^APP_KEY=base64:.+' .env; then
    php artisan key:generate --no-interaction --ansi
  else
    ok "cardio-track APP_KEY already set (kept)"
  fi
  if [[ ! -f database/database.sqlite ]]; then
    touch database/database.sqlite
    info "Created cardio-track/database/database.sqlite"
  fi
  php artisan migrate --force --no-interaction
  if [[ ! -f node_modules/.package-lock.json || package-lock.json -nt node_modules/.package-lock.json ]]; then
    info "npm ci (cardio-track)"
    npm ci --no-audit --no-fund
  else
    ok "cardio-track node_modules up to date"
  fi
  npm run build --silent
  cd "$PROJECT_ROOT"
  ok "Cardio Track dependencies ready"
fi

# ---------------------------------------------------------------- Heart Guard (Flutter)
if wants flutter; then
  require_cmd flutter "Run: brew install --cask flutter"
  (cd "$HEART_GUARD_DIR" && flutter pub get)
  ok "Heart Guard packages ready"
fi

mkdir -p "$PROJECT_ROOT/infrastructure/mqtt/data" "$LOG_DIR" "$RUN_DIR"

# ---------------------------------------------------------------- Manual steps that need an administrator
if command -v xcodebuild >/dev/null 2>&1 && ! xcodebuild -checkFirstLaunchStatus >/dev/null 2>&1; then
  warn "Xcode first launch is incomplete; iOS builds are blocked until you run (administrator password required):"
  warn "    sudo xcodebuild -runFirstLaunch && xcodebuild -downloadPlatform iOS"
fi
ok "Dependency installation finished. Next: scripts/verify_environment.sh && scripts/run_tests.sh"
