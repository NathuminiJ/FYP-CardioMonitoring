# ECG Preprocessing Pipeline

| Item | Value |
|---|---|
| Document status | v1.0, end of Phases 2–3 (18 December 2026) |
| Code | `ml_engine/ptbxl/records.py` (loading and integrity), `ml_engine/preprocessing/filters.py`, `ml_engine/preprocessing/rpeaks.py`, `ml_engine/preprocessing/quality.py`, `ml_engine/pipeline/` (orchestration) |
| Configuration | `ml_engine/config.py`: `FilterConfig`, `QualityConfig`, `RPeakConfig`; serialised to `datasets/processed/ptbxl/v1/metadata/processing_config.json` (configuration hash `3bd68e78b903`) |
| Versions | Pipeline 1.0.0 · signal-quality method `ptbxl_offline_sqi_v2` · feature extraction 1.2.0 · random seed 42 |
| Decisions | [TDR-029 to TDR-034, TDR-039](technical-decision-records.md) |
| Related | [Feature engineering](feature-engineering.md) · [Dataset selection](../requirements/dataset-selection-and-justification.md) · [Testing report](../testing/phase2-phase3-testing-report.md) |

## 1. Overview

```mermaid
flowchart LR
    A[WFDB record<br/>records100, read-only] --> B[Load + integrity check<br/>checksum, shape, units, sentinels]
    B --> C[Band-pass 0.5–40 Hz<br/>zero-phase Butterworth]
    C --> D[R-peak detection per lead<br/>NeuroKit2 primary + Pan–Tompkins secondary<br/>dominant-deflection polarity]
    B --> E[Signal-quality index per lead<br/>hard failures, soft flags]
    C --> E
    D --> E
    D --> F[Pathway A consensus beats<br/>≥ half of usable leads within ±50 ms]
    E --> G[Stage 1 features<br/>time, spectral, rhythm]
    F --> G
    E --> H[Stage 2 features<br/>median-beat morphology]
    F --> H
    G --> I[Assemble ML-ready tables<br/>+ exclusion manifest + provenance]
    H --> I
    I --> J[Automated feature QA<br/>training partition only]
```

The raw PTB-XL files are never modified. Every intermediate and output file is written under `datasets/processed/ptbxl/v1/` (git-ignored). The same filter, quality and R-peak modules are used for PTB-XL and, later, for the wearable ECG, so preprocessing differences between the two sources are limited to the documented streaming adaptations (§8).

## 2. Signal loading and input validation

`load_record` reads each record in WFDB *digital* form and converts it explicitly:

* The 16-bit checksum and the initial sample stored in each header are compared with the samples on disk. This detects truncated or corrupted `.dat` files.
* The WFDB invalid-sample sentinel (−32768 for format 16) becomes `NaN` instead of a large negative voltage.
* Digital values are converted to millivolts as `(sample − baseline) / adc_gain`. This is what `wfdb.rdrecord(..., physical=True)` returns; a test confirms identical values.
* Sampling frequency (100 Hz), length (1,000 samples), lead names and order (I, II, III, aVR, aVL, aVF, V1–V6), units (mV) and gain (1,000 per mV) are checked against constants in `ml_engine/config.py`.

Any failure is recorded with the ECG ID, stage and reason instead of stopping the run. On the full dataset there were **0 integrity failures, 0 non-finite samples and 0 metadata errors** among 21,799 records.

The filter module also validates its inputs: a non-positive or non-finite sampling frequency, or a cut-off at or above Nyquist, raises `FilterConfigError` (tested). Signals that are too short for `sosfiltfilt` padding raise a clear `ValueError`.

**Missing values.** Up to 5 % non-finite samples in a lead are linearly interpolated so that the filter can run, and are set back to `NaN` after filtering. A lead with more than 5 % missing samples is returned as all `NaN`, and the quality module marks it `unusable` with the reason `missing_samples`.

## 3. Filter design (TDR-029)

| Parameter | Value | Rationale |
|---|---|---|
| High-pass | Butterworth, 0.5 Hz, order 2 | Removes baseline wander from respiration and movement while keeping the ST segment (§4) |
| Low-pass | Butterworth, 4th order, 40 Hz | Removes high-frequency noise and the band near Nyquist where mains interference can alias |
| Implementation | Second-order sections (`scipy.signal.butter(..., output="sos")`) | Numerically stable at a low normalised cut-off (0.5 Hz / 50 Hz Nyquist) |
| Offline application | `scipy.signal.sosfiltfilt` (forward-backward) | Zero phase: waves are not shifted in time, and the ST segment is not distorted by phase delay |
| Effective −3 dB band (zero-phase) | **0.625–38.92 Hz** (computed by `effective_cutoffs`) | Forward-backward filtering squares the magnitude response, which moves the corners inwards from the single-pass 0.50 and 39.99 Hz |
| Notch filter | **None** | See below |

