"""Leakage-safe loading of the frozen Phase 4 feature tables.

Only columns whose schema role is ``feature`` become model inputs. Identifiers, fold assignments, diagnostic context,
demographics and quality context are retained separately for grouping, error analysis and reproducibility, and the
loader raises if any of them are requested as features.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

from ml_engine.config import PROJECT_ROOT, DataPaths
from ml_engine.features.registry import PATHWAY_A, PATHWAY_B

PATHWAYS = (PATHWAY_A, PATHWAY_B)
LABEL = "primary_mi_vs_rest_label"
COHORT = "in_primary_mi_vs_rest"
PARTITIONS = ("train", "validation", "test")

# These columns exist in the ML-ready tables but must never enter a model. The feature schemas also exclude them;
# the explicit list makes the prohibition obvious to reviewers and is checked by unit tests.
FORBIDDEN_FEATURES = frozenset(
    {
        "ecg_id",
        "patient_id",
        "filename_lr",
        "strat_fold",
        "cv_fold",
        "partition",
        COHORT,
        LABEL,
        "in_sensitivity_mi_vs_norm",
        "sensitivity_mi_vs_norm_label",
        "label_mi_any",
        "label_mi_strict",
        "mi_max_likelihood",
        "negative_subtype",
        "diagnostic_superclasses",
        "diagnostic_subclasses",
        "mi_codes",
        "mi_subclasses",
        "age_years",
        "age_censored",
        "sex",
        "sqi_record__A_class",
        "sqi_record__B_class",
    }
)

# Retained for grouping, paired comparisons, calibration diagnostics and descriptive error analysis only. None of
# these columns can enter the model input: ``validate_feature_frame`` rejects the forbidden identifiers/labels.
_METADATA_COLUMNS = (
    "ecg_id",
    "patient_id",
    "filename_lr",
    "strat_fold",
    "cv_fold",
    "partition",
    COHORT,
    LABEL,
    "age_years",
    "age_censored",
    "sex",
    "negative_subtype",
    "label_mi_any",
    "label_mi_strict",
    "mi_max_likelihood",
    "sqi_record__A_class",
    "sqi_record__B_class",
)


@dataclass(frozen=True)
class PathwayData:
    pathway: str
    feature_names: tuple[str, ...]
    X: pd.DataFrame
    y: np.ndarray
    groups: np.ndarray
    patient_ids: np.ndarray
    partition: np.ndarray
    ecg_ids: np.ndarray
    covariates: pd.DataFrame

    def subset(self, partition: str) -> PathwayData:
        mask = self.partition == partition
        if not mask.any():
            raise ValueError(f"partition {partition!r} is empty")
        return PathwayData(
            self.pathway,
            self.feature_names,
            self.X.loc[mask].reset_index(drop=True),
            self.y[mask],
            self.groups[mask],
            self.patient_ids[mask],
            self.partition[mask],
            self.ecg_ids[mask],
            self.covariates.loc[mask].reset_index(drop=True),
        )


def processed_dir() -> Path:
    return DataPaths.resolve().processed_dir


def schema_path(pathway: str, base: Path | None = None) -> Path:
    if pathway not in PATHWAYS:
        raise ValueError(f"unknown pathway {pathway!r}")
    name = "schema_pathway_A_multilead.json" if pathway == PATHWAY_A else "schema_pathway_B_single_lead.json"
    return (base or processed_dir()) / "ml_ready" / name


def load_schema(pathway: str, base: Path | None = None) -> dict:
    path = schema_path(pathway, base)
    with path.open(encoding="utf-8") as handle:
        schema = json.load(handle)
    if schema["pathway"] != pathway:
        raise ValueError(f"schema pathway mismatch in {path}")
    return schema


def feature_names(pathway: str, base: Path | None = None) -> tuple[str, ...]:
    return tuple(load_schema(pathway, base)["roles"]["feature"])


def validate_feature_frame(frame: pd.DataFrame, expected: tuple[str, ...]) -> None:
    """Require exactly the documented raw feature schema, in order, with numeric values or NaN."""
    columns = tuple(frame.columns)
    forbidden = FORBIDDEN_FEATURES.intersection(columns)
    if forbidden:
        raise ValueError(f"forbidden columns in model input: {sorted(forbidden)}")
    if columns != expected:
        missing = [name for name in expected if name not in columns]
        extra = [name for name in columns if name not in expected]
        order_ok = set(missing) == set(extra) == set() and len(columns) == len(expected)
        detail = "wrong feature order" if order_ok else f"missing={missing}, extra={extra}"
        raise ValueError(f"feature schema mismatch: {detail}")
    # A single row may legitimately have a NaN in every column position; dtype, not NaN count, decides numeric validity.
    non_numeric = [name for name in columns if not pd.api.types.is_numeric_dtype(frame[name])]
    if non_numeric:
        raise ValueError(f"non-numeric feature columns: {non_numeric}")
    numeric = frame.astype(float)
    if np.isinf(numeric.to_numpy(dtype=float)).any():
        raise ValueError("infinite feature values are not allowed; use NaN for missing values")


def load_pathway(
    pathway: str,
    partitions: tuple[str, ...] = ("train", "validation"),
    base: Path | None = None,
) -> PathwayData:
    """Load eligible primary-cohort records for the requested partitions.

    ``test`` is intentionally not a default: selection and threshold code cannot accidentally read fold 10.
    """
    if not set(partitions) <= set(PARTITIONS):
        raise ValueError(f"unknown partitions: {partitions}")
    schema = load_schema(pathway, base)
    expected = tuple(schema["roles"]["feature"])
    root = base or processed_dir()
    schema_file = Path(schema["file"])
    source = schema_file if schema_file.is_absolute() else PROJECT_ROOT / schema_file
    if not source.exists():  # tolerate a relocated processed directory with a copied schema
        source = root / "ml_ready" / schema_file.name
    columns = list(dict.fromkeys([*expected, *_METADATA_COLUMNS]))
    available = set(pq.ParquetFile(source).schema_arrow.names)
    columns = [name for name in columns if name in available]
    frame = pd.read_parquet(source, columns=columns)
    frame = frame.loc[frame[COHORT]].copy()
    frame = frame.loc[frame["partition"].isin(partitions)].copy()
    frame = frame.sort_values("ecg_id", kind="stable").reset_index(drop=True)

    X = frame.loc[:, expected].apply(pd.to_numeric, errors="coerce").astype(float)
    validate_feature_frame(X, expected)
    y = frame[LABEL].astype(int).to_numpy()
    if not np.isin(y, (0, 1)).all():
        raise ValueError("primary label contains values outside {0, 1}")

    covariates = frame.loc[:, [name for name in _METADATA_COLUMNS if name in frame.columns]].copy()
    result = PathwayData(
        pathway=pathway,
        feature_names=expected,
        X=X,
        y=y,
        # Official folds 9/10 are encoded as missing by the Phase 2 split manifest; they are not CV training groups.
        groups=pd.to_numeric(frame["cv_fold"], errors="coerce").fillna(-1).astype(int).to_numpy(),
        patient_ids=frame["patient_id"].astype(str).to_numpy(),
        partition=frame["partition"].to_numpy(),
        ecg_ids=frame["ecg_id"].astype(int).to_numpy(),
        covariates=covariates,
    )
    assert_patient_separation(result)
    return result


def assert_patient_separation(data: PathwayData) -> None:
    """Official folds are the CV groups; assert each patient stays inside one fold and one partition."""
    table = pd.DataFrame({"patient_id": data.patient_ids, "partition": data.partition, "cv_fold": data.groups})
    spanning_partitions = int((table.groupby("patient_id")["partition"].nunique() > 1).sum())
    if spanning_partitions:
        raise ValueError(f"{spanning_partitions} patients span partitions")
    train = table[table["partition"] == "train"]
    if not train.empty:
        spanning_folds = int((train.groupby("patient_id")["cv_fold"].nunique() > 1).sum())
        if spanning_folds:
            raise ValueError(f"{spanning_folds} training patients span cv_fold groups")


def partition_counts(data: PathwayData) -> dict:
    return pd.Series(data.partition).value_counts().to_dict()


def paired_record_ids(a: PathwayData, b: PathwayData) -> np.ndarray:
    """Record IDs present in both pathways, for paired A/B comparisons."""
    ids_a = pd.Index(a.ecg_ids)
    ids_b = pd.Index(b.ecg_ids)
    shared = ids_a.intersection(ids_b, sort=False)
    return np.asarray(shared, dtype=int)
