#!/usr/bin/env bash
# Create an AES-256 encrypted macOS disk image backup of the project, including git history,
# local .env files, datasets, model binaries, manifests, results, screenshots and documentation.
# Regenerable dependency/build folders are excluded. Nothing is uploaded anywhere.
#
# Usage: scripts/backup_project.sh <destination-directory> [--dry-run]
#   e.g. scripts/backup_project.sh /Volumes/BackupDrive
# hdiutil prompts for the image passphrase (not echoed, never stored by this script).
set -euo pipefail

usage() { echo "Usage: $0 <destination-directory> [--dry-run]" >&2; exit 2; }
[[ $# -ge 1 ]] || usage
DEST="$1"
DRY_RUN="${2:-}"
[[ -z "$DRY_RUN" || "$DRY_RUN" == "--dry-run" ]] || usage

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
[[ -d "$DEST" ]] || { echo "Destination does not exist: $DEST" >&2; exit 1; }
DEST="$(cd "$DEST" && pwd)"
case "$DEST/" in
  "$ROOT"/*) echo "Destination must be outside the project folder." >&2; exit 1 ;;
esac

EXCLUDES=(
  --exclude '.venv/' --exclude 'tmp/' --exclude '__pycache__/' --exclude '.pytest_cache/'
  --exclude '.ruff_cache/' --exclude '.coverage' --exclude '.DS_Store'
  --exclude 'cardio-track/vendor/' --exclude 'cardio-track/node_modules/'
  --exclude 'heart_guard/build/' --exclude 'heart_guard/.dart_tool/'
  --exclude 'wearable/firmware/.toolchain/' --exclude 'wearable/firmware/.pio/'
)

if [[ "$DRY_RUN" == "--dry-run" ]]; then
  rsync -a --dry-run --stats "${EXCLUDES[@]}" "$ROOT/" "/tmp/cardiomon-backup-dry-run/" \
    | grep -E 'Number of files|Total file size'
  echo "Dry run only; no files written."
  exit 0
fi

STAMP="$(date +%Y%m%d-%H%M)"
STAGE="$(mktemp -d "${TMPDIR:-/tmp}/cardiomon-backup.XXXXXX")"
trap 'rm -rf "$STAGE"' EXIT
mkdir -p "$STAGE/FYP-CardioMonitoring"

# SQLite files are copied with the online backup API so a running backend cannot leave a torn copy.
rsync -a "${EXCLUDES[@]}" --exclude '*.db' "$ROOT/" "$STAGE/FYP-CardioMonitoring/"
while IFS= read -r -d '' db; do
  rel="${db#"$ROOT"/}"
  mkdir -p "$STAGE/FYP-CardioMonitoring/$(dirname "$rel")"
  sqlite3 "$db" ".backup '$STAGE/FYP-CardioMonitoring/$rel'"
done < <(find "$ROOT" -name '*.db' -not -path "$ROOT/.venv/*" -not -path "$ROOT/tmp/*" -print0)

git -C "$ROOT" bundle create "$STAGE/FYP-CardioMonitoring-history.gitbundle" --all >/dev/null 2>&1

IMAGE="$DEST/FYP-CardioMonitoring-backup-$STAMP.dmg"
hdiutil create -encryption AES-256 -fs APFS -volname "FYP-CardioMonitoring-$STAMP" \
  -srcfolder "$STAGE" "$IMAGE"
shasum -a 256 "$IMAGE" | tee "$IMAGE.sha256"
echo "Encrypted backup written to $IMAGE"
