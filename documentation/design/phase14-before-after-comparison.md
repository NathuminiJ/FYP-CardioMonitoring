# Phase 14 — Before/After Interface Comparison

Screenshots are genuine captures of the running applications against the live Flask backend, made with
`scripts/capture_phase14.py` (Playwright with system Chrome, headless).

- **Before:** `documentation/evidence/phase14/screenshots/before/`, captured from the Phase 13 build at tag `phase13-pre-phase14-checkpoint`.
- **After:** `documentation/evidence/phase14/screenshots/after/`
- **Scenarios:** `after/scenarios/{poor-signal,disconnect,restore}/`

The page heights below are measured from the full-page captures at 1440 px width (CSS pixels = image height ÷ device scale 1.25).

## 1. Cardio Track (desktop 1440 px; tablet 834 px captured for both stages)

| Page | Before | After | Change |
|------|--------|-------|--------|
| Login | Functional form | Same flow; branded panel, research disclaimer, visible focus | Presentation only |
| Overview | Totals and a patient list in registration order (900 px) | KPI tiles (High priority, Review needed, Monitoring issues, Wearables connected) and a **review queue** ranked by priority with reasons (1,028 px) | C1, C2 |
| Patients | Table without review status | Review-status column and **Needs review** filter | C9 |
| Patient detail | One column with raw model internals, **3,767 px** | Needs-attention strip; separate API, wearable, signal and freshness indicators; plain-language classification with top factors; research detail in disclosures; record tabs. **2,748 px** by default (4,354 px with all disclosures expanded) | C3, C4, C5 |
| Alerts | List and action buttons, 1,232 px | Three-step workflow per alert, a manual-resolution note required for ECG alerts, and an audit trail with actor and time (1,392 px) | C6 |
| Devices | Device table | Connectivity, battery, heartbeat and provenance badges (Simulated / Physical prototype) with data origin | C5 |
| Research analytics | One page, **5,908 px** | ARIA tabs: Model comparison (**1,308 px**), Explainability (976 px), Figures (4,355 px) | C7 |

## 2. Heart Guard (mobile 390 px, 360 px; tablet 834 px)

| Screen | Before | After | Change |
|--------|--------|-------|--------|
| Login | Functional | Larger fields and button, plain-language help, research notice | Readability |
| Home | Vitals plus technical device and model text | Greeting, plain-language monitoring headline, wearable/battery card, large reading cards with time, stale-data notice, shortcuts to *Report a symptom* and *Record weight*, recent updates | P1, P2, P6 |
| Trends | Small charts | Larger charts with readable time axes; missing readings shown as gaps; weight chart | P5 |
| Updates (was Notifications) | Research-worded messages | Plain-language headlines, relative times, read/unread | P4 |
| Report | One combined page | Hub with separate **symptom** and **weight** forms, validation, confirmation stating the information may not have been reviewed yet, and history | P3, P7 |
| Me (was Profile) | Hardware part names and research text inline | Profile, wearable status in plain words ("Heart recording (ECG)", "Blood oxygen", not component part numbers), research information behind *About this research* | P1 |

## 3. Scenario states (after)

| Scenario | Cardio Track | Heart Guard |
|----------|--------------|-------------|
| `elevated` (ECG 17, score above threshold) | High-priority card in the review queue; classification above the research threshold, marked experimental; top SHAP factors | "A recent heart recording was shared with your care team"; no score or threshold shown |
| `poor-signal` | Signal-quality indicator shows weak signal; ECG_SIGNAL_INSUFFICIENT alert | Wearable card shows Signal "Weak" with a guidance hint |
| `disconnect` | Wearable **Offline**, separate from API status | "Wearable not connected"; readings labelled "may not be current" |
| `restore` | Wearable online; readings fresh | "Wearable connected" |

## 4. Notes on fairness of comparison

- Both stages used the same seeded demonstration data and backend. Data values differ only where new telemetry arrived between captures.
- Cardio Track "after" captures were refreshed after the contrast fix described in the
  [accessibility assessment](phase14-accessibility-assessment.md) (primary buttons changed from teal-600 to teal-700).
- Page height is a proxy for scanning effort, not a usability measurement. No time-on-task or error-rate data were collected.
