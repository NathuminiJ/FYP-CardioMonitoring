"""Model factories and leakage-safe preprocessing pipelines for Phase 4.

A pipeline always owns its own imputer, missingness indicators, scaler (where used) and optional sampler.
``GridSearchCV`` therefore fits every learned transformation inside each grouped training fold only. The same fitted
object is the deployment artifact: inference never computes its own statistics from incoming observations.
"""

from __future__ import annotations

import inspect
from collections.abc import Sequence

import numpy as np
import pandas as pd
from imblearn.over_sampling import SMOTE, RandomOverSampler
from imblearn.pipeline import Pipeline as ImbPipeline
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

from ml_engine.models.data import validate_feature_frame

FAMILIES = ("logistic_regression", "random_forest", "xgboost", "mlp", "dummy_majority", "dummy_stratified")
SAMPLERS = ("passthrough", "oversample", "smote")


class FeatureSchemaValidator(BaseEstimator, TransformerMixin):
    """Fail fast if inference or training data does not match the frozen raw feature schema."""

    def __init__(self, feature_names: Sequence[str]):
        self.feature_names = tuple(feature_names)

    def _frame(self, X) -> pd.DataFrame:
        if isinstance(X, pd.DataFrame):
            validate_feature_frame(X, self.feature_names)
            return X.loc[:, self.feature_names].astype(float)
        values = np.asarray(X, dtype=float)
        if values.ndim != 2 or values.shape[1] != len(self.feature_names):
            raise ValueError(f"expected {len(self.feature_names)} features, got shape {values.shape}")
        if np.isinf(values).any():
            raise ValueError("infinite feature values are not allowed")
        return pd.DataFrame(values, columns=self.feature_names)

    def fit(self, X, y=None):
        self._frame(X)
        self.n_features_in_ = len(self.feature_names)
        self.feature_names_in_ = np.asarray(self.feature_names, dtype=object)
        return self

    def transform(self, X) -> pd.DataFrame:
        return self._frame(X)

    def get_feature_names_out(self, input_features=None):
        return np.asarray(self.feature_names, dtype=object)


# XGBClassifier exposes 40 sklearn parameters. An explicit signature is needed for clone/get_params inside
# RandomizedSearchCV, but duplicating all 40 by hand would drift from the installed version. Build it from the
# installed estimator while keeping our own research defaults.
_XGB_PARAM_DEFAULTS = dict(XGBClassifier().get_params())
_XGB_PARAM_NAMES = tuple(_XGB_PARAM_DEFAULTS)
_XGB_RESEARCH_DEFAULTS = {
    "scale_pos_weight": "auto_fold",
    "n_estimators": 300,
    "max_depth": 5,
    "learning_rate": 0.1,
    "min_child_weight": 1,
    "subsample": 1.0,
    "colsample_bytree": 1.0,
    "reg_lambda": 1.0,
    "n_jobs": 1,
    "random_state": 42,
    "verbosity": 0,
}
_XGB_INIT_DEFAULTS = {**_XGB_PARAM_DEFAULTS, **_XGB_RESEARCH_DEFAULTS}


def _xgb_init(self, **kwargs):
    values = {**_XGB_INIT_DEFAULTS, **kwargs}
    for name in _XGB_PARAM_NAMES:
        setattr(self, name, values[name])
    forwarded = {
        name: 1.0 if name == "scale_pos_weight" and values[name] == "auto_fold" else values[name]
        for name in _XGB_PARAM_NAMES
    }
    XGBClassifier.__init__(self, **forwarded)
    # XGBClassifier.__init__ would overwrite the wrapper instruction with its numeric placeholder.
    self.scale_pos_weight = values["scale_pos_weight"]


_xgb_signature_parameters = [
    inspect.Parameter(name, inspect.Parameter.KEYWORD_ONLY, default=_XGB_INIT_DEFAULTS[name])
    for name in _XGB_PARAM_NAMES
]
_xgb_init.__signature__ = inspect.Signature(_xgb_signature_parameters)  # type: ignore[attr-defined]


class FoldWeightedXGBClassifier(XGBClassifier):
    """XGBoost whose imbalance weight is computed from the actual fit fold only.

    ``auto_fold`` is a wrapper-level instruction and never reaches XGBoost. The installed estimator's full
    parameter list is preserved so that ``clone`` and ``RandomizedSearchCV`` remain valid.
    """

    __init__ = _xgb_init

    def fit(self, X, y, **kwargs):
        if self.scale_pos_weight == "auto_fold":
            target = np.asarray(y)
            negatives = int((target == 0).sum())
            positives = int((target == 1).sum())
            self.set_params(scale_pos_weight=negatives / positives if positives else 1.0)
        return XGBClassifier.fit(self, X, y, **kwargs)


def _sampler(value: str, seed: int):
    if value == "passthrough":
        return "passthrough"
    if value == "oversample":
        return RandomOverSampler(random_state=seed, shrinkage=None)
    if value == "smote":
        return SMOTE(random_state=seed, k_neighbors=3)
    raise ValueError(f"unknown sampling strategy {value!r}")


