"""Reusable local inference interface for frozen Phase 4 model artifacts.

This is a library/CLI for research reproduction. It does not expose a public diagnostic service and does not perform
its own imputation or scaling: those transformations live inside the verified artifact's fitted pipeline.
"""

from __future__ import annotations

import argparse
import json
import math
import time
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from ml_engine.models.artifact import FrozenModel, load_frozen_model
from ml_engine.models.data import validate_feature_frame

PATHWAY_CHOICES = ("A_multilead", "B_single_lead")


@dataclass(frozen=True)
class InferenceResponse:
    success: bool
    model_id: str | None
    model_version: str | None
    pathway: str | None
    mi_score: float | None
    prediction: int | None
    threshold: float | None
    inference_ms: float
    error: str | None = None

    def as_dict(self) -> dict:
        payload = asdict(self)
        if payload["mi_score"] is not None and not math.isfinite(payload["mi_score"]):
            payload["mi_score"] = None
        return payload


class Phase4InferenceService:
    """Load one verified artifact and score raw feature vectors through its frozen pipeline."""

    def __init__(
        self, artifact_path: Path | str, expected_checksum: str | None = None, expected_pathway: str | None = None
    ):
        self.artifact_path = Path(artifact_path)
        self.model: FrozenModel = load_frozen_model(self.artifact_path, expected_checksum)
        if expected_pathway is not None and self.model.pathway != expected_pathway:
            raise ValueError(f"pathway mismatch: artifact is {self.model.pathway}, expected {expected_pathway}")
        if self.model.pathway not in PATHWAY_CHOICES:
            raise ValueError(f"unsupported pathway {self.model.pathway!r}")

    @property
    def feature_names(self) -> tuple[str, ...]:
        return self.model.feature_names

    def _frame(self, features: Mapping | pd.DataFrame | Sequence) -> pd.DataFrame:
        names = list(self.feature_names)
        if isinstance(features, pd.DataFrame):
            validate_feature_frame(features, tuple(names))
            return features.loc[:, names]
        if isinstance(features, Mapping):
            missing = [name for name in names if name not in features]
            extra = [name for name in features if name not in names]
            if missing or extra:
                raise ValueError(f"feature schema mismatch: missing={missing[:10]}, extra={extra[:10]}")
            values = [[features[name] for name in names]]
        else:
            values = np.asarray(features, dtype=float)
            if values.ndim == 1:
                values = values.reshape(1, -1)
            if values.ndim != 2 or values.shape[1] != len(names):
                raise ValueError(f"expected {len(names)} features, got shape {values.shape}")
        frame = pd.DataFrame(values, columns=names, dtype=float)
        validate_feature_frame(frame, tuple(names))
        return frame

    def predict(self, features: Mapping | pd.DataFrame | Sequence, expected_pathway: str | None = None) -> dict:
        started = time.perf_counter()
        try:
            if expected_pathway is not None and self.model.pathway != expected_pathway:
                raise ValueError(f"pathway mismatch: artifact is {self.model.pathway}, expected {expected_pathway}")
            frame = self._frame(features)
            if len(frame) != 1:
                raise ValueError(f"single-record inference expects one row, got {len(frame)}")
            score = float(self.model.predict_probability(frame)[0])
            response = InferenceResponse(
                success=True,
                model_id=self.model.model_id,
                model_version=self.model.model_version,
                pathway=self.model.pathway,
                mi_score=score,
                prediction=int(score >= self.model.threshold),
                threshold=float(self.model.threshold),
                inference_ms=(time.perf_counter() - started) * 1000,
            )
        except Exception as exc:  # noqa: BLE001 - structured errors are part of the interface contract
            response = InferenceResponse(
                success=False,
                model_id=self.model.model_id,
                model_version=self.model.model_version,
                pathway=self.model.pathway,
                mi_score=None,
                prediction=None,
                threshold=float(self.model.threshold),
                inference_ms=(time.perf_counter() - started) * 1000,
                error=f"{type(exc).__name__}: {exc}",
            )
        return response.as_dict()

    def predict_batch(self, frame: pd.DataFrame) -> np.ndarray:
        return self.model.predict_probability(self._frame(frame))


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Score one raw feature vector with a verified Phase 4 artifact")
    parser.add_argument("--artifact", type=Path, required=True)
    parser.add_argument("--input-json", type=Path, required=True, help="JSON object of raw feature names to values")
    parser.add_argument("--checksum", help="expected artifact SHA-256 from the frozen experiment manifest")
    parser.add_argument("--expected-pathway", choices=PATHWAY_CHOICES)
    args = parser.parse_args(argv)
    service = Phase4InferenceService(args.artifact, args.checksum, args.expected_pathway)
    payload = json.loads(args.input_json.read_text(encoding="utf-8"))
    result = service.predict(payload)
    print(json.dumps(result, indent=2))
    return 0 if result["success"] else 1


if __name__ == "__main__":  # pragma: no cover - exercised through the CLI in integration checks
    raise SystemExit(main())
