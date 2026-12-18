# Development Log

This log records what was done in Phase 1, in what order, which problems occurred, their causes, the fixes applied and how each fix was verified. It is the narrative companion to the [Phase 1 testing report](../testing/phase1-testing-report.md) and the [technical decision records](../architecture/technical-decision-records.md) (TDR).

**Authorship and integrity.** Phase 1 was carried out in the project workspace by the student with the GitHub Copilot coding agent, which executed the terminal commands and file edits under the student's direction. Every outcome below is actual command output captured at the time. Appendix A lists each command and its result in execution order. "Step N" references in this log and the testing report point to that appendix. First-person remarks in Appendix A ("my shell syntax") refer to the agent. Nothing here is a projected or simulated result.

## 1. Timeline (verified timestamps only)

All times are local (+0530). Times are shown only where a file or log records them. Other work is ordered by step number.

| Date and time | Event | Timestamp source |
|---|---|---|
| 2026-12-17 22:06 | Development session started; environment inspection (steps 1–7) | Session state files |
| 2026-12-17 22:29:21 – 22:36:05 | PTB-XL metadata download, checksums verified (step 10) | `datasets/metadata/ptbxl_provenance.json`, run 0 |
| 2026-12-17 22:36:46 → 2026-12-18 00:43:16 | PTB-XL records100 download, detached and resumable (step 32) | Provenance, run 1 |
| 2026-12-17 22:37 | Python 3.11 `.venv` created (step 13) | `.venv/pyvenv.cfg` |
| 2026-12-17 22:50:15 | Mosquitto 2.1.4 first started on 127.0.0.1:1883 (step 15) | `logs/mqtt.log` |
| 2026-12-18 08:39:43 | Flask backend first started on :5001 (step 41) | `logs/backend.log` |
| 2026-12-18 08:45:08 | Cardio Track first served on :8000 (step 51) | `logs/dashboard.log` |
| 2026-12-18 08:56:34 | Heart Guard web build first served on :3000 (step 63) | `logs/heart_guard_web.log` |
| 2026-12-18 08:59:26 | Native iOS build attempt; blocker captured (step 60) | `heart_guard_ios_build_blocker.txt` |
| 2026-12-18 09:04:03 | Python environment verification: 27/27 imports, 6/6 smoke checks | `python_env_verification.json` |
| 2026-12-18 09:08:33 | Environment report generated (step 70) | `environment_report.md` |
| 2026-12-18 09:11:37 | Full SHA-256 verification of PTB-XL (step 75) | `ptbxl_verification_report.json` |
| 2026-12-18 09:11:45 – 09:11:50 | Resume and skip rerun of the metadata download (step 76) | Provenance, run 2 |
| 2026-12-18 09:14:34 | Full stop and restart of all services (steps 80–82) | `logs/mqtt.log` |
| 2026-12-18 09:28:39 | Network exposure check (step 89) | `network_exposure.txt` |
| 2026-12-18 09:39:37 | Full test run: 11/11 checks passed (step 94) | Step 94 output (superseded in `run_tests_output.txt` by step 107) |
| 2026-12-18 09:56:57 | Python dependency audit: 0 known vulnerabilities in 165 packages (step 101) | `pip_audit.txt` |
| 2026-12-18 10:08:19 | Git ignore-rule check: 26/26 paths ignored (step 103) | `git_ignore_check.txt` |
| 2026-12-18 10:10:45 | Initial local Git commit `bbb9eef` with 236 files; no remote (step 105) | `git log` |
| 2026-12-18 10:12:33 | Final Heart Guard release web build (0.1.0+1) served on :3000 (step 106) | `logs/heart_guard_web.log` |
| 2026-12-18 10:16:14 | UI network check: no third-party requests from either application (step 106) | `ui_network_check.txt` |
| 2026-12-18 10:17:25 | Final full test run: 11/11 checks passed (step 107) | `run_tests_output.txt` |

## 2. Log entries

### DL-01 Environment inspection (steps 1–5)
- **Findings.** macOS 26.6.1 on Apple M2 (arm64), 16 GB RAM, 75 GiB free.
  - Present: Homebrew 7.0.18 (no packages yet), git, Node 24, Xcode 27.2, Arduino IDE 2.3.11.
  - Missing: Python 3.11, PHP, Composer, Flutter/Dart, Mosquitto and CocoaPods.
- **Decision.** `sudo -n true` requires a password, so no privileged step is run by the agent. Every such step is printed for the student to run instead (TDR-020).
- **Decision.** Port 5000 is held by macOS ControlCenter (AirPlay Receiver), so the backend uses **5001** (TDR-008).

### DL-02 Toolchain installation (steps 8, 31)
- **Action.** Installed `python@3.11`, `php`, `composer`, `mosquitto`, `cocoapods` and the `flutter` cask with Homebrew. These are user-space installs that need no `sudo`.
- **Observation.** The network was slow: about 210 KB/s aggregate, and about 28 KB/s per S3 connection while Homebrew was downloading (step 7). To avoid blocking on the toolchain, the PTB-XL download was started in parallel using the standard library only, under the system Python 3.9.6 (DL-03).

### DL-03 PTB-XL acquisition (steps 6, 9–12, 32, 33, 73–76, 79, 88)
- **Finding.** `physionet.org` answers with HTTP 302 to the AWS Open Data mirror (`physionet-open.s3.amazonaws.com`), and Range requests are supported (step 6).
- **Design.** The downloader (`ml_engine/data/`) works as follows:
  - It is stdlib-only and Python 3.9-compatible.
  - It accepts HTTPS only, from an allow-list of hosts.
  - It verifies the SHA-256 of every file against the official `SHA256SUMS.txt`.
  - Files are written atomically through `.part` files.
  - It skips files that are already verified.
  - It retries with backoff but never retries permanent errors.
  - It never selects 500 Hz files.
  - It records provenance (TDR-011, TDR-014).
- **Result.** Metadata was downloaded and verified in 6.7 min. records100 completed with **0 failures** (536.3 MB, 126.5 min). The full verification found 43,605/43,605 files present with **0 checksum mismatches**, and **0 patients spanning folds** (steps 33, 75).
- **Rerun.** Rerunning the download fetched 0 files and found 7 already present and verified, which demonstrates resume and skip (step 76). Invalid arguments exit 1 with a clear message (step 73).
- **API currency.** Documentation was moved from `wfdb.rdsamp` to `wfdb.read_record`. A real record was read with `DeprecationWarning` treated as an error: shape (1000, 12) at 100 Hz, with no warning (steps 79, 88; TDR-018).

