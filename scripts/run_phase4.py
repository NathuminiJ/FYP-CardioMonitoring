#!/usr/bin/env python3
"""Execute, freeze and evaluate the approved Phase 4 comparative ML experiment.

Stages
------
``train``     bounded grouped-CV search for eight primary models plus two dummy baselines per pathway;
``freeze``    checksum the protocol/thresholds/artifacts before fold 10 is accessed;
``evaluate``  one frozen held-out evaluation with patient-clustered CIs and diagnostics;
``all``       train, freeze and evaluate in order.

The script never downloads data, never uses fold 10 during training/selection and refuses to run unless the
recorded authorisation and data readiness gate pass.
"""

from __future__ import annotations

import argparse
import os
import platform
import re
import sys
import time
import warnings
from pathlib import Path

# Running this file directly puts ``scripts/`` first on sys.path; the repository root must also be importable.
_REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
if str(_REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPOSITORY_ROOT))

import numpy as np
import pandas as pd
from sklearn.model_selection import GroupKFold, RandomizedSearchCV, cross_val_predict

from ml_engine.config import DATASET_VERSION, PIPELINE_VERSION, PROCESSED_DATASET_VERSION, PROJECT_ROOT, DataPaths
from ml_engine.evaluation.bootstrap import bootstrap_metrics, paired_bootstrap_differences
from ml_engine.evaluation.calibration import calibration_report, fit_platt
from ml_engine.evaluation.metrics import binary_metrics, predicted_labels
from ml_engine.evaluation.thresholds import ThresholdSelection, select_threshold, threshold_curve
from ml_engine.explainability.readiness import build_readiness, write_readiness
from ml_engine.models.artifact import (
    FrozenModel,
    build_metadata,
    load_frozen_model,
    package_versions,
    register_artifact,
    relative_artifact_path,
    save_frozen_model,
    write_metadata,
)
from ml_engine.models.data import (
    FORBIDDEN_FEATURES,
    PATHWAYS,
    load_pathway,
    load_schema,
    partition_counts,
    schema_path,
)
from ml_engine.models.pipelines import (
    FAMILIES,
    baseline_pipeline,
    build_pipeline,
    needs_scaling,
    search_space,
)
from ml_engine.pipeline.io import (
    git_commit,
    git_dirty,
    read_json,
    sha256_file,
    utc_now,
    write_csv,
    write_json,
    write_parquet,
)
from scripts.check_phase4_readiness import run_checks

READINESS_CONFIG = PROJECT_ROOT / "config" / "phase4_readiness.json"
PRIMARY_FAMILIES = tuple(FAMILIES[:4])
DUMMY_FAMILIES = tuple(FAMILIES[4:])
ALL_FAMILIES = PRIMARY_FAMILIES + DUMMY_FAMILIES
INTERPRETABILITY_RANK = {"logistic_regression": 4, "random_forest": 3, "xgboost": 2, "mlp": 1}
SELECTION_RULE = (
    "Before fold 10 was read: among validation models with recall >= 0.85, specificity >= 0.10 and predicted "
    "positive rate <= 0.90, maximise ROC-AUC, then specificity, average precision, F1, observed inference speed "
    "and interpretability rank (LR > RF > XGBoost > MLP). If no model meets recall, report the shortfall and choose "
    "the safe model with the largest recall + specificity; never lower the target after seeing test results."
)
THRESHOLD_RULE = (
    "On validation fold 9 only, maximise specificity subject to recall >= 0.85, specificity >= 0.10 and predicted "
    "positive rate <= 0.90; report recall_target_met when infeasible."
)
CI_METHOD = "patient-clustered percentile bootstrap with replacement at patient_id level"
CANONICAL_FILES = (
    "model_comparison.csv",
    "model_comparison.json",
    "cross_validation_results.csv",
    "validation_results.csv",
    "heldout_test_results.csv",
    "selected_thresholds.json",
    "confusion_matrices.json",
    "confidence_intervals.csv",
    "calibration_results.csv",
    "inference_benchmark.json",
    "training_performance.json",
    "subgroup_analysis.csv",
    "paired_comparisons.csv",
    "error_analysis.csv",
    "model_registry.json",
    "experiment_manifest.json",
)
METRIC_FIELDS = (
    "accuracy",
    "balanced_accuracy",
    "precision",
    "recall",
    "specificity",
    "f1",
    "roc_auc",
    "average_precision",
    "pr_auc",
    "npv",
    "false_positive_rate",
    "false_negative_rate",
    "mcc",
    "brier",
    "tp",
    "tn",
    "fp",
    "fn",
    "threshold",
)


class Phase4Error(RuntimeError):
    """Refusal raised by an explicit research guardrail."""


def experiment_dir(experiment_id: str) -> Path:
    return DataPaths.resolve().results_dir / "experiments" / experiment_id


def metrics_dir(experiment_id: str) -> Path:
    return experiment_dir(experiment_id) / "metrics"


def canonical_dir() -> Path:
    return DataPaths.resolve().results_dir / "metrics" / "phase4"


def artifacts_dir(experiment_id: str) -> Path:
    return experiment_dir(experiment_id) / "artifacts"


def config_cache_dir(experiment_id: str) -> Path:
    return experiment_dir(experiment_id) / "configs"


def model_id(pathway: str, family: str) -> str:
    return f"{pathway}__{family}__v1"


def safe_experiment_id(value: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{2,63}", value):
        raise Phase4Error("experiment id must contain only letters, digits, '_' or '-' (3-64 characters)")
    return value


def load_profile(name: str, config: dict) -> dict:
    path = PROJECT_ROOT / "config" / f"phase4_{name}.json"
    if not path.exists():
        raise Phase4Error(f"unknown execution profile {name!r}: {path}")
    profile = read_json(path)
    profile["name"] = name
    profile["random_seed"] = config["protocol"]["random_seed"]
    if profile["search_iterations"] < 1 or profile["cv_splits"] < 2:
        raise Phase4Error("profile search_iterations must be >= 1 and cv_splits >= 2")
    return profile


def require_authorised(config: dict) -> None:
    if config.get("run_training") is not True or config.get("status") != "TRAINING_AUTHORISED":
        raise Phase4Error("training is not authorised in config/phase4_readiness.json")
    if "training_authorization" not in config:
        raise Phase4Error("training authorisation record is missing")
    checks = run_checks(config)
    failed = [check.name for check in checks if not check.ok]
    if failed:
        raise Phase4Error(f"readiness gate failed: {failed}")


def cv_split(profile: dict, groups: np.ndarray):
    n_groups = len(np.unique(groups))
    if n_groups < 2:
        raise Phase4Error("grouped CV requires at least two cv_fold groups")
    return GroupKFold(n_splits=min(int(profile["cv_splits"]), n_groups))


def capture_convergence() -> warnings.catch_warnings:
    context = warnings.catch_warnings(record=True)
    return context


def warning_strings(caught: list) -> list[str]:
    return sorted({f"{item.category.__name__}: {item.message}" for item in caught})


def metric_row(pathway: str, family: str, experiment_id: str, metrics: dict) -> dict:
    row = {
        "experiment_id": experiment_id,
        "pathway": pathway,
        "model_family": family,
        "model_id": model_id(pathway, family),
    }
    row.update({field: metrics.get(field) for field in METRIC_FIELDS})
    row["predicted_positive_rate"] = metrics.get("predicted_positive_rate")
    return row


def write_summary_csv(rows: list[dict], path: Path) -> None:
    frame = pd.DataFrame(rows)
    if not frame.empty:
        frame = frame.sort_values(["pathway", "model_family"], kind="stable").reset_index(drop=True)
    write_csv(frame, path)


def probability_table(data, probabilities: np.ndarray, predictions: np.ndarray) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "ecg_id": data.ecg_ids,
            "patient_id": data.patient_ids,
            "partition": data.partition,
            "y_true": data.y,
            "score": probabilities,
            "prediction": predictions,
        }
    )


