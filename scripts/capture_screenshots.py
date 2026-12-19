"""Capture genuine demonstration screenshots from the running Cardio Track and Heart Guard apps.

Drives the real UIs against the live backend (no mocked data). The demo password is read from .env and never printed.
Usage: tmp/shotvenv/bin/python scripts/capture_screenshots.py <stage>
  stage = clinician-stable | clinician-elevated | clinician-lime | patient
"""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "documentation" / "evidence" / "phase13" / "screenshots"
CT = "http://localhost:8000"
HG = "http://localhost:3000"
API = "http://127.0.0.1:5001/api/v1"


def password() -> str:
    for line in (ROOT / ".env").read_text().splitlines():
        if line.startswith("CARDIOMON_DEMO_PASSWORD="):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    raise SystemExit("CARDIOMON_DEMO_PASSWORD missing from .env")


def api(method: str, path: str, token: str | None = None, body: dict | None = None) -> dict:
    req = urllib.request.Request(f"{API}{path}", data=json.dumps(body).encode() if body else None, method=method)  # noqa: S310
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=60) as res:  # noqa: S310 - fixed local API
        return json.loads(res.read())["data"]


def demo_patient() -> tuple[str, str]:
    token = api("POST", "/auth/login", body={"email": "clinician@cardiomonitoring.local", "password": password()})[
        "access_token"
    ]
    items = api("GET", "/patients", token)["items"]
    return token, next(p["patient_id"] for p in items if p.get("display_code") == "CMP-2026-0001")


def shot(page: Page, folder: str, name: str, selector: str | None = None) -> None:
    path = OUT / folder / f"{name}.png"
    path.parent.mkdir(parents=True, exist_ok=True)
    if selector:
        # Unstick the page header so it does not overlap element captures (presentation only).
        page.add_style_tag(content="header.sticky{position:static!important}")
        page.locator(selector).first.scroll_into_view_if_needed()
        page.locator(selector).first.screenshot(path=path)
    else:
        page.screenshot(path=path)
    print(f"saved {path.relative_to(ROOT)}")


def clinician_login(page: Page, capture: bool) -> None:
    page.goto(f"{CT}/login")
    if capture:
        shot(page, "cardio-track", "01-login")
    page.fill("#email", "clinician@cardiomonitoring.local")
    page.fill("#password", password())
    page.click("button[type=submit]")
    page.wait_for_url(f"{CT}/")


def patient_page(page: Page, pid: str) -> None:
    page.goto(f"{CT}/patients/{pid}")
    page.wait_for_function("!document.body.innerText.includes('Loading ECG')", timeout=20000)
    time.sleep(6)  # allow one full polling cycle so live tiles and charts render


def clinician_stable(page: Page) -> None:
    _, pid = demo_patient()
    clinician_login(page, capture=True)
    time.sleep(2)
    shot(page, "cardio-track", "02-overview")
    page.goto(f"{CT}/patients")
    shot(page, "cardio-track", "03-patient-management")
    patient_page(page, pid)
    shot(page, "cardio-track", "04-patient-monitoring")
    shot(page, "cardio-track", "05-ecg-waveform", "section:has(#ecg-heading)")
    shot(page, "cardio-track", "06-physiological-charts", "section:has(#history-heading)")
    shot(page, "cardio-track", "07-classification-below-threshold", "#ai")
    page.goto(f"{CT}/devices")
    shot(page, "cardio-track", "13-device-management")
    page.goto(f"{CT}/research")
    time.sleep(1)
    page.screenshot(path=OUT / "cardio-track" / "14-research-analytics.png", full_page=True)
    print("saved research (full page)")


def clinician_elevated(page: Page) -> None:
    token, pid = demo_patient()
    clinician_login(page, capture=False)
    patient_page(page, pid)
    shot(page, "cardio-track", "08-classification-above-threshold", "#ai")
    shot(page, "cardio-track", "09-shap-explanation", "#xai")
    lime_button = page.locator("form[action*='/lime'] button")
    if lime_button.count():
        lime_button.first.click()
        page.wait_for_load_state("load", timeout=120000)
        page.wait_for_function("document.body.innerText.includes('LIME local surrogate')", timeout=120000)
        time.sleep(2)
        shot(page, "cardio-track", "10-lime-comparison", "section:has(#xai-heading)")
    items = api("GET", "/alerts?status=open", token)["items"]
    alert = next(
        a for a in items if a["patient_id"] == pid and "ECG_SCORE_ABOVE_FROZEN_THRESHOLD" in json.dumps(a["details"])
    )
    alert_id = alert["id"]
    page.goto(f"{CT}/alerts?alert={alert_id}")
    shot(page, "cardio-track", "11-automatic-alert")
    page.locator(f"form[action$='/alerts/{alert_id}/acknowledge'] button").first.click()
    page.wait_for_load_state("load")
    page.fill("#notes", "Reviewed replayed PTB-XL ECG 17 during research demonstration; no clinical action.")
    page.locator(f"form[action$='/alerts/{alert_id}/resolve'] button").first.click()
    page.wait_for_load_state("load")
    page.goto(f"{CT}/alerts?alert={alert_id}")
    page.screenshot(path=OUT / "cardio-track" / "12-alert-history.png", full_page=True)
    print("saved alert history (full page)")
    page.goto(f"{CT}/explainability")
    shot(page, "cardio-track", "15-explainability-list")


