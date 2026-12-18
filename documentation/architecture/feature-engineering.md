# ECG Feature Engineering

| Item | Value |
|---|---|
| Document status | v1.0, end of Phases 2–3 (18 December 2026) |
| Code | `ml_engine/features/` (`time_domain.py`, `spectral.py`, `rhythm.py`, `morphology.py`, `extractor.py`, `registry.py`), `ml_engine/pipeline/assemble.py`, `ml_engine/pipeline/feature_qa.py`, `ml_engine/pipeline/delineation_validation.py`, `ml_engine/multimodal/` |
| Configuration | `ml_engine/config.py`: `FeatureConfig` (serialised in `datasets/processed/ptbxl/v1/metadata/processing_config.json`, configuration hash `3bd68e78b903`) |
| Versions | Feature extraction 1.2.0 · schema 1.0.0 · pipeline 1.0.0 · random seed 42 · cache keys `baseline-d37bdddc9bae`, `morphology-657bbf4c05ec` |
| Decisions | [TDR-012 (partly superseded), TDR-024, TDR-035 to TDR-038, TDR-040 to TDR-042](technical-decision-records.md) |
| Related | [ECG preprocessing pipeline](ecg-preprocessing-pipeline.md) · [Dataset selection](../requirements/dataset-selection-and-justification.md) · [Research limitations](../requirements/research-limitations.md) · [Testing report](../testing/phase2-phase3-testing-report.md) |

No classification performance is reported in this document. No model is trained before Phase 4.

## 1. Scope and design principles

* **Interpretable, deterministic features.** Every feature is a named, documented signal or ECG measurement that a clinician or examiner can inspect. This matches the explainability goal: SHAP and LIME explanations in later phases will be expressed in these terms. No learned or deep features are used in this phase.
* **Two separate input schemas** (TDR-035). Pathway A is a 12-lead clinical benchmark. Pathway B is a single-lead, wearable-compatible pathway. They never share a model or a schema (§2, §9).
* **Missing means missing.** When a wave, interval or beat sequence cannot be measured reliably, the value is `NaN` and the reason is recorded (§6.4, §8.2). No value is invented, interpolated across records or replaced with a population default at this stage.
* **No label-derived input.** Identifiers, diagnostic codes, likelihoods, cohort flags and quality classes are never feature columns (§3). This is enforced by tests and by the automated QA (§8.3).
* **Training-pipeline decisions are deferred.** Imputation, scaling, oversampling and supervised feature selection belong to the Phase 4 training pipeline. There they are fitted inside the training folds only. Missingness and correlation reports use the training partition only (TDR-042).

```mermaid
flowchart LR
    P[Prepared record<br/>filtered 0.5–40 Hz, SQI, R peaks] --> S1[Stage 1: baseline<br/>time domain · spectral · rhythm]
    P --> S2[Stage 2: morphology<br/>median beat · QRS boundaries · ST · T · QT]
    S1 --> A[Pathway A<br/>397 features, 12 leads]
    S2 --> A
    S1 --> B[Pathway B<br/>45 features, lead II only]
    S2 --> B
    A --> M[ML-ready tables<br/>primary cohort, 19,920 rows]
    B --> M
    M --> Q[Automated QA<br/>57 checks per pathway]
```

## 2. Pathways and feature counts

| | Pathway A: clinical multi-lead benchmark | Pathway B: single-lead wearable-compatible |
|---|---|---|
| Purpose | Benchmark of what interpretable ECG features achieve on clinical 12-lead recordings | Features that can be computed from one ECG signal, for later experimental wearable integration |
| Leads | I, II, III, aVR, aVL, aVF, V1–V6 | Lead II only (**provisional**, TDR-024, §9.1) |
| Deployment | **Never** applied to the AD8232 wearable (enforced in `ContextWindow`, §10) | Wearable use only after the compatibility steps in §9 |
| **Features** | **397** | **45** |
| Time domain | 168 (14 × 12 leads) | 14 |
| Spectral | 120 (10 × 12 leads) | 10 |
| Rhythm | 9 (multi-lead consensus beats) | 9 (lead II beats) |
| Morphology | 100 (8 × 12 leads + 4 global) | 12 (8 per-lead + 4 interval) |
| Stage | Baseline 297 · morphology 100 | Baseline 33 · morphology 12 |
| Units | mV 216 · dimensionless 73 · mV² 48 · Hz 24 · ms 22 · mV²·s 12 · count 1 · beats/min 1 | mV 18 · ms 11 · dimensionless 7 · mV² 4 · Hz 2 · mV²·s 1 · count 1 · beats/min 1 |

Source: `results/metrics/phase3_feature_summary.json`. The total is 442 feature definitions.

**Naming convention.**

* Pathway A per-lead features are `<LEAD>__<feature>`, for example `V2__st_j0_mv`. Lead names are upper case, as in the WFDB headers (`AVR`, `AVL`, `AVF`).
* Pathway A record-level features are `rhythm__<feature>` and `global__<feature>`.
* Every Pathway B feature is `sl__<feature>`.
* The unit is part of the name (`_mv`, `_ms`, `_hz`, `_mv2`, `_mv2s`, `_bpm`). A unit mismatch is therefore visible at every use, and the QA checks it (§8.3).

## 3. Feature dictionary and column roles

The feature dictionary is generated from the code registry (`ml_engine/features/registry.py`), not written by hand, so it cannot drift from the implementation.

