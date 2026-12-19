"""Tests for the Phase 4 readiness gate.

The gate is a policy guard, not a model: it must refuse to authorise training on unverified data and must never
run training itself. Dataset-backed checks are skipped on a fresh clone via the ``dataset`` marker.
"""

from __future__ import annotations

import json

import pytest

from scripts.check_phase4_readiness import DEFAULT_CONFIG, _document_status_version, main, run_checks


@pytest.fixture(scope="module")
def config() -> dict:
    with DEFAULT_CONFIG.open(encoding="utf-8") as handle:
        return json.load(handle)


def test_config_records_training_authorisation(config):
    assert config["run_training"] is True
    assert config["status"] == "TRAINING_AUTHORISED"
    assert config["training_authorization"]["gate_result"] == "PASS"
    assert "authorised" in config["rationale"].lower()
    assert config["training_authorization"]["authorised_at"].startswith("2026-12-18")


def test_protocol_guards_against_leakage(config):
    protocol = config["protocol"]
    assert protocol["cv"]["group_column"] == "cv_fold"
    assert protocol["cv"]["patient_column"] == "patient_id"
    assert protocol["cv"]["training_folds"] == [1, 2, 3, 4, 5, 6, 7, 8]
    assert protocol["model_selection"]["partition"] == "validation (fold 9)"
    assert protocol["final_evaluation"]["partition"] == "test (fold 10)"
    assert any("fold 10" in rule for rule in protocol["model_selection"]["forbidden"])
    assert protocol["final_evaluation"]["rule"].startswith("evaluate once per frozen model")
    for transform in ("imputation", "scaling", "class_imbalance_handling"):
        assert "training folds only" in protocol["fit_scope"][transform]


def test_both_pathways_and_four_model_families_are_declared(config):
    assert set(config["models"]["pathways"]) == {"A_multilead", "B_single_lead"}
    assert set(config["models"]["families"]) == {"logistic_regression", "random_forest", "xgboost", "mlp"}
    assert set(config["models"]["search_spaces"]) == set(config["models"]["families"])
    assert config["models"]["search_spaces"]["mlp"]["early_stopping_inside_training_folds"] is False
    assert "random" in config["models"]["search_spaces"]["mlp"]["early_stopping_rationale"].lower()


def test_scientific_guardrails_are_explicit(config):
    joined = " ".join(config["guardrails"]).lower()
    assert "research proxy" in joined
    assert "patient leakage" in joined
    assert "no national hospital kandy" in joined
    assert "uncalibrated" in joined


def test_document_status_accepts_superseding_versions():
    assert _document_status_version("| Document status | v1.1, end of Phases 2-3 |") == (1, 1)
    assert _document_status_version("| Document status | v1.3, end of Phase 8 |") == (1, 3)
    assert _document_status_version("no status row") is None


def test_missing_artifacts_are_detected_without_data(config):
    broken = json.loads(json.dumps(config))
    broken["data"]["inputs"]["manifest"] = "datasets/processed/does-not-exist.parquet"
    checks = run_checks(broken)
    assert len(checks) == 1
    assert checks[0].name == "processed artifacts present"
    assert checks[0].ok is False
    assert "does-not-exist" in checks[0].detail


@pytest.mark.dataset
def test_gate_passes_on_verified_outputs():
    assert all(check.ok for check in run_checks(json.loads(DEFAULT_CONFIG.read_text(encoding="utf-8"))))


@pytest.mark.dataset
def test_gate_refuses_training_when_evidence_is_tampered(tmp_path, capsys):
    broken = json.loads(DEFAULT_CONFIG.read_text(encoding="utf-8"))
    broken["data"]["expected"]["primary_rows"] = 1
    broken["run_training"] = True
    path = tmp_path / "phase4.json"
    path.write_text(json.dumps(broken), encoding="utf-8")
    assert main(["--config", str(path)]) == 1
    assert "REFUSED" in capsys.readouterr().out
