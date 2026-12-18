"""Central configuration for the PTB-XL research pipeline (Phases 2-3).

Paths are resolved from, in order of precedence:

1. explicit arguments (CLI flags such as ``--raw-dir``);
2. environment variables ``CARDIOMON_PTBXL_DIR``, ``CARDIOMON_PROCESSED_DIR`` and ``CARDIOMON_RESULTS_DIR``;
3. repository-relative defaults.

No absolute, machine-specific path is hard-coded. Every processing parameter lives in a frozen dataclass so that
it can be serialised into ``processing_config.json`` and hashed. Cached results are keyed by that hash, so changing
any parameter invalidates the cache instead of silently mixing outputs.
"""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
GLOBAL_RANDOM_SEED = 42

DATASET_NAME = "PTB-XL"
DATASET_VERSION = "1.0.3"
DATASET_DOI = "10.13026/kfzx-aw45"
PROCESSED_DATASET_VERSION = "v1"
# PTB-XL+ (Strodthoff et al., 2023) is used only as an external reference for validating the automatic delineation
# (GE 12SL measurements computed from the 500 Hz recordings); its values are never model inputs.
PTBXL_PLUS_NAME = "PTB-XL+"
PTBXL_PLUS_VERSION = "1.0.1"
PTBXL_PLUS_DOI = "10.13026/g6h6-7g88"
PIPELINE_VERSION = "1.0.0"

PTBXL_LEADS: tuple[str, ...] = ("I", "II", "III", "AVR", "AVL", "AVF", "V1", "V2", "V3", "V4", "V5", "V6")
PTBXL_FS_HZ = 100
PTBXL_N_SAMPLES = 1000
PTBXL_UNITS = "mV"
PTBXL_ADC_GAIN = 1000.0  # 1 uV per LSB, as stated by Wagner et al. (2020) and every record header


@dataclass(frozen=True)
class DataPaths:
    raw_dir: Path
    processed_root: Path
    results_dir: Path
    plus_dir: Path | None = None  # PTB-XL+ release directory (optional external delineation reference)

    @property
    def processed_dir(self) -> Path:
        """Versioned output directory for the full run."""
        return self.processed_root / "ptbxl" / PROCESSED_DATASET_VERSION

    def run_dir(self, subset: str) -> Path:
        """``full`` writes to the versioned directory; any other subset writes to an isolated sub-directory."""
        return self.processed_dir if subset == "full" else self.processed_dir / "subsets" / subset

    @property
    def metrics_dir(self) -> Path:
        return self.results_dir / "metrics"

    def figures_dir(self, phase: str) -> Path:
        return self.results_dir / "figures" / phase

    @classmethod
    def resolve(
        cls,
        raw_dir: Path | str | None = None,
        processed_root: Path | str | None = None,
        results_dir: Path | str | None = None,
        plus_dir: Path | str | None = None,
    ) -> DataPaths:
        def pick(explicit: Path | str | None, env: str, default: Path) -> Path:
            value = explicit if explicit is not None else os.environ.get(env)
            return Path(value).expanduser().resolve() if value else default

        return cls(
            raw_dir=pick(
                raw_dir, "CARDIOMON_PTBXL_DIR", PROJECT_ROOT / "datasets" / "raw" / "ptb-xl" / DATASET_VERSION
            ),
            processed_root=pick(processed_root, "CARDIOMON_PROCESSED_DIR", PROJECT_ROOT / "datasets" / "processed"),
            results_dir=pick(results_dir, "CARDIOMON_RESULTS_DIR", PROJECT_ROOT / "results"),
            plus_dir=pick(
                plus_dir,
                "CARDIOMON_PTBXL_PLUS_DIR",
                PROJECT_ROOT / "datasets" / "raw" / "ptb-xl-plus" / PTBXL_PLUS_VERSION,
            ),
        )


