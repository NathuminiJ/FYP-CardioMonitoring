#!/usr/bin/env bash
# Verify the local PTB-XL v1.0.3 copy against the official SHA256SUMS.txt and metadata.
#   scripts/verify_ptbxl.sh            # full check: metadata + records100 checksums (~1 min)
#   scripts/verify_ptbxl.sh --quick    # presence checks and record counts only (no hashing)
#   scripts/verify_ptbxl.sh --status   # one-line-per-item summary of what is on disk
# Exit status is non-zero if any expected file is missing or fails its checksum.
source "$(dirname "$0")/lib/common.sh"
require_venv
cd "$PROJECT_ROOT"

case "${1:-}" in
  "") extra=() ;;
  --quick) extra=(--skip-checksums) ;;
  --status) exec "$VENV_PYTHON" -m ml_engine.data.ptbxl status ;;
  -h|--help) sed -n '2,6p' "$0"; exit 0 ;;
  *) die "Unknown option '$1' (see --help)" ;;
esac

for scope in metadata records100; do
  info "Verifying PTB-XL scope '$scope'${extra[0]:+ (presence only)}"
  "$VENV_PYTHON" -m ml_engine.data.ptbxl verify --scope "$scope" ${extra[@]+"${extra[@]}"} \
    || die "PTB-XL '$scope' verification failed. Resume the download with: scripts/download_ptbxl.sh"
done
ok "PTB-XL v1.0.3 metadata and 100 Hz records verified"