def benchmark_frozen_model(model: FrozenModel, frame: pd.DataFrame, repeats: int = 3) -> dict:
    if frame.empty:
        raise Phase4Error("cannot benchmark an empty feature frame")
    model.predict_probability(frame.iloc[: min(16, len(frame))])  # warm up BLAS/JIT paths
    totals = []
    for _ in range(repeats):
        started = time.perf_counter()
        model.predict_probability(frame)
        totals.append((time.perf_counter() - started) * 1000)
    return {
        "records": int(len(frame)),
        "repeats": int(repeats),
        "batch_total_ms_median": float(np.median(totals)),
        "per_record_ms_median": float(np.median(totals) / len(frame)),
        "method": "frozen pipeline predict_proba on validation rows after one warm-up batch",
    }


def fit_primary(
    *, family: str, pathway: str, data, validation, profile: dict, cv, experiment_id: str, root: Path
) -> dict:
    seed = int(profile["random_seed"])
    names = data.feature_names
    total_started = time.perf_counter()
    baseline = build_pipeline(family, names, scaling=needs_scaling(family), seed=seed)

    with capture_convergence() as caught:
        baseline_oof = cross_val_predict(
            baseline, data.X, data.y, cv=cv, groups=data.groups, method="predict_proba", n_jobs=int(profile["n_jobs"])
        )[:, 1]
        baseline.fit(data.X, data.y)
        baseline_val = baseline.predict_proba(validation.X)[:, 1]
    baseline_warnings = warning_strings(caught)

    param_distributions = search_space(family, profile)
    search_started = time.perf_counter()
    with capture_convergence() as caught:
        search = RandomizedSearchCV(
            estimator=baseline,
            param_distributions=param_distributions,
            n_iter=int(profile["search_iterations"]),
            scoring="roc_auc",
            cv=cv,
            n_jobs=int(profile["n_jobs"]),
            refit=True,
            random_state=seed,
            error_score=-1.0,
            return_train_score=False,
        )
        search.fit(data.X, data.y, groups=data.groups)
    search_seconds = time.perf_counter() - search_started
    search_warnings = warning_strings(caught)
    if search.best_score_ < 0:
        raise Phase4Error(f"all search configurations failed for {pathway}/{family}")

    trials = []
    failed = []
    for index in range(len(search.cv_results_["params"])):
        params = search.cv_results_["params"][index]
        score = float(search.cv_results_["mean_test_score"][index])
        record = {"index": index, "params": params, "mean_test_roc_auc": score}
        trials.append(record)
        if score < 0:
            failed.append(record)

    best_params = dict(search.best_params_)
    sampler = str(best_params.pop("sample", "passthrough"))
    hyperparameters = {
        key.removeprefix("model__"): value for key, value in best_params.items() if key.startswith("model__")
    }
    best_fitted = search.best_estimator_
    resolved_weight = getattr(best_fitted.named_steps["model"], "scale_pos_weight", None)

    # Clone from an unfitted pipeline so XGBoost's auto_fold weight is recomputed inside every CV training fold.
    oof_estimator = build_pipeline(family, names, scaling=needs_scaling(family), seed=seed)
    oof_estimator.set_params(**search.best_params_)
    with capture_convergence() as caught:
        oof_prob = cross_val_predict(
            oof_estimator,
            data.X,
            data.y,
            cv=cv,
            groups=data.groups,
            method="predict_proba",
            n_jobs=int(profile["n_jobs"]),
        )[:, 1]
    calibration_warnings = warning_strings(caught)

    raw_validation = best_fitted.predict_proba(validation.X)[:, 1]
    calibration = None
    calibration_problems: list[str] = []
    try:
        calibrator = fit_platt(data.y, oof_prob)
        calibration = calibrator.as_dict()
        calibrated_validation = calibrator.transform(raw_validation)
        calibrated_oof = calibrator.transform(oof_prob)
    except Exception as exc:  # noqa: BLE001 - keep the failure visible rather than silently pretending success
        calibration_problems.append(f"{type(exc).__name__}: {exc}")
        calibrated_validation = raw_validation
        calibrated_oof = oof_prob

    try:
        threshold_selection = select_threshold(validation.y, calibrated_validation)
    except ValueError as exc:
        calibration_problems.append(f"threshold selection fallback: {exc}")
        threshold_selection = ThresholdSelection(
            threshold=0.5,
            metrics=binary_metrics(validation.y, calibrated_validation, 0.5),
            recall_target_met=False,
            n_candidates=0,
            rule="fallback 0.5 because no threshold met the safety constraints",
        )
    threshold = threshold_selection.threshold
    validation_predictions = predicted_labels(calibrated_validation, threshold)

    frozen = FrozenModel(
        pipeline=best_fitted,
        feature_names=names,
        threshold=threshold,
        model_id=model_id(pathway, family),
        pathway=pathway,
        algorithm=family,
        calibration=calibration,
    )
    validation_metrics = binary_metrics(validation.y, calibrated_validation, threshold)
    validation_metrics["recall_target_met"] = threshold_selection.recall_target_met
    preprocessing = {
        "schema_validator": True,
        "imputer": "SimpleImputer(strategy=median, add_indicator=True, keep_empty_features=True)",
        "scaling": "StandardScaler" if needs_scaling(family) else "none",
        "sampler": sampler,
        "sampler_is_training_fold_only": True,
        "calibration": calibration or {"method": "none"},
        "mlp_early_stopping": False,
        "patient_id_as_feature": False,
    }
    metadata = build_metadata(
        model=frozen,
        algorithm=family,
        hyperparameters={**hyperparameters, "resolved_scale_pos_weight": resolved_weight},
        preprocessing=preprocessing,
        training_folds=config_training_folds(),
        cv_splits=int(profile["cv_splits"]),
        search_iterations=int(profile["search_iterations"]),
        validation_metrics=validation_metrics,
        dataset_version=f"PTB-XL {DATASET_VERSION} / processed {PROCESSED_DATASET_VERSION}",
        schema_sha256=sha256_file(schema_path(pathway)),
    )
    artifact = artifacts_dir(experiment_id) / f"{frozen.model_id}.joblib"
    save_frozen_model(frozen, artifact)
    metadata_path = artifacts_dir(experiment_id) / f"{frozen.model_id}.metadata.json"
    write_metadata(metadata_path, metadata)

    prediction_path = experiment_dir(experiment_id) / "predictions" / f"{frozen.model_id}__validation.parquet"
    write_parquet(probability_table(validation, calibrated_validation, validation_predictions), prediction_path)
    curve_path = experiment_dir(experiment_id) / "threshold_curves" / f"{frozen.model_id}.json"
    write_json(curve_path, threshold_curve(validation.y, calibrated_validation))

    cv_model_metrics = binary_metrics(data.y, calibrated_oof, threshold)
    result = {
        "experiment_id": experiment_id,
        "status": "complete",
        "model_id": frozen.model_id,
        "pathway": pathway,
        "model_family": family,
        "algorithm": family,
        "sampler": sampler,
        "artifact_path": relative_artifact_path(artifact),
        "artifact_sha256": sha256_file(artifact),
        "metadata_path": relative_artifact_path(metadata_path),
        "metadata_sha256": sha256_file(metadata_path),
        "prediction_path": relative_artifact_path(prediction_path),
        "threshold_curve_path": relative_artifact_path(curve_path),
        "baseline": {
            "cv_metrics": binary_metrics(data.y, baseline_oof, 0.5),
            "validation_metrics": binary_metrics(validation.y, baseline_val, 0.5),
            "convergence_warnings": baseline_warnings,
        },
        "search": {
            "method": "RandomizedSearchCV",
            "scoring": "roc_auc",
            "n_iter": int(profile["search_iterations"]),
            "cv": f"GroupKFold({profile['cv_splits']}) on official cv_fold",
            "search_space": param_distributions,
            "trials": trials,
            "failed_configurations": failed,
            "best_params": search.best_params_,
            "best_cv_roc_auc": float(search.best_score_),
            "duration_seconds": search_seconds,
            "convergence_warnings": search_warnings,
        },
        "cv_metrics": cv_model_metrics,
        "cv_oof_metrics_raw": binary_metrics(data.y, oof_prob, threshold),
        "calibration": {
            "method": calibration or {"method": "none"},
            "oof_raw": calibration_report(data.y, oof_prob),
            "oof_calibrated": calibration_report(data.y, calibrated_oof),
            "validation_calibrated": calibration_report(validation.y, calibrated_validation),
            "problems": calibration_problems,
            "convergence_warnings": calibration_warnings,
        },
        "threshold_selection": {
            "threshold": float(threshold),
            "recall_target_met": bool(threshold_selection.recall_target_met),
            "n_candidates": int(threshold_selection.n_candidates),
            "rule": threshold_selection.rule,
            "validation_metrics_at_threshold": validation_metrics,
        },
        "validation_metrics": validation_metrics,
        "benchmark": benchmark_frozen_model(frozen, validation.X),
        "training_seconds": time.perf_counter() - total_started,
    }
    return result