* It is written to `datasets/processed/ptbxl/v1/metadata/feature_dictionary.{parquet,csv}`, with an inspection copy in `results/tables/phase3_feature_dictionary.csv`.
* It has one row per feature and pathway (442 rows). Its columns are `feature_name`, `pathway`, `group`, `extraction_stage`, `applicable_lead`, `unit`, `description`, `extraction_method`, `missing_value_behaviour`, `scientific_rationale`, `known_limitations`, `dtype` and `feature_extraction_version`.
* The morphology method text is generated from `FeatureConfig`, for example the 8 % slope fraction. A test fails if the text and the configuration disagree (`test_morphology_method_text_follows_the_configured_delineation_parameters`).

Each ML-ready table also has a JSON schema (`ml_ready/schema_<pathway>.json`) that assigns every column a **role**:

| Role | Columns | Model input? |
|---|---|---|
| `identifier` | `ecg_id`, `patient_id`, `filename_lr` | Never |
| `split` | `strat_fold`, `partition`, `cv_fold` | Never (used for grouping only) |
| `cohort` | `in_primary_mi_vs_rest`, `primary_mi_vs_rest_label`, `in_sensitivity_mi_vs_norm`, `sensitivity_mi_vs_norm_label` | Never (target and row filter) |
| `label_context` | `label_mi_any`, `label_mi_strict`, `mi_max_likelihood`, `negative_subtype` | Never (analysis only) |
| `covariate` | `age_years`, `age_censored`, `sex` | Only in an explicitly declared ablation |
| `quality_context` | `sqi_record__A_class` or `sqi_record__B_class` | Never (stratified analysis only) |
| `feature` | 397 (A) or 45 (B) columns | Yes |

The schema states the rule verbatim: *"Only 'feature' columns are ECG model inputs. 'covariate' columns may only be added in an explicitly declared ablation. Identifier, split, cohort, label_context and quality_context columns must never be model inputs."* Each schema also records the SHA-256 of its table, the feature extraction version and the cache keys.

## 4. Time-domain and spectral features

