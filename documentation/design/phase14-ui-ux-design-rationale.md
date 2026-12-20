# Phase 14 — Healthcare UI/UX Design Rationale

Date: 20 December 2026  
Scope: Cardio Track (Laravel/Blade/Chart.js clinician dashboard) and Heart Guard (Flutter Web patient app)  
Rollback point: tag `phase13-pre-phase14-checkpoint` (commit `8a4d8c0`)

Related documents:
[personas and journeys](phase14-personas-and-journeys.md) ·
[usability checklist](phase14-usability-evaluation-checklist.md) ·
[before/after comparison](phase14-before-after-comparison.md) ·
[accessibility assessment](phase14-accessibility-assessment.md) ·
[testing report](../testing/phase14-testing-report.md)

## 1. Constraints that shaped the design

The redesign changed presentation only. The following were treated as fixed:

- Flask API contracts, SQLite schema, MQTT topics, JWT authentication and patient-level RBAC.
- Frozen models and thresholds (wearable threshold 0.15085023184503468). No retraining and no change to classification or alert-policy logic.
- Data provenance: simulated telemetry, real PTB-XL replay and physical-prototype data stay labelled distinctly.
- Missing values stay missing ("Unavailable" or "Not available yet"). They are never shown as 0 or replaced with a normal value.
- The manual ECG-alert resolution workflow and existing non-ECG alert policies.
- Scientific framing: the models classify PTB-XL MI-associated ECG patterns. Scores are not diagnoses, clinical risk probabilities or predictions of future cardiac events.

## 2. Problems found in the Phase 13 interfaces

The problems were identified by heuristic inspection of the Phase 13 screens (screenshots in
`documentation/evidence/phase14/screenshots/before/`) against Nielsen's usability heuristics and the needs described in
the design-assumption personas. **No user study was performed.**

### Cardio Track (clinician)

| ID | Problem | Heuristic |
|----|---------|-----------|
| C1 | The overview listed patients in registration order, so a patient with a high alert was not surfaced first | Match to real-world task (triage) |
| C2 | No summary counts for high or medium alerts, monitoring issues or connected devices | Visibility of system status |
| C3 | The patient page was a single 3,767 px column at 1440 px width | Aesthetic and minimalist design |
| C4 | Raw model internals (feature codes, SHAP values, manifest hashes) were shown by default | Minimalist design; recognition over recall |
| C5 | API connectivity, wearable connectivity, signal quality and reading freshness were merged into one status | Visibility of system status; error prevention |
| C6 | The alert lifecycle (open → acknowledged → resolved) and the manual ECG-resolution rule were not explained in the UI | Help and documentation; error prevention |
| C7 | The research analytics page was a single 5,908 px scroll | Flexibility and efficiency |
| C8 | No skip link, weak focus indication, no ARIA tab semantics, and some light-grey text | Accessibility |
| C9 | The patients list showed no review status | Visibility of system status |

### Heart Guard (patient)

| ID | Problem | Heuristic |
|----|---------|-----------|
| P1 | Hardware component names (AD8232, MAX30102, DS18B20, MPU6050) were shown to patients | Match between system and real world |
| P2 | Model names, classification scores, thresholds and feature-level text appeared in patient views | Match to user; risk of misinterpretation |
| P3 | Symptom and weight entry shared one long "Report" page | Minimalist design; error prevention |
| P4 | Notifications used research and engineering wording | Match between system and real world |
| P5 | Trend charts were small and their timestamps hard to read | Accessibility |
| P6 | Old readings looked identical to current ones (no stale state) | Visibility of system status |
| P7 | Nothing distinguished "submitted" from "reviewed by a clinician" | Visibility of system status; trust |
| P8 | A null `device.id` or `latest_model_result.id` from the monitoring API could crash a screen | Error handling (defect) |

## 3. Design decisions

### 3.1 Shared visual language

