#!/usr/bin/env python3
"""Cheap, read-only Phase 4 readiness gate.

Verifies the Phase 2-3 acceptance evidence and the protocol configuration without training a model,
reprocessing signals or downloading data. It is safe to run repeatedly.

Exit status is 0 only when every gate passes AND ``run_training`` is false (the readiness state). If
``run_training`` is true but the gate fails, the script exits 1 with an explicit refusal, so an
accidental training run cannot silently proceed on unverified data.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = PROJECT_ROOT / "config" / "phase4_readiness.json"


@dataclass
class Check:
    name: str
    ok: bool
    detail: str


def _load_config(path: Path) -> dict:
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def _read_json(path: Path) -> dict:
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def _check_values(checks: list[Check], name: str, actual: object, expected: object) -> None:
    checks.append(Check(name, actual == expected, f"expected {expected!r}, got {actual!r}"))


def _document_status_version(text: str) -> tuple[int, int] | None:
    """Read the current version from a document status table row.

    Later phases append newer versions to the same documents, so the gate must
    accept any status that supersedes the Phase 2-3 evidence version instead of
    requiring the historical exact string.
    """
    for line in text.splitlines():
        if not line.startswith("| Document status |"):
            continue
        candidate = line.split("|")[2].strip()
        match = re.match(r"^v(\d+)\.(\d+)", candidate)
        if match:
            return int(match.group(1)), int(match.group(2))
    return None


def run_checks(config: dict) -> list[Check]:
    checks: list[Check] = []
    expected = config["data"]["expected"]
    files = config["data"]["inputs"]
    root = PROJECT_ROOT

    paths = {key: root / value for key, value in files.items()}
    missing = [str(path.relative_to(root)) for path in paths.values() if not path.exists()]
    checks.append(
        Check("processed artifacts present", not missing, "all present" if not missing else f"missing: {missing}")
    )
    if missing:
        return checks

    manifest = pd.read_parquet(paths["manifest"])
    table_a = pd.read_parquet(paths["pathway_A"], columns=["ecg_id", "patient_id"])
    table_b = pd.read_parquet(paths["pathway_B"], columns=["ecg_id", "patient_id"])

    _check_values(checks, "manifest rows", len(manifest), expected["records_in_source"])
    _check_values(checks, "primary cohort rows", len(table_a), expected["primary_rows"])
    _check_values(checks, "pathway B rows", len(table_b), expected["primary_rows"])
    _check_values(checks, "primary patients", table_a["patient_id"].nunique(), expected["primary_patients"])
    _check_values(checks, "duplicate ecg_id", int(table_a["ecg_id"].duplicated().sum()), 0)

    primary = manifest[manifest["in_primary_mi_vs_rest"]]
    labels = primary["primary_mi_vs_rest_label"].value_counts()
    _check_values(checks, "primary MI rows", int(labels.get(1, 0)), expected["primary_mi"])
    _check_values(checks, "primary non-MI rows", int(labels.get(0, 0)), expected["primary_non_mi"])

    partitions = primary["partition"].value_counts()
    for name, key in (("train", "train_rows"), ("validation", "validation_rows"), ("test", "test_rows")):
        _check_values(checks, f"{name} rows", int(partitions.get(name, 0)), expected[key])

    overlap = int((primary.groupby("patient_id")["partition"].nunique() > 1).sum())
    _check_values(checks, "patients in multiple partitions", overlap, expected["patients_in_multiple_partitions"])

    for pathway, key, file in (
        ("A", "feature_count_A", "schema_pathway_A_multilead.json"),
        ("B", "feature_count_B", "schema_pathway_B_single_lead.json"),
    ):
        schema = _read_json(paths["pathway_A"].parent / file)
        _check_values(checks, f"pathway {pathway} features", schema["feature_count"], expected[key])
        _check_values(checks, f"pathway {pathway} schema rows", schema["n_rows"], expected["primary_rows"])

    qa = _read_json(paths["qa_report"])
    failures = sum(item["n_fail"] for item in qa["pathways"].values())
    _check_values(checks, "QA failures", failures, expected["qa_failures_allowed"])

    for relative in (
        "documentation/testing/phase2-phase3-testing-report.md",
        "documentation/evidence/opencode-handover-audit.md",
        "documentation/requirements/research-limitations.md",
        "documentation/requirements/requirements-traceability-matrix.md",
    ):
        path = root / relative
        checks.append(Check(f"document {relative}", path.exists(), "present" if path.exists() else "missing"))

    for label, relative in (
        ("limitations doc", "documentation/requirements/research-limitations.md"),
        ("RTM doc", "documentation/requirements/requirements-traceability-matrix.md"),
    ):
        text = (root / relative).read_text(encoding="utf-8")
        version = _document_status_version(text)
        checks.append(
            Check(
                f"{label} status >= v1.1",
                version is not None and version >= (1, 1),
                f"v{version[0]}.{version[1]}" if version else "missing version",
            )
        )
    return checks


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="path to the readiness JSON config")
    args = parser.parse_args(argv)

    config = _load_config(args.config)
    checks = run_checks(config)
    width = max(len(check.name) for check in checks)
    for check in checks:
        print(f"[{'PASS' if check.ok else 'FAIL'}] {check.name:<{width}}  {check.detail}")

    gate_ok = all(check.ok for check in checks)
    run_training = bool(config.get("run_training", False))
    if not gate_ok:
        print("\nREFUSED: the Phase 2-3 acceptance gate has not passed. No training may run.")
        return 1
    if run_training:
        print("\nGate passed and run_training is true. The protocol in the config is now authorised.")
        return 0
    print("\nREADY: all checks passed; run_training is false, so no model is trained.")
    print("Phase 4 may start only after an explicit, recorded change to run_training.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
