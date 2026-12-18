"""Deterministic unit tests for Phase 4 modelling, leakage guards, persistence and inference.

No full model is trained here. Real PTB-XL integration is exercised by the executed experiment and by the
``dataset``-marked tests; these fixtures are deliberately tiny and synthetic.
"""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest
from sklearn.base import clone
from sklearn.model_selection import GroupKFold, RandomizedSearchCV, cross_val_predict

from ml_engine.evaluation.bootstrap import (
    bootstrap_metrics,
    paired_bootstrap_differences,
    patient_index,
    resample_indices,
)
from ml_engine.evaluation.calibration import PlattCalibrator, calibration_report, fit_platt
from ml_engine.evaluation.metrics import binary_metrics, predicted_labels
from ml_engine.evaluation.thresholds import select_threshold, threshold_curve
from ml_engine.explainability.readiness import lime_predict_fn, missing_indicators
from ml_engine.inference.phase4 import Phase4InferenceService
from ml_engine.models.artifact import FrozenModel, load_frozen_model, save_frozen_model
from ml_engine.models.data import (
    FORBIDDEN_FEATURES,
    PathwayData,
    assert_patient_separation,
    load_pathway,
    validate_feature_frame,
)
from ml_engine.models.pipelines import (
    FoldWeightedXGBClassifier,
    build_pipeline,
    needs_scaling,
    search_space,
    transformed_feature_names,
)

FEATURES = tuple(f"f{i}" for i in range(12))


def frame(rows: int = 80, seed: int = 7) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    values = rng.normal(size=(rows, len(FEATURES)))
    values[::11, 0] = np.nan
    return pd.DataFrame(values, columns=FEATURES)


def labels(frame_: pd.DataFrame, seed: int = 7) -> np.ndarray:
    rng = np.random.default_rng(seed)
    signal = frame_.iloc[:, 0].fillna(0).to_numpy() + 0.35 * rng.normal(size=len(frame_))
    return (signal > np.median(signal)).astype(int)


def frozen_model(frame_: pd.DataFrame, y: np.ndarray, family: str = "logistic_regression") -> FrozenModel:
    pipeline = build_pipeline(family, FEATURES, scaling=needs_scaling(family), seed=42)
    pipeline.fit(frame_, y)
    return FrozenModel(
        pipeline=pipeline,
        feature_names=FEATURES,
        threshold=0.5,
        model_id="unit__logistic_regression__v1",
        pathway="B_single_lead",
        algorithm=family,
    )


def test_feature_schema_rejects_forbidden_and_non_numeric_columns():
    X = frame(4)
    validate_feature_frame(X, FEATURES)
    with pytest.raises(ValueError, match="missing|extra|schema mismatch"):
        validate_feature_frame(X.drop(columns=["f0"]), FEATURES)
    forbidden = X.copy()
    forbidden["patient_id"] = ["p1", "p1", "p2", "p2"]
    with pytest.raises(ValueError, match="forbidden columns"):
        validate_feature_frame(forbidden.loc[:, [*FEATURES, "patient_id"]], [*FEATURES, "patient_id"])
    assert {"patient_id", "cv_fold", "primary_mi_vs_rest_label"} <= FORBIDDEN_FEATURES


def test_single_row_missing_value_is_valid_missingness_not_non_numeric():
    X = frame(4)
    one = X.iloc[[0]].copy()
    one.loc[:, "f0"] = np.nan
    validate_feature_frame(one, FEATURES)
    with pytest.raises(ValueError, match="infinite"):
        bad = X.copy()
        bad.iloc[0, 0] = np.inf
        validate_feature_frame(bad, FEATURES)


def test_patient_grouping_rejects_a_patient_in_two_cv_folds():
    data = PathwayData(
        pathway="B_single_lead",
        feature_names=FEATURES,
        X=frame(3),
        y=np.array([0, 1, 0]),
        groups=np.array([1, 2, 1]),
        patient_ids=np.array(["p1", "p1", "p2"]),
        partition=np.array(["train", "train", "train"]),
        ecg_ids=np.array([1, 2, 3]),
        covariates=pd.DataFrame({"sex": ["F", "F", "M"]}),
    )
    with pytest.raises(ValueError, match="cv_fold"):
        assert_patient_separation(data)


def test_pipeline_transformers_are_fitted_on_training_rows_only():
    X = frame(200)
    y = labels(X)
    pipeline = build_pipeline("logistic_regression", FEATURES, scaling=True, seed=42)
    pipeline.fit(X.iloc[:100], y[:100])
    expected_medians = X.iloc[:100].median().to_numpy()
    np.testing.assert_allclose(pipeline.named_steps["impute"].statistics_[: len(FEATURES)], expected_medians)
    # Scaling sees only the imputed training rows; validation is transformed, never used to fit the scaler.
    n_transformed = pipeline.named_steps["scale"].mean_.shape[0]
    assert len(FEATURES) <= n_transformed <= len(FEATURES) * 2
    transformed = pipeline[:-1].transform(X.iloc[100:])
    assert transformed.shape == (100, n_transformed)