**Nyquist and the notch filter.** At 100 Hz the Nyquist frequency is 50 Hz. A 50 Hz notch would sit exactly at Nyquist, where a digital notch is ill-defined; a 60 Hz notch would be above Nyquist and cannot be realised. PTB-XL's 100 Hz files are a downsampled version of the 500 Hz recordings, so mains interference has already been handled or aliased by the dataset's own processing. The 40 Hz low-pass attenuates the 40–50 Hz band in which residual interference could appear. The high-frequency quality index (§6) still measures 40–50 Hz power on the raw signal, so residual interference is reported rather than hidden.

**Clinical filter guidance.** The AHA/ACCF/HRS recommendations (Kligfield et al. 2007) give 0.05 Hz as the routine low-frequency cut-off for diagnostic ECGs, and allow a higher cut-off of up to 0.67 Hz for linear-phase (zero-phase) filters because they do not distort the ST segment in the way that single-pass filters do. The pipeline's effective zero-phase corner (0.625 Hz) is inside that limit. This summary of the recommendation **requires manual verification against the full text**.

**Why not 0.05 Hz?** A 0.05 Hz high-pass leaves most respiratory baseline wander in a 10-s record, and wander is the most frequent quality problem in this dataset (soft flag on 30,743 lead recordings, §6). The cost of 0.5 Hz was measured directly instead of assumed (§4).

## 4. Effect of filtering on ST-segment morphology (TDR-039)

`python -m ml_engine.pipeline st-analysis` measures how each candidate filter changes the ST deviation at the J point (ST-J0) and at J + 60 ms (ST-J60). The reference is a 0.05 Hz zero-phase high-pass with the same 40 Hz low-pass, which is close to the diagnostic-bandwidth recommendation.

* **Sample.** 600 training-partition records, seeded and stratified by class: 596 analysed (3 could not be delineated and 1 had no reliable template), giving 7,011 lead measurements. Validation and test folds were not used.
* **Category change.** The ST value moves across the ±0.1 mV category boundary used in this analysis (below −0.1, between, above +0.1 mV) compared with the reference.

| Variant | ST-J0 category changes (all / MI / non-MI) | 95th percentile absolute ST-J0 change | ST-J60 category changes (all) |
|---|---|---|---|
| Low-pass only (no high-pass) | 4.4 % / 4.7 % / 4.0 % | 0.049 mV | 4.9 % |
| **0.5 Hz zero-phase (pipeline)** | **4.2 % / 4.7 % / 3.7 %** | **0.047 mV** | **4.5 %** |
| 0.67 Hz zero-phase | 4.5 % / 4.9 % / 4.0 % | 0.049 mV | 5.4 % |
| 1 Hz zero-phase | 6.3 % / 6.6 % / 6.0 % | 0.065 mV | 10.2 % |
| 0.5 Hz **causal** (single pass) | **32.0 % / 35.0 % / 29.0 %** | **0.231 mV** | **23.6 %** |

Source: `results/metrics/st_filter_analysis.json` (3,500 MI and 3,511 non-MI lead measurements). The causal templates were aligned to the reference by cross-correlation before measurement (lag 0 samples in 531 records, 1 sample in 65), so the causal result reflects waveform distortion, not only delay.

**Interpretation.**

* The pipeline filter changes the ST category in 4.2 % of lead measurements. This is about the same as removing the high-pass entirely (4.4 %), so most of these changes reflect measurement sensitivity near the category boundary rather than filter distortion. The 0.5 Hz zero-phase high-pass is therefore kept.
* A single-pass causal 0.5 Hz high-pass changes the ST category in 32 % of measurements, and slightly more often in MI records. Causal filtering must not be used before morphology features are measured. This decides the wearable design in §8.
* The comparison is relative to a 0.05 Hz reference computed on the same 100 Hz data. It is not a comparison with an independent clinical ST measurement. The agreement of the pipeline's ST values with the PTB-XL+ 12SL values is reported in the [feature engineering document](feature-engineering.md#7-delineation-validation-against-ptb-xl-12sl).

