# Phase 14 — Personas and User Journey Maps

> **Design assumptions, not research findings.** The personas below are *proto-personas*, written from the project
> brief, the published literature on post-ACS remote monitoring cited in the proposal, and the Phase 13 interfaces. No
> interviews, surveys or usability sessions with clinicians or patients were conducted. The names are fictional. Any
> resemblance to real people is coincidental. They should be validated with real users, under ethics approval, before
> any clinical use.

## 1. Clinician proto-persona: "Dr Nimali Perera" (fictional)

| Attribute | Assumption |
|-----------|-----------|
| Role | Cardiology registrar who reviews remotely monitored post-discharge ACS patients between ward duties |
| Context | Desktop at a workstation, sometimes a tablet on ward rounds. Frequently interrupted |
| Goals | See within seconds which patients need attention and why. Check whether a reading is current and trustworthy before acting. Document actions |
| Frustrations (assumed) | Alert fatigue. Dashboards that hide *why* something was flagged. Unclear whether "no data" means "normal" or "device off" |
| Technical familiarity | Comfortable with clinical systems. Not a data scientist |
| Implications | Triage queue sorted by priority with reasons; separate freshness and connectivity indicators; plain-language model summary with research detail on demand; explicit acknowledgement and resolution steps |

## 2. Patient proto-persona: "Mr Sunil Fernando" (fictional)

| Attribute | Assumption |
|-----------|-----------|
| Age / situation | 67, recently discharged after an ACS admission, lives with family |
| Device | Mid-range smartphone (360–390 px wide), often uses enlarged system text |
| Goals | Know the wearable is working. Tell the care team about symptoms easily. Record weight as instructed |
| Frustrations (assumed) | Technical jargon. Small text and buttons. Worry caused by numbers he does not understand |
| Technical familiarity | Low to moderate |
| Implications | Large readable cards, plain language, no model scores or thresholds, clear confirmations, visible "submitted vs reviewed" status, no reassurance or alarm based on experimental output |

## 3. Journey map: clinician reviews a flagged patient

| Stage | Action | Touchpoint (Cardio Track) | Assumed need | Design response |
|-------|--------|---------------------------|--------------|-----------------|
| 1. Orient | Opens the dashboard | Overview KPI tiles | "Is anything urgent?" | High priority, Review needed, Monitoring issues and Wearables connected tiles |
| 2. Prioritise | Scans the review queue | Review queue cards | "Who first, and why?" | Sorted by priority, with reasons listed per patient |
| 3. Verify data | Opens the patient | Status strip | "Can I trust this reading?" | API, wearable, signal-quality and freshness shown separately |
| 4. Understand | Reads the classification | Classification summary | "What did the model see?" | Plain-language result plus top factors; SHAP/LIME in disclosures; experimental label |
| 5. Correlate | Checks ECG, vitals and symptoms | ECG waveform, charts, symptom list | "Does the context agree?" | Real PTB-XL replay waveform with provenance badge; patient-reported symptoms on the same page |
| 6. Act | Acknowledges, then resolves the ECG alert | Alert card workflow | "Record what I did" | Three-step workflow; manual-resolution note required for ECG alerts |
| 7. Audit | Reviews history | Alert history / audit trail | "Who did what, and when?" | Actor and timestamp per transition |

## 4. Journey map: patient reports a symptom

| Stage | Action | Touchpoint (Heart Guard) | Assumed feeling | Design response |
|-------|--------|--------------------------|-----------------|-----------------|
| 1. Check in | Opens the app | Home greeting and monitoring status | Uncertain | Plain-language headline; wearable connection and battery card |
| 2. Notice | Feels unwell | Home shortcut "Report a symptom" | Anxious | Large, prominent shortcut button |
| 3. Report | Chooses symptom, severity and optional note | Symptom form | Needs simplicity | Symptom chips, three severity options (mild/moderate/severe) with plain descriptions, validation messages; an emergency-services notice for chest pain or severe symptoms |
| 4. Confirm | Submits | Confirmation | Wants reassurance it was received | Confirmation naming the symptom and severity: "Your care team will see it in their monitoring dashboard. It may not have been reviewed yet." |
| 5. Follow up | Looks later | Symptom history and updates | Wants to know if seen | Symptom history lists what was sent and when; review status is not exposed by the patient API, so it is never claimed |
| Safety | Severe symptoms | Persistent research banner and report notice | — | "Research prototype · not a medical device. If you feel unwell, contact your care team or emergency services." |

## 5. Journey map: patient whose wearable disconnects

| Stage | System state | What the patient sees |
|-------|-------------|-----------------------|
| Connected | `device.status = active`, fresh readings | "Wearable connected", battery level, latest readings with time |
| Disconnected | `device.status = inactive` | "Wearable not connected", last-known values labelled "may not be current", with their time |
| API unreachable | Network or backend error | Error panel with a Retry action |
| Restored | `restore` scenario | Returns to "connected"; readings update on the next poll |

These states were exercised live with `./scripts/demo_control.sh {disconnect,restore}`. Screenshots are in
`documentation/evidence/phase14/screenshots/after/scenarios/`.