def config_training_folds() -> list[int]:
    config = read_json(READINESS_CONFIG)
    return list(config["protocol"]["cv"]["training_folds"])


def fit_dummy(*, family: str, pathway: str, data, validation, profile: dict, cv, experiment_id: str) -> dict:
    started = time.perf_counter()
    names = data.feature_names
    pipeline = baseline_pipeline(family, names, seed=int(profile["random_seed"]))
    with capture_convergence() as caught:
        oof = cross_val_predict(
            pipeline, data.X, data.y, cv=cv, groups=data.groups, method="predict_proba", n_jobs=int(profile["n_jobs"])
        )[:, 1]
        pipeline.fit(data.X, data.y)
        validation_prob = pipeline.predict_proba(validation.X)[:, 1]
    frozen = FrozenModel(
        pipeline=pipeline,
        feature_names=names,
        threshold=0.5,
        model_id=model_id(pathway, family),
        pathway=pathway,
        algorithm=family,
        calibration=None,
    )
    artifact = artifacts_dir(experiment_id) / f"{frozen.model_id}.joblib"
    save_frozen_model(frozen, artifact)
    metadata = build_metadata(
        model=frozen,
        algorithm=family,
        hyperparameters={"strategy": "most_frequent" if family == "dummy_majority" else "stratified"},
        preprocessing={"schema_validator": True, "imputer": "median", "scaling": "none", "sampler": "passthrough"},
        training_folds=config_training_folds(),
        cv_splits=int(profile["cv_splits"]),
        search_iterations=0,
        validation_metrics=binary_metrics(validation.y, validation_prob, 0.5),
        dataset_version=f"PTB-XL {DATASET_VERSION} / processed {PROCESSED_DATASET_VERSION}",
        schema_sha256=sha256_file(schema_path(pathway)),
    )
    metadata_path = artifacts_dir(experiment_id) / f"{frozen.model_id}.metadata.json"
    write_metadata(metadata_path, metadata)
    prediction_path = experiment_dir(experiment_id) / "predictions" / f"{frozen.model_id}__validation.parquet"
    write_parquet(
        probability_table(validation, validation_prob, predicted_labels(validation_prob, 0.5)), prediction_path
    )
    return {
        "experiment_id": experiment_id,
        "status": "complete",
        "model_id": frozen.model_id,
        "pathway": pathway,
        "model_family": family,
        "algorithm": family,
        "sampler": "passthrough",
        "artifact_path": relative_artifact_path(artifact),
        "artifact_sha256": sha256_file(artifact),
        "metadata_path": relative_artifact_path(metadata_path),
        "metadata_sha256": sha256_file(metadata_path),
        "prediction_path": relative_artifact_path(prediction_path),
        "baseline": {
            "cv_metrics": binary_metrics(data.y, oof, 0.5),
            "validation_metrics": binary_metrics(validation.y, validation_prob, 0.5),
        },
        "search": {"method": "none (dummy baseline)", "n_iter": 0, "failed_configurations": []},
        "cv_metrics": binary_metrics(data.y, oof, 0.5),
        "calibration": {"method": {"method": "none"}, "problems": []},
        "threshold_selection": {"threshold": 0.5, "recall_target_met": False, "rule": "fixed 0.5 for dummy baseline"},
        "validation_metrics": binary_metrics(validation.y, validation_prob, 0.5),
        "benchmark": benchmark_frozen_model(frozen, validation.X),
        "training_seconds": time.perf_counter() - started,
        "convergence_warnings": warning_strings(caught),
    }


