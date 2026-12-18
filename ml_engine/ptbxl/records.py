"""Loading and integrity validation of individual PTB-XL WFDB records (100 Hz ``records100`` files).

Records are read in WFDB *digital* form so that file integrity can be verified before conversion:

* the 16-bit checksum and the initial sample stored in the header are compared with the samples on disk, which
  detects truncated or corrupted ``.dat`` files;
* the WFDB invalid-sample sentinel (-32768 for format 16) is converted to ``NaN`` rather than to a physical value;
* digital values are converted to millivolts with each lead's ``(sample - baseline) / adc_gain``, which is exactly
  what ``wfdb.read_record(kind="physical")`` does (verified to give identical values).

The raw files are opened read-only and never modified.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import wfdb

from ml_engine.config import PTBXL_ADC_GAIN, PTBXL_FS_HZ, PTBXL_LEADS, PTBXL_N_SAMPLES, PTBXL_UNITS

WFDB_INVALID_SAMPLE_FMT16 = -32768


class RecordLoadError(Exception):
    """A record could not be loaded or failed an integrity check. ``reason`` is a stable machine-readable code."""

    def __init__(self, reason: str, detail: str) -> None:
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


@dataclass(frozen=True)
class ECGRecord:
    ecg_id: int
    signal_mv: np.ndarray  # shape (n_samples, n_leads), float64, millivolts, NaN for invalid samples
    fs_hz: float
    leads: tuple[str, ...]
    units: tuple[str, ...]
    n_invalid_samples: int

    @property
    def duration_s(self) -> float:
        return self.signal_mv.shape[0] / self.fs_hz

    def lead(self, name: str) -> np.ndarray:
        return self.signal_mv[:, self.leads.index(name)]


def record_base_path(raw_dir: Path, filename_lr: str) -> Path:
    """Path of a record without extension, rejecting values that could escape the dataset directory."""
    relative = Path(filename_lr)
    if relative.is_absolute() or ".." in relative.parts:
        raise RecordLoadError("record_path_invalid", f"unsafe record path {filename_lr!r}")
    return Path(raw_dir) / relative


def load_record(
    raw_dir: Path,
    filename_lr: str,
    ecg_id: int,
    *,
    expected_fs: float = PTBXL_FS_HZ,
    expected_samples: int = PTBXL_N_SAMPLES,
    expected_leads: Sequence[str] = PTBXL_LEADS,
    expected_units: str = PTBXL_UNITS,
    expected_gain: float = PTBXL_ADC_GAIN,
    verify_checksum: bool = True,
) -> ECGRecord:
    """Load one record, validate its header and samples, and return the signal in millivolts."""
    path = record_base_path(raw_dir, filename_lr)
    if not path.with_suffix(".hea").exists() or not path.with_suffix(".dat").exists():
        raise RecordLoadError("record_file_missing", f"{filename_lr} .hea/.dat not found")
    try:
        record = wfdb.read_record(path, layout="uniform", kind="digital")
    except Exception as exc:  # noqa: BLE001 - wfdb raises many unrelated types for damaged files
        raise RecordLoadError("record_unreadable", f"{type(exc).__name__}: {exc}") from exc

    metadata = record.metadata
    digital = np.asarray(record.signals.values)
    if float(metadata.fs) != float(expected_fs):
        raise RecordLoadError("sampling_frequency_mismatch", f"fs={metadata.fs} Hz, expected {expected_fs} Hz")
    if digital.ndim != 2 or digital.shape != (expected_samples, len(expected_leads)):
        raise RecordLoadError("signal_shape_mismatch", f"shape={digital.shape}")
    if int(metadata.n_frames) != expected_samples:
        raise RecordLoadError("signal_length_mismatch", f"n_frames={metadata.n_frames}")
    leads = tuple(str(signal.name).upper() for signal in metadata.signals)
    if leads != tuple(expected_leads):
        raise RecordLoadError("lead_order_mismatch", f"leads={leads}")
    units = tuple(str(signal.units) for signal in metadata.signals)
    if any(unit != expected_units for unit in units):
        raise RecordLoadError("units_mismatch", f"units={units}")
    gains = np.array([float(signal.adc_gain) for signal in metadata.signals])
    baselines = np.array([float(signal.baseline) for signal in metadata.signals])
    if not np.all(gains == expected_gain):
        raise RecordLoadError("adc_gain_mismatch", f"adc_gain={gains.tolist()}")

    if verify_checksum:
        for index, channel in enumerate(metadata.channels):
            storage = channel.storage
            column = digital[:, index].astype(np.int64)
            if storage.checksum is not None and int(column.sum()) % 65536 != int(storage.checksum) % 65536:
                raise RecordLoadError("checksum_mismatch", f"lead {leads[index]} checksum does not match header")
            if storage.init_value is not None and int(column[0]) != int(storage.init_value):
                raise RecordLoadError("initial_value_mismatch", f"lead {leads[index]} first sample differs")

    invalid = digital == WFDB_INVALID_SAMPLE_FMT16
    signal_mv = (digital.astype(np.float64) - baselines) / gains
    signal_mv[invalid] = np.nan
    return ECGRecord(
        ecg_id=int(ecg_id),
        signal_mv=signal_mv,
        fs_hz=float(metadata.fs),
        leads=leads,
        units=units,
        n_invalid_samples=int(invalid.sum()),
    )


def record_integrity(raw_dir: Path, filename_lr: str, ecg_id: int) -> dict:
    """Integrity summary for one record; never raises (failures are returned as a reason code)."""
    try:
        record = load_record(raw_dir, filename_lr, ecg_id)
    except RecordLoadError as exc:
        return {"ecg_id": int(ecg_id), "integrity_ok": False, "integrity_reason": exc.reason, "detail": exc.detail}
    finite = np.isfinite(record.signal_mv)
    return {
        "ecg_id": int(ecg_id),
        "integrity_ok": True,
        "integrity_reason": None,
        "detail": None,
        "fs_hz": record.fs_hz,
        "n_samples": int(record.signal_mv.shape[0]),
        "n_leads": int(record.signal_mv.shape[1]),
        "duration_s": record.duration_s,
        "n_invalid_samples": record.n_invalid_samples,
        "n_nonfinite_samples": int((~finite).sum()),
        "max_abs_mv": float(np.nanmax(np.abs(record.signal_mv))) if finite.any() else float("nan"),
    }
