"""Phase 5 explainability engine for frozen Phase 4 PTB-XL MI-proxy models.

Explains model behaviour only. No clinical causation / ACS prediction claims.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd

from ml_engine.config import PROJECT_ROOT, DataPaths
from ml_engine.models.artifact import FrozenModel, load_frozen_model
from ml_engine.models.data import validate_feature_frame
from ml_engine.models.pipelines import transformed_feature_names
from ml_engine.pipeline.io import read_json, sha256_file, utc_now

EXPERIMENT_ID = "phase4-fast-20261218"
RANDOM_SEED = 42


def paths() -> DataPaths:
    return DataPaths.resolve()


def load_feature_spec_map(pathway: str) -> dict[str, dict]:
    """Load human-readable feature metadata from the Phase 3 feature dictionary."""
    dict_path = paths().processed_dir / "metadata" / "feature_dictionary.csv"
    if dict_path.exists():
        df = pd.read_csv(dict_path)
        df = df[df["pathway"] == pathway].copy()
        out = {}
        for _, row in df.iterrows():
            name = str(row["feature_name"])
            out[name] = {
                "feature_id": name,
                "description": row.get("description"),
                "unit": row.get("unit"),
                "lead": row.get("applicable_lead"),
                "group": row.get("group"),
                "extraction_method": row.get("extraction_method"),
                "missing_value_behaviour": row.get("missing_value_behaviour"),
                "scientific_rationale": row.get("scientific_rationale"),
                "known_limitations": row.get("known_limitations"),
            }
        return out
    schema = read_json(paths().processed_dir / "ml_ready" / f"schema_pathway_{pathway}.json")
    return {name: {"feature_id": name, "description": name} for name in schema["roles"]["feature"]}


@dataclass
class LoadedModel:
    role: str
    model: FrozenModel
    spec: dict
    manifest: dict
    feature_specs: dict[str, dict]
    transformed_names: list[str]

    @property
    def estimator(self):
        return self.model.pipeline.steps[-1][1]

    @property
    def model_id(self):
        return self.model.model_id

    @property
    def pathway(self):
        return self.model.pathway

    @property
    def threshold(self):
        return float(self.model.threshold)

    @property
    def model_family(self):
        return self.spec["model_family"]


def load_selected_model(role: str, experiment_id: str = EXPERIMENT_ID) -> LoadedModel:
    manifest = read_json(paths().results_dir / "experiments" / experiment_id / "experiment_manifest.json")
    selected = manifest["model_selection"]["preferred"]
    pathway = "A_multilead" if role == "clinical" else "B_single_lead"
    spec = manifest["models"][selected[pathway]["model_id"]]
    artifact = PROJECT_ROOT / spec["artifact_path"]
    actual = sha256_file(artifact)
    if actual != spec["artifact_sha256"]:
        raise ValueError(f"checksum mismatch for {artifact}")
    model = load_frozen_model(artifact, spec["artifact_sha256"])
    return LoadedModel(
        role=role,
        model=model,
        spec=spec,
        manifest=manifest,
        feature_specs=load_feature_spec_map(model.pathway),
        transformed_names=transformed_feature_names(model.pipeline, model.feature_names),
    )


def transform_raw(lm: LoadedModel, X_raw: pd.DataFrame) -> np.ndarray:
    X = X_raw.loc[:, list(lm.model.feature_names)].astype(float)
    validate_feature_frame(X, tuple(lm.model.feature_names))
    Xt = X
    for _, step in lm.model.pipeline.steps[:-1]:
        if step == "passthrough":
            continue
        Xt = step.transform(Xt)
    return np.asarray(Xt, dtype=float)


def estimator_predict_proba(lm: LoadedModel, X_transformed: np.ndarray) -> np.ndarray:
    return np.asarray(lm.estimator.predict_proba(np.asarray(X_transformed, dtype=float))[:, 1], dtype=float)


def calibrated_predict_proba(lm: LoadedModel, X_raw: pd.DataFrame) -> np.ndarray:
    return np.asarray(lm.model.predict_probability(X_raw), dtype=float)


def make_shap_explainer(lm: LoadedModel, background_transformed: np.ndarray):
    import shap

    return shap.TreeExplainer(
        lm.estimator,
        data=np.asarray(background_transformed, dtype=float),
        feature_perturbation="interventional",
        model_output="probability",
    )


def shap_explain(lm: LoadedModel, explainer, X_transformed: np.ndarray):
    sv = explainer(np.asarray(X_transformed, dtype=float))
    values = np.asarray(sv.values, dtype=float)
    base = np.asarray(sv.base_values, dtype=float)
    if values.ndim == 3:  # (n, features, classes)
        values = values[:, :, 1]
        if base.ndim == 2:
            base = base[:, 1]
    if base.ndim == 0:
        base = np.full(values.shape[0], float(base))
    return values, base


def make_lime_explainer(lm: LoadedModel, background_transformed: np.ndarray, seed: int = RANDOM_SEED):
    from lime.lime_tabular import LimeTabularExplainer

    return LimeTabularExplainer(
        training_data=np.asarray(background_transformed, dtype=float),
        feature_names=lm.transformed_names,
        class_names=["non_mi_proxy", "mi_proxy"],
        mode="classification",
        discretize_continuous=True,
        random_state=seed,
        verbose=False,
    )


def lime_predict_fn(lm: LoadedModel):
    def fn(X):
        X = np.asarray(X, dtype=float)
        p = estimator_predict_proba(lm, X)
        return np.column_stack([1 - p, p])

    return fn


def _base_feature_name(name: str) -> str:
    if name.startswith("missingindicator_"):
        # sklearn may append index or feature name depending; handle both
        rest = name[len("missingindicator_") :]
        return rest
    return name


def feature_meta(lm: LoadedModel, transformed_name: str) -> dict:
    is_missing = transformed_name.startswith("missingindicator_")
    raw = _base_feature_name(transformed_name)
    spec = lm.feature_specs.get(raw) or lm.feature_specs.get(transformed_name) or {}
    lead = spec.get("lead")
    if not lead:
        part = raw.split("__", 1)[0]
        if part in {"I", "II", "III", "AVR", "AVL", "AVF", "V1", "V2", "V3", "V4", "V5", "V6", "global", "rhythm"}:
            lead = part
    return {
        "feature_name": transformed_name,
        "raw_feature_name": raw,
        "is_missingness_indicator": bool(is_missing),
        "description": spec.get("description", raw),
        "unit": spec.get("unit"),
        "lead": lead,
        "feature_group": spec.get("group") or spec.get("category"),
    }


def contribution_rows(lm: LoadedModel, transformed_values: np.ndarray, contributions: np.ndarray, top_n: int = 10):
    rows = []
    for name, val, contrib in zip(lm.transformed_names, transformed_values, contributions, strict=False):
        meta = feature_meta(lm, name)
        value = None if (isinstance(val, float) and (math.isnan(val) or math.isinf(val))) else float(val)
        rows.append(
            {
                **meta,
                "value": value,
                "contribution": float(contrib),
                "abs_contribution": float(abs(contrib)),
                "direction": "increased_mi_score"
                if contrib > 0
                else ("decreased_mi_score" if contrib < 0 else "neutral"),
            }
        )
    rows.sort(key=lambda r: r["abs_contribution"], reverse=True)
    for i, r in enumerate(rows, start=1):
        r["rank"] = i
    return rows[:top_n], rows


def clinician_summary(top_rows: list[dict], score: float, threshold: float, predicted_class: int) -> str:
    label = "above" if predicted_class == 1 else "below"
    bits = []
    for r in top_rows[:3]:
        verb = "increased" if r["contribution"] > 0 else "decreased"
        lead = r.get("lead")
        lead_txt = f" ({lead} lead)" if lead and lead not in {"global", "rhythm"} else ""
        bits.append(f"{r['raw_feature_name']}{lead_txt} {verb} the model score")
    detail = "; ".join(bits) if bits else "no dominant feature contributions were identified"
    return (
        f"Research MI-proxy model score {score:.3f} is {label} the selected threshold {threshold:.3f}. "
        f"Top model attributions: {detail}. "
        "These are model-input attributions for a PTB-XL MI research proxy, "
        "not a clinical diagnosis or causal explanation."
    )


def patient_summary(score: float, threshold: float, predicted_class: int) -> str:
    if predicted_class == 1:
        higher_lower = "higher"
        msg = "showed ECG patterns that pushed the research risk score above the selected threshold"
    else:
        higher_lower = "lower"
        msg = "did not show ECG patterns that pushed the research risk score above the selected threshold"
    return (
        f"The research model produced a {higher_lower} score because it {msg}. "
        "This is not a medical diagnosis and cannot confirm or rule out a heart problem. "
        "If there are symptoms or concerns, seek medical help or follow a clinician's advice."
    )


def limitations() -> list[str]:
    return [
        "PTB-XL MI classification is a research proxy, not post-discharge ACS deterioration prediction.",
        "SHAP/LIME explain this model's behaviour on provided features; not physiological causation.",
        "Attributions depend on preprocessing/imputation, feature definitions, background data, and model version.",
        "The single-lead pathway is a wearable-feasibility proxy, not AD8232 clinical validation.",
        "Outputs are for research demonstration only and are not diagnosis or treatment advice.",
    ]


def explanation_record(
    lm: LoadedModel,
    *,
    method: str,
    row_index: int,
    case_type: str,
    partition: str,
    score_uncalibrated: float,
    score_calibrated: float,
    pred: int,
    top_rows: list[dict],
    all_rows: list[dict],
    base_value: float | None,
    output_space: str,
    duration_ms: float,
    extra: dict | None = None,
) -> dict:
    rec = {
        "schema_version": "1.0.0",
        "explanation_id": f"{lm.model_id}__{method.lower()}__{partition}__{row_index}",
        "prediction_id": f"{lm.model_id}__{partition}__row{row_index}",
        "case_type": case_type,
        "partition": partition,
        "row_index": int(row_index),
        "model_id": lm.model_id,
        "model_role": lm.role,
        "model_version": lm.model.model_version,
        "model_family": lm.model_family,
        "pathway": lm.pathway,
        "method": method,
        "prediction_score_uncalibrated": float(score_uncalibrated),
        "prediction_score_calibrated": float(score_calibrated),
        "prediction_score": float(score_calibrated),  # deployed score
        "classification_threshold": float(lm.threshold),
        "predicted_class": int(pred),
        "predicted_label": "mi_proxy_positive" if int(pred) == 1 else "mi_proxy_negative",
        "explanation_status": "completed",
        "base_value": None if base_value is None else float(base_value),
        "output_space": output_space,
        "top_features": top_rows,
        "all_feature_count": len(all_rows),
        "explanation_duration_ms": float(duration_ms),
        "generated_at": utc_now(),
        "clinician_summary": clinician_summary(top_rows, float(score_calibrated), float(lm.threshold), int(pred)),
        "patient_summary": patient_summary(float(score_calibrated), float(lm.threshold), int(pred)),
        "limitations": limitations(),
    }
    if extra:
        rec.update(extra)
    return rec


def jaccard(a, b):
    sa, sb = set(a), set(b)
    if not sa and not sb:
        return 1.0
    return len(sa & sb) / len(sa | sb)


def rank_agreement(a, b):
    k = max(len(a), len(b)) or 1
    return len(set(a) & set(b)) / k
