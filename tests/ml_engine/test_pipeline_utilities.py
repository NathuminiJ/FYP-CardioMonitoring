"""Meaningful unit tests for the small pipeline utilities used by the research pipeline.

These are deterministic and synthetic: no PTB-XL records are read and no signals are processed. They cover the
atomic I/O helpers, bounded parallelism and the pure data-assembly helpers that were previously exercised only
by the full pipeline run.
"""

from __future__ import annotations

import hashlib
import json
import math
import os

import numpy as np
import pandas as pd
import pytest

from ml_engine.config import PROJECT_ROOT
from ml_engine.features.registry import PATHWAY_A, PATHWAY_B
from ml_engine.pipeline import assemble, io, parallel
from ml_engine.ptbxl.labels import COHORTS


def test_json_default_handles_numpy_types_and_paths():
    assert io._json_default(np.int64(3)) == 3
    assert io._json_default(np.float64(1.5)) == 1.5
    assert io._json_default(np.bool_(True)) is True
    assert io._json_default(np.array([1, 2])) == [1, 2]
    assert io._json_default(PROJECT_ROOT / "x") == str(PROJECT_ROOT / "x")
    assert io._json_default(pd.NA) is None
    with pytest.raises(TypeError, match="not JSON serialisable"):
        io._json_default(object())


def test_json_default_rejects_non_finite_floats():
    assert io._json_default(np.float64("nan")) is None
    assert io._json_default(np.float64("inf")) is None


def test_clean_floats_replaces_non_finite_values_recursively():
    payload = {"a": math.inf, "b": [1.0, -math.inf], "c": (2.0, math.nan), "d": "ok"}
    assert io._clean_floats(payload) == {"a": None, "b": [1.0, None], "c": [2.0, None], "d": "ok"}


def test_write_json_is_atomic_readable_and_rejects_nan(tmp_path):
    target = tmp_path / "nested" / "value.json"
    io.write_json(target, {"a": np.int64(2), "b": float("nan"), "c": pd.NA})
    assert json.loads(target.read_text()) == {"a": 2, "b": None, "c": None}
    assert not list(target.parent.glob("*.tmp"))
    with pytest.raises(TypeError, match="not JSON serialisable"):
        io.write_json(tmp_path / "bad.json", {"a": object()})
    assert not list(tmp_path.glob("*.tmp"))


def test_write_table_writes_parquet_csv_and_can_skip_csv(tmp_path):
    frame = pd.DataFrame({"ecg_id": [2, 1], "value": [1.25, np.nan]})
    written = io.write_table(frame, tmp_path / "table")
    assert [path.suffix for path in written] == [".parquet", ".csv"]
    assert io.sha256_file(written[0]) == hashlib.sha256(written[0].read_bytes()).hexdigest()
    only_parquet = io.write_table(frame, tmp_path / "other", csv=False)
    assert [path.suffix for path in only_parquet] == [".parquet"]
    assert pd.read_parquet(written[0])["ecg_id"].tolist() == [2, 1]


def test_relative_paths_and_utc_timestamp():
    assert io.relative_to_project(PROJECT_ROOT / "docs" / "file.md") == "docs/file.md"
    assert io.relative_to_project("/elsewhere/file.md") == "file.md"
    assert io.utc_now().endswith("Z")


def test_git_provenance_helpers_return_real_values():
    commit = io.git_commit()
    assert commit is None or len(commit) == 40
    assert io.git_dirty() in (True, False, None)


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [(0, "0m00s"), (59, "0m59s"), (90, "1m30s"), (3600, "1h00m00s"), (3661, "1h01m01s"), (-5, "0m00s")],
)
def test_format_seconds(seconds, expected):
    assert parallel.format_seconds(seconds) == expected


def test_worker_bounds():
    assert 1 <= parallel.default_workers() <= parallel.MAX_WORKERS
    assert parallel.bounded_workers(None) == parallel.default_workers()
    assert parallel.bounded_workers(1) == 1
    assert parallel.bounded_workers(10_000) == max(1, os.cpu_count() or 2)
    with pytest.raises(ValueError, match="at least 1"):
        parallel.bounded_workers(0)


def test_make_pool_sets_thread_limits(monkeypatch):
    monkeypatch.delenv("OMP_NUM_THREADS", raising=False)
    pool = parallel.make_pool(1)
    try:
        assert os.environ["OMP_NUM_THREADS"] == "1"
    finally:
        pool.shutdown(wait=True)


