"""Per-record processing: filtering, R-peak detection, signal quality and feature extraction for both pathways.

Two stages are cached separately so that the expensive or experimental morphology stage cannot block the fast
baseline stage:

* ``baseline``: signal quality (all leads), time-domain and spectral features per lead, rhythm features.
* ``morphology``: median-beat delineation features.

Both stages repeat the (cheap, deterministic) preparation step, so each can be run and resumed independently.
A record that cannot be processed produces a failure row instead of stopping the pipeline.
"""

from __future__ import annotations

import math
import traceback
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from ml_engine.config import ProcessingConfig
from ml_engine.features.morphology import MORPH_GLOBAL_KEYS, MORPH_LEAD_KEYS, morphology_features
from ml_engine.features.registry import STAGE_BASELINE, STAGE_MORPHOLOGY, STAGES
from ml_engine.features.rhythm import RHYTHM_KEYS, median_rr_s, rhythm_features
from ml_engine.features.spectral import spectral_features, spectral_keys
from ml_engine.features.time_domain import TIME_DOMAIN_KEYS, time_domain_features
from ml_engine.preprocessing.filters import apply_filter
from ml_engine.preprocessing.quality import (
    QUALITY_METHOD,
    LeadQuality,
    assess_lead,
    quality_columns,
    record_class_multilead,
)
from ml_engine.preprocessing.rpeaks import (
    RPeakDetectionError,
    consensus_peaks,
    detect_rpeaks,
    detection_sign,
    refine_peaks,
)
from ml_engine.ptbxl.records import ECGRecord, RecordLoadError, load_record

TABLES_BY_STAGE = {
    STAGE_BASELINE: ("quality", "features_A", "features_B", "failures"),
    STAGE_MORPHOLOGY: ("morph_A", "morph_B", "morph_info", "failures"),
}


@dataclass
class PreparedRecord:
    record: ECGRecord
    filtered: np.ndarray  # (n_samples, n_leads) mV, NaN where the input was invalid or the lead is unrecoverable
    primary_peaks: dict[str, np.ndarray]
    secondary_peaks: dict[str, np.ndarray]
    qualities: list[LeadQuality]
    consensus: np.ndarray
    detector_errors: list[str]
    inverted_leads: tuple[str, ...] = ()

    @property
    def usable(self) -> np.ndarray:
        return np.array([quality.usable for quality in self.qualities], dtype=bool)

    def quality(self, lead: str) -> LeadQuality:
        return self.qualities[self.record.leads.index(lead)]


def _fill_nan(column: np.ndarray) -> np.ndarray:
    finite = np.isfinite(column)
    if finite.all():
        return column
    index = np.arange(column.size)
    filled = column.copy()
    filled[~finite] = np.interp(index[~finite], index[finite], column[finite])
    return filled


def _detect(column: np.ndarray, fs: float, method: str, refine_window_s: float, sign: int = 1) -> np.ndarray:
    peaks = detect_rpeaks(sign * column, fs, method)
    return refine_peaks(column, peaks, fs, refine_window_s)


def prepare_record(record: ECGRecord, config: ProcessingConfig) -> PreparedRecord:
    fs = record.fs_hz
    filtered = apply_filter(record.signal_mv, config.filters, max_missing_fraction=config.quality.max_missing_fraction)
    empty = np.array([], dtype=int)
    primary: dict[str, np.ndarray] = {}
    secondary: dict[str, np.ndarray] = {}
    qualities: list[LeadQuality] = []
    errors: list[str] = []
    inverted: list[str] = []
    rpeaks = config.rpeaks
    for index, lead in enumerate(record.leads):
        column = filtered[:, index]
        primary[lead] = secondary[lead] = empty
        if np.isfinite(column).any():
            detect_input = _fill_nan(column)
            sign = detection_sign(detect_input, fs, rpeaks.polarity, rpeaks.polarity_window_s)
            if sign < 0:
                inverted.append(lead)
            for method, store in ((rpeaks.primary_method, primary), (rpeaks.secondary_method, secondary)):
                try:
                    store[lead] = _detect(detect_input, fs, method, rpeaks.refine_window_s, sign)
                except RPeakDetectionError as exc:
                    errors.append(f"{lead}:{method}:{exc}")
        qualities.append(
            assess_lead(lead, record.signal_mv[:, index], column, fs, primary[lead], secondary[lead], config.quality)
        )
    usable_peaks = {quality.lead: primary[quality.lead] for quality in qualities if quality.usable}
    consensus = consensus_peaks(
        usable_peaks, fs, config.rpeaks.consensus_tolerance_s, config.rpeaks.consensus_min_fraction
    )
    return PreparedRecord(record, filtered, primary, secondary, qualities, consensus, errors, tuple(inverted))


def quality_row(prepared: PreparedRecord, config: ProcessingConfig) -> dict[str, object]:
    classes = [quality.quality_class for quality in prepared.qualities]
    single = prepared.quality(config.features.single_lead)
    return {
        "ecg_id": prepared.record.ecg_id,
        "sqi_method": QUALITY_METHOD,
        "sqi_record__A_class": record_class_multilead(prepared.qualities, config.quality),
        "sqi_record__B_class": single.quality_class,
        "sqi_record__B_lead": config.features.single_lead,
        "sqi_record__n_good": classes.count("good"),
        "sqi_record__n_acceptable": classes.count("acceptable"),
        "sqi_record__n_poor": classes.count("poor"),
        "sqi_record__n_unusable": classes.count("unusable"),
        "sqi_record__consensus_beats": int(prepared.consensus.size),
        "sqi_record__n_invalid_samples": prepared.record.n_invalid_samples,
        "sqi_record__detector_errors": "|".join(prepared.detector_errors),
        "sqi_record__detection_inverted_leads": "|".join(prepared.inverted_leads),
        **quality_columns(prepared.qualities),
    }


