"""Raw ECG window processing using the frozen Phase 3 feature pipeline.

This is the genuine research pathway: millivolt samples, 10 s at 100 Hz,
processed by the exact Phase 3 filters/feature extractors and scored by the
frozen wearable model. ADC counts from an uncalibrated wearable are rejected.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

import numpy as np
import pandas as pd

from backend.errors import APIError
from backend.services.model_registry import ModelSpec, validate_feature_vector
from ml_engine.config import (
    PTBXL_FS_HZ,
    PTBXL_LEADS,
    PTBXL_N_SAMPLES,
    PTBXL_UNITS,
    DataPaths,
    ProcessingConfig,
)
from ml_engine.features.extractor import baseline_rows, morphology_rows, prepare_record
from ml_engine.pipeline.assemble import combine_features
from ml_engine.ptbxl.records import ECGRecord, load_record


@dataclass
class RawECGResult:
    features: dict
    quality_class: str
    preprocessing_ms: float
    feature_extraction_ms: float
    sample_count: int
    fs_hz: int
    leads: list[str]


def process_raw_ecg_window(
    *,
    samples_mv,
    fs_hz: int,
    leads: list[str] | tuple[str, ...],
    units: str,
    spec: ModelSpec,
    claimed_schema_version: str | None = None,
) -> RawECGResult:
    if spec.pathway != "B_single_lead":
        raise APIError("WRONG_PATHWAY", "Raw ECG replay in Phase 6 uses the wearable pathway only.", 422)
    if fs_hz != PTBXL_FS_HZ:
        raise APIError("VALIDATION_ERROR", f"Only {PTBXL_FS_HZ} Hz ECG is accepted for the frozen pathway.", 422)
    if str(units).strip().lower() != PTBXL_UNITS.lower():
        raise APIError(
            "VALIDATION_ERROR",
            "Raw ECG must be calibrated millivolts (mV); uncalibrated ADC counts are not accepted.",
            422,
        )
    lead_tuple = tuple(str(lead).upper() for lead in leads)
    if "II" not in lead_tuple:
        raise APIError("VALIDATION_ERROR", "Lead II is required for the wearable pathway.", 422)
    if lead_tuple != PTBXL_LEADS:
        raise APIError("VALIDATION_ERROR", f"Expected PTB-XL lead order {list(PTBXL_LEADS)}.", 422)

    started = time.perf_counter()
    try:
        signal = np.asarray(samples_mv, dtype=float)
    except (TypeError, ValueError) as exc:
        raise APIError("VALIDATION_ERROR", "samples_mv must be a numeric array.", 422) from exc
    if signal.shape != (PTBXL_N_SAMPLES, len(lead_tuple)):
        raise APIError(
            "VALIDATION_ERROR",
            f"Expected {PTBXL_N_SAMPLES} samples x {len(lead_tuple)} leads, got {signal.shape}.",
            422,
        )
    if not np.isfinite(signal[~np.isnan(signal)]).all():
        raise APIError("VALIDATION_ERROR", "ECG samples contain non-finite values.", 422)

    config = ProcessingConfig()
    record = ECGRecord(
        ecg_id=0,
        signal_mv=signal,
        fs_hz=float(fs_hz),
        leads=lead_tuple,
        units=(units,) * len(lead_tuple),
        n_invalid_samples=int(np.isnan(signal).sum()),
    )
    prepared = prepare_record(record, config)
    quality = prepared.quality(config.features.single_lead)
    if not quality.usable:
        raise APIError("REJECTED_LOW_QUALITY", f"Lead II signal quality is {quality.quality_class}.", 422)
    preprocessing_ms = (time.perf_counter() - started) * 1000

    started = time.perf_counter()
    baseline_a, baseline_b = baseline_rows(prepared, config)
    morph_a, morph_b, _ = morphology_rows(prepared, config)
    combined = combine_features(pd.DataFrame([baseline_b]), pd.DataFrame([morph_b]), "B_single_lead")
    feature_row = {name: combined.iloc[0][name] for name in spec.feature_names}
    features = validate_feature_vector(spec, feature_row, claimed_schema_version=claimed_schema_version)
    feature_ms = (time.perf_counter() - started) * 1000
    return RawECGResult(
        features=features,
        quality_class=quality.quality_class,
        preprocessing_ms=preprocessing_ms,
        feature_extraction_ms=feature_ms,
        sample_count=PTBXL_N_SAMPLES,
        fs_hz=PTBXL_FS_HZ,
        leads=list(lead_tuple),
    )


def load_ptbxl_replay_window(ecg_id: int | None = None) -> dict:
    """Load one real PTB-XL 100 Hz record in millivolts for deterministic replay."""
    paths = DataPaths.resolve()
    database = pd.read_csv(paths.raw_dir / "ptbxl_database.csv")
    if ecg_id is None:
        row = database.iloc[0]
    else:
        matches = database[database["ecg_id"] == int(ecg_id)]
        if matches.empty:
            raise APIError("RESOURCE_NOT_FOUND", f"PTB-XL record {ecg_id} not found.", 404)
        row = matches.iloc[0]
    filename = str(row["filename_lr"])
    record = load_record(paths.raw_dir, filename, int(row["ecg_id"]))
    if record.n_invalid_samples:
        raise APIError("REJECTED_LOW_QUALITY", "Selected PTB-XL record has invalid samples.", 422)
    return {
        "ecg_id": int(row["ecg_id"]),
        "filename_lr": filename,
        "samples_mv": record.signal_mv.tolist(),
        "fs_hz": int(record.fs_hz),
        "n_samples": int(record.signal_mv.shape[0]),
        "leads": list(record.leads),
        "units": PTBXL_UNITS,
    }
