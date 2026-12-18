"""Feature dictionary for the two experimental pathways.

Every model-input column is described by a :class:`FeatureSpec` (name, unit, method, lead, missing-value behaviour,
rationale and limitations). The dictionary is the schema: the assembled ML-ready tables must contain exactly these
columns, in this order, and the feature-quality validation checks that they do.

Naming:

* Pathway A (clinical 12-lead benchmark): ``{LEAD}__{key}`` for per-lead features, ``rhythm__{key}`` for rhythm
  features from the multi-lead R-peak consensus and ``global__{key}`` for multi-lead morphology (QRS, QT).
* Pathway B (single-lead, wearable-compatible): ``sl__{key}``. Every Pathway B feature is computed from lead II
  alone (provisional lead choice, TDR-024), so it can in principle be computed from one wearable ECG channel.

Identifiers, folds, diagnostic statements and anything derived from the labels are not features.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

import pandas as pd

from ml_engine.config import PTBXL_LEADS, FeatureConfig
from ml_engine.features.morphology import QRS_PLAUSIBLE_MS

# Version history (the per-stage code version is part of that stage's cache key):
#   1.0.0  initial baseline and morphology extraction.
#   1.1.0  morphology: per-lead Q/R/S/ST/T/P measurements are withheld (NaN) when the QRS boundaries give a
#          physiologically implausible QRS duration, because every per-lead measure is referenced to them.
#   1.2.0  both stages: R peaks are detected on each lead in its dominant-deflection polarity (TDR-032), because the
#          NeuroKit2 detector only finds positive peaks and missed beats in negative-QRS leads.
FEATURE_EXTRACTION_VERSION = "1.2.0"
PATHWAY_A = "A_multilead"
PATHWAY_B = "B_single_lead"
PATHWAYS = (PATHWAY_A, PATHWAY_B)
STAGE_BASELINE = "baseline"
STAGE_MORPHOLOGY = "morphology"
STAGES = (STAGE_BASELINE, STAGE_MORPHOLOGY)
STAGE_CODE_VERSIONS = {STAGE_BASELINE: "1.2.0", STAGE_MORPHOLOGY: "1.2.0"}

_LEAD_UNUSABLE = "NaN when the lead has a hard signal-quality failure (missing samples, flat, saturated, no signal)."
_SPECTRAL_METHOD = (
    "Welch PSD of the filtered lead (Hann window, 200-sample = 2 s segments, 50 % overlap, 9 segments, "
    "0.5 Hz resolution), restricted to 0.5-40 Hz."
)
_SPECTRAL_LIMIT = (
    "Signal descriptor only; not a clinical HRV frequency-domain measure (those need minutes of RR data). "
    "Coarse 0.5 Hz resolution from a 10-s record."
)
_RHYTHM_METHOD = (
    "R peaks from the NeuroKit2 'neurokit' detector on the 0.5-40 Hz filtered signal after per-lead polarity "
    "normalisation (dominant-deflection rule of NeuroKit2's ecg_invert, TDR-032), refined on the original lead to the "
    "largest absolute deflection within +/-50 ms. Pathway A: multi-lead consensus (peak present in >= 50 % of usable "
    "leads within +/-50 ms). Pathway B: lead II only. RR intervals outside 0.25-2.0 s are treated as implausible and "
    "ignored."
)
_ULTRA_SHORT = (
    "Ultra-short (10-s, about 8-15 beats) estimate; not equivalent to standard 5-min or 24-h clinical HRV "
    "(Task Force 1996). Sensitive to missed or extra beats."
)


def _morph_method(config: FeatureConfig) -> str:
    """Morphology method text, generated from the configuration so the dictionary cannot drift from the code."""
    return (
        f"Median-beat template ({-config.beat_window_pre_s * 1000:g} to +{config.beat_window_post_s * 1000:g} ms "
        f"around each R peak, >= {config.min_beats_for_template} complete beats, median beat-template correlation "
        f">= {config.min_template_correlation:g}). Amplitudes are relative to the PR-segment baseline (mean of the "
        f"flattest {config.pr_flat_width_s * 1000:g}-ms window in the {config.pr_search_s * 1000:g} ms before QRS "
        f"onset). QRS onset/offset: where the smoothed slope falls below {config.qrs_slope_fraction * 100:g} % of its "
        "maximum (Pathway A: spatial velocity of leads I, II, V1-V6; Pathway B: single-lead slope)."
    )


def _morph_missing(config: FeatureConfig) -> str:
    low, high = QRS_PLAUSIBLE_MS
    return (
        f"NaN when the lead is unusable, fewer than {config.min_beats_for_template} complete beats exist, the median "
        f"beat-template correlation is below {config.min_template_correlation:g}, or the QRS delineation is rejected "
        f"(boundaries not found or QRS duration outside {low:g}-{high:g} ms)."
    )


_RESOLUTION = "10-ms sampling interval at 100 Hz limits timing precision to about +/-10 ms."


@dataclass(frozen=True)
class FeatureTemplate:
    key: str
    group: str
    stage: str
    scope: str  # "lead" (one value per lead) or "record"
    unit: str
    description: str
    method: str
    missing: str
    rationale: str
    limitations: str


def _time(key: str, unit: str, description: str, rationale: str, limitations: str) -> FeatureTemplate:
    return FeatureTemplate(
        key=key,
        group="time_domain",
        stage=STAGE_BASELINE,
        scope="lead",
        unit=unit,
        description=description,
        method="Computed on the zero-phase 0.5-40 Hz Butterworth-filtered lead (all 1000 samples, 10 s).",
        missing=_LEAD_UNUSABLE,
        rationale=rationale,
        limitations=limitations,
    )


def _spectral(key: str, unit: str, description: str, rationale: str) -> FeatureTemplate:
    return FeatureTemplate(
        key, "spectral", STAGE_BASELINE, "lead", unit, description, _SPECTRAL_METHOD, _LEAD_UNUSABLE, rationale,
        _SPECTRAL_LIMIT,
    )  # fmt: skip


def _rhythm(key: str, unit: str, description: str, missing: str, limitations: str) -> FeatureTemplate:
    return FeatureTemplate(
        key,
        "rhythm",
        STAGE_BASELINE,
        "record",
        unit,
        description,
        _RHYTHM_METHOD,
        missing,
        "Heart rate and short-term beat-to-beat variability describe rhythm; they are not MI-specific but provide "
        "context (e.g. sinus tachycardia, ectopy) and are measurable by the wearable.",
        limitations,
    )


def _morph(key: str, unit: str, description: str, rationale: str, limitations: str, scope: str = "lead"):
    # method and missing-value text depend on the configuration and are filled in by feature_templates()
    return FeatureTemplate(
        key, "morphology", STAGE_MORPHOLOGY, scope, unit, description, "", "", rationale, limitations,
    )  # fmt: skip


def _band_key(low: float, high: float) -> str:
    def fmt(value: float) -> str:
        return f"{value:g}".replace(".", "p")

    return f"{fmt(low)}_{fmt(high)}"


def feature_templates(config: FeatureConfig | None = None) -> tuple[FeatureTemplate, ...]:
    config = config or FeatureConfig()
    bands = [_band_key(low, high) for low, high in config.band_edges_hz]
    band_text = {
        _band_key(0.5, 5.0): "0.5-5 Hz (P and T waves, ST-T segment, heart-rate harmonics)",
        _band_key(5.0, 15.0): "5-15 Hz (main QRS energy band)",
        _band_key(15.0, 40.0): "15-40 Hz (high-frequency QRS content, fragmentation and muscle noise)",
    }
    templates = [
        _time("mean_mv", "mV", "Mean amplitude", "Requested descriptor of overall level.",
              "Close to zero by construction after 0.5 Hz high-pass filtering; expected to carry little information."),
        _time("std_mv", "mV", "Standard deviation of amplitude (ddof=1)",
              "Overall signal variability, dominated by QRS and T-wave amplitude.", "Inflated by noise and artefact."),
        _time("median_mv", "mV", "Median amplitude",
              "Robust central level; shifts when ST-T segments lie persistently above or below baseline.",
              "Depends on heart rate (fraction of time spent in each wave)."),
        _time("min_mv", "mV", "Minimum amplitude", "Depth of the most negative deflection (Q/S waves, inverted T).",
              "Single-sample statistic; sensitive to artefact spikes."),
        _time("max_mv", "mV", "Maximum amplitude", "Height of the most positive deflection (usually R).",
              "Single-sample statistic; sensitive to artefact spikes."),
        _time("ptp_mv", "mV", "Peak-to-peak amplitude (max - min)",
              "QRS voltage proxy; loss of R-wave voltage accompanies established infarction.",
              "Sensitive to artefact spikes and electrode contact."),
        _time("rms_mv", "mV", "Root mean square amplitude", "Overall signal power.", "Inflated by noise."),
        _time("skewness", "dimensionless", "Sample skewness (Fisher-Pearson, biased estimator)",
              "Asymmetry of the amplitude distribution; reflects dominant QRS polarity and T-wave direction.",
              "Unstable when the lead has very low amplitude."),
        _time("kurtosis", "dimensionless", "Excess kurtosis (Fisher definition, normal = 0)",
              "Peakedness: high for narrow QRS on a flat baseline, lower for wide QRS or noisy signals.",
              "Also changes with noise; not used as a quality flag because genuine morphology changes it."),
        _time("energy_mv2s", "mV^2*s", "Signal energy (sum of squared samples / fs)",
              "Total signal energy over the 10-s record.", "Scales with amplitude and noise."),
        _time("iqr_mv", "mV", "Interquartile range (P75 - P25)",
              "Robust spread, mostly reflecting ST-T and P-wave levels rather than QRS spikes.", "Rate dependent."),
        _time("mad_mv", "mV", "Median absolute deviation from the median (unscaled)",
              "Robust spread estimate.", "Rate dependent."),
        _time("p05_mv", "mV", "5th percentile of amplitude", "Robust lower envelope.", "Rate dependent."),
        _time("p95_mv", "mV", "95th percentile of amplitude", "Robust upper envelope.", "Rate dependent."),
        _spectral("dom_freq_hz", "Hz", "Frequency of the largest PSD value in 0.5-40 Hz",
                  "Usually a heart-rate harmonic or the QRS spectral peak."),
        _spectral("spec_centroid_hz", "Hz", "Power-weighted mean frequency in 0.5-40 Hz",
                  "Shifts upwards with sharper or fragmented QRS complexes and noise, downwards with wide QRS."),
        _spectral("spec_entropy", "dimensionless", "Normalised Shannon entropy of the 0.5-40 Hz PSD (0-1)",
                  "Spectral flatness; organised beats concentrate power, noise spreads it."),
        _spectral("total_power_mv2", "mV^2", "Integrated PSD over 0.5-40 Hz", "Total in-band signal power."),
    ]  # fmt: skip
    band_rationale = "Distribution of energy between repolarisation and depolarisation bands."
    for key in bands:
        description = f"Absolute power, {band_text.get(key, key)}"
        templates.append(_spectral(f"bp_{key}_mv2", "mV^2", description, band_rationale))
    for key in bands:
        description = f"Relative power, {band_text.get(key, key)}"
        rationale = "Amplitude-independent version of the band power (bands sum to 1)."
        templates.append(_spectral(f"rbp_{key}", "dimensionless", description, rationale))
    basic = f"NaN with fewer than {config.min_rr_for_basic} plausible RR intervals."
    variability = f"NaN with fewer than {config.min_rr_for_variability} plausible RR intervals."
    templates += [
        _rhythm("rpeak_count", "count", "Number of detected R peaks in the 10-s record",
                "0 when no beat is detected (never NaN for a processed lead).", "Edge beats may be missed."),
        _rhythm("hr_bpm", "beats/min", "Heart rate = 60 / median plausible RR interval", basic,
                "Short-record estimate; resting conditions assumed."),
        _rhythm("rr_mean_ms", "ms", "Mean plausible RR interval", basic, _RESOLUTION),
        _rhythm("rr_median_ms", "ms", "Median plausible RR interval", basic, _RESOLUTION),
        _rhythm("rr_min_ms", "ms", "Shortest plausible RR interval", basic, "Sensitive to ectopic beats."),
        _rhythm("rr_max_ms", "ms", "Longest plausible RR interval", basic, "Sensitive to pauses and missed beats."),
        _rhythm("sdnn_ms", "ms", "Standard deviation of plausible RR intervals (ddof=1)", variability, _ULTRA_SHORT),
        _rhythm("rmssd_ms", "ms", "Root mean square of successive differences between adjacent plausible RR intervals",
                variability, _ULTRA_SHORT),
        _rhythm("rr_cv", "dimensionless", "Coefficient of variation of RR intervals (SDNN / mean RR)", variability,
                _ULTRA_SHORT),
        _morph("q_amp_mv", "mV",
               "Q-wave amplitude: most negative deflection between QRS onset and the R peak relative to the PR "
               "baseline (<= 0; QS complexes are assigned entirely to Q)",
               "Pathological Q waves are an ECG sign of prior myocardial infarction.",
               "Small Q waves (< 0.1 mV) are near the noise level; " + _RESOLUTION),
        _morph("q_dur_ms", "ms",
               "Q-wave duration from QRS onset to the return to baseline (linear interpolation of the zero "
               "crossing); 0 when the Q amplitude is above -0.05 mV",
               "Q-wave duration (>= 30-40 ms) is part of the ECG criteria for prior infarction.",
               "Pathological durations are only 3-4 samples long at 100 Hz; low precision."),
        _morph("r_amp_mv", "mV", "Largest positive QRS deflection relative to the PR baseline (>= 0)",
               "Loss of R-wave amplitude or poor R-wave progression accompanies anterior infarction.",
               "Low-pass filtering at 40 Hz and 100 Hz sampling can underestimate sharp R peaks."),
        _morph("s_amp_mv", "mV", "Most negative deflection after the R peak within the QRS (<= 0)",
               "S-wave depth contributes to QRS morphology and R/S progression.", _RESOLUTION),
        _morph("st_j0_mv", "mV", "Amplitude at the J point (QRS offset) relative to the PR baseline",
               "J-point elevation or depression is the primary ECG criterion for acute ischaemia.",
               "J point located to +/-10 ms; zero-phase 0.5 Hz high-pass effect quantified separately."),
        _morph("st_j60_mv", "mV", "Amplitude 60 ms after the J point relative to the PR baseline",
               "ST-segment deviation is a central ECG marker of acute myocardial injury.",
               "Filter-induced ST distortion is quantified in the ST distortion experiment; " + _RESOLUTION),
        _morph("t_amp_mv", "mV",
               "Signed amplitude of the largest T-wave deflection (J + 80 ms to min(J + 450 ms, J + 0.6 RR)) "
               "relative to the PR baseline",
               "T-wave inversion and hyperacute T waves occur in ischaemia and infarction.",
               "Biphasic T waves are represented by their larger lobe only."),
        _morph("p_amp_mv", "mV",
               "Signed amplitude of the largest deflection 250-30 ms before QRS onset (P-wave region) relative "
               "to the PR baseline",
               "Atrial activity descriptor; included for completeness of the delineation.",
               "LOW CONFIDENCE: P waves are small and only 8-11 samples long at 100 Hz, absent in atrial "
               "fibrillation and may overlap the preceding T wave at high heart rates."),
        _morph("qrs_dur_ms", "ms", "QRS duration (offset - onset) on the median-beat template",
               "QRS widening reflects conduction delay (bundle branch block), a common comorbidity and confounder.",
               "Coarse (+/-10 ms per boundary); plausible range 40-200 ms, otherwise NaN.", scope="record"),
        _morph("qt_ms", "ms",
               "QT interval: QRS onset to T-wave end (tangent method on the descending limb), median over leads "
               "with |T| >= 0.1 mV",
               "Repolarisation duration; QT prolongation is associated with ischaemia and drug effects.",
               "Tangent method underestimates QT for flat T waves; plausible range 200-700 ms, otherwise NaN.",
               scope="record"),
        _morph("qtc_bazett_ms", "ms", "Heart-rate-corrected QT, Bazett: QT / sqrt(RR in s)",
               "Standard rate correction (over-corrects at high heart rates).",
               "Inherits QT and RR uncertainty.", scope="record"),
        _morph("qtc_fridericia_ms", "ms", "Heart-rate-corrected QT, Fridericia: QT / cbrt(RR in s)",
               "Rate correction with less over-correction at high heart rates than Bazett.",
               "Inherits QT and RR uncertainty.", scope="record"),
    ]  # fmt: skip
    morph_method, morph_missing = _morph_method(config), _morph_missing(config)
    return tuple(
        replace(template, method=morph_method, missing=morph_missing)
        if template.stage == STAGE_MORPHOLOGY
        else template
        for template in templates
    )


@dataclass(frozen=True)
class FeatureSpec:
    name: str
    pathway: str
    key: str
    group: str
    stage: str
    lead: str
    unit: str
    description: str
    method: str
    missing: str
    rationale: str
    limitations: str


def _record_prefix(template: FeatureTemplate) -> str:
    return "rhythm" if template.group == "rhythm" else "global"


def feature_specs(
    pathway: str, stages: tuple[str, ...] = STAGES, config: FeatureConfig | None = None
) -> list[FeatureSpec]:
    """Ordered specifications of the model-input columns of one pathway."""
    config = config or FeatureConfig()
    if pathway not in PATHWAYS:
        raise ValueError(f"unknown pathway {pathway!r}")
    specs: list[FeatureSpec] = []
    for stage in STAGES:
        if stage not in stages:
            continue
        templates = [template for template in feature_templates(config) if template.stage == stage]
        if pathway == PATHWAY_B:
            lead = f"{config.single_lead} (provisional wearable-compatible lead)"
            for template in templates:
                specs.append(_spec(f"sl__{template.key}", pathway, template, lead if template.scope == "lead" else
                                   f"record ({config.single_lead} only)"))  # fmt: skip
            continue
        for template in (t for t in templates if t.scope == "lead"):
            for lead in PTBXL_LEADS:
                specs.append(_spec(f"{lead}__{template.key}", pathway, template, lead))
        for template in (t for t in templates if t.scope == "record"):
            specs.append(_spec(f"{_record_prefix(template)}__{template.key}", pathway, template, "record (12-lead)"))
    return specs


def _spec(name: str, pathway: str, template: FeatureTemplate, lead: str) -> FeatureSpec:
    return FeatureSpec(
        name=name,
        pathway=pathway,
        key=template.key,
        group=template.group,
        stage=template.stage,
        lead=lead,
        unit=template.unit,
        description=template.description,
        method=template.method,
        missing=template.missing,
        rationale=template.rationale,
        limitations=template.limitations,
    )


def feature_columns(pathway: str, stages: tuple[str, ...] = STAGES, config: FeatureConfig | None = None) -> list[str]:
    return [spec.name for spec in feature_specs(pathway, stages, config)]


def feature_dictionary(config: FeatureConfig | None = None) -> pd.DataFrame:
    """The complete feature dictionary (both pathways, both stages) as a table."""
    rows = []
    for pathway in PATHWAYS:
        for spec in feature_specs(pathway, STAGES, config):
            rows.append(
                {
                    "feature_name": spec.name,
                    "pathway": spec.pathway,
                    "group": spec.group,
                    "extraction_stage": spec.stage,
                    "applicable_lead": spec.lead,
                    "unit": spec.unit,
                    "description": spec.description,
                    "extraction_method": spec.method,
                    "missing_value_behaviour": spec.missing,
                    "scientific_rationale": spec.rationale,
                    "known_limitations": spec.limitations,
                    "dtype": "float64",
                    "feature_extraction_version": FEATURE_EXTRACTION_VERSION,
                }
            )
    return pd.DataFrame(rows)