def cache_is_complete(record: dict, root: Path) -> bool:
    if not record.get("status") == "complete":
        return False
    artifact = root / record["artifact_path"]
    return artifact.exists() and sha256_file(artifact) == record["artifact_sha256"]


def train_experiment(experiment_id: str, profile_name: str) -> dict:
    experiment_id = safe_experiment_id(experiment_id)
    config = read_json(READINESS_CONFIG)
    require_authorised(config)
    profile = load_profile(profile_name, config)
    root = experiment_dir(experiment_id)
    for directory in (root, artifacts_dir(experiment_id), config_cache_dir(experiment_id), metrics_dir(experiment_id)):
        directory.mkdir(parents=True, exist_ok=True)
    state_path = root / "experiment_state.json"
    if not state_path.exists():
        write_json(
            state_path,
            {
                "experiment_id": experiment_id,
                "profile": profile,
                "created_at": utc_now(),
                "authorization": config["training_authorization"],
                "git_commit": git_commit(),
                "git_dirty": git_dirty(),
            },
        )

    cv_results, validation_results, training_performance, benchmarks = [], [], {}, {}
    records: dict[str, dict] = {}
    for pathway in PATHWAYS:
        data = load_pathway(pathway, partitions=("train",))
        validation = load_pathway(pathway, partitions=("validation",))
        if partition_counts(data) != {"train": len(data.y)}:
            raise Phase4Error(f"unexpected training partition composition for {pathway}")
        cv = cv_split(profile, data.groups)
        print(f"[train] {pathway}: {len(data.y)} training, {len(validation.y)} validation rows")
        for family in ALL_FAMILIES:
            mid = model_id(pathway, family)
            cache_path = config_cache_dir(experiment_id) / f"{pathway}__{family}.json"
            if cache_path.exists():
                record = read_json(cache_path)
                if cache_is_complete(record, PROJECT_ROOT):
                    print(f"  [cached] {family}")
                    records[mid] = record
                    cv_results.append(metric_row(pathway, family, experiment_id, record["cv_metrics"]))
                    validation_results.append(metric_row(pathway, family, experiment_id, record["validation_metrics"]))
                    training_performance[mid] = record["training_seconds"]
                    benchmarks[mid] = record["benchmark"]
                    continue
                print(f"  [retry] {family}: cache incomplete or artifact checksum changed")
            print(f"  [fit] {family}")
            if family in PRIMARY_FAMILIES:
                record = fit_primary(
                    family=family,
                    pathway=pathway,
                    data=data,
                    validation=validation,
                    profile=profile,
                    cv=cv,
                    experiment_id=experiment_id,
                    root=root,
                )
            else:
                record = fit_dummy(
                    family=family,
                    pathway=pathway,
                    data=data,
                    validation=validation,
                    profile=profile,
                    cv=cv,
                    experiment_id=experiment_id,
                )
            write_json(cache_path, record)
            records[mid] = record
            cv_results.append(metric_row(pathway, family, experiment_id, record["cv_metrics"]))
            validation_results.append(metric_row(pathway, family, experiment_id, record["validation_metrics"]))
            training_performance[mid] = record["training_seconds"]
            benchmarks[mid] = record["benchmark"]

    preferred = choose_preferred(records)
    write_json(
        root / "selection.json",
        {
            "experiment_id": experiment_id,
            "selection_rule": SELECTION_RULE,
            "threshold_rule": THRESHOLD_RULE,
            "preferred": preferred,
            "access_to_fold_10": False,
            "created_at": utc_now(),
        },
    )
    write_summary_csv(cv_results, metrics_dir(experiment_id) / "cross_validation_results.csv")
    write_summary_csv(validation_results, metrics_dir(experiment_id) / "validation_results.csv")
    write_json(
        metrics_dir(experiment_id) / "training_performance.json",
        {"experiment_id": experiment_id, "models": training_performance},
    )
    write_json(
        metrics_dir(experiment_id) / "inference_benchmark.json",
        {"experiment_id": experiment_id, "validation": benchmarks},
    )
    print(f"[train] preferred clinical={preferred['A_multilead']['model_id']}")
    print(f"[train] preferred wearable={preferred['B_single_lead']['model_id']}")
    return {"experiment_id": experiment_id, "records": records, "preferred": preferred, "profile": profile}


def choose_preferred(records: dict[str, dict]) -> dict:
    result = {}
    for pathway in PATHWAYS:
        candidates = []
        for family in PRIMARY_FAMILIES:
            record = records[model_id(pathway, family)]
            metrics = record["validation_metrics"]
            safe = (
                metrics["recall"] >= 0.85
                and metrics["specificity"] >= 0.10
                and metrics["predicted_positive_rate"] <= 0.90
            )
            candidates.append({"family": family, "record": record, "metrics": metrics, "safe": safe})
        eligible = [item for item in candidates if item["safe"]]

        def rank(item: dict) -> tuple:
            metrics = item["metrics"]
            return (
                metrics["roc_auc"],
                metrics["specificity"],
                metrics["average_precision"],
                metrics["f1"],
                -item["record"]["benchmark"]["per_record_ms_median"],
                INTERPRETABILITY_RANK[item["family"]],
            )

        fallback = False
        if eligible:
            winner = max(eligible, key=rank)
        else:
            fallback = True
            winner = max(
                candidates,
                key=lambda item: (
                    item["metrics"]["recall"] + item["metrics"]["specificity"],
                    item["metrics"]["roc_auc"],
                    INTERPRETABILITY_RANK[item["family"]],
                ),
            )
        result[pathway] = {
            "model_id": winner["record"]["model_id"],
            "model_family": winner["family"],
            "recall_target_met": bool(winner["metrics"]["recall"] >= 0.85),
            "fallback_used": fallback,
            "validation_metrics": winner["metrics"],
            "eligible_model_ids": [item["record"]["model_id"] for item in eligible],
            "rule": SELECTION_RULE,
        }
    return result


def load_all_records(experiment_id: str) -> dict[str, dict]:
    records = {}
    for cache_path in sorted(config_cache_dir(experiment_id).glob("*.json")):
        record = read_json(cache_path)
        if cache_is_complete(record, PROJECT_ROOT):
            records[record["model_id"]] = record
    return records