### DL-04 Python environment (steps 13, 26–30)
- **Action.** Created `.venv` with Python 3.11.18 and installed the direct requirements. This took **44 min 55 s** because of the slow network. `pip check` reported no broken requirements.
- **Issue D-01.** `import xgboost` failed with `Library not loaded: @rpath/libomp.dylib`.
  - **Cause:** XGBoost wheels for macOS need the OpenMP runtime, which macOS does not ship.
  - **Fix:** `brew install libomp` (keg-only, no sudo, 5.7 s).
  - **Verified:** XGBoost 3.2.0 reports `USE_OPENMP=True`, and fit/predict works on synthetic smoke data (labelled as not a research result).
- **Reproducibility.** `requirements-lock.txt` pins the 165 installed packages (TDR-002).

### DL-05 MQTT broker (steps 14–18, 22–24, 68)
- **Action.** Configured Mosquitto for development with a listener on **127.0.0.1:1883 only** and anonymous access *on loopback only*. Also created a TLS and password device template for the future ESP32 connection (TDR-004).
- **Issue D-02.** The first CLI publish-subscribe attempt failed.
  - **Cause:** an error in the agent's command. `&` backgrounded the whole `&&` chain, so the topic variable was unset in the foreground shell. The broker was not at fault.
  - **Fix:** separated the statements.
  - **Verified:** exact topic and payload received (step 16). The broker is not reachable from the LAN address (step 17).
- **Template validation.** The device template was rendered in `/tmp` with throwaway certificates and validated with `mosquitto --test-config`. Mosquitto warned that the password file group must be `staff` on macOS, which is documented. The temporary files were deleted (step 23).
- **Result.** Scripted test: **20/20** messages in order at QoS 1. Loopback latency was min 0.12 / median 0.153 / max 0.197 ms. This is loopback only and is not an end-to-end device latency (step 68).

### DL-06 Cardio Track (Laravel) foundation (steps 19–21, 25, 34, 48, 77, 91)
- **Action.**
  - Created `BackendApiClient`, the layout and a system-status page that shows live backend health and a Chart.js latency chart.
  - Removed the boilerplate welcome page and feature test.
  - Removed the external font CDN, so the page makes no third-party runtime requests (TDR-019). A Chrome network log later confirmed this: 4 requests, all to `127.0.0.1:8000` (step 106).
- **Verified.**
  - PHPUnit: 5 tests and 19 assertions, which are 4 project feature tests plus the unmodified scaffold `ExampleTest`.
  - Pint passes.
  - Vite build: `app.css` 16.91 kB, `app.js` 160.47 kB.
  - `npm audit` and `composer audit` found 0 vulnerabilities.

### DL-07 Python test-suite hygiene (steps 35–39)
- **Issue D-03.** pytest passed but emitted a `PytestUnhandledThreadExceptionWarning`.
  - **Cause:** the retained-message test cleared the retained topic while its subscriber was still connected, so the paho callback thread parsed an empty payload.
  - **Fix:** disconnect the subscriber first and ignore empty payloads.
  - **Prevention:** unraisable and thread exceptions are now treated as errors in `pyproject.toml`.
  - **Verified:** 55 passed, 0 warnings.
- **Issue D-05.** ruff reported S110 (`try`/`except`/`pass`), S311 (non-cryptographic random) and E501.
  - **Fix:**
    - S110: replaced with `contextlib.suppress(OSError)`.
    - S311: justified as retry jitter.
    - E501: wrapped the line.
  - **Verified:** all checks pass. The `ml_engine/data` code still runs under Python 3.9.
- **Issue D-04.** `paho.mqtt.client` has no `__version__`.
  - **Fix:** use `importlib.metadata.version("paho-mqtt")`.

### DL-08 Secrets (steps 40, 72)
- `scripts/create_env.py` generates 64-character random `SECRET_KEY` and `JWT_SECRET_KEY` values, writes `.env` with mode **0600**, and keeps existing secrets on rerun.
- **Issue D-14.** The Laravel scaffold created `cardio-track/.env` with mode 0644. `install_dependencies.sh` now applies `chmod 600`, and the rerun was verified idempotent (TDR-021).

### DL-09 Backend: CORS defect (steps 41, 42, 46)
- **Issue D-07.** `Access-Control-Allow-Origin` was sent even on requests without an `Origin` header.
  - **Cause:** the flask-cors default `always_send=True`.
  - **Fix:** `always_send=False` (TDR-010).
  - **Negative control:** the new test failed without the fix (1 failed) and passed with it (11 passed).
  - **Live check:** no header without `Origin`; the configured origin is echoed; `attacker.example` is refused.

### DL-10 Backend: 35-second start-up stall (steps 43–46)
- **Issue D-06.** `start_backend.sh` reported success, but `curl` to :5001 timed out. The log showed a 35 s gap before "Running on".
- **Diagnosis.** `socket.getfqdn("127.0.0.1")` took **35.006 s** (reverse DNS). `http.server.HTTPServer.server_bind()` calls it after binding and before listening. The readiness loop also counted iterations rather than wall-clock time.
- **Fix.**
  - `backend/devserver.py` provides `LocalDevServer`, which skips `getfqdn`.
  - The readiness helpers in `scripts/lib/common.sh` use wall-clock deadlines (`SECONDS`) (TDR-009).
- **Verified.** Regression test negative control: 1 failed without the fix, 1 passed with it. The backend is healthy within 1 s.

### DL-11 Automation scripts (steps 47, 69–72, 80–82)
- **Issue D-13.** While writing the scripts, a `PIPESTATUS` check inside `$(...)` was found unable to detect missing commands. It was replaced with `command -v` before first use.
- **Verified.**
  - Selective stop works, and unknown services are rejected (step 47).
  - `install_dependencies.sh` rerun: exit 0 in 8 s with no changes (step 72).
  - `stop_all.sh` → `start_all.sh` → integration 4/4 (steps 80–82).
- **Tooling.** VS Code tasks and launch configurations were added (step 69). `verify_environment.sh` reports 4 warnings, all listed among the blockers in §3 (step 70).

### DL-12 Dashboard visual verification (steps 51–54)
- **Chart.js check.** The Chart.js canvas painted **151,854 pixels** (step 52). The in-app browser screenshot tool returned blank, so evidence was captured with headless Chrome.
- **Issue D-08.** In the screenshot review, long values wrapped poorly and the single-column grid overflowed because of the grid track `min-content` sizing. Headless Chrome's minimum viewport is 500 px, so a 390 px capture is not possible.
  - **Fix:** stacked label/value pairs, `break-all` for IDs, `shrink-0` labels, a wrapping header and a table wrapper.
  - **Verified:** the layout fits at 500 px and on desktop, and PHPUnit still passes.

