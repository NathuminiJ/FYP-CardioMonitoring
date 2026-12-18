"""Shared infrastructure for the Phase 2/3 research figures: data access, styling, selection and saving."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd
from matplotlib.figure import Figure

from ml_engine.pipeline.io import read_json, relative_to_project, sha256_file
from ml_engine.pipeline.layout import RunLayout
from ml_engine.ptbxl.metadata import DATABASE_FILE, load_database
from ml_engine.ptbxl.records import ECGRecord, load_record, record_base_path

PRINCIPLES = (
    "Every plotted number is read from versioned pipeline outputs or recomputed from raw PTB-XL records with the "
    "pipeline's own functions; recomputed values are checked against the stored outputs and a mismatch is an error.",
    "Class-conditional distributions use the training partition (folds 1-8) only; validation and test records "
    "appear only in counts of records and patients per partition.",
    "Representative records are drawn with a seeded generator from documented eligibility pools sorted by ecg_id; "
    "they are illustrations, not selected to exaggerate class differences.",
    "Figures are written as 300 dpi PNG and SVG without timestamps so that reruns are byte-reproducible.",
    "No figure reports classification performance: no model has been trained in Phases 2-3.",
)

STYLE = {
    "font.family": "DejaVu Sans",
    "font.size": 9,
    "axes.titlesize": 10,
    "axes.labelsize": 9,
    "legend.fontsize": 8,
    "xtick.labelsize": 8,
    "ytick.labelsize": 8,
    "figure.titlesize": 11,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "svg.hashsalt": "fyp-cardiomonitoring-phase2-3",
    "svg.fonttype": "none",
    "path.simplify": False,
}
PNG_DPI = 300

# Okabe-Ito colour-blind-safe palette.
MI_COLOUR = "#D55E00"
NON_MI_COLOUR = "#0072B2"
EXCLUDED_COLOUR = "#8C8C8C"
CLASS_COLOURS = {1: MI_COLOUR, 0: NON_MI_COLOUR}
CLASS_NAMES = {1: "MI-annotated", 0: "non-MI (eligible)"}
SQI_ORDER = ("good", "acceptable", "poor", "unusable")
SQI_COLOURS = {"good": "#009E73", "acceptable": "#56B4E9", "poor": "#E69F00", "unusable": "#000000"}
SUPERCLASS_ORDER = ("NORM", "MI", "STTC", "CD", "HYP")
SUPERCLASS_COLOURS = {"NORM": "#009E73", "MI": "#D55E00", "STTC": "#CC79A7", "CD": "#E69F00", "HYP": "#56B4E9"}
PARTITIONS = ("train", "validation", "test")

SELECTION_STREAMS = {
    "normal": 1,
    "mi": 2,
    "noisy": 3,
    "baseline_drift": 4,
    "st_example": 5,
    "delineation_example": 6,
}


def display_lead(lead: str) -> str:
    return {"AVR": "aVR", "AVL": "aVL", "AVF": "aVF"}.get(lead, lead)


class SkipFigure(Exception):  # noqa: N818 - control-flow signal, not an error
    """A figure cannot be built for a documented reason (for example an experiment output that is absent)."""


class MissingSourceError(FileNotFoundError):
    def __init__(self, path: Path):
        super().__init__(f"required figure input not found: {relative_to_project(path)}")
        self.path = path


class ConsistencyError(RuntimeError):
    """A value recomputed for a figure disagrees with the stored pipeline output."""


@dataclass
class FigureOutput:
    figure: Figure
    title: str
    caption: str
    details: dict = field(default_factory=dict)


def select_representative(ids, seed: int, stream: str, rule: str) -> tuple[int, dict]:
    """Seeded, documented draw from an eligibility pool (sorted by ecg_id so the result is order-independent)."""
    pool = np.unique(np.asarray(pd.Series(ids).dropna(), dtype=np.int64))
    if pool.size == 0:
        raise SkipFigure(f"empty representative-record pool for '{stream}' ({rule})")
    rng = np.random.default_rng([seed, SELECTION_STREAMS[stream]])
    chosen = int(pool[int(rng.integers(pool.size))])
    return chosen, {"stream": stream, "rule": rule, "pool_size": int(pool.size), "seed": seed, "ecg_id": chosen}


def binary_label(series: pd.Series) -> pd.Series:
    """Nullable Int8 label -> plain int with -1 for 'not assigned' (never coerces missing labels to 0)."""
    return series.astype("Int8").fillna(-1).astype(int)


def train_primary(frame: pd.DataFrame) -> pd.DataFrame:
    """Training-partition records in the primary MI-vs-rest cohort (the only rows used for class-wise plots)."""
    keep = frame["partition"].eq("train") & frame["in_primary_mi_vs_rest"].astype(bool)
    out = frame.loc[keep].copy()
    out["label"] = binary_label(out["primary_mi_vs_rest_label"])
    if not out["label"].isin((0, 1)).all():
        raise ConsistencyError("primary cohort contains records without a binary label")
    return out


def save_figure(fig: Figure, directory: Path, stem: str) -> list[dict]:
    directory.mkdir(parents=True, exist_ok=True)
    files = []
    formats = ((".png", {"dpi": PNG_DPI, "metadata": {"Software": None}}), (".svg", {"metadata": {"Date": None}}))
    # A fixed salt makes SVG element ids deterministic even when the caller has not applied STYLE.
    with matplotlib.rc_context({"svg.hashsalt": STYLE["svg.hashsalt"]}):
        for suffix, options in formats:
            path = directory / f"{stem}{suffix}"
            fig.savefig(path, format=suffix[1:], **options)
            files.append({"path": relative_to_project(path), "bytes": path.stat().st_size, "sha256": sha256_file(path)})
    return files


def bar_labels(ax, bars, texts, *, inside: bool = False, fontsize: float = 7.5, horizontal: bool = False) -> None:
    for bar, text in zip(bars, texts, strict=True):
        if horizontal:
            anchor, offset, align = (bar.get_x() + bar.get_width(), bar.get_y() + bar.get_height() / 2), (3, 0), "left"
            ax.annotate(
                text, anchor, xytext=offset, textcoords="offset points", va="center", ha=align, fontsize=fontsize
            )
            continue
        y = bar.get_y() + (bar.get_height() / 2 if inside else bar.get_height())
        ax.annotate(
            text,
            (bar.get_x() + bar.get_width() / 2, y),
            xytext=(0, 0 if inside else 2),
            textcoords="offset points",
            ha="center",
            va="center" if inside else "bottom",
            fontsize=fontsize,
            color="white" if inside else "black",
        )


def percent(part: float, whole: float) -> float:
    return 100.0 * part / whole if whole else float("nan")


class FigureData:
    """Lazy, cached access to pipeline outputs that records which files each figure actually used."""

    def __init__(self, layout: RunLayout):
        self.layout = layout
        self._cache: dict = {}
        self._sha: dict[Path, str] = {}
        self.used: dict[str, Path] = {}

    def begin(self) -> None:
        self.used = {}

    def register(self, path: Path) -> Path:
        if not path.exists():
            raise MissingSourceError(path)
        self.used[relative_to_project(path)] = path
        return path

    def sources(self) -> list[dict]:
        out = []
        for rel in sorted(self.used):
            path = self.used[rel]
            if path not in self._sha:
                self._sha[path] = sha256_file(path)
            out.append({"path": rel, "sha256": self._sha[path]})
        return out

    def table(self, path: Path) -> pd.DataFrame:
        self.register(path)
        key = ("table", path)
        if key not in self._cache:
            self._cache[key] = pd.read_parquet(path)
        return self._cache[key]

    def json(self, path: Path) -> dict:
        self.register(path)
        key = ("json", path)
        if key not in self._cache:
            self._cache[key] = read_json(path)
        return self._cache[key]

    @property
    def labels(self) -> pd.DataFrame:
        return self.table(self.layout.labels_dir / "label_manifest.parquet")

    @property
    def splits(self) -> pd.DataFrame:
        return self.table(self.layout.splits_dir / "split_manifest.parquet")

    @property
    def pre_signal_exclusions(self) -> pd.DataFrame:
        return self.table(self.layout.labels_dir / "pre_signal_exclusions.parquet")

    @property
    def exclusion_manifest(self) -> pd.DataFrame:
        return self.table(self.layout.exclusions_dir / "exclusion_manifest.parquet")

    @property
    def quality(self) -> pd.DataFrame:
        return self.table(self.layout.quality_dir / "signal_quality_report.parquet")

    @property
    def delineation_info(self) -> pd.DataFrame:
        return self.table(self.layout.quality_dir / "delineation_info.parquet")

    @property
    def feature_dictionary(self) -> pd.DataFrame:
        return self.table(self.layout.metadata_dir / "feature_dictionary.parquet")

    def ml_ready(self, pathway: str) -> pd.DataFrame:
        return self.table(self.layout.ml_ready_dir / f"pathway_{pathway}.parquet")

    @property
    def dataset_validation(self) -> dict:
        return self.json(self.layout.validation_dir / "dataset_validation.json")

    @property
    def database(self) -> pd.DataFrame:
        self.register(self.layout.paths.raw_dir / DATABASE_FILE)
        if "database" not in self._cache:
            self._cache["database"] = load_database(self.layout.paths.raw_dir).set_index("ecg_id", drop=False)
        return self._cache["database"]

    def records(self) -> pd.DataFrame:
        """Label manifest with partition and CV fold (one row per PTB-XL record)."""
        labels, splits = self.labels, self.splits
        if "records" not in self._cache:
            merged = labels.merge(splits[["ecg_id", "partition", "cv_fold"]], on="ecg_id", how="left", validate="1:1")
            if merged["partition"].isna().any():
                raise ConsistencyError("records without a partition assignment")
            self._cache["records"] = merged
        return self._cache["records"]

    def records_with_quality(self) -> pd.DataFrame:
        """Records that have a signal-quality row in this run (all records for 'full', the subset otherwise)."""
        records, quality = self.records(), self.quality
        if "records_quality" not in self._cache:
            columns = ["ecg_id", *[c for c in quality.columns if c.startswith("sqi")]]
            self._cache["records_quality"] = records.merge(quality[columns], on="ecg_id", how="inner", validate="1:1")
        return self._cache["records_quality"]

    def raw_record(self, ecg_id: int) -> ECGRecord:
        row = self.records().set_index("ecg_id").loc[int(ecg_id)]
        base = record_base_path(self.layout.paths.raw_dir, row["filename_lr"])
        for suffix in (".hea", ".dat"):
            self.register(base.with_name(base.name + suffix))
        return load_record(self.layout.paths.raw_dir, row["filename_lr"], int(ecg_id))