def test_progress_and_log_output(capsys):
    progress = parallel.Progress("test", 2, already_done=1)
    progress.update(1, "first")
    assert progress.done == 2
    assert progress.elapsed >= 0
    output = capsys.readouterr().out
    assert "[test] 2/2" in output
    assert "first" in output
    parallel.log("message")
    assert "message" in capsys.readouterr().out


def test_progress_with_zero_total_reports_complete(capsys):
    progress = parallel.Progress("empty", 0)
    progress.update(0)
    assert "100.0%" in capsys.readouterr().out


def test_map_tasks_serial_path_preserves_results(capsys):
    assert parallel.map_tasks(lambda value: value * 2, [1, 2, 3], workers=1, label="double") == [2, 4, 6]
    assert "3/3" in capsys.readouterr().out


def test_column_roles_are_disjoint_and_cover_the_schema():
    for pathway, expected_features in ((PATHWAY_A, 397), (PATHWAY_B, 45)):
        roles = assemble.column_roles(pathway)
        flat = [column for columns in roles.values() for column in columns]
        assert len(flat) == len(set(flat))
        assert len(roles["feature"]) == expected_features
        assert not set(roles["feature"]) & set(roles["identifier"])
        assert not set(roles["feature"]) & set(roles["cohort"]) & set(roles["label_context"])


def test_combine_features_orders_columns_and_rejects_schema_mismatch(monkeypatch):
    monkeypatch.setattr(assemble, "feature_columns", lambda _pathway: ["x__a", "y__b"])
    baseline = pd.DataFrame({"ecg_id": [2, 1], "x__a": [1.0, 2.0]})
    morphology = pd.DataFrame({"ecg_id": [1, 2], "y__b": [3.0, 4.0]})
    combined = assemble.combine_features(baseline, morphology, PATHWAY_B)
    assert combined.columns.tolist() == ["ecg_id", "x__a", "y__b"]
    assert combined["ecg_id"].tolist() == [1, 2]
    assert combined["y__b"].tolist() == [3.0, 4.0]
    with pytest.raises(AssertionError, match="schema mismatch"):
        assemble.combine_features(baseline, pd.DataFrame({"ecg_id": [1, 2], "z": [1.0, 2.0]}), PATHWAY_B)


def test_cohort_partition_counts_counts_records_patients_and_labels():
    table = pd.DataFrame(
        {
            "ecg_id": [1, 2, 3],
            "patient_id": ["p1", "p2", "p3"],
            "partition": ["train", "test", "train"],
            "sqi_record__B_class": ["good", "good", "good"],
            f"in_{COHORTS[0]}": [True, True, False],
            f"{COHORTS[0]}_label": [1, 0, pd.NA],
            f"in_{COHORTS[1]}": [True, False, False],
            f"{COHORTS[1]}_label": [1, pd.NA, pd.NA],
            "x__only_feature": [1.0, 2.0, 3.0],
        }
    )
    summary = assemble.cohort_partition_counts(table)
    assert summary["rows"] == 3
    assert summary["feature_count"] == 1
    primary = summary["cohorts"][COHORTS[0]]
    assert primary["all"]["records"] == 2
    assert primary["all"]["patients"] == 2
    assert primary["all"]["positive_mi"] == 1
    assert primary["train"]["records"] == 1
    assert primary["test"]["records"] == 1


def test_exclusion_summaries_group_by_pathway_cohort_and_reason():
    manifest = pd.DataFrame(
        {
            "pathway": [PATHWAY_A, PATHWAY_A, PATHWAY_B],
            "cohort": [COHORTS[0], COHORTS[0], COHORTS[1]],
            "reason_code": ["age_minor", "age_minor", "quality_unusable"],
            "stage": ["cohort", "cohort", "signal_quality"],
            "label_mi_any": [1, 0, 0],
        }
    )
    counts = assemble.exclusion_counts(manifest)
    assert counts[PATHWAY_A][COHORTS[0]] == {"age_minor": 2}
    by_class = assemble.quality_exclusions_by_class(manifest)
    entry = by_class[PATHWAY_B][COHORTS[1]]
    assert entry == {"records": 1, "with_mi_statement": 0, "without_mi_statement": 1, "label_unassigned": 0}


def test_finite_fraction_ignores_nan_and_inf():
    frame = pd.DataFrame({"a": [1.0, np.nan, 3.0], "b": [1.0, 2.0, np.inf]})
    fractions = assemble.finite_fraction(frame)
    assert fractions["a"] == pytest.approx(2 / 3)
    assert fractions["b"] == pytest.approx(2 / 3)