### DL-13 Heart Guard (Flutter) foundation (steps 49, 50, 55, 56, 61–65, 87)
- **Setup.** Created with `--org lk.apiit.cb012526`, giving bundle ID `lk.apiit.cb012526.heartGuard`. Added `http`, `provider`, `fl_chart` and `intl`.
- **Issue D-09.** `flutter analyze` reported 8 errors because a referenced test fixture file did not exist, plus 2 infos. Added `test/support/health_fixtures.dart` and fixed the infos, giving "No issues found!".
- **Issue D-11.** The default web build loaded CanvasKit from the `www.gstatic.com` CDN.
  - **Fix:** `--no-web-resources-cdn`, which serves CanvasKit and the fallback font locally.
  - **Verified:** rendering is identical with external DNS blocked (TDR-016).
- **Issue D-12.** Chart axis labels were non-round (1.92, 0.26). An `AxisScale` helper with 4 unit tests now produces round ticks.
- **Behaviour protection (step 87).** Added a controller test proving that a stale "healthy" report is cleared when a later refresh fails (TDR-017). This protects existing behaviour and was not a defect. Negative control: removing `_health = null;` makes the test fail. Flutter now has 15 tests.

### DL-14 Native iOS blocker (steps 3, 57–60)
- **Issue D-10.** `flutter build ios --simulator` fails because `xcodebuild` cannot load `IDESimulatorFoundation`.
  - **Cause:** Xcode first-launch tasks are pending (exit 69), and `CoreSimulator.framework` and any iOS simulator runtime are missing.
- **Status.** **Blocked; this needs administrator rights.** The student must run `sudo xcodebuild -runFirstLaunch` and then `xcodebuild -downloadPlatform iOS`. Until then, Flutter Web on :3000 is the verified fallback.

### DL-15 Coverage and test totals (steps 66, 67, 78, 94, 107)
- **Final run.** pytest 57 passed with 62% branch coverage. Backend modules are mostly 90–100%. The data-acquisition CLI has lower coverage; its paths ran against real infrastructure but have no unit tests, so this is a Phase 2 action.
- **Full runner.** 11/11 checks in 21 s (step 78), in 22 s (step 94) and in the final run at 10:17:25 (step 107; per-check durations total 26 s). Test counts and coverage were identical in steps 94 and 107.

### DL-16 Documentation with claim verification (steps 83–86, 89–93, 96, 97)
- **Approach.** Every factual statement in the documentation was cross-checked against code, test names or this log before saving. Corrections made include:
  - the data-contract cross-reference §13 → §16 (step 83);
  - six TDR wording corrections (step 90);
  - 28 RTM corrections and 8 limitations wording fixes (step 96);
  - testing-report corrections, including disclosing that one of the five PHPUnit tests is the Laravel scaffold test (step 97).
- **Mermaid validation.** Diagrams are checked by a temporary validator using Mermaid 11.17.2 in headless Chrome, which was confirmed by a negative control to detect broken diagrams (step 85).
- **Security evidence.** Network exposure: all four services bind to 127.0.0.1 only (step 89). The Composer and npm audits are clean (step 91). Werkzeug's default password hash is scrypt, which is planned for Phase 2 authentication (step 92).
- **Dataset facts.** Descriptive PTB-XL metadata facts were computed for the limitations document without any modelling (step 93).

### DL-17 Final documentation, audits and housekeeping (steps 98–102)
- **Guides and indexes (steps 98, 100, 102).** Added:
  - the installation guide, documentation index, root README, changelog and project status report;
  - READMEs for Cardio Track, Heart Guard, wearable, datasets, results and database notes.

  The Cardio Track and Heart Guard READMEs replaced the generic scaffold READMEs. Statements were checked against code and earlier log steps before saving. Two corrections came out of this:
  - The architecture deployment view understated the network check: all four ports were tested from the LAN address, not only the broker's (step 89).
  - The Heart Guard version was aligned with the project version (`0.1.0+1`).
- **Laravel Boost not installed (step 100).** The Laravel installer generated `cardio-track/AGENTS.md` and `CLAUDE.md`, which recommend installing `laravel/boost`. The files are kept unmodified, and the package is deliberately not installed (TDR-023).
- **FileVault (step 99).** `fdesetup status` reports FileVault **Off**. This is acceptable for the public PTB-XL data, but it is recorded as a user action before any identifiable data is stored.
- **Python dependency audit (step 101).** `pip-audit` 2.10.1 ran from a throwaway environment, deleted afterwards, so the project `.venv` was untouched. It audited all 165 pinned packages in `requirements-lock.txt` and found 0 known vulnerabilities, with 0 packages skipped ([`pip_audit.txt`](phase1/pip_audit.txt)).

### DL-18 Git repository (steps 103–105)
- **Set-up (step 103).** `git init -b main` with Git 2.56.1. There was no global Git identity, so the name and e-mail were set in the **repository-local** configuration only. The e-mail is the GitHub no-reply address for the student's account, which keeps a personal address out of the history. There are no nested repositories from the Laravel or Flutter templates. **No remote is configured, and nothing has been pushed.**
- **Ignore rules (step 103).** `git check-ignore -v -n` was run on 26 sensitive or generated paths and **all 26 are ignored** by the intended rule ([`git_ignore_check.txt`](phase1/git_ignore_check.txt)). The paths cover:
  - secrets;
  - raw and processed data and databases;
  - model artefacts;
  - dependencies and build output;
  - runtime files and caches.

  A supplementary pattern check of the 5 credential paths named in TDR-021 (MQTT password, keys, certificates and ACL; firmware `secrets.h`) found **5/5 ignored**.
- **Staged-content review (step 104).**
  - 235 files were staged and reviewed. The ignore-check evidence file was then added, so the commit contains 236 files.
  - The binary files are only the 3 evidence screenshots and the Flutter template's icons and launch images.
  - Scans of the staged content found no secret values, private keys, tokens, home-directory paths, user or computer names, or private LAN addresses.
  - The `.env.example` files contain only placeholders. The backend refuses placeholder secrets in production (TDR-021).
- **Commit (step 105).** The initial commit is `bbb9eef35fc955d5b8763ecffdbefd567417413a` on `main` (18 December 2026, 10:10:45 +0530), "Phase 1: foundation and environment setup", with 236 files. Afterwards the working tree was clean and no remote existed. The commit that records this hash also contains this entry.

### DL-19 Final verification and UI network check (steps 106, 107)
- **Rebuild (step 106).**
  - After the step-100 version change, the web app was rebuilt in release mode with `scripts/start_heart_guard_web.sh --rebuild --background` (26.6 s).
  - `version.json` now reports 0.1.0, build 1, and the screen showed live backend health.
- **Network check (step 106).** Headless Chrome 159 loaded each application once with a network log, and requests were grouped by network isolation key ([`ui_network_check.txt`](phase1/ui_network_check.txt)).
  - Heart Guard made 13 requests, all to `localhost:3000` or the backend on `127.0.0.1:5001`.
  - Cardio Track made 4 requests, all to `127.0.0.1:8000`.
  - Neither application made a third-party request. Chrome's own background requests (Google services, WPAD) appeared identically for both pages and are excluded.