def create_selected_aliases(experiment_id: str, preferred: dict, manifest_models: dict) -> dict:
    aliases = {}
    roles = {"A_multilead": "selected_clinical", "B_single_lead": "selected_wearable"}
    for pathway, role in roles.items():
        source_id = preferred[pathway]["model_id"]
        source = manifest_models[source_id]
        target_name = Path(source["artifact_path"]).name
        link = artifacts_dir(experiment_id) / f"{role}.joblib"
        if link.exists() or link.is_symlink():
            link.unlink()
        link.symlink_to(target_name)
        source_metadata = read_json(PROJECT_ROOT / source["metadata_path"])
        source_metadata["deployment_role"] = role
        source_metadata["alias_of"] = source_id
        metadata_path = artifacts_dir(experiment_id) / f"{role}.metadata.json"
        write_metadata(metadata_path, source_metadata)
        aliases[role] = {
            "model_id": source_id,
            "artifact_path": relative_artifact_path(link),
            "metadata_path": relative_artifact_path(metadata_path),
            "artifact_sha256": sha256_file(link),
            "note": "symlink to the identical frozen primary artifact; no model binary is duplicated",
        }
    return aliases


def freeze_experiment(experiment_id: str, force: bool = False) -> dict:
    experiment_id = safe_experiment_id(experiment_id)
    config = read_json(READINESS_CONFIG)
    require_authorised(config)
    root = experiment_dir(experiment_id)
    selection_path = root / "selection.json"
    if not selection_path.exists():
        raise Phase4Error("run the training stage before freezing the experiment")
    selection = read_json(selection_path)
    records = load_all_records(experiment_id)
    expected_ids = {model_id(pathway, family) for pathway in PATHWAYS for family in ALL_FAMILIES}
    missing = sorted(expected_ids - set(records))
    if missing:
        raise Phase4Error(f"cannot freeze: missing model records {missing}")
    manifest_path = root / "experiment_manifest.json"
    checksum_path = root / "experiment_manifest.sha256"
    if manifest_path.exists() and not force:
        verify_manifest(experiment_id)
        print(f"[freeze] manifest already frozen and verified: {relative_artifact_path(manifest_path)}")
        return read_json(manifest_path)

    models = {}
    for mid, record in sorted(records.items()):
        artifact = PROJECT_ROOT / record["artifact_path"]
        if not artifact.exists() or sha256_file(artifact) != record["artifact_sha256"]:
            raise Phase4Error(f"artifact checksum changed before freeze: {mid}")
        models[mid] = {
            "pathway": record["pathway"],
            "model_family": record["model_family"],
            "algorithm": record["algorithm"],
            "artifact_path": record["artifact_path"],
            "artifact_sha256": record["artifact_sha256"],
            "metadata_path": record["metadata_path"],
            "metadata_sha256": record["metadata_sha256"],
            "threshold": float(record["threshold_selection"]["threshold"]),
            "calibration": record["calibration"]["method"],
            "hyperparameters": record["search"].get("best_params", {}),
            "sampler": record.get("sampler", "recorded in metadata"),
        }
    aliases = create_selected_aliases(experiment_id, selection["preferred"], models)
    manifest = {
        "schema_version": "1.0.0",
        "experiment_id": experiment_id,
        "frozen_at": utc_now(),
        "dataset": {
            "dataset_name": "PTB-XL",
            "dataset_version": DATASET_VERSION,
            "processed_version": PROCESSED_DATASET_VERSION,
            "pipeline_version": PIPELINE_VERSION,
            "cohort": "in_primary_mi_vs_rest == True",
            "label": config["protocol"]["label"],
            "partitions": {"train": [1, 2, 3, 4, 5, 6, 7, 8], "validation": [9], "test": [10]},
            "manifest_sha256": sha256_file(PROJECT_ROOT / config["data"]["inputs"]["manifest"]),
        },
        "feature_schemas": {
            pathway: {
                "path": relative_artifact_path(schema_path(pathway)),
                "sha256": sha256_file(schema_path(pathway)),
                "feature_count": len(load_schema(pathway)["roles"]["feature"]),
            }
            for pathway in PATHWAYS
        },
        "random_seed": config["protocol"]["random_seed"],
        "execution_profile": read_json(root / "experiment_state.json")["profile"],
        "training_authorization": config["training_authorization"],
        "readiness_gate": {"result": "PASS", "evidence": config["training_authorization"]["gate_evidence"]},
        "protocol": {
            "cv": config["protocol"]["cv"],
            "fit_scope": config["protocol"]["fit_scope"],
            "model_selection": config["protocol"]["model_selection"],
            "final_evaluation": config["protocol"]["final_evaluation"],
        },
        "preprocessing": {
            "transformers": (
                "schema validation, median imputation with indicators, conditional StandardScaler, "
                "conditional training-fold sampler, training-OOF Platt calibration"
            ),
            "all_learned_state_serialized_with_model": True,
            "forbidden_model_inputs": sorted(FORBIDDEN_FEATURES),
        },
        "model_selection": {
            "rule": SELECTION_RULE,
            "threshold_rule": THRESHOLD_RULE,
            "preferred": selection["preferred"],
            "selected_before_fold_10_access": True,
        },
        "models": models,
        "selected_artifact_aliases": aliases,
        "planned_metrics": list(config["protocol"]["final_evaluation"]["metrics"]),
        "confidence_interval_method": CI_METHOD,
        "git_commit": git_commit(),
        "git_dirty_at_freeze": git_dirty(),
        "package_versions": package_versions(),
        "holdout_rule": "Fold 10 was not read by train/freeze; evaluate verifies this manifest checksum before access.",
    }
    write_json(manifest_path, manifest)
    checksum_path.write_text(f"{sha256_file(manifest_path)}  {manifest_path.name}\n", encoding="utf-8")
    print(f"[freeze] frozen manifest: {relative_artifact_path(manifest_path)}")
    return manifest


def verify_manifest(experiment_id: str) -> dict:
    root = experiment_dir(experiment_id)
    manifest_path = root / "experiment_manifest.json"
    checksum_path = root / "experiment_manifest.sha256"
    if not manifest_path.exists() or not checksum_path.exists():
        raise Phase4Error("frozen manifest or its checksum is missing; refusing fold-10 access")
    expected = checksum_path.read_text(encoding="utf-8").split()[0]
    actual = sha256_file(manifest_path)
    if expected != actual:
        raise Phase4Error(f"manifest checksum mismatch: {actual} != {expected}")
    manifest = read_json(manifest_path)
    if manifest["experiment_id"] != experiment_id:
        raise Phase4Error("manifest experiment id mismatch")
    for mid, model in manifest["models"].items():
        artifact = PROJECT_ROOT / model["artifact_path"]
        if not artifact.exists() or sha256_file(artifact) != model["artifact_sha256"]:
            raise Phase4Error(f"artifact checksum mismatch for {mid}; refusing evaluation")
    return manifest


