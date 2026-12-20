# Phase 14 Testing Report — Healthcare UI/UX Redesign

Date: 20 December 2026 · Environment: macOS, Python 3.11.18 (`.venv`), PHP/Laravel, Flutter (web), Chrome (headless via Playwright)  
Commits: `f0ee8be` (Cardio Track redesign); Heart Guard, accessibility fixes and evidence in the following Phase 14 commits (see `git log`)  
Rollback: tag `phase13-pre-phase14-checkpoint`

## 1. Scope

Presentation-layer changes to Cardio Track and Heart Guard. No changes to the Flask API, database schema, MQTT, RBAC,
frozen models, thresholds (wearable 0.15085023184503468) or alert policy. The pytest suite (298 tests, unchanged)
confirms that the backend behaviour is preserved.

## 2. Automated results (executed)

| Suite | Command | Result |
|-------|---------|--------|
| Full regression | `./scripts/run_tests.sh` | **11/11 checks passed** (20 Dec 2026, 11:43 +0530) |
| Python lint | `ruff check`, `ruff format --check` | Pass (after formatting `scripts/capture_phase14.py`, which had failed on the first run) |
| Backend and ML | pytest with coverage | **298 passed**, 60% branch coverage |
| Laravel | `pint --test`, `php artisan test` | Pass; **16 tests, 58 assertions** (14 before Phase 14) |
| Flutter | `flutter analyze` | No issues |
| Flutter | `flutter test` | **30 passed** (24 in Phase 12) |
| Flutter Web | `flutter build web --release --no-web-resources-cdn` | Built; served at :3000 (HTTP 200) |
| Integration | health, Cardio Track, Heart Guard assets, MQTT loopback | Pass (MQTT 10/10) |

New or changed tests in Phase 14:
- Laravel (2 added in Phase 14): review queue lists high-priority patients first; needs-review filter hides patients without review items. (The LIME-condition test came from Phase 13.) Existing tests for missing readings, no model result and required resolution notes still pass against the redesigned views.
- Flutter:
  - Null `device.id` / `latest_model_result.id` produce empty states, not a crash.
  - Old readings are labelled not current.
  - A backend-inactive device is not shown as connected.
  - No overflow at 200% text scale at 360 px.
  - Plain-language headline mapping.
  - No model names, scores, thresholds, "healthy" or "safe" on Home.
  - Separate symptom and weight flows with confirmations.
  - Tap-target, labelling and text-contrast guidelines on all five tabs.

## 3. Live scenario verification (actual backend, simulator and frozen model)

All scenarios were run with `./scripts/demo_control.sh <scenario>` and inspected in both applications. Screenshots are in
`documentation/evidence/phase14/screenshots/after/scenarios/`.

| Scenario | Cardio Track observed | Heart Guard observed |
|----------|----------------------|----------------------|
| `stable` (ECG 3, score 0.1391 < 0.1509) | Below the research threshold, marked experimental; medium symptom-review alert from the seeded report | Readings and connected wearable; no reassurance wording |
| `elevated` (ECG 17, score 0.2747 > 0.1509) | High-priority card first in the review queue; SHAP top factors; alert workflow | "Your recent heart recording was shared with your care team"; no score shown |
| `poor-signal` | Signal-quality indicator degraded; ECG insufficient for interpretation | Signal "Weak" with guidance |
| `disconnect` | Wearable Offline; API still connected (shown separately) | "Wearable not connected"; readings "may not be current" |
| `restore` | Wearable online; fresh readings | "Wearable connected" |

Viewports captured: Cardio Track at 1440 and 834 px; Heart Guard at 390, 360 and 834 px.

## 4. Defects found and fixed during Phase 14

| # | Defect | Found by | Fix |
|---|--------|----------|-----|
| D1 | Heart Guard could crash when the monitoring API returned `device` or `latest_model_result` objects with null ids | Code review and widget test | Null-safe parsing and empty states |
| D2 | Profile sensor list overflowed horizontally at 200% text scale | 200% text-scale widget test | Status moved from `trailing` to `subtitle` |
| D3 | Heart Guard showed "Wearable connected" during `disconnect` while Cardio Track showed Offline | Live scenario capture | `device.status == 'inactive'` treated as not connected; regression test added |
| D4 | On an 834 px tablet the 4-column vitals grid wrapped "Temperatur e" | Tablet screenshot review | 4 columns only when width ≥ 760 × text scale |
| D5 | Cardio Track primary buttons: white on teal-600 = 3.74:1 (below 4.5:1) | Contrast computation | Changed to teal-700 (5.47:1) |
| D6 | Cardio Track secondary text in slate-400 ≈ 2.56:1 | Contrast computation | Raised to slate-500 (4.76:1) in 22 places |
| D7 | `ruff` line-length and format failure in the new capture script | Regression suite | `ruff format` |

## 5. Accessibility and keyboard

See [phase14-accessibility-assessment.md](../design/phase14-accessibility-assessment.md). In summary:
- Keyboard-only login works. The skip link is the first focus stop, with a 3 px focus outline.
- ARIA tabs respond to arrow keys, and disclosures open with Enter.
- No unlabelled controls or images without `alt` were found on 7 pages. All chart canvases are labelled.
- Flutter tap-target, labelling and contrast guidelines pass.

**This is not a formal audit or a WCAG conformance claim.**

## 6. Not verified

- No usability testing with real clinicians or patients. No SUS, timing or satisfaction data exist.
- No screen-reader testing. Native iOS/Android were not built or tested in Phase 14.
- Heart Guard signs out on browser refresh (deferred by design: the token is kept in memory only).
- The prediction timestamp is not exposed by the monitoring API, so the UI shows the reading time instead.
- Physical wearable hardware not tested; all live data came from the simulator and real PTB-XL replay.