- **Finding: wording corrected.** The Flutter engine bundles only the Roboto font with `--no-web-resources-cdn`. It keeps its default Google Fonts fallback URL for glyphs Roboto lacks, such as emoji and non-Latin scripts. The current screens do not trigger it.
  - The earlier unqualified claim "no third-party requests" was therefore made precise in TDR-016, the Heart Guard README and `start_heart_guard_web.sh`.
  - Later screens must avoid such glyphs or host the fallback fonts locally.
- **Final test run (step 107).** `scripts/run_tests.sh` passed **11/11** at 10:17:25 with all four services running ([`run_tests_output.txt`](phase1/run_tests_output.txt)). It ran 57 pytest tests (62% branch coverage), 5 PHPUnit tests and 15 Flutter tests. MQTT delivered 10/10 messages in order.

## 3. Open blockers and user actions

| Blocker | Impact | Action required |
|---|---|---|
| Xcode first launch and iOS platform not installed | Native iOS build and simulator run blocked | Student runs `sudo xcodebuild -runFirstLaunch` then `xcodebuild -downloadPlatform iOS` |
| ESP32 Arduino core not installed | Firmware cannot be compiled yet (firmware is out of Phase 1 scope) | Install the `esp32:esp32` core when firmware work starts |
| `/opt/homebrew/sbin` not on the login `PATH` | `mosquitto` is not found in a fresh terminal (the project scripts add it automatically) | Optional: add it to the shell profile |
| National Hospital Kandy data | Pending approval; not assumed anywhere | Await access and ethics approval |
| FileVault (full-disk encryption) is Off | Acceptable for public PTB-XL data; not acceptable for identifiable data | Student enables FileVault before any identifiable data is stored (step 99) |
| No Git remote configured | The code has no off-machine backup | Student decides whether to create a **private** remote. Nothing is pushed without explicit approval (step 105). |

## Appendix A: Command and outcome log

Exported from the agent's command log in the order outcomes were recorded. Step numbers were assigned when each outcome was logged, so a few steps (for example step 33, the full records100 verification, which ran after the download finished) are not in strict chronological order. Home-directory paths are replaced with `~` and the private LAN address is redacted. Two entries were tidied in the command log before this export. Step 95 was given its missing area label. Step 104 now says "home-directory paths" instead of the literal path prefix it scanned for, so the log does not contain that pattern itself. No outcome was changed.