def test_resampling_is_inside_the_pipeline_and_does_not_expand_validation_predictions():
    X = frame(160)
    y = labels(X)
    groups = np.repeat([1, 2, 3, 4], 40)
    pipeline = build_pipeline("logistic_regression", FEATURES, sampling="smote", scaling=True, seed=42)
    fitted = clone(pipeline).fit(X.iloc[:120], y[:120])
    resampled_X, resampled_y = clone(fitted.named_steps["sample"]).fit_resample(
        fitted.named_steps["impute"].transform(X.iloc[:120]), y[:120]
    )
    assert len(resampled_y) > 120
    assert resampled_X.shape[0] == len(resampled_y)
    predictions = cross_val_predict(pipeline, X, y, cv=GroupKFold(2), groups=groups)
    assert predictions.shape == y.shape


def test_xgboost_wrapper_clones_with_installed_parameter_set():
    model = FoldWeightedXGBClassifier(scale_pos_weight="auto_fold", n_estimators=5)
    copied = clone(model)
    assert copied.get_params()["scale_pos_weight"] == "auto_fold"
    assert copied.get_params()["n_estimators"] == 5
    assert "base_score" in copied.get_params()
    space = search_space("xgboost", {"include_smote": True, "xgboost_max_estimators": 20})
    assert "auto_fold" in space["model__scale_pos_weight"]
    assert "smote" not in space["sample"]


def test_bounded_search_records_best_configuration():
    X = frame(80)
    y = labels(X)
    groups = np.repeat([1, 2, 3, 4], 20)
    profile = {
        "include_smote": False,
        "random_forest_max_estimators": 20,
        "xgboost_max_estimators": 20,
        "mlp_max_iter": 10,
    }
    pipeline = build_pipeline("random_forest", FEATURES, seed=42)
    search = RandomizedSearchCV(
        pipeline,
        search_space("random_forest", profile),
        n_iter=2,
        cv=GroupKFold(2),
        scoring="roc_auc",
        random_state=42,
        n_jobs=1,
        error_score=-1.0,
    )
    search.fit(X, y, groups=groups)
    assert search.best_score_ >= 0
    assert set(search.best_params_) <= set(search_space("random_forest", profile))
    assert len(search.cv_results_["params"]) == 2


def test_binary_metrics_are_computed_from_predictions():
    y = np.array([0, 0, 1, 1])
    score = np.array([0.1, 0.4, 0.6, 0.9])
    metrics = binary_metrics(y, score, 0.5)
    assert (metrics["tn"], metrics["fp"], metrics["fn"], metrics["tp"]) == (2, 0, 0, 2)
    assert metrics["roc_auc"] == pytest.approx(1.0)
    assert metrics["average_precision"] == pytest.approx(1.0)
    assert metrics["pr_auc"] == pytest.approx(1.0)
    assert metrics["recall"] == metrics["sensitivity"] == 1.0
    assert metrics["specificity"] == 1.0
    assert metrics["brier"] == pytest.approx(0.085)
    np.testing.assert_array_equal(predicted_labels(score, 0.5), np.array([0, 0, 1, 1]))
    with pytest.raises(ValueError, match="threshold"):
        binary_metrics(y, score, 1.5)


def test_threshold_selection_maximises_specificity_subject_to_recall():
    y = np.concatenate((np.ones(10, dtype=int), np.zeros(10, dtype=int)))
    scores = np.concatenate((np.full(10, 0.9), np.linspace(0.1, 0.95, 10)))
    selection = select_threshold(y, scores, recall_target=0.85)
    assert selection.recall_target_met
    assert selection.metrics["recall"] >= 0.85
    assert selection.metrics["specificity"] >= 0.8
    assert selection.metrics["predicted_positive_rate"] <= 0.9
    assert selection.n_candidates == len(np.unique(np.concatenate(([0.0], scores, [1.0]))))
    curve = threshold_curve(y, scores)
    assert curve["positive_rate"][0] == 1.0  # threshold 0 is excluded by the all-positive safety constraint


def test_patient_bootstrap_keeps_all_records_of_each_sampled_patient():
    patients = np.array(["p1", "p1", "p2", "p3", "p3", "p3"])
    groups = patient_index(patients)
    rng = np.random.default_rng(42)
    for _ in range(5):
        indices = resample_indices(patients, rng)
        counts = pd.Series(patients[indices]).value_counts().to_dict()
        assert counts.get("p1", 0) % 2 == 0
        assert counts.get("p3", 0) % 3 == 0
    assert set(groups) == {"p1", "p2", "p3"}


