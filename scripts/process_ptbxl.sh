#!/usr/bin/env bash
# PTB-XL research pipeline (Phases 2-3): validation, labels, patient-level splits, signal quality, features, QA.
#   scripts/process_ptbxl.sh smoke          # whole pipeline on the stratified smoke subset, then its figures
#   scripts/process_ptbxl.sh full           # whole pipeline on all records, then figures and research summary
#   scripts/process_ptbxl.sh resume         # continue an interrupted run from its completed chunks (default: full)
#   scripts/process_ptbxl.sh explore        # dataset validation, MI labels and cohorts, patient-level partitions
#   scripts/process_ptbxl.sh preprocess     # filtering + signal quality + baseline features (stage 1 only)
#   scripts/process_ptbxl.sh extract        # both feature stages (baseline, then morphology)
#   scripts/process_ptbxl.sh validate       # build ML-ready tables and run the automated feature QA
#   scripts/process_ptbxl.sh figures        # Phase 2 (EDA) and Phase 3 (preprocessing/features) figures
#   scripts/process_ptbxl.sh experiments    # ST-filter, R-peak polarity and delineation validation studies
#   scripts/process_ptbxl.sh summary        # metrics JSON files and the Markdown research summary
#   scripts/process_ptbxl.sh status         # extraction progress of a subset
# Options after the command go to `python -m ml_engine.pipeline`, e.g. `--subset smoke`, `--workers 2`, `--fresh`.
# Every step is deterministic and safe to re-run: completed chunks are reused and raw PTB-XL files are never modified.
# Press Ctrl-C to stop; completed chunks are kept and `resume` continues from them.
source "$(dirname "$0")/lib/common.sh"
require_venv
cd "$PROJECT_ROOT"
export PYTHONPATH="$PROJECT_ROOT${PYTHONPATH:+:$PYTHONPATH}"
export PYTHONUNBUFFERED=1

pipeline() {
  info "python -m ml_engine.pipeline $*"
  "$VENV_PYTHON" -m ml_engine.pipeline "$@" || die "pipeline step '$1' failed (exit $?); fix the reported problem and re-run"
}

# Commands that always process one subset reject a conflicting --subset option.
reject_subset() {
  local arg
  for arg in "$@"; do
    [[ "$arg" == --subset* ]] && die "'$COMMAND' fixes the subset; use 'resume --subset ...' or the single steps instead"
  done
  return 0
}

COMMAND="${1:-}"
[[ $# -gt 0 ]] && shift
started=$SECONDS

case "$COMMAND" in
  smoke)
    reject_subset "$@"
    pipeline all --subset smoke "$@"
    pipeline figures --subset smoke
    ;;
  full)
    reject_subset "$@"
    pipeline all --subset full "$@"
    pipeline figures --subset full
    pipeline summary --subset full
    ;;
  resume) pipeline all "$@" ;;
  explore)
    pipeline validate "$@"
    pipeline labels "$@"
    pipeline splits "$@"
    ;;
  preprocess) pipeline extract --stage baseline "$@" ;;
  extract) pipeline extract "$@" ;;
  validate)
    pipeline assemble "$@"
    pipeline validate-features "$@"
    ;;
  figures) pipeline figures "$@" ;;
  experiments)
    pipeline st-analysis "$@"
    pipeline rpeak-polarity "$@"
    pipeline delineation-validation "$@"
    ;;
  summary) pipeline summary "$@" ;;
  status) pipeline status "$@" ;;
  -h|--help|help) sed -n '2,16p' "$0"; exit 0 ;;
  "") sed -n '2,16p' "$0"; die "No command given" ;;
  *) die "Unknown command '$COMMAND' (see --help)" ;;
esac
ok "process_ptbxl.sh $COMMAND finished in $(( (SECONDS - started) / 60 ))m$(( (SECONDS - started) % 60 ))s"