| Step | Area | Command or action | Outcome |
|---|---|---|---|
| 1 | env | sw_vers; uname -m; sysctl hw.memsize; df -h | macOS 26.6.1 (25G76), arm64 Apple M2, 16 GB RAM, 8 cores, 75 GiB free of 228 GiB |
| 2 | env | command -v <tools>; <tool> --version | Found: brew 7.0.18 (no packages), git 2.56.1 (Copilot-bundled; CLT git 2.50.1; Xcode git 2.54.0), python3 3.9.6 (CLT), node v24.23.0, npm 11.21.3, ruby 2.6.10 (system), Xcode 27.2 (27B52), CLT 26.6, Arduino IDE 2.3.11 with bundled arduino-cli 1.6.0 (arduino:avr 1.8.8 only). Missing: python3.11, php, composer, flutter, dart, mosquitto, cocoapods, java runtime |
| 3 | env | xcodebuild -checkFirstLaunchStatus; xcrun simctl list | exit 69 = first-launch tasks pending; CoreSimulator.framework missing -> simctl fails; no iOS simulator runtime installed; Xcode license accepted (27.2) |
| 4 | env | sudo -n true | password required -> privileged steps must be run by the user |
| 5 | env | lsof -iTCP:<port> -sTCP:LISTEN | 1883, 3000, 5001, 8000 free; 5000 used by macOS ControlCenter (AirPlay Receiver) |
| 6 | dataset | curl -I physionet.org/files/ptb-xl/1.0.3/... | HTTP 302 to https://physionet-open.s3.amazonaws.com/ptb-xl/1.0.3/... (AWS Open Data mirror); Range requests supported (206) |
| 7 | network | curl speed tests; brew cache growth | ~210 KB/s aggregate; ~28 KB/s per single S3 connection while brew downloading |
| 8 | brew | HOMEBREW_NO_AUTO_UPDATE=1 brew install python@3.11 php composer mosquitto cocoapods; brew install --cask flutter | started (async) |
| 9 | dataset | python3 -m ml_engine.data.ptbxl download --scope metadata --workers 4 | started (system Python 3.9.6, stdlib only) |
| 10 |  | python3 -m ml_engine.data.ptbxl download --scope metadata | OK: 7 files downloaded + SHA256SUMS.txt; checksums verified; 6.7 min |
| 11 |  | python3 -m ml_engine.data.ptbxl verify --scope metadata | PASSED: 21799 records, 21799 unique ecg_id, 18869 patients, 0 patients spanning folds, 71 SCP statements |
| 12 |  | python3 -m ml_engine.data.ptbxl download --scope records100 --workers 4 (detached, log logs/ptbxl_records100_download.log) | RUNNING: ~4.7 files/s, ETA ~150 min at start |
| 13 |  | /opt/homebrew/bin/python3.11 -m venv .venv; pip install --upgrade pip setuptools wheel | OK: Python 3.11.18, pip 26.3.1 |
| 14 |  | mosquitto --test-config -c infrastructure/mqtt/mosquitto.dev.conf | OK: Configuration file is OK |
| 15 |  | scripts/start_mqtt.sh --background | OK: mosquitto 2.1.4 PID 58933 listening 127.0.0.1:1883 only |
| 16 |  | mosquitto_sub -C 1 -q 1 + mosquitto_pub -q 1 on cardiomon/v1/system/test/cli-<ts> | PASS: exact topic+payload received; pub exit 0, sub exit 0 |
| 17 |  | nc -z <LAN IP> 1883 | Not reachable from LAN IP (loopback-only confirmed) |
| 18 |  | first CLI pubsub attempt | FAILED due to my shell syntax (& backgrounded the && chain so TOPIC unset); fixed by separating statements |
| 19 | laravel | php artisan test (after BackendApiClient, layout, routes, TestCase preventStrayRequests+withoutVite) | PASSED: 5 tests, 5 passed, 19 assertions, 130 ms (4 SystemStatusTest + skeleton Unit ExampleTest) |
| 20 | laravel | Removed boilerplate tests/Feature/ExampleTest.php and resources/views/welcome.blade.php; removed bunny fonts from vite.config.js; system font stack in app.css | done |
| 21 | laravel | .env/.env.example: APP_NAME="Cardio Track", APP_URL=http://127.0.0.1:8000, CARDIOMON_API_BASE_URL, CARDIOMON_API_TIMEOUT_SECONDS | done |
| 22 | mqtt | mosquitto --test-config -c infrastructure/mqtt/mosquitto.dev.conf (from project root) | Configuration file is OK |
| 23 | mqtt | Template validation: mosquitto.device.conf.example rendered in /tmp with throwaway CA/broker cert (openssl), mosquitto_passwd users cardiomon-backend + cm-esp32-a1b2c3, acl.example | Configuration file is OK, exit 0; temp dir deleted. Note: mosquitto warns password/db file group must be staff (macOS /tmp is wheel) - document chmod/ownership |
| 24 | mqtt | Fixed device template persistence_location trailing slash; dev conf comment log path logs/mqtt.log | done |
| 25 | laravel | npm install && npm install --save chart.js@^4 && npm audit --omit=dev | added 97 packages in 13m; chart.js added 2 packages in 54s; npm audit: found 0 vulnerabilities; NPM_EXIT=0 |
| 26 | python | .venv/bin/pip install -r (direct deps) — 44m55s wall time (slow network) | PIP_EXIT=0; numpy 2.4.6, pandas 3.1.2, scipy 1.17.1, scikit-learn 1.9.1, xgboost 3.2.0, imbalanced-learn 0.14.2, wfdb 6.3.0, neurokit2 0.3.0, shap 0.51.0, lime 0.2.0.1, flask 3.1.3, paho-mqtt 2.2.0, pydantic 2.14.4, pytest 9.2.0, ruff 0.17.8 |
| 27 | python | .venv/bin/python -m pip check | No broken requirements found (exit 0) |
| 28 | python | import all 27 required modules | 26 OK; xgboost FAILED: libxgboost.dylib could not be loaded - Library not loaded: @rpath/libomp.dylib (OpenMP runtime missing) |
| 29 | python | brew install libomp (keg-only, no sudo) - 5.7 s | LIBOMP_EXIT=0; /opt/homebrew/opt/libomp/lib/libomp.dylib present |
| 30 | python | xgboost re-test: import + XGBClassifier fit on synthetic smoke data | xgboost 3.2.0, USE_OPENMP=True, fit/predict_proba OK (synthetic smoke test only, not a research result) |
| 31 | brew | brew install --cask flutter | FLUTTER_EXIT=0; Flutter at /opt/homebrew/bin/flutter; Dart SDK 3.14.0 (stable) |
| 32 | dataset | python -m ml_engine.data.ptbxl download --scope records100 (detached, resumable) | Outcome: complete \| downloaded=43598 verified-existing=7 failed=0 \| 536.3 MB \| elapsed 126.5 min |
| 33 | dataset | .venv/bin/python -m ml_engine.data.ptbxl verify --scope records100 (SHA-256 every file) | PASSED in 7.4 s: 43605/43605 files present, 0 missing, 0 checksum mismatches; 21799 records, 18869 patients, 0 patients spanning folds; records100 43598 files |
| 34 | laravel | cardio-track: created app/Services/BackendApiClient.php, resources/views/layouts/app.blade.php | done |
| 35 | python | .venv/bin/python -m pytest -q (first run) | 55 passed, 1 warning in 6.56s. Warning = PytestUnhandledThreadExceptionWarning: JSONDecodeError in paho thread (retained-status test cleanup published empty retained payload while subscriber still connected) |
| 36 | python | Fix: test_mqtt_pubsub.py disconnect subscriber before clearing retained msg, ignore empty payloads; moved test topics to cardiomon/v1/system/test/; pyproject filterwarnings error::PytestUnhandledThreadExceptionWarning | pytest: 55 passed in 6.41s, 0 warnings |
| 37 | python | .venv/bin/ruff check . | 3 findings: S110 try-except-pass (downloader.py:156), S311 random jitter (downloader.py:277), E501 (mqtt_pubsub_test.py:115). Fixed: contextlib.suppress(OSError), justified noqa S311, wrapped line. Re-run: All checks passed! |
| 38 | python | .venv/bin/ruff format . | 3 files reformatted, 34 unchanged; ruff format --check: 37 files already formatted; ml_engine/data py3.9 syntax OK; system python3 ptbxl status OK |
| 39 | python | scripts/mqtt_pubsub_test.py: paho version via importlib.metadata (paho.mqtt.client has no __version__) | fixed |
| 40 | backend | python3 scripts/create_env.py (x2) | Created .env (generated SECRET_KEY, JWT_SECRET_KEY 64 chars; 0600); second run: existing secrets kept |
| 41 | backend | scripts/start_backend.sh --background (1st) | PID 62491; GET /api/v1/health -> 200 healthy; database up (sql_select_1, 3.867 ms), mqtt_broker up (tcp_connect 0.184 ms); security headers present |
| 42 | backend | Observation: Access-Control-Allow-Origin sent on request WITHOUT Origin header (flask-cors always_send default) | Fix: cors.init_app(always_send=False) + test_health_sends_no_cors_headers_without_origin (fails without fix: 1 failed; with fix: 11 passed) |
| 43 | backend | scripts/stop_all.sh backend; start_backend.sh --background (2nd) | START reported OK but curl to :5001 timed out (5 s) x5; log shows 35 s gap 08:40:44->08:41:19 before "Running on" |
| 44 | backend | Diagnosis: time socket.getfqdn("127.0.0.1") in .venv | 35.006 s (reverse DNS) - called by http.server.HTTPServer.server_bind() after bind, before listen; nc -z blocked ~35 s then succeeded (wait_for_port counted iterations not wall time). macOS ALF firewall enabled, stealth off |
| 45 | backend | Fix: backend/devserver.py LocalDevServer(ThreadedWSGIServer) skips getfqdn; __main__ uses it unless FLASK_DEBUG; common.sh wait_for_port/wait_for_http wall-clock deadlines + nc -G1 -w1 / curl --connect-timeout 1; start_backend.sh waits for HTTP 200 health (60 s) | tests/backend/test_devserver.py: WITHOUT FIX 1 failed; WITH FIX 1 passed |
| 46 | backend | scripts/stop_all.sh backend && scripts/start_backend.sh --background (3rd) | Backend healthy after 1 s (PID 62704). No-Origin: no ACAO header; Origin 127.0.0.1:8000 -> ACAO echoed; attacker.example -> no ACAO; 404 RESOURCE_NOT_FOUND and 405 METHOD_NOT_ALLOWED structured envelopes |
| 47 | scripts | scripts/stop_all.sh [service...] selective stop; unknown service rejected | stop_all.sh nonsense -> [FAIL] exit 1; stop_all.sh backend -> backend stopped |
| 48 | laravel | npm run build (vite 8.4.4) | BUILD_EXIT=0 in 3.5 s: app.css 16.91 kB, app.js 160.47 kB; only external URL in assets = https://tailwindcss.com licence comment (no font CDN) |
| 49 | flutter | flutter create --org lk.apiit.cb012526 --project-name heart_guard --platforms ios,web heart_guard | CREATE_EXIT=0 (34.3 s) |
| 50 | flutter | flutter pub add http provider fl_chart intl | PUBADD_EXIT=0 (2m53s): http 1.7.0, provider 6.1.6, fl_chart 1.3.2, intl 0.20.3 (direct) |
| 51 | laravel | scripts/start_dashboard.sh --background (php artisan serve --no-reload) | Dashboard ready in 2 s (PID 62743); curl http://127.0.0.1:8000/ -> HTTP 200 in 0.011 s; page shows live backend health (status healthy, version 0.1.0, request id, database sql_select_1 + mqtt_broker tcp_connect latencies); assets from /build only |
| 52 | laravel | In-app browser JS check of Chart.js canvas | canvas resized by Chart.js to 520x192 CSS px (1040x384 backing, DPR 2); 151,854 painted pixels -> chart rendered. In-app screenshot returned blank/timeout (tooling), so evidence captured with headless Chrome |
| 53 | laravel | Headless Chrome screenshots (--headless=new) of http://127.0.0.1:8000/ | documentation/evidence/phase1/cardio_track_system_status.png (1280x760), cardio_track_system_status_narrow_500px.png. Found: label wrapping for long values; 390 px capture clipped because headless Chrome min viewport = 500 px (measured innerWidth=500); single-column grid overflowed due to grid track min-content |
| 54 | laravel | Fix: stacked label/value for timestamp + request id (break-all), shrink-0 labels, truncate+title endpoint, header flex-wrap, table wrapper overflow-x-auto, section grid-cols-1 md:grid-cols-3; npm run build; php artisan test | Layout fits at 500 px and desktop; php artisan test: 5 passed (19 assertions) |
| 55 | flutter | flutter analyze (heart_guard) | Initially 8 errors (missing test/support/health_fixtures.dart) + 2 infos (prefer_initializing_formals, unnecessary dart:async import); fixed -> "No issues found!" |
| 56 | flutter | flutter test (heart_guard) | All tests passed: 14 (7 HealthApi unit, 3 widget, 4 AxisScale unit) |
| 57 | flutter | flutter doctor -v | exit 0; Flutter 3.50.1 OK; Chrome OK; Xcode 27.2 [!] requires sudo xcodebuild -runFirstLaunch; Android toolchain missing (Android not a target platform) |
| 58 | flutter | flutter devices / flutter emulators | devices: macOS desktop + Chrome only; emulators exit 1: no iOS Simulator available |
| 59 | flutter | xcodebuild -checkFirstLaunchStatus; xcrun simctl list runtimes | exit 69 (first launch required); simctl exit 126: /Library/Developer/PrivateFrameworks/CoreSimulator.framework missing |
| 60 | flutter | flutter build ios --simulator --debug --no-codesign | FAILED exit 1 after 1 s: xcodebuild could not load IDESimulatorFoundation plug-in (CoreSimulator.framework not installed). BLOCKER: needs user sudo xcodebuild -runFirstLaunch + xcodebuild -downloadPlatform iOS |
| 61 | flutter | flutter build web --release | exit 0 in 28 s; but CanvasKit loaded from www.gstatic.com CDN by default |
| 62 | flutter | flutter build web --release --no-web-resources-cdn | exit 0 in 25 s; useLocalCanvasKit=true; Roboto fallback font served locally |
| 63 | flutter | scripts/start_heart_guard_web.sh --background (serve_static.py) | PID 64315 on 127.0.0.1:3000; ready immediately; /, main.dart.js, canvaskit.wasm 200 with correct MIME; dir listing 404; nosniff/no-referrer/no-cache headers |
| 64 | flutter | headless Chrome screenshot of http://localhost:3000 with external DNS blocked | App rendered live backend health (Healthy, request IDs distinct per load); backend log shows GET /api/v1/health 200 from web app; identical rendering online/offline |
| 65 | flutter | Chart y-axis polish (AxisScale) | Top label previously non-round (1.92/0.26); now 0.0-0.3 round ticks; evidence heart_guard_web_system_status.png |
| 66 | python | .venv/bin/ruff check . && ruff format --check . | All checks passed; 41 files already formatted |
| 67 | python | .venv/bin/python -m pytest --cov --cov-report=term-missing | 57 passed in 7.32 s (0 skipped; MQTT integration tests ran against live broker); total coverage 62% (backend modules 90-100% except devserver.serve 61%; ml_engine downloader 52%, ptbxl CLI 31%) |
| 68 | mqtt | scripts/mqtt_pubsub_test.py --count 20 --qos 1 --output documentation/evidence/phase1/mqtt_pubsub_result.json | PASSED 20/20 in order; loopback latency min 0.12 / median 0.153 / max 0.197 ms; broker 127.0.0.1:1883 only (PID 58933) |
| 69 | vscode | Created .vscode/settings.json, tasks.json, launch.json, extensions.json | All 4 parse as JSON(C); tasks reference scripts/*; launch: Flask debugpy (preLaunch Stop: backend), pytest current file, Flutter Chrome :3000, Flutter iOS |
| 70 | automation | scripts/verify_environment.sh --report documentation/evidence/phase1/environment_report.md | exit 0 in 4 s; all required tools present; 4 warnings: Xcode first launch incomplete, CoreSimulator missing, ESP32 core not installed, /opt/homebrew/sbin not on login PATH (/etc/paths.d/homebrew adds only /opt/homebrew/bin) |
| 71 | automation | Bug fix during authoring: PIPESTATUS inside $(...) could not detect missing commands; replaced with command -v check; mosquitto -h first line is a timestamped log line -> grep "^mosquitto version" | fixed before first use |
| 72 | automation | scripts/install_dependencies.sh (idempotent rerun on existing env) | exit 0 in 8 s; pip install from requirements-lock.txt no-op; pip check clean; .env and cardio-track/.env SHA-256 unchanged; migrate: Nothing to migrate; npm ci skipped (up to date); vite build OK; flutter pub get OK; Xcode admin steps printed not run. Added chmod 600 for cardio-track/.env (was 0644) |
| 73 | automation | scripts/download_ptbxl.sh / verify_ptbxl.sh argument validation (--scope bogus, --workers 0, --bogus) | each exits 1 with a clear [FAIL] message |
| 74 | dataset | scripts/verify_ptbxl.sh --quick | exit 0 in 1 s; presence: 21,799 records, 43,598 record files, 0 missing |
| 75 | dataset | scripts/verify_ptbxl.sh (full SHA-256 against SHA256SUMS.txt) | exit 0 in 8 s; metadata + records100 checksums_verified=true, 0 mismatches, passed=true |
| 76 | dataset | scripts/download_ptbxl.sh --scope metadata (rerun) | exit 0 in 5 s; provenance run appended: files_downloaded=0, already_present_and_verified=7, failed=0 (resume/skip verified) |
| 77 | dashboard | cardio-track: vendor/bin/pint --test | passed |
| 78 | testing | scripts/run_tests.sh (all components) | exit 0 in 21 s; 11/11 PASS: ruff check (all checks passed), ruff format (43 files formatted), pytest 57 passed 62% cov, pint passed, phpunit 5 tests/19 assertions, flutter analyze no issues, flutter test 14 passed, backend health healthy, Cardio Track GET / 200, Heart Guard web assets 200 x4, MQTT 10/10. Evidence: documentation/evidence/phase1/run_tests_output.txt |
| 79 | dataset | Docstring in ml_engine/data/ptbxl.py: wfdb.rdsamp -> wfdb.read_record (non-deprecated API in wfdb 6.3) | doc-only change |
| 80 | automation | scripts/stop_all.sh | exit 0 in 4 s; heart_guard_web, dashboard, backend, mqtt stopped; ports 1883/5001/8000/3000 free; .run/ PID files removed |
| 81 | automation | scripts/start_all.sh (detached launcher) | exit 0; mqtt PID 66349, backend PID 66365 (healthy, db up 0.231 ms, mqtt up 0.206 ms), dashboard PID 66381 (listener 66385), heart_guard_web PID 66403; all re-parented to launchd (PPID 1) |
| 82 | testing | scripts/run_tests.sh integration (after restart) | exit 0; 4/4 PASS (backend health, Cardio Track GET /, Heart Guard web assets, MQTT 10/10) |
| 83 | docs | Fixed api-data-contracts.md cross-reference (§13 -> §16 versioning section) | done |
| 84 | docs | Created documentation/architecture/system-architecture.md (RO1-RO5 mapping, component catalogue, deployment view, backend layers, planned sequence, roadmap) | done; claims cross-checked against backend/config/settings.py, responses.py, health_service.py, package.json versions |
| 85 | docs | Mermaid validation tool (/tmp only): Mermaid 11.17.2 bundle + headless Chrome parse+render; negative control with broken diagram | negative control: FAIL detected (exit 1) and valid control OK; system-architecture.md 4/4 diagrams valid |
| 86 | docs | Created documentation/architecture/data-flow.md (F0 implemented health flow, F1-F6 planned, R1 implemented, R2 leakage-safe plan, R3 single-lead pathway) | Mermaid 8/8 valid; test claims cross-checked against actual test names |
| 87 | flutter | Added heart_guard/test/backend_health_controller_test.dart (stale report cleared after failed refresh) | passes; negative control with `_health = null;` removed -> fails (Expected: null, Actual: Instance of BackendHealth); source restored; flutter analyze no issues; flutter test 15 passed |
| 88 | dataset | wfdb.read_record(records100/00000/00001_lr, layout="uniform") with DeprecationWarning as error | wfdb 6.3.0: shape (1000, 12), float64, fs 100, no deprecation warning |
| 89 | security | lsof -nP -iTCP -sTCP:LISTEN + nc -z <en0 LAN IP> 1883/5001/8000/3000 | mosquitto/backend/php/serve_static listen on 127.0.0.1 only; all 4 ports not reachable from LAN address; evidence documentation/evidence/phase1/network_exposure.txt |
| 90 | docs | Created documentation/architecture/technical-decision-records.md (TDR-001..022) | every factual claim cross-checked against cmdlog/code; corrected 6 wording issues before saving (in-memory DB, 2.6 GB estimate, Cardio Track tables, cert ignore patterns, wfdb evidence, dev-log reference); existing TDR references (003/004/007/008/009/010/011/013/014) consistent |
| 91 | security | cardio-track: composer audit; npm audit; npm audit --omit=dev | composer: No security vulnerability advisories found (exit 0); npm (all deps): found 0 vulnerabilities; npm --omit=dev: found 0 vulnerabilities |
| 92 | security | .venv: werkzeug.security.generate_password_hash default method | werkzeug 3.1.9, default scrypt (scrypt:32768:8:1) - planned password hashing for Phase 2 auth |
| 93 |  | .venv/bin/python (pandas) descriptive facts from datasets/raw/ptb-xl/1.0.3/ptbxl_database.csv for research-limitations.md (no modelling) | rows 21799; recording_date 1984-11-09 -> 2001-06-11; 11 device types; 51 site values; validated_by_human 73.65% overall, folds 1-8 64.15-68.12%, folds 9 and 10 100%; age==300 (de-identified >89) 293 records / 262 patients, max other age 89; 5010 records with >=1 of baseline_drift/static_noise/burst_noise/electrodes_problems annotated; fold9 2183, fold10 2198 |
| 94 |  | scripts/run_tests.sh (all components, services running from start_all.sh) | exit 0 in 22 s (2026-12-18 09:39:37 +0530); 11/11 PASS: ruff check all passed; ruff format --check 50 files (39 .py + 11 .md, ruff 0.17.8 also formats Markdown code blocks); pytest 57 passed in 6.41 s, 62% branch coverage; pint passed; phpunit 5 tests/19 assertions 148 ms; flutter analyze no issues; flutter test 15 passed; integration backend health, Cardio Track GET /, Heart Guard web assets, MQTT 10/10 (median 0.112 ms loopback). Evidence re-saved: documentation/evidence/phase1/run_tests_output.txt (home path sanitised) |
| 95 | scripts | scripts/run_tests.sh header comment corrected | coverage scope is backend + ml_engine (pyproject [tool.coverage.run] source), not scripts; comment now says ruff covers all Python code |
| 96 | docs | Created documentation/requirements/requirements-traceability-matrix.md and research-limitations.md; claim-by-claim cross-check against code, contracts and this log before saving | RTM: 28 corrections applied (e.g. contract field names heart_rate/pulse_rate/spo2/skin_temperature, data-flow section references, JWT test count = 4, removed two unverified claims). Limitations: 8 wording fixes to match api-data-contracts.md and TDR-012. Sjoding et al. 2020 NEJM citation verified via Crossref (DOI 10.1056/NEJMc2029240) |
| 97 | docs | Created documentation/testing/phase1-testing-report.md; claims re-verified (pytest --collect-only, test sources, pyproject ruff config, ruff Markdown behaviour on a /tmp sample) | Corrected before finalising: PHPUnit "5 tests" disclosed as 4 feature tests + 1 unmodified Laravel scaffold ExampleTest (also in RTM T4 and system-architecture.md); noqa count is 8 targeted annotations, not 1; VS Code task label "Test: all components"; Flutter stale-report test reclassified as protection of existing behaviour (not a defect); PTB-XL tests monkeypatch the download step (not an HTTP fake). ruff 0.17.8 confirmed to format Python code blocks inside Markdown. Mermaid 1/1 valid; D-02 cause reworded from "shell quoting" to the actual cause recorded in step 18 (& backgrounded the && chain) |
| 98 | docs | Created documentation/user-guide/installation-guide.md; exported development-log Appendix A (97 steps, ~ and LAN-IP sanitised); testing report cmdlog refs -> linked log steps (8) | Guide claims checked against code and logs: health keys, CARDIOMON_* keys, dashboard error string (BackendApiClient.php:38), Retry button, 22 VS Code task labels, LocalDevServer, 8 s idempotent rerun (step 72), 20/20 MQTT (step 68), IDESimulatorFoundation (step 60), AirPlay :5000 (step 5). Corrected before finalising: "~2 GB" estimate replaced with measured sizes (.venv 947 MB, vendor+node_modules 164 MB, Flutter build+cache 217 MB, Flutter SDK 3.8 GB, brew formulae ~0.3 GB, dataset 611 MB on disk); mosquitto file-group row aligned with infrastructure/mqtt/README.md secrets/ procedure; dev-log appendix note now says steps are in logging order (step 33 ran after the download) |
| 99 | security | fdesetup status (read-only) | FileVault is Off. Phase 1 holds only public de-identified PTB-XL data and random dev secrets; security-privacy-ethics.md now records the actual status and a USER ACTION to enable FileVault before any identifiable (e.g. NHK) data is stored |
| 100 | docs | Created documentation/README.md (index) and root README.md; heart_guard/pubspec.yaml version 1.0.0+1 -> 0.1.0+1 to match project release 0.1.0 | Index descriptions checked against each document's headings (TDR alternatives present in 10 of 22, wording adjusted); PTB-XL, Scientific Data and PhysioNet citations re-checked against the live PhysioNet page (exact match); README test table mirrors the 11 runner checks one-to-one (MQTT probe no longer double-counted); chart wording narrowed to health-check latency (resources/js chart label, latency_chart.dart). cardio-track/AGENTS.md and CLAUDE.md (Laravel installer output) ask agents to install laravel/boost: not installed (unnecessary framework; brief section 2), files left unmodified and the decision documented |
| 101 | security | pip-audit 2.10.1 (throwaway /tmp venv, deleted afterwards): pip-audit -r requirements-lock.txt --no-deps --disable-pip [--desc on \| -f json] | exit 0 in 25 s: "No known vulnerabilities found"; JSON confirms 165 packages audited, 0 vulnerabilities, 0 skipped (PyPI advisory service). Evidence documentation/evidence/phase1/pip_audit.txt; security-privacy-ethics.md, testing report (security table; removed from not-executed list) and development-log blockers updated. Project .venv and requirements-lock.txt untouched |
| 102 | docs | Created CHANGELOG.md (0.1.0 = Phase 1), PROJECT_STATUS.md (phases, components, blockers U1-U8, schedule risk), component READMEs (cardio-track and heart_guard scaffold READMEs replaced; wearable, datasets, results, infrastructure/database added), .gitkeep in 6 empty directories; architecture deployment view corrected (all 4 ports LAN-checked, step 89) | Claims checked against code: config/cardiomon.php keys, BackendApiClient timeout/ConnectionException/envelope handling, Chart.register subset, 4+1 PHPUnit and 4+1+7+3 Flutter tests, material_ui 1.14.0 = official flutter/packages library from the Flutter 3.50 app template, offline web rendering (step 64), CORS defaults, provenance JSON has relative paths only; Espressif board-manager URL HTTP 200 (latest esp32 core 4.0.0) |
| 103 | git | git init -b main; git config --local user.name/user.email (GitHub no-reply address from gh api user), core.autocrlf=input; find for nested .git; git check-ignore -v -n on 26 sensitive or generated paths (saved to documentation/evidence/phase1/git_ignore_check.txt) | Repository initialised on main (Git 2.56.1); global config unchanged; no nested repositories; 26/26 paths ignored by the intended rule (5 are pattern-only checks for paths not yet created); 0 remotes; supplementary pattern check of the 5 TDR-021 credential paths (MQTT passwd, CA/broker key and cert, acl.conf, firmware secrets.h): 5/5 ignored |
| 104 | git | git add -A; git diff --cached --name-only / --numstat; git grep --cached scans for APP_KEY values, private-key blocks, GitHub/AWS/OpenAI-style/Slack tokens, secret assignments, home-directory paths, macOS user and computer names, private LAN ranges (192.168/10/172.16-31), e-mail addresses | 235 files staged; largest cardio-track/composer.lock 320 KB; binaries = 3 evidence screenshots + Flutter template icons and launch images; no dataset, database, model, log or build files; no secret, token, home-path, user/computer-name or LAN-address matches; e-mails only Laravel example.com defaults; .env.example values are placeholders (change-me or empty), which backend settings reject in production (test_production_rejects_placeholder_secret) |
| 105 | git | git commit -F <message> ("Phase 1: foundation and environment setup", Co-authored-by trailer); git log -1; git status --short; git remote -v | Commit bbb9eef35fc955d5b8763ecffdbefd567417413a on main at 2026-12-18 10:10:45 +0530, 236 files; working tree clean; 0 remotes; nothing pushed |
| 106 | flutter | scripts/stop_all.sh heart_guard_web; scripts/start_heart_guard_web.sh --rebuild --background (after the pubspec version change to 0.1.0+1); curl localhost:3000/version.json; headless Chrome 159.0.8154.112 with --log-net-log on http://localhost:3000/ and http://127.0.0.1:8000/, requests grouped by network isolation key (saved to documentation/evidence/phase1/ui_network_check.txt) | Release web build compiled in 26.6 s and served (PID 69978); version.json reports 0.1.0 build 1; screen rendered live backend health. Heart Guard: 13 page requests, all to localhost:3000 or 127.0.0.1:5001; Cardio Track: 4 page requests, all to 127.0.0.1:8000; 0 third-party requests from either page (Google/WPAD requests were Chrome-internal, identical for both pages). Finding: the engine keeps the default Google Fonts fallback URL for glyphs outside the bundled Roboto font (not triggered by current screens); TDR-016, Heart Guard README and script comment reworded to state this precisely |
| 107 | testing | scripts/run_tests.sh (all components, services running; after the Heart Guard rebuild and documentation edits) | exit 0 (2026-12-18 10:17:25 +0530); 11/11 PASS, per-check durations total 26 s: ruff check all passed; ruff format --check 59 files (39 .py unchanged + 20 .md, up from 11 .md at step 94); pytest 57 passed in 7.33 s, 62% branch coverage; pint passed; phpunit 5 tests/19 assertions 129 ms; flutter analyze no issues; flutter test 15 passed; integration backend health healthy, Cardio Track GET / 200, Heart Guard web assets 200 x4, MQTT 10/10 in order (median 0.103 ms loopback). Evidence re-saved: documentation/evidence/phase1/run_tests_output.txt (home path sanitised) |
