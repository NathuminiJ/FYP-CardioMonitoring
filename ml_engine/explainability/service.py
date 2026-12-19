"""Backend-facing explanation service with caching and structured status."""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from ml_engine.explainability.engine import (
    calibrated_predict_proba,
    contribution_rows,
    estimator_predict_proba,
    explanation_record,
    lime_predict_fn,
    limitations,
    load_selected_model,
    make_lime_explainer,
    make_shap_explainer,
    shap_explain,
    transform_raw,
)
from ml_engine.explainability.schema import EXPLANATION_SCHEMA_VERSION, validate_explanation_payload
from ml_engine.pipeline.io import read_json, write_json

CACHE_DIR = Path("results/experiments/phase5/cache")


def _hash_payload(payload: dict) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


@dataclass
class ExplanationResponse:
    payload: dict

    def as_dict(self) -> dict:
        return self.payload


class ExplanationService:
    def __init__(self, role: str, cache_dir: Path = CACHE_DIR):
        self.role = role
        self.lm = load_selected_model(role)
        self.cache_dir = cache_dir / self.lm.model_id
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._shap_explainer = None
        self._lime_explainer = None
        self._bg_t = None

    def _background(self, n: int = 100) -> np.ndarray:
        if self._bg_t is None:
            from ml_engine.config import DataPaths

            bg_path = (
                DataPaths.resolve().results_dir
                / "experiments"
                / "phase4-fast-20261218"
                / "explainability"
                / f"background_{self.lm.pathway}.parquet"
            )
            bg = pd.read_parquet(bg_path)[list(self.lm.model.feature_names)].head(n)
            self._bg_t = transform_raw(self.lm, bg)
        return self._bg_t

    def _get_shap(self):
        if self._shap_explainer is None:
            self._shap_explainer = make_shap_explainer(self.lm, self._background())
        return self._shap_explainer

    def _get_lime(self, seed: int = 42):
        if self._lime_explainer is None:
            self._lime_explainer = make_lime_explainer(self.lm, self._background(), seed=seed)
        return self._lime_explainer

    def _cache_key(self, method: str, features: dict[str, Any], config: dict) -> str:
        payload = {
            "schema_version": EXPLANATION_SCHEMA_VERSION,
            "method": method,
            "model_id": self.lm.model_id,
            "model_version": self.lm.model.model_version,
            "pathway": self.lm.pathway,
            "threshold": self.lm.threshold,
            "features": features,
            "config": config,
        }
        return _hash_payload(payload)

    def _cache_path(self, key: str) -> Path:
        return self.cache_dir / f"{key}.json"

    def explain(
        self,
        features: dict[str, Any],
        method: str = "SHAP",
        *,
        case_type: str = "single",
        partition: str = "runtime",
        row_index: int = 0,
        config: dict | None = None,
    ) -> dict:
        config = config or {}
        method = method.upper()
        key = self._cache_key(method, features, config)
        cpath = self._cache_path(key)
        if cpath.exists():
            cached = read_json(cpath)
            cached["cache_hit"] = True
            cached["cache_key"] = key
            return cached
        started = time.perf_counter()
        try:
            raw = pd.DataFrame(
                [{n: features[n] for n in self.lm.model.feature_names}], columns=list(self.lm.model.feature_names)
            )
            x_t = transform_raw(self.lm, raw)[0]
            uncal = float(estimator_predict_proba(self.lm, x_t.reshape(1, -1))[0])
            cal = float(calibrated_predict_proba(self.lm, raw)[0])
            pred = int(cal >= self.lm.threshold)
            if method == "SHAP":
                vals, base = shap_explain(self.lm, self._get_shap(), x_t.reshape(1, -1))
                top, all_rows = contribution_rows(self.lm, x_t, vals[0], top_n=10)
                rec = explanation_record(
                    self.lm,
                    method="SHAP",
                    row_index=row_index,
                    case_type=case_type,
                    partition=partition,
                    score_uncalibrated=uncal,
                    score_calibrated=cal,
                    pred=pred,
                    top_rows=top,
                    all_rows=all_rows,
                    base_value=float(base[0]),
                    output_space="positive_class_probability_uncalibrated",
                    duration_ms=(time.perf_counter() - started) * 1000,
                    extra={"schema_version": EXPLANATION_SCHEMA_VERSION},
                )
            elif method == "LIME":
                num_samples = int(config.get("num_samples", 500))
                num_features = int(config.get("num_features", 10))
                exp = self._get_lime().explain_instance(
                    x_t, lime_predict_fn(self.lm), num_features=num_features, num_samples=num_samples, top_labels=1
                )
                label = 1 if 1 in exp.available_labels() else exp.available_labels()[0]
                pairs = exp.as_list(label=label)
                top = []
                for rank, (cond, weight) in enumerate(pairs, start=1):
                    name = cond
                    for sep in [" <= ", " >= ", " < ", " > ", "="]:
                        if sep in cond:
                            name = cond.split(sep)[0].strip()
                            break
                    from ml_engine.explainability.engine import feature_meta

                    fm = feature_meta(self.lm, name.strip())
                    top.append(
                        {
                            **fm,
                            "feature_condition": cond,
                            "contribution": float(weight),
                            "abs_contribution": abs(float(weight)),
                            "direction": "increased_mi_score" if weight > 0 else "decreased_mi_score",
                            "rank": rank,
                        }
                    )
                rec = {
                    "schema_version": EXPLANATION_SCHEMA_VERSION,
                    "explanation_id": f"{self.lm.model_id}__lime__{partition}__{row_index}",
                    "prediction_id": f"{self.lm.model_id}__{partition}__row{row_index}",
                    "model_id": self.lm.model_id,
                    "model_version": self.lm.model.model_version,
                    "pathway": self.lm.pathway,
                    "method": "LIME",
                    "prediction_score": cal,
                    "classification_threshold": self.lm.threshold,
                    "predicted_class": pred,
                    "explanation_status": "completed",
                    "base_value": None,
                    "output_space": "positive_class_probability_uncalibrated_local_surrogate",
                    "top_features": top,
                    "explanation_duration_ms": (time.perf_counter() - started) * 1000,
                    "generated_at": __import__("datetime").datetime.utcnow().isoformat() + "Z",
                    "clinician_summary": "Research MI-proxy model score {:.3f} {} threshold {:.3f}. Local LIME attributions are model-behaviour only, not diagnosis.".format(  # noqa: E501
                        cal, "above" if pred == 1 else "below", self.lm.threshold
                    ),
                    "patient_summary": "The research model produced a higher/lower score based on ECG patterns. This is not a medical diagnosis.",  # noqa: E501
                    "limitations": limitations(),
                }
            else:
                raise ValueError("method must be SHAP or LIME")
            rec.setdefault("schema_version", EXPLANATION_SCHEMA_VERSION)
            rec["cache_hit"] = False
            rec["cache_key"] = key
            errs = validate_explanation_payload(rec)
            rec["validation_errors"] = errs
            if errs:
                rec["explanation_status"] = "failed"
                rec["error"] = ";".join(errs)
            else:
                write_json(cpath, rec)
            return rec
        except Exception as e:  # noqa: BLE001 - service must return structured failure
            return {
                "schema_version": EXPLANATION_SCHEMA_VERSION,
                "explanation_id": f"{self.lm.model_id}__{method.lower()}__error",
                "prediction_id": f"{self.lm.model_id}__runtime__row{row_index}",
                "model_id": self.lm.model_id,
                "model_version": self.lm.model.model_version,
                "pathway": self.lm.pathway,
                "method": method,
                "prediction_score": 0.0,
                "classification_threshold": self.lm.threshold,
                "predicted_class": 0,
                "explanation_status": "failed",
                "base_value": None,
                "output_space": "unknown",
                "top_features": [],
                "explanation_duration_ms": (time.perf_counter() - started) * 1000,
                "generated_at": __import__("datetime").datetime.utcnow().isoformat() + "Z",
                "clinician_summary": "Explanation unavailable.",
                "patient_summary": (
                    "The explanation could not be generated. This system is not a medical diagnosis tool."
                ),
                "limitations": limitations(),
                "error": f"{type(e).__name__}: {e}",
                "cache_hit": False,
                "cache_key": key,
            }