def baseline_rows(prepared: PreparedRecord, config: ProcessingConfig) -> tuple[dict, dict]:
    """Pathway A and Pathway B baseline feature rows (time domain, spectral, rhythm)."""
    record, fs, features = prepared.record, prepared.record.fs_hz, config.features
    spectral_names = spectral_keys(features)
    missing = dict.fromkeys((*TIME_DOMAIN_KEYS, *spectral_names), math.nan)
    per_lead: dict[str, dict[str, float]] = {}
    for index, lead in enumerate(record.leads):
        if prepared.qualities[index].usable:
            column = prepared.filtered[:, index]
            per_lead[lead] = {**time_domain_features(column, fs), **spectral_features(column, fs, features)}
        else:
            per_lead[lead] = missing
    row_a: dict[str, object] = {"ecg_id": record.ecg_id}
    for lead, values in per_lead.items():
        row_a.update({f"{lead}__{key}": value for key, value in values.items()})
    quality = config.quality
    rhythm_a = rhythm_features(prepared.consensus, fs, features, quality.rr_min_s, quality.rr_max_s)
    row_a.update({f"rhythm__{key}": value for key, value in rhythm_a.items()})

    lead_b = features.single_lead
    row_b: dict[str, object] = {"ecg_id": record.ecg_id}
    row_b.update({f"sl__{key}": value for key, value in per_lead[lead_b].items()})
    if prepared.quality(lead_b).usable:
        rhythm_b = rhythm_features(prepared.primary_peaks[lead_b], fs, features, quality.rr_min_s, quality.rr_max_s)
    else:
        rhythm_b = dict.fromkeys(RHYTHM_KEYS, math.nan)
    row_b.update({f"sl__{key}": value for key, value in rhythm_b.items()})
    return row_a, row_b


def morphology_rows(prepared: PreparedRecord, config: ProcessingConfig) -> tuple[dict, dict, dict]:
    """Pathway A and Pathway B morphology rows plus a delineation information row (not model input)."""
    record, fs, features, quality = prepared.record, prepared.record.fs_hz, config.features, config.quality
    rr_a = median_rr_s(prepared.consensus, fs, features, quality.rr_min_s, quality.rr_max_s)
    lead_a, global_a, info_a = morphology_features(
        prepared.filtered, record.leads, prepared.usable, prepared.consensus, rr_a, fs, features
    )
    row_a: dict[str, object] = {"ecg_id": record.ecg_id}
    for lead in record.leads:
        row_a.update({f"{lead}__{key}": lead_a[lead][key] for key in MORPH_LEAD_KEYS})
    row_a.update({f"global__{key}": global_a[key] for key in MORPH_GLOBAL_KEYS})

    lead_b = features.single_lead
    index_b = record.leads.index(lead_b)
    peaks_b = prepared.primary_peaks[lead_b]
    rr_b = median_rr_s(peaks_b, fs, features, quality.rr_min_s, quality.rr_max_s)
    single_b, global_b, info_b = morphology_features(
        prepared.filtered[:, [index_b]],
        [lead_b],
        [prepared.qualities[index_b].usable],
        peaks_b,
        rr_b,
        fs,
        features,
        velocity_leads=(lead_b,),
    )
    row_b: dict[str, object] = {"ecg_id": record.ecg_id}
    row_b.update({f"sl__{key}": single_b[lead_b][key] for key in MORPH_LEAD_KEYS})
    row_b.update({f"sl__{key}": global_b[key] for key in MORPH_GLOBAL_KEYS})

    info: dict[str, object] = {"ecg_id": record.ecg_id}
    for prefix, values in (("morph_A", info_a), ("morph_B", info_b)):
        for key, value in values.items():
            if key == "template_corr":
                info.update({f"{prefix}__corr__{lead}": corr for lead, corr in value.items()})
            else:
                info[f"{prefix}__{key}"] = value
    return row_a, row_b, info


FAILURE_COLUMNS = ("ecg_id", "stage", "reason", "detail")


def _failure(ecg_id: int, stage: str, reason: str, detail: str) -> dict[str, object]:
    return {"ecg_id": int(ecg_id), "stage": stage, "reason": reason, "detail": detail[:2000]}


def extract_record(
    raw_dir: Path, filename_lr: str, ecg_id: int, config: ProcessingConfig, stage: str
) -> dict[str, list[dict]]:
    """Process one record for one stage. Never raises for data problems: failures are returned as rows."""
    if stage not in STAGES:
        raise ValueError(f"unknown stage {stage!r}")
    output: dict[str, list[dict]] = {table: [] for table in TABLES_BY_STAGE[stage]}
    try:
        record = load_record(raw_dir, filename_lr, ecg_id)
        prepared = prepare_record(record, config)
        if stage == STAGE_BASELINE:
            row_a, row_b = baseline_rows(prepared, config)
            output["quality"].append(quality_row(prepared, config))
            output["features_A"].append(row_a)
            output["features_B"].append(row_b)
        else:
            row_a, row_b, info = morphology_rows(prepared, config)
            output["morph_A"].append(row_a)
            output["morph_B"].append(row_b)
            output["morph_info"].append(info)
    except RecordLoadError as exc:
        output["failures"].append(_failure(ecg_id, stage, exc.reason, exc.detail))
    except Exception as exc:  # noqa: BLE001 - one faulty record must not stop the whole dataset run
        detail = f"{type(exc).__name__}: {exc}\n{traceback.format_exc(limit=4)}"
        output["failures"].append(_failure(ecg_id, stage, "processing_error", detail))
    return output