def ensure_canonical() -> None:
    target = canonical_dir()
    target.mkdir(parents=True, exist_ok=True)
    marker = target / ".experiment_id"
    current = experiment_dir_marker(target)
    if marker.exists():
        existing = marker.read_text(encoding="utf-8").strip()
        if existing != current:
            raise Phase4Error(f"canonical results belong to {existing}; refusing to overwrite with {current}")
    else:
        marker.write_text(current, encoding="utf-8")


def experiment_dir_marker(target: Path) -> str:
    # The current experiment is supplied through the environment by ``evaluate_experiment``.
    value = os.environ.get("PHASE4_EXPERIMENT_ID")
    if not value:
        raise Phase4Error("canonical output guard requires PHASE4_EXPERIMENT_ID")
    return value


def write_canonical(name: str, writer) -> Path:
    path = canonical_dir() / name
    writer(path)
    return path


def load_test_cache(pathway: str):
    data = load_pathway(pathway, partitions=("test",))
    train_validation = load_pathway(pathway, partitions=("train", "validation"))
    overlap = set(data.patient_ids).intersection(train_validation.patient_ids)
    if overlap:
        raise Phase4Error(f"{pathway}: {len(overlap)} test patients also occur in train/validation")
    return data


def bootstrap_rows(model_id: str, pathway: str, family: str, experiment_id: str, intervals: dict) -> list[dict]:
    rows = []
    for name, values in intervals.items():
        rows.append(
            {
                "experiment_id": experiment_id,
                "model_id": model_id,
                "pathway": pathway,
                "model_family": family,
                "metric": name,
                "point": values["point"],
                "ci_low": values["ci_low"],
                "ci_high": values["ci_high"],
                "n_boot": values["n_boot"],
                "n_valid": values["n_valid"],
                "method": values["method"],
                "seed": values["seed"],
            }
        )
    return rows


def age_band(series: pd.Series) -> pd.Series:
    values = pd.to_numeric(series, errors="coerce")
    return pd.cut(values, bins=[0, 50, 60, 70, 200], labels=["<=50", "51-60", "61-70", ">70"], include_lowest=True)


def subgroup_rows(
    data, probabilities: np.ndarray, threshold: float, experiment_id: str, model_id: str, n_boot: int
) -> list[dict]:
    covariates = data.covariates
    quality_column = "sqi_record__B_class" if "single" in data.pathway else "sqi_record__A_class"
    specs = {
        "sex": covariates.get("sex"),
        "age_band": age_band(covariates["age_years"]),
        "signal_quality_class": covariates.get(quality_column),
        "negative_subtype": covariates.get("negative_subtype"),
    }
    rows = []
    for name, values in specs.items():
        if values is None:
            continue
        for level in pd.Series(values).dropna().unique():
            mask = np.asarray(pd.Series(values).eq(level).to_numpy())
            if int(mask.sum()) < 50:
                rows.append(
                    {
                        "experiment_id": experiment_id,
                        "model_id": model_id,
                        "pathway": data.pathway,
                        "subgroup": name,
                        "level": str(level),
                        "n": int(mask.sum()),
                        "status": "insufficient_sample",
                    }
                )
                continue
            y = data.y[mask]
            score = probabilities[mask]
            patients = data.patient_ids[mask]
            if len(np.unique(y)) < 2:
                rows.append(
                    {
                        "experiment_id": experiment_id,
                        "model_id": model_id,
                        "pathway": data.pathway,
                        "subgroup": name,
                        "level": str(level),
                        "n": int(mask.sum()),
                        "positives": int(y.sum()),
                        "status": "single_class_uncertainty_undefined",
                    }
                )
                continue
            metrics = binary_metrics(y, score, threshold)
            intervals = bootstrap_metrics(y, score, patients, threshold, n_boot=n_boot, seed=42)
            rows.append(
                {
                    "experiment_id": experiment_id,
                    "model_id": model_id,
                    "pathway": data.pathway,
                    "subgroup": name,
                    "level": str(level),
                    "n": int(mask.sum()),
                    "positives": int(y.sum()),
                    "status": "estimated",
                    "roc_auc": metrics["roc_auc"],
                    "recall": metrics["recall"],
                    "specificity": metrics["specificity"],
                    "f1": metrics["f1"],
                    "roc_auc_ci_low": intervals["roc_auc"]["ci_low"],
                    "roc_auc_ci_high": intervals["roc_auc"]["ci_high"],
                    "recall_ci_low": intervals["recall"]["ci_low"],
                    "recall_ci_high": intervals["recall"]["ci_high"],
                }
            )
    return rows


def error_rows(data, probabilities: np.ndarray, threshold: float, experiment_id: str, model_id: str) -> list[dict]:
    pred = predicted_labels(probabilities, threshold)
    false_negative = (data.y == 1) & (pred == 0)
    false_positive = (data.y == 0) & (pred == 1)
    covariates = data.covariates
    specs = {
        "sex": covariates.get("sex"),
        "age_band": age_band(covariates["age_years"]),
        "negative_subtype": covariates.get("negative_subtype"),
    }
    rows = []
    for error_name, mask in (("false_negative", false_negative), ("false_positive", false_positive)):
        rows.append(
            {
                "experiment_id": experiment_id,
                "model_id": model_id,
                "pathway": data.pathway,
                "error": error_name,
                "subgroup": "overall",
                "level": "all",
                "count": int(mask.sum()),
                "rate_within_class": float(
                    mask.sum()
                    / max(1, int((data.y == 1).sum() if error_name == "false_negative" else (data.y == 0).sum()))
                ),
            }
        )
        for name, values in specs.items():
            if values is None:
                continue
            for level in pd.Series(values).dropna().unique():
                subgroup = np.asarray(pd.Series(values).eq(level).to_numpy()) & mask
                rows.append(
                    {
                        "experiment_id": experiment_id,
                        "model_id": model_id,
                        "pathway": data.pathway,
                        "error": error_name,
                        "subgroup": name,
                        "level": str(level),
                        "count": int(subgroup.sum()),
                        "rate_within_class": float(subgroup.sum() / max(1, int(mask.sum()))),
                    }
                )
    return rows