@dataclass(frozen=True)
class LabelConfig:
    """Binary MI target definition. Fixed before any model training (see labels.py for the full rules)."""

    mi_diagnostic_class: str = "MI"
    # Wagner et al. (2020), Table 4: 15 = "cannot be excluded", 35 = "consider/suggest", 50 = "possible/probably/
    # suspected", 80 = "Bild", 100 = "consistent with/status post". A positive needs at least "possible" (>= 50).
    mi_min_likelihood: float = 50.0
    strict_mi_min_likelihood: float = 100.0
    normal_min_likelihood: float = 50.0
    min_age_years: int = 18
    age_censor_code: int = 300  # PTB-XL codes ages >= 90 as 300 (HIPAA)
    age_censored_value: int = 90


@dataclass(frozen=True)
class SplitConfig:
    train_folds: tuple[int, ...] = (1, 2, 3, 4, 5, 6, 7, 8)
    validation_folds: tuple[int, ...] = (9,)
    test_folds: tuple[int, ...] = (10,)


@dataclass(frozen=True)
class FilterConfig:
    """Butterworth band-pass used for the research pipeline.

    * High-pass 0.5 Hz (order 2): removes baseline wander. Applied with zero phase offline (``sosfiltfilt``), so
      it does not shift the ST segment in time; its amplitude effect on ST is measured in ``st_analysis.py``.
    * Low-pass 40 Hz (order 4): below the 50 Hz Nyquist limit of the 100 Hz data. Because the 50 Hz mains
      frequency equals the Nyquist frequency, no notch filter is applied (it would be ill-defined at 100 Hz).
    """

    fs_hz: float = float(PTBXL_FS_HZ)
    highpass_hz: float | None = 0.5
    highpass_order: int = 2
    lowpass_hz: float | None = 40.0
    lowpass_order: int = 4
    zero_phase: bool = True


@dataclass(frozen=True)
class QualityConfig:
    """Signal-quality thresholds (rationale in documentation/architecture/ecg-preprocessing-pipeline.md).

    Hard failures make a lead unusable; soft flags only lower its quality class. Indices that respond to unusual
    but genuine morphology (kurtosis, skewness) are reported as descriptive metrics and never used as flags.
    """

    flat_delta_mv: float = 0.001  # 1 uV = one PTB-XL quantisation step
    flatline_soft_s: float = 1.0
    flatline_hard_s: float = 5.0
    saturation_abs_mv: float = 32.0  # close to the +/-32.767 mV limit of 16-bit samples at 1 uV/LSB
    saturation_hard_fraction: float = 0.01
    clipping_plateau_samples: int = 3
    clipping_tolerance_mv: float = 0.001
    excessive_amplitude_mv: float = 10.0
    negligible_amplitude_mv: float = 0.02
    max_missing_fraction: float = 0.05
    welch_nperseg: int = 500  # 0.2 Hz resolution, three half-overlapping Hann segments cover the 10-s record
    # Baseline band is 0-0.5 Hz rather than the 0-1 Hz of Clifford et al. (2012): at 100 Hz and 10 s the 0-1 Hz band
    # contains the heart-rate fundamental of bradycardic rhythms (<= 60 bpm), which would be misread as wander.
    baseline_band_hz: tuple[float, float] = (0.0, 0.5)
    baseline_reference_band_hz: tuple[float, float] = (0.0, 40.0)
    bas_sqi_min: float = 0.8
    qrs_band_hz: tuple[float, float] = (5.0, 15.0)
    qrs_reference_band_hz: tuple[float, float] = (5.0, 40.0)
    p_sqi_min: float = 0.4
    hf_band_hz: tuple[float, float] = (40.0, 50.0)
    hf_reference_band_hz: tuple[float, float] = (0.5, 50.0)
    hf_ratio_max: float = 0.10
    b_sqi_min: float = 0.8
    beat_match_tolerance_s: float = 0.15  # Li, Mark and Clifford (2008)
    b_sqi_edge_s: float = 0.5  # ignore detector start-up and filter edge effects in the first/last 0.5 s
    rr_min_s: float = 0.25  # 240 bpm
    rr_max_s: float = 2.0  # 30 bpm
    implausible_rr_fraction_max: float = 0.2
    min_beats: int = 4
    unusable_leads_for_record_exclusion: int = 4
    good_leads_for_good_record: int = 9