All are computed per lead on the 0.5–40 Hz zero-phase filtered signal over the whole 10-s record (1,000 samples). They are general signal descriptors. They summarise amplitude, waveform shape and energy distribution without requiring delineation, so they are available whenever the lead is usable. A lead with a hard quality failure (missing, flat, saturated or negligible amplitude; see the [preprocessing document §6](ecg-preprocessing-pipeline.md#6-signal-quality-assessment-tdr-030)) gives `NaN` for all of them.

### 4.1 Time domain (14 per lead)

| Feature | Definition | Unit |
|---|---|---|
| `mean_mv`, `median_mv` | Mean and median of the filtered lead | mV |
| `std_mv` | Standard deviation (ddof = 1) | mV |
| `min_mv`, `max_mv`, `ptp_mv` | Minimum, maximum and peak-to-peak range | mV |
| `p05_mv`, `p95_mv` | 5th and 95th percentiles (robust extremes) | mV |
| `iqr_mv`, `mad_mv` | Interquartile range; median absolute deviation (unscaled) | mV |
| `rms_mv` | Root mean square | mV |
| `energy_mv2s` | Σx² / fs | mV²·s |
| `skewness` | Biased Fisher–Pearson skewness | dimensionless |
| `kurtosis` | Excess (Fisher) kurtosis | dimensionless |

After high-pass filtering the mean is close to zero. The **median** and **skewness** still differ between leads and records because they describe the asymmetry of the waveform: the balance of positive and negative deflections, and the relative size of the R and T waves. On the training partition the median amplitude of aVR and lead II has the strongest univariate association with the MI label (§8.3). This is physiologically consistent with the smaller R and T waves observed in MI-annotated records. It is not a sign of leakage, but it does make these features sensitive to amplitude calibration (§9.3).

### 4.2 Spectral (10 per lead)

* **Estimator.** Welch's method (Welch, 1967) with a Hann window and 200-sample (2-s) segments overlapping by 50 %. This gives 9 segments over the 1,000 samples and a frequency resolution of 0.5 Hz. Only the 0.5–40 Hz pass band is used.
* **Features.**
  * Dominant frequency and spectral centroid (Hz).
  * Normalised Shannon spectral entropy (0–1).
  * Total power (mV²).
  * Absolute power in three documented bands, 0.5–5, 5–15 and 15–40 Hz (mV²): mainly T/P-wave and rhythm energy, QRS energy, and high-frequency QRS content plus residual noise respectively.
  * The relative power of each band. The three relative powers sum to 1; the maximum error is below 6 × 10⁻¹⁶.
* **Not HRV.** These features describe the ECG waveform spectrum. They are **not** HRV frequency-domain measures (LF, HF, LF/HF). Those are computed from RR-interval series and need minutes of recording (Task Force, 1996). They are neither computed nor claimed (TDR-040).

## 5. Rhythm features (TDR-040)

| Feature | Definition | Minimum data |
|---|---|---|
| `rpeak_count` | Detected R peaks in the 10-s record | None: 0 when no beat is found, never `NaN` |
| `hr_bpm` | 60 / median plausible RR | ≥ 3 plausible RR intervals |
| `rr_mean_ms`, `rr_median_ms`, `rr_min_ms`, `rr_max_ms` | Statistics of the plausible RR intervals | ≥ 3 plausible RR intervals |
| `sdnn_ms` | Standard deviation of the plausible RR intervals | ≥ 5 plausible RR intervals |
| `rmssd_ms` | RMS of successive differences, only between two adjacent plausible intervals | ≥ 5 plausible RR intervals |
| `rr_cv` | SDNN / mean RR | ≥ 5 plausible RR intervals |

* **Beat source.**
  * Pathway A uses the multi-lead **consensus** beats: a peak present in at least half of the usable leads within ±50 ms.
  * Pathway B uses **only lead II's own** NeuroKit2 peaks, after the lead II polarity decision. It therefore never borrows timing information from other leads.
  * RR intervals outside 0.25–2.0 s are treated as implausible and excluded rather than averaged.
  * Detection, polarity and its evaluation against PTB-XL+ are described in the [preprocessing document §5](ecg-preprocessing-pipeline.md#5-r-peak-detection-tdr-031-tdr-032).
* **Ultra-short records.** A 10-s record contains about 8–15 beats (consensus beats per record: median 11, range 2–30). SDNN and RMSSD from 10 s are *ultra-short* estimates with large sampling variability. They are not equivalent to the standard 5-min short-term or 24-h clinical HRV measurements (Task Force, 1996). One missed or extra beat changes them substantially. They are retained as descriptive rhythm-irregularity features, explicitly named and documented as such, and are never interpreted as autonomic-function measures (L-29).
* **Agreement of heart rate with the 12SL reference** on fold 9: mean absolute error 1.08 beats/min for Pathway A and 1.24 beats/min for Pathway B (§7).

## 6. Morphology features (TDR-036, TDR-038)

### 6.1 Method

Morphology is measured on a **median beat** rather than on individual beats. This reduces noise, and it suits 10-s resting records. The method is implemented in `ml_engine/features/morphology.py`, with parameters in `FeatureConfig`:

1. **Template.**
   * A median beat is formed from −250 ms to +550 ms around each R peak. Pathway A uses consensus beats; Pathway B uses lead II beats.
   * The template needs at least 3 complete beats.
   * A lead's template is used only if the median correlation of its beats with the template is at least 0.7. Otherwise the lead's morphology is `NaN`.
2. **QRS boundaries.** The maximum of the smoothed slope is located within ±80 ms of the R peak. Onset and offset are where the slope falls below **8 %** of that maximum, searched outwards to at most 120 ms before and 160 ms after the R peak.
   * Pathway A uses the spatial velocity (root sum of squared slopes) of the 8 independent leads, I, II and V1–V6. It falls back to all reliable leads if fewer than 3 of these are reliable.
   * Pathway B uses the slope of lead II alone.
   * The 8 % fraction was selected on training records against the 12SL reference (§7).
3. **QRS plausibility gate.** If the QRS duration is outside 40–200 ms, the delineation is rejected and **every** per-lead value of that record becomes `NaN`. Q, R, S, J, ST and T are all referenced to the QRS boundaries, so none of them can be trusted (TDR-038).
4. **Baseline reference.** The isoelectric reference is the mean of the flattest 30-ms window in the 80 ms before QRS onset (the PR segment). A 120-ms search window reached the top of broad P waves (observed on ECG 957, lead V5), so the window was narrowed.
5. **Measurements per lead**, all relative to the PR baseline:
   * Q, R and S amplitudes.
   * ST deviation at the J point (QRS offset) and at J + 60 ms.
   * T-wave peak amplitude, searched from J + 80 ms to min(J + 450 ms, J + 0.6 RR). The RR bound keeps the next P wave out of the window at faster heart rates (also observed on ECG 957).
   * P-wave amplitude, searched from 250 ms to 30 ms before QRS onset.
   * Q-wave duration. It is 0 ms when the Q amplitude is above −0.05 mV, so it records whether a Q wave exists as well as its width.
6. **Intervals.**
   * QRS duration comes from the boundaries.
   * T end is found with the tangent method, only on leads with |T| ≥ 0.1 mV.
   * QT runs from QRS onset to T end. It is the median over the qualifying leads (Pathway A) or the lead II value (Pathway B). Values outside 200–700 ms become `NaN`.
   * QTc uses Bazett's formula, QT/√RR, and Fridericia's, QT/∛RR, with the median plausible RR.

### 6.2 Features

| Feature (per lead) | Unit | Clinical relevance to MI |
|---|---|---|
| `q_amp_mv`, `q_dur_ms` | mV, ms | Pathological Q waves are a sign of established (older) infarction |
| `r_amp_mv`, `s_amp_mv` | mV | Loss of R-wave amplitude (for example poor R-wave progression in V1–V4) |
| `st_j0_mv`, `st_j60_mv` | mV | ST elevation or depression in acute ischaemia and injury |
| `t_amp_mv` | mV | T-wave inversion or flattening after infarction or with ischaemia |
| `p_amp_mv` | mV | Atrial context; mainly a delineation-quality indicator here |

| Feature (record level) | Unit | Pathway A name | Pathway B name |
|---|---|---|---|
| QRS duration | ms | `global__qrs_dur_ms` | `sl__qrs_dur_ms` |
| QT interval | ms | `global__qt_ms` | `sl__qt_ms` |
| QTc (Bazett) | ms | `global__qtc_bazett_ms` | `sl__qtc_bazett_ms` |
| QTc (Fridericia) | ms | `global__qtc_fridericia_ms` | `sl__qtc_fridericia_ms` |

### 6.3 Limitations of automatic delineation at 100 Hz

* **Timing resolution is 10 ms per sample.** QRS duration, Q-wave duration and QT are quantised to 10 ms. The PTB-XL+ reference was measured on the 500 Hz recordings (2 ms resolution).
* **Attenuated high-frequency content.** The 0.5–40 Hz filter and the 100 Hz sampling attenuate the high-frequency content of the QRS complex. This smooths the onset and offset. Small Q waves and notches below about 20 ms may be missed or merged.
* **T end is the least reliable boundary.** It depends on a tangent fitted to a low-amplitude, slowly varying wave. Leads with |T| < 0.1 mV are excluded from QT, which is a major source of missingness (§8.2).
* **P waves** are small (often below 0.1 mV) and partly attenuated by the 0.5 Hz high-pass. `p_amp_mv` is reported, but P-wave duration and PR interval are not measured.
* **Systematic bias against the 12SL reference** is reported in §7 rather than corrected. QT in particular is shorter than the 12SL value. The features are therefore internally consistent measurements produced by this pipeline, not substitutes for clinical interval measurements.

### 6.4 Delineation outcome on all 21,799 records

Source: `datasets/processed/ptbxl/v1/quality/delineation_info.parquet`. This is diagnostic information and never a model input.

| Status | Pathway A | Pathway B (lead II) |
|---|---|---|
| `ok` | 21,601 | 21,182 |
| `qrs_implausible` (gate, all per-lead values `NaN`) | 175 | 229 |
| `no_reliable_template` (template correlation < 0.7) | 22 | 386 |
| `too_few_complete_beats` (< 3) | 1 | 2 |
| QRS boundary at the edge of its search window (`boundary_clipped`; values kept, duration is a lower bound) | 209 | 480 |

## 7. Delineation validation against PTB-XL+ 12SL

The pipeline's measurements were compared with the GE Marquette 12SL measurements distributed in **PTB-XL+ 1.0.1** (Strodthoff et al., 2023; DOI 10.13026/g6h6-7g88). The 12SL values were computed from the 500 Hz recordings (TDR-037).

* **12SL columns used:** `QRS_Dur_Global`, `QT_Int_Global`, `HR_Ventr_Global`, `ST_Amp_II` and `ST_Amp_V2`.
* **The reference is not ground truth.** 12SL is a commercial algorithm with its own errors and definitions (L-31). Agreement therefore means agreement with an established automated measurement system. It does not mean accuracy against expert manual annotation.
* **Only the reference measurements are used.** PTB-XL+ supplies validation reference values only. None of its measurements or labels are model inputs.

### 7.1 Parameter selection on training data only

The QRS slope fraction was the only parameter tuned. It was selected on **1,000 seeded training-partition records** (seed 42) by the lowest mean absolute error of Pathway A QRS duration against `QRS_Dur_Global`. Fold 9 was used only to report agreement. **Fold 10, the held-out test fold, was not used.**

| Slope fraction | 0.05 | **0.08 (selected)** | 0.10 | 0.15 | 0.20 |
|---|---|---|---|---|---|
| Training MAE, A QRS (ms) | 8.76 | **6.46** | 8.38 | 15.49 | 21.95 |

### 7.2 Agreement on fold 9 (2,183 validation records)

Pipeline minus 12SL; limits of agreement are bias ± 1.96 SD (Bland–Altman).

| Measure | Coverage | Bias | 95 % limits of agreement | MAE | Pearson r | Within tolerance |
|---|---|---|---|---|---|---|
| A: QRS duration | 99.2 % | −1.59 ms | −18.1 to 14.9 ms | 6.39 ms | 0.893 | 83.2 % ≤ 10 ms · 98.1 % ≤ 20 ms |
| B: QRS duration (lead II) | 96.9 % | −5.65 ms | −43.3 to 32.0 ms | 14.48 ms | 0.638 | 48.5 % ≤ 10 ms · 78.2 % ≤ 20 ms |
| A: QT | 98.8 % | −22.22 ms | −67.8 to 23.4 ms | 26.79 ms | 0.836 | 31.6 % ≤ 20 ms · 89.5 % ≤ 40 ms |
| B: QT (lead II) | 79.9 % | −14.15 ms | −84.6 to 56.3 ms | 26.63 ms | 0.651 | 46.8 % ≤ 20 ms · 88.3 % ≤ 40 ms |
| A: heart rate | 100 % | 0.14 bpm | — | 1.08 bpm | 0.982 | 88.8 % ≤ 2 bpm · 96.2 % ≤ 5 bpm |
| B: heart rate (lead II) | 100 % | 0.30 bpm | — | 1.24 bpm | 0.973 | 88.1 % ≤ 2 bpm · 95.6 % ≤ 5 bpm |
| A: ST at J, lead II | 97.9 % | −0.008 mV | −0.076 to 0.061 mV | 0.022 mV | 0.794 | 91.4 % ≤ 0.05 mV · 97.1 % ≤ 0.1 mV |
| B: ST at J, lead II | 96.9 % | −0.008 mV | −0.110 to 0.094 mV | 0.028 mV | 0.649 | 85.6 % ≤ 0.05 mV · 96.0 % ≤ 0.1 mV |
| A: ST at J, V2 | 98.6 % | 0.009 mV | −0.060 to 0.079 mV | 0.028 mV | 0.921 | 85.3 % ≤ 0.05 mV · 98.7 % ≤ 0.1 mV |

**By class** (fold 9, Pathway A):

| Measure | MI (412 records) | Non-MI (1,606 records) |
|---|---|---|
| QRS duration | MAE 7.23 ms (r 0.873) | MAE 6.01 ms (r 0.887) |
| QT | MAE 29.86 ms, bias −21.8 ms | MAE 25.67 ms, bias −22.5 ms |
| ST at J, V2 | MAE 0.029 mV (r 0.930) | MAE 0.028 mV (r 0.909) |

Agreement is similar in both classes, so the delineation is not markedly worse on MI-annotated records. QRS duration is slightly less accurate for MI records.

Sources: `results/metrics/delineation_validation_summary.json` and `datasets/processed/ptbxl/v1/reports/delineation_validation/`. Figures: `results/figures/phase3/fig04_delineation_example` and `fig05_delineation_agreement`.

### 7.3 Interpretation

* **Pathway A QRS duration** agrees closely with 12SL: 83 % of records within 10 ms, about one sample at 100 Hz.
* **QT is systematically about 22 ms shorter** than 12SL in both classes. 12SL's global QT spans the earliest QRS onset to the latest T end across all 12 leads; this pipeline uses a median of per-lead T ends on 100 Hz data. A consistent bias is not a problem for a classifier trained on these features. However, the pipeline's QT values must not be compared with clinical QT thresholds.
* **Pathway B QRS** shows a larger negative bias and wider limits. This is expected: a single lead does not see the earliest onset and latest offset across all 12 leads.
* **Pathway B QT** is available in only 79.9 % of records, because lead II often has a T wave below 0.1 mV (§8.2).
* **ST at the J point** agrees within 0.05 mV in 85–91 % of records. Lead II has a narrow dynamic range, which lowers its correlation; V2 has wider ST variation and correlates better.

## 8. ML-ready tables, missingness, QA and leakage prevention (TDR-042)

### 8.1 Tables

| File | Rows | Patients | Columns |
|---|---|---|---|
| `datasets/processed/ptbxl/v1/ml_ready/pathway_A_multilead.{parquet,csv}` | 19,920 | 17,531 | 18 context + 397 features |
| `datasets/processed/ptbxl/v1/ml_ready/pathway_B_single_lead.{parquet,csv}` | 19,920 | 17,531 | 18 context + 45 features |

* **Rows.** Both tables contain the **primary MI-versus-rest cohort**: 4,132 MI and 15,788 non-MI records. The 13,042-record MI-versus-NORM sensitivity cohort is a subset of these rows. It is selected with `in_sensitivity_mi_vs_norm == True`, so the two cohorts can never be confused.
* **All-record features.** `features/pathway_*_all_records.parquet` keep the features of all 21,799 records, including those excluded from the cohorts, for quality and selection-bias analysis.
* **Traceability.** Every row can be traced to its source record through `ecg_id` and `filename_lr`. The exclusion manifest records why a record is absent from a cohort.
* **Extraction outcome.** 21,799 of 21,799 records were processed with 0 processing failures and 0 warnings (`exclusions/processing_failures.parquet` is empty apart from its header).

### 8.2 Missingness and informative missingness

| | Pathway A | Pathway B |
|---|---|---|
| Feature cells available (19,920 rows) | 99.57 % | 98.28 % |
| Records with every feature available | 18,756 (94.2 %) | 16,243 (81.5 %) |
| Lowest availability of any feature | 97.24 % | 81.56 % (QT, QTc) |
| Training features with any missing value | 156 of 397 | 20 of 45 |
| Highest training missing fraction | 2.77 % (lead III morphology) | 18.43 % (`sl__qt_ms`, both QTc) |
| Features > 50 % missing in training | 0 | 0 |

**Missingness is class-dependent** in the training partition (15,901 rows; L-32):

* **Pathway B QT and QTc** are missing in **38.2 % of MI** records against **13.2 % of non-MI** records.
  * QT is missing in 2,931 training records. 374 of these have no lead II morphology at all.
  * Of the remaining 2,557, **2,298 (90 %)** have a lead II T wave below the 0.1 mV threshold for T-end measurement.
  * Low-amplitude T waves occur in **31.7 % of MI** against **10.5 % of non-MI** training records with lead II morphology. Flattened T waves are a recognised feature of post-infarction ECGs, so the missingness itself carries diagnostic information.
* **Pathway B Q, R, S and ST features** are missing in 4.78 % of MI against 1.71 % of non-MI records.
* **Pathway A** missingness is small. The largest class gap is lead II morphology, 2.27 % against 1.45 %.

**Consequences for Phase 4.**

* Missing values must not be dropped row-wise, because that would remove MI records preferentially.
* Imputation must be fitted on training folds only. Explicit missing-value indicators (for example "QT measurable") should be evaluated, because the fact that a measurement is missing is itself informative.
* Tree models (Random Forest, XGBoost) can use missingness directly. Logistic Regression and the MLP need imputation plus indicators.
* Reports: `reports/missingness_train_pathway_{A,B}.{parquet,csv}`, with overall, MI and non-MI fractions per feature. Figure: `results/figures/phase3/fig06_feature_missingness`.

### 8.3 Automated QA (`ml_engine/pipeline/feature_qa.py`)

Each pathway is checked by 57 automated checks: 18 structural and leakage checks plus 39 physiological range checks. A failed check blocks the pipeline. A warning is reported but removes nothing.

| Check | Purpose | A | B |
|---|---|---|---|
| `unexpected_or_missing_columns`, `feature_schema_matches_registry` | Table columns equal the schema and the code registry (397 / 45) | pass | pass |
| `multilead_schema_has_no_single_lead_columns` / `single_lead_schema_only_sl_columns` | Schemas are not mixed | pass | pass |
| `duplicate_ecg_id_rows`, `identical_feature_vectors_in_different_records` | No duplicated rows or copied feature vectors (0 / 0) | pass | pass |
| `missing_identifiers`, `data_types`, `infinite_values` | Traceability and numeric integrity (0 missing IDs, 0 infinite values) | pass | pass |
| `label_leakage_by_name` | No feature name contains a label, diagnostic code or identifier term; no column has two roles | pass | pass |
| `label_or_identifier_leakage_screen_train` | No training feature separates the label (\|rank-biserial\| > 0.95) or tracks `ecg_id`/`patient_id` (\|Spearman ρ\| > 0.95) | pass (max 0.52) | pass (max 0.52) |
| `partition_assignment` | Partition follows `strat_fold` (1–8 train, 9 validation, 10 test); `cv_fold` equals the fold within training only | pass | pass |
| `patient_overlap_between_partitions` | 0 patients in more than one partition (all rows, primary cohort and sensitivity cohort) | pass | pass |
| `constant_features_train`, `excessive_missingness_train` | No constant feature; none > 50 % missing in training | pass | pass |
| `relative_band_power_sums_to_one` | Spectral consistency (maximum error < 6 × 10⁻¹⁶) | pass | pass |
| `unit_consistency_*` (3) | Median peak-to-peak 0.99 mV, median RR 840 ms, median QRS 90 ms are in the expected unit ranges, catching µV/mV or s/ms errors | pass | pass |
| `range_*` (39) | Physiological plausibility bounds per feature type | 38 pass, 1 warn | 37 pass, 2 warn |
| **Total** | | **56 pass · 1 warn · 0 fail** | **55 pass · 2 warn · 0 fail** |

* **Range warnings.** QTc outside 250–700 ms in 2 of 19,734 Pathway A values (Bazett) and in 35 (Bazett) and 14 (Fridericia) of 16,247 Pathway B values.
  * Most of the Bazett cases are over-correction at high heart rates; for example, one Pathway A record has QT 415 ms at 171 bpm.
  * These values are recorded, not removed (L-40). Phase 4 decides on robust scaling or clipping inside the training folds.
* **Leakage screen interpretation.** The largest univariate separation in the training data is the median amplitude of aVR (rank-biserial −0.52) and of lead II (+0.52). Moderate separation is expected for a diagnostic ECG feature. A value near 1 would indicate that a feature encodes the label.
* **Report:** `datasets/processed/ptbxl/v1/reports/feature_validation_report.json`.

### 8.4 Redundancy (training partition)

Spearman |ρ| ≥ 0.95 pairs: **120** in Pathway A and **16** in Pathway B. They are listed in `reports/high_correlation_pairs_train_pathway_{A,B}.{parquet,csv}`, and the Pathway B correlation matrix is in `results/figures/phase3/fig08_single_lead_feature_correlation`.

Many pairs are redundant by definition:

* `rms_mv` and `energy_mv2s` (ρ = 1, because energy = N·rms²/fs).
* `hr_bpm` and `rr_median_ms` (ρ = −1).
* `std_mv` and `rms_mv` (ρ ≈ 1 after high-pass filtering).
* `sdnn_ms` and `rr_cv`.

No feature is removed at this stage (L-39). Phase 4 handles redundancy inside the training folds:

* Regularisation (Logistic Regression).
* Feature-group ablations.
* Correlation-aware interpretation of SHAP values. Correlated features share attributions, so explanations will be reported at feature-group level where appropriate.

### 8.5 Leakage-prevention design summary

* **Patient level.** The official patient-separated folds are used, and 0 patients cross partitions. Within training, `cv_fold` equals `strat_fold`, so cross-validation in Phase 4 is grouped by patient automatically.
* **Feature level.** Feature extraction is per record. It uses no information from other records, labels or folds, and has no fitted parameters. The only tuned parameter, the QRS slope fraction, was chosen on training records (§7.1).
* **Report level.** Missingness, correlation and leakage screens use the training partition only. The test fold has not been used for any decision.
* **Column level.** Column roles are fixed in the schemas and checked by name, by role and statistically.

## 9. Pathway B wearable compatibility and domain shift

### 9.1 Lead choice (provisional, TDR-024)

Lead II is the provisional single lead. The reasons are:

* **Conventional monitoring lead.** Lead II is the conventional rhythm-monitoring lead, with typically clear P waves and R waves.
* **It covers the most frequent MI territory in this cohort.** Lead II faces the inferior wall. Among the 4,132 primary-cohort MI records:
  * 2,241 (54.2 %) carry a qualifying inferior-wall statement (IMI subclass, likelihood ≥ 50).
  * 996 (24.1 %) carry a statement involving the lateral wall, which lead I faces.
* **Lead I is a real alternative.** In the training cohort, lead I has slightly better signal quality: 88.7 % of records are "good" against 82.0 % for lead II.
* **Default AD8232 placement measures a lead I-like signal.** The Phase 1 device contract example (`ecg_config.approximate_lead = "lead_i_like"` in [api-data-contracts.md](api-data-contracts.md)) assumes the default AD8232 three-electrode RA/LA/RL placement. For a lead II-like signal, the electrode on the amplifier's positive input must be placed on the lower left torso rather than the left upper chest. On common breakout boards this is the LA-labelled electrode; confirm it from the board schematic. An inverted connection would only invert the signal, which the polarity rule handles.

The garment electrode configuration has not been confirmed, so the choice remains **provisional**.

* **Phase 4 confirms or reverses it.** The decision needs the confirmed placement plus a fold-9 comparison of single-lead models.
* **Switching is cheap.** The lead is a single configuration value (`FeatureConfig.single_lead`). Changing it creates a new cache key and requires an extraction re-run of about 5 minutes on the development machine.
* **The device record must match.** The device's `approximate_lead` must match the Pathway B training lead before any wearable inference.

### 9.2 Single-signal computability

Every Pathway B feature can be computed from one ECG signal:

* The filter is applied to each channel independently.
* Lead II polarity, R peaks, the signal-quality class and the rhythm features use lead II only.
* The morphology QRS boundaries come from lead II's own slope (`velocity_leads=("II",)`).
* No consensus beat or other-lead information is used.

This is enforced by the schema check `single_lead_schema_only_sl_columns` and by `test_single_lead_schema_depends_only_on_the_configured_lead`.

### 9.3 Amplitude calibration and gain sensitivity

| Gain behaviour | Pathway B features | Count |
|---|---|---|
| **Requires calibrated mV** (a constant gain error scales them) | 18 mV features, 4 mV² band and total powers, `energy_mv2s` | 23 |
| **Insensitive to a constant gain error** by definition | 11 ms features, 7 dimensionless features (skewness, kurtosis, spectral entropy, 3 relative band powers, `rr_cv`), 2 Hz features, `hr_bpm`, `rpeak_count` | 22 |

`q_dur_ms` is only partly gain-insensitive, because the presence of a Q wave uses the absolute −0.05 mV threshold.

**Recorded discrepancy with TDR-012.** The proposed TDR-012 called for amplitude-normalised features. The implemented Pathway B keeps absolute mV features, because MI-relevant ST and Q-wave criteria are defined in mV and PTB-XL is calibrated. Before any wearable inference, Phase 4 must do one of two things:

1. Bench-calibrate the AD8232 and ESP32 signal chain in mV with a known test signal; or
2. Train and report an **amplitude-invariant sub-schema** (the 22 gain-insensitive features, optionally with amplitude ratios) alongside the full Pathway B.

TDR-012 is therefore marked as partly superseded by TDR-024 (L-41).

### 9.4 Hardware and domain differences

| Aspect | PTB-XL (training data) | Planned wearable (ESP32 + AD8232) |
|---|---|---|
| Recording system | Clinical 12-lead electrocardiographs (Schiller AG devices), standard limb and precordial electrodes | AD8232 single-lead analogue front end with three torso electrodes in a garment |
| Lead | Standard lead II (limb electrodes) | Lead II-*like* torso approximation (provisional); torso placement changes amplitudes and morphology relative to limb leads |
| Sampling | 100 Hz version (downsampled from 500 Hz) | ESP32 ADC (contract example 250 Hz, 12-bit); windows must be anti-alias filtered and **resampled to 100 Hz** (planned, not yet implemented) |
| Analogue filtering | Recorder's clinical filtering | AD8232 board band-pass set by its passive components (values to be confirmed from the board schematic) |
| Units | Calibrated mV (16-bit storage, 1,000 units per mV) | ADC counts; gain not yet calibrated (§9.3) |
| Conditions | Resting, supine, clinical setting | Ambulatory, with motion artefact, electrode movement, sweat and lead-off events |
| Population | Clinical population from one country, recorded 1989–1996; statements from up to two cardiologists | Post-discharge ACS patients in Sri Lanka (NHK data pending; none used) |

**Consequences.**

* Pathway B performance on PTB-XL will be an **upper bound** for wearable performance, not an estimate of it.
* The AD8232 is **not** clinically equivalent to a PTB-XL recording system, and no such claim is made.
* Wearable outputs remain experimental scores (TDR-013), gated by the device signal-quality index and the activity context.
* Device morphology features are comparable with the training features only after the windowed zero-phase pathway is implemented and bench-tested ([preprocessing document §8](ecg-preprocessing-pipeline.md#8-offline-research-pipeline-versus-the-real-time-wearable-implementation)).

### 9.5 Territory blind spot of a single lead (L-38)

Lead II faces the inferior wall. Of the 4,132 primary MI records, **1,891 (45.8 %) have no qualifying inferior-wall statement**, and 1,435 (34.7 %) have neither an inferior nor a lateral statement. These are mainly anterior and anteroseptal infarctions, whose changes appear chiefly in V1–V4.

A lead II model is therefore expected to be less sensitive to these infarctions than the 12-lead benchmark. Phase 4 should report Pathway B sensitivity stratified by MI territory on the validation fold. This is a fundamental limitation of single-lead monitoring for MI, not a defect of the pipeline.

## 10. Multimodal interfaces and the no-pairing rule (TDR-041)

PTB-XL contains ECGs only. SpO2, skin temperature, pulse rate and activity were never recorded with those ECGs. Combining PTB-XL ECGs with independently sourced sensor values would create **fabricated patients**. Training a supervised multimodal model on such data would be scientifically invalid. This phase therefore prepares **interfaces only** (`ml_engine/multimodal/`):

* **`interfaces.py`** defines typed, provenance-carrying Pydantic models:
  * `ContextWindow`, which carries the subject reference, device, data origin, delivery mode, window start and length, and optional modalities.
  * The modalities: `HeartRate`, `PulseRate`, `SpO2`, `SkinTemperature`, `ActivityContext`, `QualityAssessment` and `EcgClassificationOutput`.
  * They mirror the vitals, signal-quality and prediction contracts in [api-data-contracts.md](api-data-contracts.md). A value is either present or carries a `missing_reason`, such as `lead_off`, `motion_artifact` or `low_signal_quality`. It is never a placeholder.
* **Provenance rules enforced on construction:**
  * A `public_dataset` window (PTB-XL) may carry **only ECG-derived modalities** and may only be **replayed**, never delivered as live data.
  * Physical-sensor data needs a `cm-esp32-*` device.
  * Non-dataset subjects must be pseudonymous UUIDs.
  * **A Pathway A output can never be attached to non-dataset data.**
  * `EcgClassificationOutput` fixes `clinically_validated` to `False` and carries the disclaimer that the score is an experimental research output, not a probability of future deterioration.
* **`pairing.py`** provides three guards:
  * `ensure_same_acquisition` allows windows to be analysed together only if they share subject, origin, device and source.
  * `merge_modalities` joins only modalities of the same acquisition window, within a 1-s tolerance.
  * `assert_supervised_multimodal_training_allowed` rejects every supervised multimodal training set until physical-sensor windows are collected under an approved paired-data protocol. Nothing of this kind exists in the project.
* **Planned use.** The contextual early-warning engine (later phase) will combine the ECG model output with sensor context through separately documented, rule-based experimental logic, not through a model trained on unpaired data.
* **Tests:** 40 in `tests/ml_engine/test_multimodal.py`.

## 11. Processing performance

| Stage (full dataset, 21,799 records, 4 workers) | Wall time | Throughput | Mean / maximum per record |
|---|---|---|---|
| Baseline: filtering, quality, time-domain, spectral and rhythm features | 170.5 s | 127.9 records/s | 30.4 ms / 76.1 ms |
| Morphology: median-beat delineation | 146.3 s | 149.0 records/s | 26.1 ms / 170.2 ms |
| **Total feature extraction** | **316.8 s** | | |

Times are per-worker seconds per record; source: `results/metrics/processing_performance.json`.

Morphology is a **separate, resumable stage** with its own cache, so it could never block the baseline features. In practice both stages completed for every record. The smoke subset (220 records) runs end to end in about 7 s. Chunking, caching and resumption are described in the [preprocessing document §9](ecg-preprocessing-pipeline.md#9-processing-architecture-and-performance-tdr-033-tdr-034).

## 12. Verification

| What | Tests |
|---|---|
| Time-domain values of a known sine; invalid samples; degenerate input | `test_features.py` |
| Spectral peak location and band-power partition; degenerate signals give `NaN` | `test_features.py` |
| Rhythm features from known RR intervals; implausible intervals excluded; too few beats give `NaN` | `test_features.py` |
| Morphology recovers known synthetic amplitudes and ST shift; no template gives `NaN` | `test_features.py` (synthetic, clearly labelled fixtures) |
| Schema sizes (397 / 45), single-lead dependence, dictionary completeness and no identifiers or labels, method text matches the configuration | `test_features.py` (13 tests in total) |
| Every QA check detects its defect; training reports ignore validation and test rows; leakage screen detects a perfect separator and an identifier-tracking feature | `test_feature_qa.py` (19 tests) |
| Real PTB-XL records: loading, filtering, R peaks and features on actual data | `test_ptbxl_real_data.py` (9 tests, marker `dataset`) |
| Provenance and pairing rules | `test_multimodal.py` (40 tests) |

The test results are in the [testing report](../testing/phase2-phase3-testing-report.md).

## 13. Limitations

* **Short-record HRV.** 10-s HRV features are ultra-short estimates, not clinical HRV (L-29).
* **100 Hz delineation.** Delineation at 100 Hz has 10 ms resolution and a systematic QT bias against 12SL (L-30).
* **Reference standard.** The 12SL reference is not ground truth (L-31).
* **Informative missingness.** Missingness and quality differ between the MI and non-MI classes (L-32).
* **Single-lead coverage.** A single lead II misses much of anterior MI (L-38).
* **Redundancy.** Feature redundancy is retained for Phase 4 (L-39).
* **QTc range.** Out-of-range QTc values are retained and flagged (L-40).
* **Gain calibration.** AD8232 gain calibration is required before the mV features can be used on device data (L-41).
* **Provisional lead.** The Pathway B lead remains provisional until the electrode placement is confirmed (TDR-024).

## References

Verified through doi.org or Crossref on 18 December 2026:

* Cliff, N. (1993). Dominance statistics: Ordinal analyses to answer ordinal questions. *Psychological Bulletin*, 114(3), 494–509. <https://doi.org/10.1037/0033-2909.114.3.494>
* Makowski, D., et al. (2021). NeuroKit2: A Python toolbox for neurophysiological signal processing. *Behavior Research Methods*, 53(4), 1689–1696. <https://doi.org/10.3758/s13428-020-01516-y>
* Strodthoff, N., Mehari, T., Nagel, C., Aston, P. J., Sundar, A., Graff, C., Kanters, J. K., Haverkamp, W., Dössel, O., Loewe, A., Bär, M., & Schaeffter, T. (2023). PTB-XL+, a comprehensive electrocardiographic feature dataset. *Scientific Data*, 10, 279. <https://doi.org/10.1038/s41597-023-02153-8>. Dataset: PTB-XL+ 1.0.1, PhysioNet, <https://doi.org/10.13026/g6h6-7g88>.
* Task Force of the European Society of Cardiology and the North American Society of Pacing and Electrophysiology. (1996). Heart rate variability: Standards of measurement, physiological interpretation, and clinical use. *Circulation*, 93(5), 1043–1065. <https://doi.org/10.1161/01.CIR.93.5.1043>
* Wagner, P., et al. (2020). PTB-XL, a large publicly available electrocardiography dataset. *Scientific Data*, 7, 154. <https://doi.org/10.1038/s41597-020-0495-6>
* Welch, P. (1967). The use of fast Fourier transform for the estimation of power spectra: A method based on time averaging over short, modified periodograms. *IEEE Transactions on Audio and Electroacoustics*, 15(2), 70–73. <https://doi.org/10.1109/TAU.1967.1161901>

**Requires manual verification** (no DOI checked in this project):

* Bazett, H. C. (1920). An analysis of the time-relations of electrocardiograms. *Heart*, 7, 353–370.
* Fridericia, L. S. (1920). Die Systolendauer im Elektrokardiogramm bei normalen Menschen und bei Herzkranken. *Acta Medica Scandinavica*, 53, 469–486.
* Analog Devices. *AD8232: Single-lead, heart rate monitor front end* (datasheet). Its filter and gain configuration must be checked against the specific breakout board used.