def clinician_lime(page: Page) -> None:
    _, pid = demo_patient()
    clinician_login(page, capture=False)
    patient_page(page, pid)
    shot(page, "cardio-track", "08-classification-above-threshold", "#ai")
    shot(page, "cardio-track", "09-shap-explanation", "#xai")
    page.locator("form[action*='/lime'] button").first.click()
    page.wait_for_function("document.body.innerText.includes('LIME local surrogate')", timeout=120000)
    time.sleep(2)
    shot(page, "cardio-track", "10-lime-comparison", "section:has(#xai-heading)")


# ---------- Heart Guard (Flutter Web): use real pointer and keyboard events on semantics nodes ----------


def node_centre(page: Page, label: str) -> tuple[float, float]:
    box = page.evaluate(
        r"""(label) => {
            const all = [...document.querySelectorAll('flt-semantics, [role], input, textarea')]
              .filter(n => n.getBoundingClientRect().width > 0);
            const text = n => ((n.getAttribute('aria-label') || '') + ' ' + (n.textContent || '')).trim();
            const aria = n => (n.getAttribute('aria-label') || '').trim();
            let nodes = all.filter(n => aria(n) === label || (n.textContent || '').trim() === label);
            if (!nodes.length) {
              nodes = all.filter(n => text(n).split(/\s+/).includes(label) && text(n).length < label.length + 12);
            }
            const n = nodes.pop();
            if (!n) return null;
            const r = n.getBoundingClientRect();
            return [r.x + r.width / 2, r.y + r.height / 2];
        }""",
        label,
    )
    if not box:
        raise RuntimeError(f"semantics node {label!r} not found")
    return box[0], box[1]


def tap(page: Page, label: str, wait: float = 1.5) -> None:
    x, y = node_centre(page, label)
    page.mouse.click(x, y)
    time.sleep(wait)


def enable_semantics(page: Page) -> None:
    # The placeholder exists only until semantics is enabled; it is absent after the first activation.
    if page.locator("flt-semantics-placeholder").count():
        page.evaluate("document.querySelector('flt-semantics-placeholder').click()")
        time.sleep(1.5)


def scroll(page: Page, dy: int) -> None:
    page.mouse.move(195, 420)
    page.mouse.wheel(0, dy)
    time.sleep(1.2)


def patient(page: Page) -> None:
    page.goto(HG)
    page.wait_for_selector("flt-semantics-placeholder, flt-glass-pane", state="attached", timeout=60000)
    time.sleep(4)
    enable_semantics(page)
    shot(page, "heart-guard", "01-login")
    tap(page, "Email", 0.6)
    page.keyboard.type("patient@cardiomonitoring.local")
    tap(page, "Password", 0.6)
    page.keyboard.type(password())
    page.keyboard.press("Enter")
    time.sleep(6)
    enable_semantics(page)
    shot(page, "heart-guard", "02-home")
    scroll(page, 500)
    shot(page, "heart-guard", "03-physiological-readings")
    tap(page, "Trends", 3)
    shot(page, "heart-guard", "04-health-trends")
    scroll(page, 700)
    shot(page, "heart-guard", "05-weight-history")
    tap(page, "Updates", 3)
    shot(page, "heart-guard", "06-notifications")
    tap(page, "Report", 2)
    shot(page, "heart-guard", "07-symptom-reporting")
    scroll(page, 800)
    shot(page, "heart-guard", "08-weight-recording")
    tap(page, "Profile", 2)
    shot(page, "heart-guard", "09-profile")
    scroll(page, 600)
    shot(page, "heart-guard", "10-wearable-status")


def main() -> None:
    stage = sys.argv[1] if len(sys.argv) > 1 else ""
    if stage not in {"clinician-stable", "clinician-elevated", "clinician-lime", "patient"}:
        raise SystemExit(__doc__)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        if stage == "patient":
            ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2)
        else:
            ctx = browser.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=1.5)
        page = ctx.new_page()
        page.set_default_timeout(30000)
        {
            "clinician-stable": clinician_stable,
            "clinician-elevated": clinician_elevated,
            "clinician-lime": clinician_lime,
            "patient": patient,
        }[stage](page)
        browser.close()


if __name__ == "__main__":
    os.chdir(ROOT)
    main()