- Deep navy (#0B1B33 / #0B1F3A) for structure and headings. White and light-grey surfaces.
- Teal (#0F766E) as the primary accent. On Cardio Track, filled buttons use teal-700 so that white text reaches 5.47:1 contrast. See the [accessibility assessment](phase14-accessibility-assessment.md).
- Status colours limited to amber (attention) and red (high priority) and always paired with a text label, so colour is never the only cue.
- Compact panels, with large cards only in Heart Guard, where readability for older users matters more than density.

### 3.2 Cardio Track: clinician-first information hierarchy

| Problem | Decision |
|---------|----------|
| C1, C2 | **Review queue** on the overview, ranked (presentation only, `Display::triage`) as: open high/critical alert → open medium alert → monitoring issue (wearable offline, stale readings, poor/unusable signal, acknowledged alert awaiting resolution) → stable. Ties are broken by the most recent reading. **KPI tiles**: High priority, Review needed, Monitoring issues, and Wearables connected (heartbeat within 5 minutes). Each patient card lists its reasons. |
| C3 | Patient page reorganised top-down: identity, then **needs-attention strip**, latest readings, ECG waveform, classification summary, alerts and symptoms. Lower-priority records (classification history, device, reports, weights) moved into **record tabs**. Default height fell from 3,767 px to 2,748 px. |
| C4 | Classification shown as a plain-language sentence ("above / below the research threshold, experimental, not a diagnosis") plus the **top SHAP factors** in words. SHAP charts, LIME comparison, model metadata, thresholds and manifest information sit in `<details>` disclosures labelled *Advanced research details*. |
| C5 | Four separate indicators: **API connection**, **Wearable** (connected/offline from `device.status`), **Signal quality**, and **Reading freshness** (fresh or stale by age of the latest reading). |
| C6 | Alert cards show a three-step workflow (Open → Acknowledged → Resolved). ECG-pattern alerts carry an explicit note that they need **manual resolution with a note**. Non-ECG alerts follow the existing automatic policies. The audit trail shows actor and time. |
| C7 | Research analytics split into ARIA tabs: Model comparison, Explainability, Figures. The default tab is 1,308 px high, down from 5,908 px. All values are still read from the existing Phase 4/5 result files. |
| C8 | Skip-to-content link, 3 px teal `:focus-visible` outline, `role="tablist"` / `aria-selected` with arrow-key navigation, `prefers-reduced-motion` support, and low-contrast text tokens raised. |
| C9 | Patients list gained a review-status column and a **Needs review** filter. |

### 3.3 Heart Guard: plain language for non-technical and older patients

| Problem | Decision |
|---------|----------|
| P1, P2 | Default views show no model names, scores, thresholds, SHAP values, feature formulas or hardware part names. Monitoring updates are mapped to plain language by `patientHeadline()` and a phrase table in `lib/ui/theme.dart`, for example "A recent heart recording was shared with your care team to look at" or "Your wearable lost its connection". The app **never** says the patient is healthy or safe; a widget test asserts this for the home screen. Research details sit behind *About this research app* on the profile screen. |
| P3 | Separate **Report a symptom** and **Record weight** pages, reached from large shortcut buttons on Home. Each has field validation, a clear confirmation ("Your care team will see it in their monitoring dashboard. It may not have been reviewed yet.") and its own history. |
| P4 | Notifications reworded into short plain-language monitoring updates with readable relative times. Read/unread state is preserved. |
| P5 | Larger trend charts with readable date/time axes. Gaps for missing readings are shown, not interpolated as zero. Weight history uses its own chart. |
| P6 | A **stale-data** banner and "may not be current" labels when the latest reading is old or the wearable is not connected. Distinct loading, error/offline (API unreachable, with a Retry action), wearable-disconnected and unavailable-reading states. |
| P7 | Every confirmation and history section states that information was **sent** to the care team and "may not have been reviewed yet". The patient API does not expose clinician review status, so the app never claims that a review has happened. |
| P8 | Null-safe parsing in `patient_data.dart` and empty states ("No wearable assigned", "Not available yet"). |
| Older users | Body and button text of 15 px or more, latest-reading values at 32 px, a 26 px greeting, buttons and text buttons with a minimum 48 px touch height, bottom navigation with icon plus text label, layouts tested at 200% text scale. |

### 3.4 What was deliberately not done

- No new backend endpoints, mock APIs or client-side computed "risk".
- No reassurance wording derived from below-threshold results.
- Heart Guard session persistence across browser refresh is still deferred (Phase 13 decision). Keeping the token in memory only avoids storing a JWT in web `localStorage`.
- No claim of WCAG conformance. See the accessibility assessment for what was and was not checked.