def benchmark_artifacts(manifest: dict, test_data: dict) -> dict:
    protocol = {
        "description": "Local model-only benchmark on Apple M2, 16 GB RAM; not end-to-end alert latency.",
        "machine": {"processor": platform.processor() or "Apple M2", "logical_cpus": os.cpu_count(), "memory_gb": 16},
        "cold_start": "first joblib load, timed separately per artifact",
        "warm_inference": "one warm-up batch, then repeated single-record calls and one full test batch",
    }
    results = {}
    for mid, model_spec in manifest["models"].items():
        artifact = PROJECT_ROOT / model_spec["artifact_path"]
        started = time.perf_counter()
        model = load_frozen_model(artifact, model_spec["artifact_sha256"])
        load_ms = (time.perf_counter() - started) * 1000
        data = test_data[model_spec["pathway"]]
        sample_size = min(20, len(data.X))
        model.predict_probability(data.X.iloc[: min(16, len(data.X))])
        single_ms = []
        for index in range(sample_size):
            started = time.perf_counter()
            model.predict_probability(data.X.iloc[[index]])
            single_ms.append((time.perf_counter() - started) * 1000)
        started = time.perf_counter()
        model.predict_probability(data.X)
        batch_ms = (time.perf_counter() - started) * 1000
        sorted_ms = np.sort(single_ms)
        results[mid] = {
            "pathway": model_spec["pathway"],
            "model_family": model_spec["model_family"],
            "model_loading_ms": float(load_ms),
            "artifact_size_bytes": int(artifact.stat().st_size),
            "single_record_median_ms": float(np.median(sorted_ms)),
            "single_record_p95_ms": float(np.percentile(sorted_ms, 95)),
            "single_record_p99_ms": float(np.percentile(sorted_ms, 99)) if sample_size >= 100 else None,
            "batch_records": int(len(data.X)),
            "batch_total_ms": float(batch_ms),
            "batch_per_record_ms": float(batch_ms / len(data.X)),
        }
    return {"experiment_id": manifest["experiment_id"], "protocol": protocol, "models": results}


def evaluate_experiment(experiment_id: str, force: bool = False) -> dict:
    experiment_id = safe_experiment_id(experiment_id)
    config = read_json(READINESS_CONFIG)
    require_authorised(config)
    manifest = verify_manifest(experiment_id)
    output_path = canonical_dir() / "heldout_test_results.csv"
    if output_path.exists() and not force:
        existing = pd.read_csv(output_path)
        if not existing.empty and str(existing.iloc[0]["experiment_id"]) == experiment_id:
            print(f"[evaluate] already evaluated {experiment_id}; use --force to repeat the frozen evaluation")
            return {"experiment_id": experiment_id, "status": "already_evaluated"}
    os.environ["PHASE4_EXPERIMENT_ID"] = experiment_id
    ensure_canonical()
    profile = manifest["execution_profile"]
    n_boot = int(profile["bootstrap_repetitions"])
    start = time.perf_counter()
    test_data = {pathway: load_test_cache(pathway) for pathway in PATHWAYS}
    prediction_frames = {}
    test_rows, ci_rows, calibration_rows, confusion = [], [], {}, {}
    registry = []
    subgroup_data, error_data = [], []
    for mid, spec in manifest["models"].items():
        pathway = spec["pathway"]
        data = test_data[pathway]
        model = load_frozen_model(PROJECT_ROOT / spec["artifact_path"], spec["artifact_sha256"])
        probabilities = model.predict_probability(data.X)
        threshold = float(spec["threshold"])
        metrics = binary_metrics(data.y, probabilities, threshold)
        intervals = bootstrap_metrics(data.y, probabilities, data.patient_ids, threshold, n_boot=n_boot, seed=42)
        calibration_result = calibration_report(data.y, probabilities)
        probabilities_path = experiment_dir(experiment_id) / "predictions" / f"{mid}__test.parquet"
        write_parquet(
            probability_table(data, probabilities, predicted_labels(probabilities, threshold)), probabilities_path
        )
        prediction_frames[mid] = pd.read_parquet(probabilities_path)
        test_rows.append(metric_row(pathway, spec["model_family"], experiment_id, metrics))
        ci_rows.extend(bootstrap_rows(mid, pathway, spec["model_family"], experiment_id, intervals))
        calibration_rows.append(
            {
                "experiment_id": experiment_id,
                "model_id": mid,
                "pathway": pathway,
                "model_family": spec["model_family"],
                "brier": calibration_result["brier"],
                "ece": calibration_result["ece"],
                "calibration_intercept": calibration_result["intercept"],
                "calibration_slope": calibration_result["slope"],
                "method": spec["calibration"].get("method", "none")
                if isinstance(spec["calibration"], dict)
                else str(spec["calibration"]),
            }
        )
        confusion[mid] = {
            "pathway": pathway,
            "model_family": spec["model_family"],
            "threshold": threshold,
            "matrix": [[int(metrics["tn"]), int(metrics["fp"])], [int(metrics["fn"]), int(metrics["tp"])]],
            "labels": ["negative", "positive"],
        }
        subgroup_data.extend(
            subgroup_rows(
                data, probabilities, threshold, experiment_id, mid, int(profile["calibration_bootstrap_repetitions"])
            )
        )
        error_data.extend(error_rows(data, probabilities, threshold, experiment_id, mid))
        metadata_path = PROJECT_ROOT / spec["metadata_path"]
        metadata = read_json(metadata_path)
        metadata["final_evaluation_metrics"] = metrics
        write_metadata(metadata_path, metadata)
        registry.append(
            register_artifact(mid, PROJECT_ROOT / spec["artifact_path"], metadata_path, spec["artifact_sha256"])
            | {
                "pathway": pathway,
                "model_family": spec["model_family"],
                "preferred": any(
                    mid == preferred["model_id"] for preferred in manifest["model_selection"]["preferred"].values()
                ),
                "final_evaluation_metrics": metrics,
            }
        )
        print(f"[evaluate] {mid}: ROC-AUC={metrics['roc_auc']:.4f}, recall={metrics['recall']:.4f}")
        del model  # release memory before the next artifact

    paired_rows = paired_comparisons(manifest, prediction_frames, n_boot, experiment_id)
    benchmark = benchmark_artifacts(manifest, test_data)
    thresholds = {
        mid: {
            "threshold": float(spec["threshold"]),
            "selection": "validation fold 9"
            if spec["model_family"] in PRIMARY_FAMILIES
            else "fixed 0.5 dummy baseline",
            "calibration": spec["calibration"],
            "recall_target_met": bool(
                model_record(experiment_id, mid)["threshold_selection"].get("recall_target_met", False)
            ),
        }
        for mid, spec in manifest["models"].items()
    }

    writers = {
        "model_comparison.csv": lambda path: write_summary_csv(test_rows, path),
        "model_comparison.json": lambda path: write_json(path, {"experiment_id": experiment_id, "models": test_rows}),
        "cross_validation_results.csv": lambda path: write_summary_csv(
            [
                metric_row(
                    item["pathway"],
                    item["model_family"],
                    experiment_id,
                    read_json(config_cache_dir(experiment_id) / f"{item['pathway']}__{item['model_family']}.json")[
                        "cv_metrics"
                    ],
                )
                for item in manifest["models"].values()
            ],
            path,
        ),
        "validation_results.csv": lambda path: write_summary_csv(
            [
                metric_row(
                    item["pathway"],
                    item["model_family"],
                    experiment_id,
                    read_json(config_cache_dir(experiment_id) / f"{item['pathway']}__{item['model_family']}.json")[
                        "validation_metrics"
                    ],
                )
                for item in manifest["models"].values()
            ],
            path,
        ),
        "heldout_test_results.csv": lambda path: write_summary_csv(test_rows, path),
        "selected_thresholds.json": lambda path: write_json(
            path, {"experiment_id": experiment_id, "thresholds": thresholds}
        ),
        "confusion_matrices.json": lambda path: write_json(
            path, {"experiment_id": experiment_id, "matrices": confusion}
        ),
        "confidence_intervals.csv": lambda path: write_csv(pd.DataFrame(ci_rows), path),
        "calibration_results.csv": lambda path: write_csv(pd.DataFrame(calibration_rows), path),
        "inference_benchmark.json": lambda path: write_json(path, benchmark),
        "training_performance.json": lambda path: write_json(
            path,
            {
                "experiment_id": experiment_id,
                "models": read_json(metrics_dir(experiment_id) / "training_performance.json")["models"],
            },
        ),
        "subgroup_analysis.csv": lambda path: write_csv(pd.DataFrame(subgroup_data), path),
        "paired_comparisons.csv": lambda path: write_csv(pd.DataFrame(paired_rows), path),
        "error_analysis.csv": lambda path: write_csv(pd.DataFrame(error_data), path),
        "model_registry.json": lambda path: write_json(path, {"experiment_id": experiment_id, "models": registry}),
        "experiment_manifest.json": lambda path: write_json(path, manifest),
    }
    for name in CANONICAL_FILES:
        write_canonical(name, writers[name])

    # Duplicate final metrics into the selected deployment aliases while keeping the binary artifact identical.
    for _role, alias in manifest["selected_artifact_aliases"].items():
        alias_metadata_path = PROJECT_ROOT / alias["metadata_path"]
        alias_metadata = read_json(alias_metadata_path)
        source_metrics = read_json(PROJECT_ROOT / manifest["models"][alias["model_id"]]["metadata_path"])[
            "final_evaluation_metrics"
        ]
        alias_metadata["final_evaluation_metrics"] = source_metrics
        write_metadata(alias_metadata_path, alias_metadata)

    elapsed = time.perf_counter() - start
    print(f"[evaluate] completed in {elapsed:.1f}s; outputs in {relative_artifact_path(canonical_dir())}")
    return {"experiment_id": experiment_id, "status": "complete", "models": len(test_rows)}


