"""Capture genuine before/after Phase 14 screenshots of Cardio Track and Heart Guard.

Drives the real running applications against the live Flask backend; nothing is mocked.
The demo password is read from .env and never printed.

Usage: tmp/shotvenv/bin/python scripts/capture_phase14.py <before|after> [clinician|patient|all]
       tmp/shotvenv/bin/python scripts/capture_phase14.py scenario <name>
         (captures both apps in whatever demo_control.sh scenario is currently active)
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

from capture_screenshots import HG, ROOT, api, demo_patient, enable_semantics, password, scroll, tap
from playwright.sync_api import Page, sync_playwright

CT = "http://localhost:8000"
CLINICIAN_VIEWPORTS = {"desktop-1440": (1440, 900), "tablet-834": (834, 1112)}
PATIENT_VIEWPORTS = {"mobile-390": (390, 844), "mobile-360": (360, 740), "tablet-834": (834, 1112)}
# Heart Guard bottom-navigation labels differ between the original and redesigned app.
PATIENT_TABS = {
    "before": ["Trends", "Updates", "Report", "Profile"],
    "after": ["Trends", "Updates", "Report", "Me"],
}


def out(stage: str, *parts: str) -> Path:
    path = ROOT / "documentation" / "evidence" / "phase14" / "screenshots" / stage / Path(*parts)
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def save(page: Page, path: Path, full: bool = True) -> None:
    page.screenshot(path=path, full_page=full)
    print(f"saved {path.relative_to(ROOT)}")


def clinician(page: Page, stage: str, vp: str) -> None:
    token, pid = demo_patient()
    page.goto(f"{CT}/login")
    save(page, out(stage, "cardio-track", vp, "01-login.png"))
    page.fill("#email", "clinician@cardiomonitoring.local")
    page.fill("#password", password())
    page.click("button[type=submit]")
    page.wait_for_url(f"{CT}/")
    time.sleep(1.5)
    save(page, out(stage, "cardio-track", vp, "02-overview.png"))
    page.goto(f"{CT}/patients")
    save(page, out(stage, "cardio-track", vp, "03-patients.png"))
    page.goto(f"{CT}/patients/{pid}")
    page.wait_for_function("!document.body.innerText.includes('Loading ECG')", timeout=20000)
    time.sleep(6)
    save(page, out(stage, "cardio-track", vp, "04-patient-detail.png"))
    if stage == "after":
        # Redesigned page: expand every research disclosure and walk the record tabs.
        page.evaluate("document.querySelectorAll('details.disclosure').forEach(d => d.open = true)")
        time.sleep(1.5)
        save(page, out(stage, "cardio-track", vp, "04b-patient-detail-expanded.png"))
        for tab in ("tab-reports", "tab-device", "tab-classifications"):
            page.click(f"#{tab}")
            time.sleep(1)
            page.locator("[role=tabpanel]:not([hidden])").last.screenshot(
                path=out(stage, "cardio-track", vp, f"04c-{tab}.png")
            )
    alerts = [a for a in api("GET", "/alerts", token)["items"] if a["patient_id"] == pid]
    page.goto(f"{CT}/alerts" + (f"?alert={alerts[0]['id']}" if alerts else ""))
    save(page, out(stage, "cardio-track", vp, "05-alerts.png"))
    page.goto(f"{CT}/devices")
    save(page, out(stage, "cardio-track", vp, "06-devices.png"))
    page.goto(f"{CT}/explainability")
    save(page, out(stage, "cardio-track", vp, "07-explainability.png"))
    page.goto(f"{CT}/research")
    time.sleep(1)
    save(page, out(stage, "cardio-track", vp, "08-research.png"))
    if stage == "after":
        for tab in ("explainability", "figures"):
            page.click(f"#tab-{tab}")
            time.sleep(2)
            save(page, out(stage, "cardio-track", vp, f"08-research-{tab}.png"))


def patient(page: Page, stage: str, vp: str) -> None:
    page.goto(HG)
    page.wait_for_selector("flt-semantics-placeholder, flt-glass-pane", state="attached", timeout=60000)
    time.sleep(4)
    enable_semantics(page)
    save(page, out(stage, "heart-guard", vp, "01-login.png"), full=False)
    tap(page, "Email", 0.6)
    page.keyboard.type("patient@cardiomonitoring.local")
    tap(page, "Password", 0.6)
    page.keyboard.type(password())
    page.keyboard.press("Enter")
    time.sleep(6)
    enable_semantics(page)
    save(page, out(stage, "heart-guard", vp, "02-home.png"), full=False)
    scroll(page, 600)
    save(page, out(stage, "heart-guard", vp, "03-home-scrolled.png"), full=False)
    for i, label in enumerate(PATIENT_TABS[stage], start=4):
        tap(page, label, 3)
        save(page, out(stage, "heart-guard", vp, f"{i:02d}-{label.lower()}.png"), full=False)
        scroll(page, 700)
        save(page, out(stage, "heart-guard", vp, f"{i:02d}-{label.lower()}-scrolled.png"), full=False)
        scroll(page, -3000)


def scenario(browser, name: str) -> None:
    token, pid = demo_patient()
    ctx = browser.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=1.25)
    page = ctx.new_page()
    page.set_default_timeout(30000)
    page.goto(f"{CT}/login")
    page.fill("#email", "clinician@cardiomonitoring.local")
    page.fill("#password", password())
    page.click("button[type=submit]")
    page.wait_for_url(f"{CT}/")
    time.sleep(1.5)
    save(page, out("after", "scenarios", name, "cardio-track-overview.png"), full=False)
    page.goto(f"{CT}/patients/{pid}")
    time.sleep(6)
    save(page, out("after", "scenarios", name, "cardio-track-patient.png"), full=False)
    ctx.close()
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2)
    page = ctx.new_page()
    page.set_default_timeout(30000)
    page.goto(HG)
    page.wait_for_selector("flt-semantics-placeholder, flt-glass-pane", state="attached", timeout=60000)
    time.sleep(4)
    enable_semantics(page)
    tap(page, "Email", 0.6)
    page.keyboard.type("patient@cardiomonitoring.local")
    tap(page, "Password", 0.6)
    page.keyboard.type(password())
    page.keyboard.press("Enter")
    time.sleep(6)
    enable_semantics(page)
    save(page, out("after", "scenarios", name, "heart-guard-home.png"), full=False)
    scroll(page, 600)
    save(page, out("after", "scenarios", name, "heart-guard-home-scrolled.png"), full=False)
    ctx.close()


def main() -> None:
    if len(sys.argv) == 3 and sys.argv[1] == "scenario":
        with sync_playwright() as p:
            browser = p.chromium.launch(channel="chrome", headless=True)
            scenario(browser, sys.argv[2])
            browser.close()
        return
    stage = sys.argv[1] if len(sys.argv) > 1 else ""
    which = sys.argv[2] if len(sys.argv) > 2 else "all"
    if stage not in PATIENT_TABS or which not in {"clinician", "patient", "all"}:
        raise SystemExit(__doc__)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        jobs = []
        if which in {"clinician", "all"}:
            jobs += [(clinician, vp, size, 1.25) for vp, size in CLINICIAN_VIEWPORTS.items()]
        if which in {"patient", "all"}:
            jobs += [(patient, vp, size, 2) for vp, size in PATIENT_VIEWPORTS.items()]
        for fn, vp, (w, h), scale in jobs:
            ctx = browser.new_context(viewport={"width": w, "height": h}, device_scale_factor=scale)
            page = ctx.new_page()
            page.set_default_timeout(30000)
            fn(page, stage, vp)
            ctx.close()
        browser.close()


if __name__ == "__main__":
    os.chdir(ROOT)
    sys.path.insert(0, str(ROOT / "scripts"))
    main()