Figures: `results/figures/phase3/fig01_filter_response.*` (magnitude responses and effective corners), `fig02_st_filter_effect.*`, `fig03_st_measurement_example.*` (ECG 5645) and `results/figures/phase2/fig10_raw_vs_filtered_ecg.*` (ECG 6982).

## 5. R-peak detection (TDR-031, TDR-032)

| Item | Choice | Evidence |
|---|---|---|
| Input | The 0.5–40 Hz band-passed lead. NeuroKit2's `ecg_clean` is **not** used: its default power-line stage is a moving average one 50 Hz period wide, which at 100 Hz becomes a two-sample forward-backward average (−6 dB at 25 Hz), an unrequested low-pass of the QRS band. | Code review of NeuroKit2 0.3.0 |
| Primary detector | NeuroKit2 `neurokit` (gradient-based QRS detector; Makowski et al. 2021) | — |
| Secondary detector | NeuroKit2 `pantompkins1985` (Pan and Tompkins 1985), used only for the beat-agreement index bSQI (Li, Mark and Clifford 2008) | Development check on 400 seeded training records (recorded in the `rpeaks.py` docstring, not saved as a separate artefact): it disagreed with the primary detector (bSQI < 0.8) in 8 % of leads, against 26 % for `hamilton2002` |
| Polarity | Each lead is presented to the detector in its **dominant-deflection** polarity: the median, over 2-s windows, of the signed sample with the largest squared deviation (the rule of NeuroKit2's `ecg_invert`) | R-peak polarity study (below) |
| Refinement | Detected positions are moved to the largest absolute deflection within ±50 ms on the original (non-inverted) lead | Aligns negative-QRS leads (for example aVR) with positive ones |
| Multi-lead consensus (Pathway A) | A beat is kept when at least half of the usable leads detect a peak within ±50 ms | Full dataset: mean 11.93 consensus beats per record, median 11, range 2–30 |
| Single lead (Pathway B) | The lead's own primary-detector peaks | — |

**Why polarity correction was needed.** The `neurokit` detector keeps only local *maxima* inside each QRS segment, so it misses beats in leads whose dominant QRS deflection is negative (QS or rS complexes, inverted limb leads). Visual inspection of ECG 16497 showed 2 detected beats in lead III against 17 in lead I. Because MI produces pathological Q waves and QS complexes, this failure was **class-dependent**, which would have biased both the quality index and the rhythm features against MI records.

**R-peak polarity study** (`python -m ml_engine.pipeline rpeak-polarity`). 1,500 seeded training records (750 per class), 17,999 lead recordings, compared with the PTB-XL+ 12SL ventricular rate (`HR_Ventr_Global`). A count failure is |detected − expected| > max(2, 0.15 × expected).

| Strategy | Count failures | Missed beats | Extra beats | Heart-rate failures | Leads inverted | Count failures MI / non-MI | Lead II MI / non-MI |
|---|---|---|---|---|---|---|---|
| As recorded | 2.63 % | 2.16 % | 0.48 % | 2.96 % | 0 % | 3.69 % / 1.58 % | 2.40 % / 0.93 % |
| **Dominant deflection (chosen)** | **1.03 %** | **0.54 %** | **0.48 %** | **2.39 %** | 45.39 % | **1.26 % / 0.80 %** | **1.73 % / 0.53 %** |
| 1st/99th percentile extreme | 1.06 % | 0.56 % | 0.51 % | 2.44 % | 44.44 % | 1.29 % / 0.83 % | 1.87 % / 0.67 % |
| Keep the polarity with more beats | 1.09 % | 0.39 % | 0.70 % | 2.64 % | 7.57 % | 1.37 % / 0.81 % | 1.60 % / 0.67 % |

The "more beats" rule misses fewer beats but adds more false ones and selects the polarity using the detector's own output. The chosen rule uses amplitude only, never the detector output, so it cannot inflate the agreement between detectors, and it has the lowest count and heart-rate failure rates. It reduced missed beats about four-fold and narrowed, but did not remove, the gap between classes. On the whole training partition, the share of lead II recordings with fewer than 80 % of the consensus beats fell from 1.15 % to 0.54 % for MI and from 0.21 % to 0.10 % for non-MI records. The remaining gap is reported as a limitation (L-32).

Detection ran on the inverted signal for: aVR 20,816 records; V1 20,626; V2 19,075; V3 13,791; III 13,122; aVF 8,218; V4 5,190; aVL 3,870; II 3,643; V5 1,540; V6 847; I 783.

## 6. Signal-quality assessment (TDR-030)

### 6.1 Principles

* Every lead is assessed independently and receives descriptive metrics, **hard failures** and **soft flags**.
* **Hard failures** are technical faults that make a lead unusable: too many missing samples, a flat or disconnected lead, saturation, no measurable signal. Only hard failures can remove data.
* **Soft flags** indicate degraded quality and only lower the quality class. They never exclude a record, because several of them also respond to genuine pathology.
* **Quality is not abnormality.** Kurtosis (kSQI) and skewness (sSQI) are reported but deliberately not used as flags, because wide QRS complexes, large T waves and other genuine abnormalities change them. An unusual ECG is never labelled as noise merely because it differs from a normal waveform.
* Baseline and high-frequency indices are computed on the **raw** lead (so filtering cannot hide noise). Amplitude indices are computed on the filtered lead.

### 6.2 Thresholds and rationale

| Indicator | Metric | Threshold | Type | Rationale |
|---|---|---|---|---|
| Missing samples | Non-finite fraction | > 5 % | Hard | Above 5 % interpolation would invent signal |
| Flat lead | Longest run with change < 0.001 mV (one PTB-XL quantisation step) | ≥ 5 s hard; 1–5 s soft (`flatline_segment`) | Hard / soft | Half the record flat indicates disconnection; shorter runs can be pauses or dropouts |
| Saturation | Fraction of samples with \|x\| ≥ 32 mV | ≥ 1 % hard; > 0 soft (`saturated_samples`) | Hard / soft | Near the ±32.767 mV limit of 16-bit samples at 1 µV per step |
| Negligible amplitude | Filtered 99th − 1st percentile | < 0.02 mV | Hard | No measurable cardiac signal |
| Clipping | Longest plateau at the lead's maximum or minimum (±0.001 mV) | ≥ 3 samples | Soft | Amplifier limit reached |
| Excessive amplitude | Max \|filtered\| | > 10 mV | Soft | About three times the 99th percentile of the per-lead filtered maximum in PTB-XL (3.19 mV) and well above the 99th percentile of the per-record raw maximum across 12 leads (5.34 mV); likely artefact |
| Baseline wander (basSQI) | 1 − power(0–0.5 Hz) / power(0–40 Hz), Welch, 5-s Hann segments | < 0.8 | Soft | Adapted from Clifford et al. (2012). The band is 0–0.5 Hz instead of 0–1 Hz because, in a 10-s record, 0–1 Hz contains the heart-rate fundamental of rhythms at or below 60 bpm |
| Low QRS-band power (pSQI) | power(5–15 Hz) / power(5–40 Hz) | < 0.4 | Soft (`low_qrs_band_power`) | Adapted from Li, Mark and Clifford (2008); the QRS energy is concentrated in 5–15 Hz |
| High-frequency noise | power(40–50 Hz) / power(0.5–50 Hz) on the raw lead | > 0.10 | Soft | Muscle or residual mains noise near Nyquist |
| Detector disagreement (bSQI) | F1-type agreement of the two detectors, ±0.15 s, first and last 0.5 s ignored | < 0.8 | Soft | Li, Mark and Clifford (2008) |
| Implausible beat intervals | Fraction of RR outside 0.25–2.0 s (240–30 bpm) | > 20 % | Soft | Physiological limits for a resting ECG |
| Too few beats | Primary-detector beats | < 4 | Soft (`insufficient_beats`) | Fewer than 3 RR intervals cannot support rhythm features |

**Lead class:** `unusable` (any hard failure), `good` (no soft flag), `acceptable` (one soft flag), `poor` (two or more).

**Record class.** Pathway A: `unusable` if 4 or more leads are unusable (the record is then excluded at the signal stage); `good` if 9 or more leads are good; `acceptable` if 9 or more leads are good or acceptable; otherwise `poor`. Pathway B: the class of the single lead (lead II).

### 6.3 Results on all 21,799 records

| Pathway | Good | Acceptable | Poor | Unusable |
|---|---|---|---|---|
| A (12-lead record class) | 17,093 | 4,597 | 109 | 0 |
| B (lead II) | 17,678 | 3,774 | 347 | 0 |

* **No record was excluded for quality.** Unusable leads: V5 in 1 record (flat with negligible amplitude) and V6 in 3 records (flat). Those leads' features are missing; the records remain.
* Poor leads are concentrated in the limb leads: III 1,444, aVF 1,083, aVL 1,044. Low-amplitude limb leads are prone to low QRS-band power and detector disagreement.
* Soft flags over all lead recordings: `baseline_wander` 30,743; `beat_detector_disagreement` 14,625; `low_qrs_band_power` 4,562; `clipping` 493; `implausible_rr` 91; `insufficient_beats` 38; `excessive_amplitude` 18; `high_frequency_noise` 6; `flatline_segment` 2. The 40–50 Hz noise ratio has a 99th percentile of 0.022 and a maximum of 0.123, so high-frequency noise is rare at 100 Hz.

### 6.4 Quality by class (selection-bias check)

Quality was compared between classes on the training partition of the primary cohort so that any class-dependent quality is visible before modelling.

| Class | A good / acceptable / poor | B good / acceptable / poor |
|---|---|---|
| MI (3,306) | 2,663 / 624 / 19 | 2,492 / 727 / 87 |
| Non-MI (12,595) | 9,987 / 2,556 / 52 | 10,550 / 1,904 / 141 |

Lead II soft flags, MI vs non-MI (training): detector disagreement 12.7 % vs 5.87 %; low QRS-band power 4.08 % vs 0.43 %; baseline wander 10.31 % vs 10.82 %; clipping 0.18 % vs 0.25 %.

Baseline wander and clipping, which are purely technical, do not differ by class. Detector disagreement and low QRS-band power are 2–10 times more common in MI records, which is consistent with the pathology itself (QS complexes, reduced R-wave amplitude) rather than worse recording conditions. **This is why these flags are soft and never exclude records:** excluding them would have removed MI records preferentially. Quality-related exclusions by class are therefore zero in both classes. Phase 4 must not filter training data on these flags without reporting the effect by class (L-32).

Figures: `results/figures/phase2/fig11_signal_quality.*`, `results/figures/phase3/fig09_lead_ii_signal_quality.*`, and the noisy example `results/figures/phase2/fig09_representative_noisy_ecg.*` (ECG 16055).

## 7. Failure handling

* Each record is processed in a `try`/`except` boundary. An exception becomes a row in `exclusions/processing_failures.*` (`ecg_id`, `stage`, `reason`, `detail`) and the run continues.
* NumPy and SciPy warnings are captured per record and counted in the processing metadata, so silent numerical problems are visible.
* A hard quality failure makes a lead's features `NaN` with the reason recorded; it never crashes the record.
* **Full-dataset result:** 21,799 of 21,799 records processed in both stages, **0 processing failures and 0 captured warnings**.

## 8. Offline research pipeline versus the real-time wearable implementation

| Aspect | Offline research pipeline (PTB-XL) | Wearable (ESP32 + AD8232, planned) |
|---|---|---|
| Input | Complete 10-s, 12-lead records at 100 Hz, in mV | Continuous single-lead stream; ESP32 ADC counts, gain not yet calibrated |
| Filtering for display and rhythm | Zero-phase `sosfiltfilt` | `CausalStreamingFilter`: the same second-order sections applied causally with carried state, initialised to the steady state of the first sample (tested) |
| Filtering for morphology features | Zero-phase | **Windowed zero-phase**: buffer a 10-s window and apply `sosfiltfilt` to the window, so features use the same filter as training. Single-pass causal filtering changed the ST category in 32 % of measurements (§4) and is not used for features. |
| Latency | Not applicable | At least one window (10 s) plus processing, acceptable for trend monitoring, not for arrhythmia alarms |
| Quality assessment | Per lead, whole record | The same functions per window. Activity context (MPU6050) is attached to the window, not used to alter the ECG |
| R-peak detection | NeuroKit2 + Pan–Tompkins on the whole record | The same detectors per window; edge beats handled by window overlap (to be implemented) |
| Amplitude units | mV | Requires bench calibration of the analogue front end (L-41) |

Until the windowed device pathway is implemented and bench-tested, device morphology features must be treated as **not comparable** with the research features.

## 9. Processing architecture and performance (TDR-033, TDR-034)

* **Two cached stages.** Stage 1 (filtering, quality, time-domain, spectral and rhythm features) and stage 2 (median-beat morphology) are cached separately, so the more expensive and experimental morphology stage can be changed without re-running stage 1.
* **Chunks and resumption.** Records are processed in chunks of 250 (88 chunks for the full dataset). Each chunk is written atomically (temporary file, then `os.replace`) and a `.done.json` marker is written last. An interrupted run resumes from the completed chunks; `Ctrl-C` keeps them.
* **Cache keys.** Each cache directory name contains a hash of every parameter that affects the output (configuration, code versions, record list), so a parameter change starts a new cache and never mixes results.
* **Bounded parallelism.** `ProcessPoolExecutor` with the `spawn` context and at most 4 workers (logical CPUs − 2, capped at 4) on the 8-core M2, so the machine stays responsive. Signals are read record by record inside each worker; the waveform dataset is never loaded into memory at once.
* **Progress.** The log shows completed chunks, records per second and the estimated remaining time; `scripts/process_ptbxl.sh status` reports progress from the markers.
* **Duplicate prevention.** Assembly checks that every `ecg_id` appears exactly once; the QA repeats the check.

| Run (full dataset, 4 workers) | Wall time | Throughput |
|---|---|---|
| Stage 1: filtering, quality, baseline features | 170.5 s | 127.9 records/s |
| Stage 2: morphology | 146.3 s | 149.0 records/s |
| **Total extraction** | **316.8 s** | 21,799 records |

Environment: Apple M2, 16 GB, macOS 26.6.1; Python 3.11.18, NumPy 2.4.6, pandas 3.1.2, SciPy 1.17.1, wfdb 6.3.0, NeuroKit2 0.3.0, PyArrow 26.0.1 (`results/metrics/processing_performance.json`).

A **smoke subset** of 220 records (10 MI and 10 non-MI per fold from the primary cohort, 10 records with noise annotations and 10 ineligible records, seed 42) exercises every code path in about 7 s. It is written to `datasets/processed/ptbxl/v1/subsets/smoke/` and can never overwrite the full outputs.

## 10. Verification

| What | How |
|---|---|
| Filter configuration, Nyquist and invalid sampling frequency | `tests/ml_engine/test_preprocessing.py` (29 tests): invalid `fs`, cut-off at or above Nyquist, zero-phase delay, causal streaming equivalence with block filtering, gap interpolation |
| Flatline, clipping, saturation, missing values, noise | Synthetic, clearly labelled fixtures in `test_preprocessing.py` |
| R-peak processing and insufficient beats | Synthetic QRS trains with known positions; inverted leads; fewer than 4 beats |
| Real PTB-XL records | `tests/ml_engine/test_ptbxl_real_data.py` (9 tests, marker `dataset`) |
| End-to-end | Smoke subset and full run; see the [testing report](../testing/phase2-phase3-testing-report.md) |

## 11. Limitations

* 100 Hz sampling limits timing resolution to 10 ms and attenuates high-frequency QRS content (L-30).
* The quality thresholds are defensible adaptations of published indices, but were not calibrated against an independent expert quality reference for PTB-XL.
* Class-dependent soft flags remain (§6.4, L-32).
* The windowed device pathway and its latency are designed but not yet implemented or bench-tested (L-34).

## References

Verified through doi.org or Crossref on 18 December 2026:

* Kligfield, P., et al. (2007). Recommendations for the standardization and interpretation of the electrocardiogram: Part I. *Circulation*, 115(10), 1306–1324. <https://doi.org/10.1161/CIRCULATIONAHA.106.180200>. **The filter recommendation summarised in §3 requires manual verification against the full text.**
* Pan, J., & Tompkins, W. J. (1985). A real-time QRS detection algorithm. *IEEE Transactions on Biomedical Engineering*, BME-32(3), 230–236. <https://doi.org/10.1109/TBME.1985.325532>
* Li, Q., Mark, R. G., & Clifford, G. D. (2008). Robust heart rate estimation from multiple asynchronous noisy sources using signal quality indices and a Kalman filter. *Physiological Measurement*, 29(1), 15–32. <https://doi.org/10.1088/0967-3334/29/1/002>
* Clifford, G. D., Behar, J., Li, Q., & Rezek, I. (2012). Signal quality indices and data fusion for determining clinical acceptability of electrocardiograms. *Physiological Measurement*, 33(9), 1419–1433. <https://doi.org/10.1088/0967-3334/33/9/1419>
* Makowski, D., et al. (2021). NeuroKit2: A Python toolbox for neurophysiological signal processing. *Behavior Research Methods*, 53(4), 1689–1696. <https://doi.org/10.3758/s13428-020-01516-y>
* Virtanen, P., et al. (2020). SciPy 1.0: Fundamental algorithms for scientific computing in Python. *Nature Methods*, 17(3), 261–272. <https://doi.org/10.1038/s41592-019-0686-2>
* Wagner, P., et al. (2020). PTB-XL, a large publicly available electrocardiography dataset. *Scientific Data*, 7, 154. <https://doi.org/10.1038/s41597-020-0495-6>
