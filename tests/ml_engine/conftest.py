"""Shared fixtures for the ml_engine tests.

SYNTHETIC TEST FIXTURES: ``synthetic_ecg`` builds a crude PQRST-like waveform from Gaussian bumps. It exists only to
exercise signal-processing code paths with known inputs (beat times, amplitudes, polarity). It is not physiological
data, is never written outside the pytest temporary directory and is never used as a research result.

Tests marked ``dataset`` read the local PTB-XL download and the processed outputs under datasets/processed/ and are
skipped when those files are absent (for example on a fresh clone).
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest
import wfdb

from ml_engine.config import PTBXL_LEADS, DataPaths
from ml_engine.pipeline.layout import FULL, RunLayout

# (offset from the R peak in s, amplitude in mV, Gaussian width in s) for P, Q, R, S and T.
_WAVES = ((-0.2, 0.15, 0.025), (-0.035, -0.1, 0.01), (0.0, 1.0, 0.015), (0.035, -0.25, 0.012), (0.28, 0.3, 0.045))
# Per-lead gains of the synthetic 12-lead fixture (aVR is inverted, as in most real recordings).
LEAD_GAINS = (0.7, 1.0, 0.4, -0.85, 0.2, 0.7, 0.5, 0.9, 1.1, 1.2, 1.0, 0.8)


def make_synthetic_ecg(
    hr_bpm: float = 72.0,
    fs: float = 100.0,
    duration_s: float = 10.0,
    amplitude_mv: float = 1.0,
    noise_mv: float = 0.0,
    seed: int = 0,
    st_shift_mv: float = 0.0,
) -> tuple[np.ndarray, np.ndarray]:
    """Return ``(signal_mv, r_peak_times_s)`` of a synthetic test waveform (see module docstring)."""
    t = np.arange(int(round(duration_s * fs))) / fs
    beats = np.arange(0.4, duration_s - 0.4, 60.0 / hr_bpm)
    x = np.zeros_like(t)
    for beat in beats:
        for offset, amplitude, width in _WAVES:
            x += amplitude * np.exp(-0.5 * ((t - beat - offset) / width) ** 2)
        if st_shift_mv:
            x += st_shift_mv * ((t > beat + 0.06) & (t < beat + 0.2))
    x *= amplitude_mv
    if noise_mv:
        x += np.random.default_rng(seed).normal(0.0, noise_mv, t.size)
    return x, beats


@pytest.fixture
def synthetic_ecg() -> Callable[..., tuple[np.ndarray, np.ndarray]]:
    return make_synthetic_ecg


@pytest.fixture(scope="session")
def synthetic_twelve_lead() -> Callable[..., np.ndarray]:
    def _make(**kwargs) -> np.ndarray:
        base, _ = make_synthetic_ecg(**kwargs)
        return np.stack([gain * base for gain in LEAD_GAINS], axis=1)

    return _make


@pytest.fixture(scope="session")
def write_record() -> Callable[..., str]:
    """Write a synthetic 12-lead record in the PTB-XL WFDB layout and return its ``filename_lr``."""

    def _write(
        raw_dir: Path, ecg_id: int, signal_mv: np.ndarray, fs: float = 100.0, leads=PTBXL_LEADS, unit: str = "mV"
    ) -> str:
        folder = f"{(ecg_id // 1000) * 1000:05d}"
        name = f"{ecg_id:05d}_lr"
        target = Path(raw_dir) / "records100" / folder
        target.mkdir(parents=True, exist_ok=True)
        wfdb.wrsamp(name, fs=fs, units=[unit] * 12, sig_name=list(leads), p_signal=signal_mv, fmt=["16"] * 12,
                    adc_gain=[1000.0] * 12, baseline=[0] * 12, write_dir=str(target))  # fmt: skip
        return f"records100/{folder}/{name}"

    return _write


@pytest.fixture
def tmp_layout(tmp_path) -> RunLayout:
    paths = DataPaths(raw_dir=tmp_path / "raw", processed_root=tmp_path / "processed", results_dir=tmp_path / "results")
    paths.raw_dir.mkdir()
    return RunLayout(paths, "unit")


@pytest.fixture(scope="session")
def ptbxl_layout() -> RunLayout:
    layout = RunLayout(DataPaths.resolve(), FULL)
    required = (
        layout.paths.raw_dir / "ptbxl_database.csv",
        layout.splits_dir / "split_manifest.parquet",
        layout.ml_ready_dir / "pathway_A_multilead.parquet",
        layout.ml_ready_dir / "pathway_B_single_lead.parquet",
    )
    missing = [str(path.name) for path in required if not path.exists()]
    if missing:
        pytest.skip(f"PTB-XL download or processed outputs not available ({missing})")
    return layout