@pytest.mark.filterwarnings("ignore:y_pred contains classes not in y_true")
def test_bootstrap_handles_single_class_resamples_without_fabricating_metrics():
    y = np.ones(8, dtype=int)
    score = np.linspace(0.1, 0.9, 8)
    patients = np.array(["p1", "p1", "p2", "p2", "p3", "p3", "p4", "p4"])
    result = bootstrap_metrics(y, score, patients, 0.5, n_boot=3, seed=1)
    assert result["roc_auc"]["n_valid"] == 0
    assert np.isnan(result["roc_auc"]["ci_low"])
    assert result["roc_auc"]["n_boot"] == 3
    with pytest.raises(ValueError, match="identical record counts"):
        paired_bootstrap_differences(y, score, score[:-1], patients[:-1], 0.5, 0.5, n_boot=2)


def test_platt_calibration_is_monotone_and_reports_reliability():
    rng = np.random.default_rng(3)
    logits = rng.normal(size=200)
    probability = 1 / (1 + np.exp(-logits))
    y = (rng.random(200) < probability).astype(int)
    calibrator = fit_platt(y, probability)
    transformed = calibrator.transform(probability)
    assert isinstance(calibrator, PlattCalibrator)
    assert np.all(np.diff(transformed[np.argsort(probability)]) >= -1e-9)
    report = calibration_report(y, transformed)
    assert 0 <= report["ece"] <= 1
    assert report["brier"] >= 0
    assert len(report["reliability"]["bin_center"]) == 10


def test_artifact_roundtrip_checksum_and_prediction_reproducibility(tmp_path):
    X = frame(60)
    y = labels(X)
    model = frozen_model(X, y)
    path = tmp_path / "model.joblib"
    save_frozen_model(model, path)
    loaded = load_frozen_model(path)
    np.testing.assert_allclose(model.predict_probability(X), loaded.predict_probability(X))
    from ml_engine.pipeline.io import sha256_file

    checksum = sha256_file(path)
    load_frozen_model(path, checksum)
    with pytest.raises(ValueError, match="checksum mismatch"):
        load_frozen_model(path, "0" * 64)


def test_inference_schema_validation_pathway_guard_and_timing(tmp_path):
    X = frame(60)
    y = labels(X)
    model = frozen_model(X, y)
    path = tmp_path / "model.joblib"
    save_frozen_model(model, path)
    service = Phase4InferenceService(path, expected_pathway="B_single_lead")
    row = X.iloc[[0]].to_dict("records")[0]
    result = service.predict(row)
    assert result["success"] is True
    assert result["pathway"] == "B_single_lead"
    assert 0 <= result["mi_score"] <= 1
    assert result["inference_ms"] >= 0
    incomplete = dict(row)
    incomplete.pop("f0")
    assert service.predict(incomplete)["success"] is False
    assert "schema mismatch" in service.predict(incomplete)["error"]
    with pytest.raises(ValueError, match="pathway mismatch"):
        Phase4InferenceService(path, expected_pathway="A_multilead")


def test_transformed_names_and_missing_indicators_are_recoverable():
    X = frame(60)
    y = labels(X)
    model = frozen_model(X, y)
    names = transformed_feature_names(model.pipeline, FEATURES)
    assert len(names) > len(FEATURES)
    assert missing_indicators(model)
    function = lime_predict_fn(model)
    probabilities = function(X.iloc[:5].to_numpy(dtype=float))
    assert probabilities.shape == (5, 2)
    np.testing.assert_allclose(probabilities.sum(axis=1), 1.0)


def test_manifest_checksum_guard_refuses_tampering(tmp_path, monkeypatch):
    monkeypatch.setenv("CARDIOMON_RESULTS_DIR", str(tmp_path))
    from ml_engine.pipeline.io import sha256_file, write_json
    from scripts import run_phase4

    root = tmp_path / "experiments" / "unit"
    root.mkdir(parents=True)
    manifest_path = root / "experiment_manifest.json"
    write_json(manifest_path, {"experiment_id": "unit", "models": {}})
    (root / "experiment_manifest.sha256").write_text(f"{sha256_file(manifest_path)}  experiment_manifest.json\n")
    run_phase4.verify_manifest("unit")
    write_json(manifest_path, {"experiment_id": "unit", "models": {}, "tampered": True})
    with pytest.raises(run_phase4.Phase4Error, match="checksum mismatch"):
        run_phase4.verify_manifest("unit")


def test_unauthorised_training_is_refused(tmp_path, monkeypatch):
    from scripts import run_phase4

    config = json.loads(run_phase4.READINESS_CONFIG.read_text(encoding="utf-8"))
    config["run_training"] = False
    path = tmp_path / "readiness.json"
    path.write_text(json.dumps(config), encoding="utf-8")
    monkeypatch.setattr(run_phase4, "READINESS_CONFIG", path)
    with pytest.raises(run_phase4.Phase4Error, match="not authorised"):
        run_phase4.require_authorised(config)


@pytest.mark.dataset
def test_default_loader_never_includes_the_heldout_partition():
    for pathway in ("A_multilead", "B_single_lead"):
        data = load_pathway(pathway)
        assert set(np.unique(data.partition)) <= {"train", "validation"}
        assert "test" not in data.partition
