#!/usr/bin/env bash
# Download (or resume) PTB-XL v1.0.3 from PhysioNet: metadata first, then the 100 Hz records.
# The 500 Hz records are never downloaded. Files already present are verified against the
# official SHA256SUMS.txt and skipped, so the script is safe to rerun or interrupt (Ctrl+C).
#
#   scripts/download_ptbxl.sh                       # metadata + records100, in this terminal
#   scripts/download_ptbxl.sh --scope metadata      # metadata only (~3 MB)
#   scripts/download_ptbxl.sh --background          # detached; follow logs/ptbxl_download.log
#   scripts/download_ptbxl.sh --workers 4           # fewer concurrent connections (default 8)
# Data are written to datasets/raw/ptb-xl/1.0.3/ (git-ignored); provenance to datasets/metadata/.
source "$(dirname "$0")/lib/common.sh"
require_venv

SCOPES=(metadata records100)
BACKGROUND=0
DOWNLOAD_ARGS=()   # options forwarded to every 'ml_engine.data.ptbxl download' call
SELF_ARGS=()       # options used when re-invoking this script detached
while [[ $# -gt 0 ]]; do
  case "$1" in
    --scope)
      case "${2:-}" in metadata|records100) ;; *) die "--scope must be metadata or records100" ;; esac
      SCOPES=("$2"); SELF_ARGS+=("$1" "$2"); shift ;;
    --workers)
      [[ "${2:-}" =~ ^[1-9][0-9]*$ ]] || die "--workers needs a positive integer"
      DOWNLOAD_ARGS+=("$1" "$2"); SELF_ARGS+=("$1" "$2"); shift ;;
    --no-mirror) DOWNLOAD_ARGS+=("$1"); SELF_ARGS+=("$1") ;;
    --background) BACKGROUND=1 ;;
    -h|--help) sed -n '2,10p' "$0"; exit 0 ;;
    *) die "Unknown option '$1' (see --help)" ;;
  esac
  shift
done

cd "$PROJECT_ROOT"
if [[ "$BACKGROUND" -eq 1 ]]; then
  if pid="$(service_pid ptbxl_download)"; then ok "PTB-XL download already running (PID $pid)"; exit 0; fi
  start_background ptbxl_download "$PROJECT_ROOT/scripts/download_ptbxl.sh" ${SELF_ARGS[@]+"${SELF_ARGS[@]}"}
  info "Follow progress: tail -f logs/ptbxl_download.log    Check: scripts/verify_ptbxl.sh --status"
  exit 0
fi

for scope in "${SCOPES[@]}"; do
  info "PTB-XL v1.0.3: scope '$scope' (resumable; verified files are skipped)"
  "$VENV_PYTHON" -m ml_engine.data.ptbxl download --scope "$scope" ${DOWNLOAD_ARGS[@]+"${DOWNLOAD_ARGS[@]}"} \
    || die "Scope '$scope' did not complete. Rerun this script to resume."
done
"$VENV_PYTHON" -m ml_engine.data.ptbxl status
ok "PTB-XL download finished. Verify checksums with: scripts/verify_ptbxl.sh"
