# Phase 14 — Accessibility Assessment

> **Scope and honesty statement.** This is a developer self-assessment against selected WCAG 2.2 success criteria.
> **No formal accessibility audit was performed, and no testing with assistive-technology users took place.** No claim of WCAG
> conformance at any level is made. Screen-reader testing (VoiceOver, NVDA or TalkBack) was **not** performed.

## 1. Methods actually used (20 December 2026)

| Method | Tool | Applies to |
|--------|------|-----------|
| Contrast ratios computed from the design tokens (WCAG relative-luminance formula) | Python script, results below | Both |
| Keyboard-only navigation and semantics probe against the live app | Playwright + Chrome (`tmp/a11y_check.py`, `tmp/a11y_patient.py`; not committed) | Cardio Track |
| Flutter accessibility guidelines `androidTapTargetGuideline` (48×48 dp), `labeledTapTargetGuideline` and `textContrastGuideline` on all five tabs | `flutter test` widget test | Heart Guard |
| 200% text scale on a 360 px phone with no overflow exceptions (covers all tabs, because `IndexedStack` lays out every tab) | `flutter test` widget test | Heart Guard |
| Visual inspection of screenshots at 1440, 834, 390 and 360 px | Manual | Both |

## 2. Contrast (computed)

| Pair | Colours | Ratio | WCAG AA, normal text (4.5:1) |
|------|---------|-------|------------------------------|
| HG navy text on white | #0B1F3A / #FFFFFF | 16.52:1 | Pass |
| HG muted text on white | #475569 / #FFFFFF | 7.58:1 | Pass |
| HG muted text on surface | #475569 / #F6F8FA | 7.12:1 | Pass |
| HG white on teal button | #FFFFFF / #0F766E | 5.47:1 | Pass |
| HG green on green-soft chip | #15803D / #DCFCE7 | 4.57:1 | Pass (narrow margin) |
| HG amber on amber-soft chip | #B45309 / #FEF3C7 | 4.51:1 | Pass (narrow margin) |
| HG red on red-soft chip | #B91C1C / #FEE2E2 | 5.30:1 | Pass |
| HG research banner text | #78350F / #FEF3C7 | 8.15:1 | Pass |
| CT navy-900 on white | #0B1B33 / #FFFFFF | 17.23:1 | Pass |
| CT slate-600 body text | #475569 / #FFFFFF | 7.58:1 | Pass |
| CT sidebar text on navy-950 | #9FB3D1 / #071226 | 8.76:1 | Pass |
| CT white on active nav (navy-800) | #FFFFFF / #12284A | 14.70:1 | Pass |
| CT red-600 on white | #DC2626 / #FFFFFF | 4.83:1 | Pass |
| CT amber-800 on amber-50 | #92400E / #FFFBEB | 6.84:1 | Pass |
| **CT white on teal-600 (primary button, before fix)** | #FFFFFF / #0D9488 | **3.74:1** | **Fail → fixed** |
| CT white on teal-700 (primary button, after fix) | #FFFFFF / #0F766E | 5.47:1 | Pass |
| **CT slate-400 secondary text (before fix)** | #94A3B8 / #FFFFFF | about 2.56:1 | **Fail → fixed** |
| CT slate-500 secondary text (after fix) | #64748B / #FFFFFF | 4.76:1 | Pass |

Defects found and fixed in this assessment:
1. The Cardio Track primary button and the alert-workflow step badges used white on teal-600. They now use teal-700 (`resources/css/app.css`, `alerts/index.blade.php`).
2. Twenty-two uses of `text-slate-400` for informational text, such as "Unassigned", "Unavailable", artifact paths and empty-state text, were raised to `text-slate-500` (4.76:1).

Placeholders still use slate-400. Placeholders are not labels: every input has a visible `<label>`.

## 3. Keyboard and semantics results (Cardio Track, live)

| Check | Result |
|-------|--------|
| Login completed with keyboard only (Tab, typing, Enter) | Pass |
| First Tab after login reaches the **Skip to main content** link (`#main-content`) | Pass |
| Focus indicator | 3 px solid outline (teal on light surfaces; white on the navy sidebar) |
| Research tabs: `role="tab"` ×3; ArrowRight moves focus and sets `aria-selected="true"` | Pass |
| Patient record tabs: ×4; ArrowRight changes selection | Pass |
| `<details>` disclosures (SHAP, LIME, model metadata) open with Enter | Pass |
| Form controls without an accessible name on overview, patients, alerts, devices, research, explainability and patient pages | 0 found |
| `<img>` without `alt` | 0 found |
| Exactly one `<h1>` per page; `<html lang="en">`; `<main>` landmark | Pass on all 7 pages checked |
| Chart `<canvas>` elements have `aria-label` or `role` | 4–6 per patient page; 0 unlabelled |
| Live region for polled readings (`aria-live`) | Present (1 per patient page) |
| `prefers-reduced-motion` respected | CSS media query present; not tested with the OS setting enabled |

## 4. Heart Guard results

| Check | Result |
|-------|--------|
| Tap targets ≥ 48×48 (Android guideline) on Home, Trends, Updates, Report and Me | Pass (widget test) |
| Every tappable element has a semantic label | Pass (widget test, including the login screen) |
| Text contrast guideline on all five tabs | Pass (widget test) |
| 200% text scale at 360 px | No overflow (widget test) |
| Bottom navigation | Icon plus visible text label. The unread badge has `semanticsLabel` "N new" |
| Colour not the only cue | Status chips carry text labels ("Connected", "Weak", "Unavailable") |
| Flutter Web semantics | Enabled. The capture script uses `flt-semantics` to drive the app, so the semantics tree is populated |

## 5. Known gaps (not addressed)

- No screen-reader walkthrough; Chart.js and fl_chart graphs have text labels but no data-table alternative.
- Session timeout warnings are not announced (WCAG 2.2.1). Heart Guard sign-out on refresh is an existing deferred limitation.
- Amber and green chip contrast pass with very small margins (4.51 and 4.57).
- Native iOS and Android accessibility services (Dynamic Type, TalkBack) were not tested. Only Flutter Web and widget tests were used.
- No testing with older adults or people with visual, motor or cognitive impairments.