def model_record(experiment_id: str, mid: str) -> dict:
    pathway, family, _ = mid.split("__")
    return read_json(config_cache_dir(experiment_id) / f"{pathway}__{family}.json")


def paired_comparisons(manifest: dict, frames: dict[str, pd.DataFrame], n_boot: int, experiment_id: str) -> list[dict]:
    rows = []
    for pathway in PATHWAYS:
        preferred_id = manifest["model_selection"]["preferred"][pathway]["model_id"]
        preferred = frames[preferred_id]
        for mid, frame in frames.items():
            if mid == preferred_id or not mid.startswith(pathway) or "primary" not in mid:
                continue
            model = manifest["models"][mid]
            if model["model_family"] not in PRIMARY_FAMILIES:
                continue
            differences = paired_bootstrap_differences(
                preferred["y_true"].to_numpy(),
                preferred["score"].to_numpy(),
                frame["score"].to_numpy(),
                preferred["patient_id"].to_numpy(),
                float(manifest["models"][preferred_id]["threshold"]),
                float(model["threshold"]),
                n_boot=n_boot,
                seed=42,
            )
            for name, values in differences.items():
                rows.append(
                    {
                        "experiment_id": experiment_id,
                        "pathway": pathway,
                        "comparison": f"{preferred_id} - {mid}",
                        "metric": name,
                        "point": values["point"],
                        "ci_low": values["ci_low"],
                        "ci_high": values["ci_high"],
                        "n_boot": values["n_boot"],
                        "significant_by_ci": bool(values["ci_low"] > 0 or values["ci_high"] < 0),
                    }
                )
    return rows


def prepare_explainability(experiment_id: str) -> dict:
    experiment_id = safe_experiment_id(experiment_id)
    manifest = verify_manifest(experiment_id)
    output_dir = experiment_dir(experiment_id) / "explainability"
    result = {"experiment_id": experiment_id, "generated_at": utc_now(), "models": {}}
    for role, alias in manifest["selected_artifact_aliases"].items():
        mid = alias["model_id"]
        model = load_frozen_model(PROJECT_ROOT / alias["artifact_path"], alias["artifact_sha256"])
        record = manifest["models"][mid]
        readiness = build_readiness(
            pathway=record["pathway"],
            model=model,
            algorithm=record["model_family"],
            output_dir=output_dir,
            n_background=100,
            seed=int(manifest["random_seed"]),
        )
        path = output_dir / f"{role}_readiness.json"
        write_readiness(path, readiness)
        result["models"][role] = readiness | {"readiness_path": relative_artifact_path(path)}
    write_json(output_dir / "readiness_summary.json", result)
    count = len(result["models"])
    print(f"[explainability] training-only background and LIME functions prepared for {count} selected models")
    return result


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    for command in ("train", "freeze", "evaluate", "all", "explainability"):
        subparser = subparsers.add_parser(command)
        subparser.add_argument("--experiment-id", default="phase4-fast-20261218")
        if command in ("train", "all"):
            subparser.add_argument("--profile", choices=("fast", "extended"), default="fast")
        if command in ("freeze", "evaluate", "all"):
            subparser.add_argument(
                "--force", action="store_true", help="allow re-freezing or repeating a frozen evaluation"
            )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command in ("train", "all"):
            train_experiment(args.experiment_id, args.profile)
        if args.command in ("all", "freeze"):
            freeze_experiment(args.experiment_id, getattr(args, "force", False))
        if args.command in ("all", "evaluate"):
            evaluate_experiment(args.experiment_id, getattr(args, "force", False))
        if args.command == "explainability":
            prepare_explainability(args.experiment_id)
    except Phase4Error as exc:
        print(f"REFUSED: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
