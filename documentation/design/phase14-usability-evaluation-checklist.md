# Phase 14 — Usability Evaluation Checklist

**Status of this checklist.** The "Developer check" column records a heuristic self-check by the developer against the
running applications on 20 December 2026. **No usability participants took part.** No task-completion times, error rates,
SUS scores or satisfaction ratings exist for Phase 14. The empty "Participant result" columns are a protocol for a future
ethics-approved study and must not be read as results.

Legend: ✔ = met in the developer self-check; ◐ = partly met (see note); ✘ = not met.

## A. Clinician tasks (Cardio Track)

| # | Task / criterion | Developer check | Evidence | Participant result |
|---|------------------|-----------------|----------|--------------------|
| A1 | Identify which patient needs review first, and why, from the overview within one screen | ✔ | Review queue and KPI tiles; `after/cardio-track/desktop-1440/02-overview.png` | |
| A2 | Tell whether the latest reading is current | ✔ | Freshness indicator separate from connectivity | |
| A3 | Tell apart "API down", "wearable offline" and "poor signal" | ✔ | Four separate indicators; scenario screenshots | |
| A4 | Understand the classification without reading SHAP values | ✔ | Plain-language summary and top factors | |
| A5 | Access SHAP, LIME, threshold and model metadata when needed | ✔ | `<details>` disclosures (keyboard-operable) | |
| A6 | Acknowledge an alert, then resolve an ECG alert with a note | ✔ | Workflow steps; note required (`minlength=3`); Laravel tests | |
| A7 | See who acknowledged or resolved an alert, and when | ✔ | Audit trail with actor and time | |
| A8 | View patient-reported symptoms next to physiological data | ✔ | Patient page alerts and symptoms section | |
| A9 | Find a patient by name or patient code and filter to "Needs review" | ✔ | Patients list search and filter | |
| A10 | Navigate research analytics without long scrolling | ✔ | Three ARIA tabs | |
| A11 | Use on a tablet (834 px) | ✔ | `after/cardio-track/tablet-834/` | |
| A12 | Operate fully by keyboard | ◐ | Skip link, focus, tabs and disclosures verified; Chart.js charts are not keyboard-explorable | |

## B. Patient tasks (Heart Guard)

| # | Task / criterion | Developer check | Evidence | Participant result |
|---|------------------|-----------------|----------|--------------------|
| B1 | Sign in | ✔ | Widget test; `after/heart-guard/mobile-390/01-login.png` | |
| B2 | See whether the wearable is connected and its battery level | ✔ | Wearable status card; disconnect scenario | |
| B3 | Read the latest readings at arm's length | ◐ | 32 px values; not tested with older adults | |
| B4 | Recognise when readings are old or missing | ✔ | Stale notice; "Unavailable" / "Not available yet"; widget tests | |
| B5 | Report a symptom in three steps or fewer from Home | ✔ | Home shortcut → symptom → severity → Send | |
| B6 | Record a weight with clear validation | ✔ | Range validation mirrors backend; widget test | |
| B7 | Understand that sent information may not yet be reviewed | ✔ | Confirmation and history wording | |
| B8 | Understand updates without technical terms | ✔ | `patientHeadline` mapping; test asserts no model names, scores or thresholds | |
| B9 | No reassurance or diagnosis based on experimental output | ✔ | Widget test asserts no "healthy"/"safe" | |
| B10 | Find research information without it dominating | ✔ | *About this research* on the Me tab; short persistent banner | |
| B11 | Use with large system text | ✔ | 200% text-scale test at 360 px | |
| B12 | Stay signed in after browser refresh | ✘ | Deferred: the token is held in memory only, for security | |

## C. Proposed protocol for a future study (not performed)

1. Recruit 5–8 clinicians and 5–8 post-ACS patients, including adults aged 65 and over, under university ethics approval.
2. Use the scenario commands (`stable`, `elevated`, `poor-signal`, `disconnect`, `restore`) to set up tasks A1–A10 and B1–B11.
3. Record task success, time on task and errors; administer SUS; conduct a short semi-structured interview.
4. Report results only from actual sessions.
