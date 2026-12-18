"""Directory layout of the processed PTB-XL dataset (``datasets/processed/ptbxl/v1``).

Metadata, label and split outputs are always computed for the whole dataset and stored in the versioned directory.
Signal processing outputs (cache, quality, features, ML-ready tables) are stored per run: ``full`` uses the
versioned directory and any other subset (for example ``smoke``) uses an isolated ``subsets/<name>`` directory, so
a smoke test can never overwrite or mix with the full dataset.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ml_engine.config import DataPaths

FULL = "full"
SMOKE = "smoke"
SUBSETS = (SMOKE, FULL)


@dataclass(frozen=True)
class RunLayout:
    paths: DataPaths
    subset: str = FULL

    @property
    def dataset_dir(self) -> Path:
        """Versioned directory holding metadata, label and split outputs for all records."""
        return self.paths.processed_dir

    @property
    def run_dir(self) -> Path:
        return self.paths.run_dir(self.subset)

    @property
    def validation_dir(self) -> Path:
        return self.dataset_dir / "validation"

    @property
    def labels_dir(self) -> Path:
        return self.dataset_dir / "labels"

    @property
    def splits_dir(self) -> Path:
        return self.dataset_dir / "splits"

    @property
    def cache_dir(self) -> Path:
        return self.run_dir / "cache"

    @property
    def quality_dir(self) -> Path:
        return self.run_dir / "quality"

    @property
    def features_dir(self) -> Path:
        return self.run_dir / "features"

    @property
    def ml_ready_dir(self) -> Path:
        return self.run_dir / "ml_ready"

    @property
    def exclusions_dir(self) -> Path:
        return self.run_dir / "exclusions"

    @property
    def metadata_dir(self) -> Path:
        return self.run_dir / "metadata"

    @property
    def reports_dir(self) -> Path:
        return self.run_dir / "reports"

    def metrics_dir(self) -> Path:
        """Committed research metrics are only written for the full run; subsets write next to their outputs."""
        return self.paths.metrics_dir if self.subset == FULL else self.reports_dir / "metrics"

    def figures_dir(self, phase: str) -> Path:
        return self.paths.figures_dir(phase) if self.subset == FULL else self.reports_dir / "figures" / phase