@dataclass(frozen=True)
class RPeakConfig:
    primary_method: str = "neurokit"
    secondary_method: str = "pantompkins1985"
    consensus_tolerance_s: float = 0.05
    consensus_min_fraction: float = 0.5
    refine_window_s: float = 0.05
    # Leads are given to the detectors in their dominant-deflection polarity (TDR-032); "as_is" reproduces <= 1.1.0.
    polarity: str = "dominant_deflection"
    polarity_window_s: float = 2.0


# FeatureConfig fields used only by the morphology stage; they are excluded from the baseline cache key so that
# delineation calibration does not invalidate the (unchanged) baseline features.
MORPHOLOGY_ONLY_FEATURE_FIELDS = (
    "beat_window_pre_s",
    "beat_window_post_s",
    "min_beats_for_template",
    "min_template_correlation",
    "st_offset_s",
    "q_wave_threshold_mv",
    "qrs_slope_fraction",
    "pr_search_s",
    "pr_flat_width_s",
    "t_search_start_s",
    "t_search_stop_s",
    "t_search_rr_fraction",
    "t_min_amplitude_mv",
)


@dataclass(frozen=True)
class FeatureConfig:
    single_lead: str = "II"  # provisional wearable-compatible lead (TDR-024)
    welch_nperseg: int = 200  # 0.5 Hz resolution; nine half-overlapping segments cover all 1000 samples
    band_edges_hz: tuple[tuple[float, float], ...] = ((0.5, 5.0), (5.0, 15.0), (15.0, 40.0))
    spectral_range_hz: tuple[float, float] = (0.5, 40.0)
    min_rr_for_basic: int = 3
    min_rr_for_variability: int = 5
    beat_window_pre_s: float = 0.25
    beat_window_post_s: float = 0.55
    min_beats_for_template: int = 3
    min_template_correlation: float = 0.7
    st_offset_s: float = 0.06  # J + 60 ms
    q_wave_threshold_mv: float = 0.05
    # Selected on 1,000 seeded training-fold records against the PTB-XL+ 12SL QRS duration (candidates 0.05-0.20,
    # lowest MAE); agreement is reported on fold 9 only (ml_engine/pipeline/delineation_validation.py).
    qrs_slope_fraction: float = 0.08
    # PR-segment reference: flattest 30-ms window within 80 ms before QRS onset. A 120-ms window reached the top of
    # broad P waves (observed on ECG 957, lead V5), shifting every amplitude of that lead.
    pr_search_s: float = 0.08
    pr_flat_width_s: float = 0.03
    # T-wave search window after the J point: [J + 80 ms, min(J + 450 ms, J + 0.6 RR)]. Bounding by 0.6 RR keeps the
    # next beat's P wave out of the window at faster heart rates (observed on ECG 957 at about 94 bpm).
    t_search_start_s: float = 0.08
    t_search_stop_s: float = 0.45
    t_search_rr_fraction: float = 0.6
    t_min_amplitude_mv: float = 0.1  # T end is only measured on leads with |T| >= 0.1 mV


@dataclass(frozen=True)
class ProcessingConfig:
    labels: LabelConfig = field(default_factory=LabelConfig)
    splits: SplitConfig = field(default_factory=SplitConfig)
    filters: FilterConfig = field(default_factory=FilterConfig)
    quality: QualityConfig = field(default_factory=QualityConfig)
    rpeaks: RPeakConfig = field(default_factory=RPeakConfig)
    features: FeatureConfig = field(default_factory=FeatureConfig)
    random_seed: int = GLOBAL_RANDOM_SEED
    pipeline_version: str = PIPELINE_VERSION

    def to_dict(self) -> dict:
        return asdict(self)

    def stage_hash(self, *sections: str) -> str:
        """Stable 12-character hash of the selected configuration sections (all sections if none are given)."""
        payload = self.to_dict()
        selected = {key: payload[key] for key in sections} if sections else payload
        selected["pipeline_version"] = self.pipeline_version
        encoded = json.dumps(selected, sort_keys=True, default=str).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()[:12]