def _estimator(family: str, seed: int, **params):
    common = params.copy()
    if family == "logistic_regression":
        return LogisticRegression(solver="lbfgs", random_state=seed, n_jobs=None, **common)
    if family == "random_forest":
        common.setdefault("n_jobs", 1)
        return RandomForestClassifier(random_state=seed, **common)
    if family == "xgboost":
        common.setdefault("tree_method", "hist")
        common.setdefault("eval_metric", "logloss")
        common.setdefault("n_jobs", 1)
        common.setdefault("verbosity", 0)
        return FoldWeightedXGBClassifier(random_state=seed, **common)
    if family == "mlp":
        common.setdefault("early_stopping", False)  # random record-level early stopping breaks patient separation
        return MLPClassifier(random_state=seed, **common)
    if family in ("dummy_majority", "dummy_stratified"):
        strategy = "most_frequent" if family == "dummy_majority" else "stratified"
        return DummyClassifier(strategy=strategy, random_state=seed, **common)
    raise ValueError(f"unknown model family {family!r}")


def build_pipeline(
    family: str,
    feature_names: Sequence[str],
    params: dict | None = None,
    sampling: str = "passthrough",
    scaling: bool = False,
    seed: int = 42,
):
    """Return an unfitted sklearn/imblearn pipeline with fixed schema validation as the first step."""
    params = dict(params or {})
    if family not in FAMILIES:
        raise ValueError(f"unknown model family {family!r}")
    scale_step = StandardScaler() if scaling else "passthrough"
    steps = [
        ("schema", FeatureSchemaValidator(feature_names)),
        ("impute", SimpleImputer(strategy="median", add_indicator=True, keep_empty_features=True)),
        ("scale", scale_step),
        ("sample", _sampler(sampling, seed)),
        ("model", _estimator(family, seed, **params)),
    ]
    return ImbPipeline(steps)


def transformed_feature_names(pipeline, input_names: Sequence[str]) -> list[str]:
    """Recover names after imputation indicators/scaling for SHAP and LIME (Phase 5)."""
    names = list(input_names)
    for _, step in pipeline.steps[:-1]:
        if step == "passthrough" or not hasattr(step, "get_feature_names_out"):
            continue
        names = list(step.get_feature_names_out(names))
    return names


def search_space(family: str, profile: dict) -> dict:
    """Bounded, recorded search space. Sampling is tuned inside CV; synthetic records never enter validation/test."""
    samplers = list(SAMPLERS) if profile.get("include_smote", True) else ["passthrough", "oversample"]
    if family == "logistic_regression":
        return {
            "sample": samplers,
            "model__C": [0.1, 1.0, 10.0],
            "model__class_weight": [None, "balanced"],
        }
    if family == "random_forest":
        # SMOTE is restricted to the linear reference model: interpolating clinical ECG features can create
        # physiologically implausible combinations, so tree/MLP searches compare only real-record strategies.
        return {
            "sample": samplers[:2],
            "model__n_estimators": [int(profile.get("random_forest_max_estimators", 300))],
            "model__max_depth": [None, 12],
            "model__min_samples_leaf": [1, 5],
            "model__min_samples_split": [2, 10],
            "model__max_features": ["sqrt", 0.5],
            "model__class_weight": [None, "balanced_subsample"],
        }
    if family == "xgboost":
        return {
            "sample": samplers[:2],
            "model__n_estimators": [200, int(profile.get("xgboost_max_estimators", 400))],
            "model__max_depth": [3, 5],
            "model__learning_rate": [0.05, 0.1],
            "model__min_child_weight": [1, 5],
            "model__subsample": [0.8, 1.0],
            "model__colsample_bytree": [0.8, 1.0],
            "model__reg_lambda": [1.0, 5.0],
            "model__scale_pos_weight": ["auto_fold", 1.0],
        }
    if family == "mlp":
        return {
            "sample": samplers[:2],
            "model__hidden_layer_sizes": [(32,), (64, 32)],
            "model__activation": ["relu", "tanh"],
            "model__alpha": [0.0001, 0.01],
            "model__learning_rate_init": [0.001],
            "model__batch_size": [256],
            "model__max_iter": [int(profile.get("mlp_max_iter", 400))],
        }
    raise ValueError(f"no search space for {family!r}")


def needs_scaling(family: str) -> bool:
    return family in ("logistic_regression", "mlp")


def baseline_pipeline(family: str, feature_names: Sequence[str], seed: int = 42):
    if family not in ("dummy_majority", "dummy_stratified"):
        raise ValueError(f"{family} is not a dummy baseline")
    return Pipeline(
        [
            ("schema", FeatureSchemaValidator(feature_names)),
            ("impute", SimpleImputer(strategy="median", add_indicator=True, keep_empty_features=True)),
            ("scale", "passthrough"),
            ("sample", "passthrough"),
            ("model", _estimator(family, seed)),
        ]
    )
