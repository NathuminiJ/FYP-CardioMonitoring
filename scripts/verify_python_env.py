#!/usr/bin/env python3
"""Verify the project Python environment: interpreter, imports, ``pip check`` and smoke tests.

Smoke tests use small synthetic inputs only to prove that each library works on this machine
(for example that XGBoost can load the OpenMP runtime). Their outputs are NOT experimental results.
One check reads a real PTB-XL record with wfdb when the dataset has been downloaded.

    .venv/bin/python scripts/verify_python_env.py
    .venv/bin/python scripts/verify_python_env.py --output documentation/evidence/phase1/python_env_verification.json
"""

from __future__ import annotations

import argparse
import importlib
import importlib.metadata as metadata
import io
import json
import os
import platform
import subprocess
import sys
import time
import warnings
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

os.environ.setdefault("MPLBACKEND", "Agg")

PROJECT_ROOT = Path(__file__).resolve().parents[1]
VENV_DIR = PROJECT_ROOT / ".venv"
PTBXL_DIR = PROJECT_ROOT / "datasets" / "raw" / "ptb-xl" / "1.0.3"
REQUIRED_PYTHON = (3, 11)
SEED = 42
SYNTHETIC_NOTE = "Functional smoke check on synthetic data; not an experimental result."

# (import name, distribution name) for every direct dependency in requirements.txt.
REQUIRED_MODULES: tuple[tuple[str, str], ...] = (
    ("numpy", "numpy"),
    ("pandas", "pandas"),
    ("scipy", "scipy"),
    ("sklearn", "scikit-learn"),
    ("xgboost", "xgboost"),
    ("imblearn", "imbalanced-learn"),
    ("joblib", "joblib"),
    ("wfdb", "wfdb"),
    ("neurokit2", "neurokit2"),
    ("shap", "shap"),
    ("lime", "lime"),
    ("flask", "flask"),
    ("flask_cors", "flask-cors"),
    ("flask_sqlalchemy", "flask-sqlalchemy"),
    ("flask_jwt_extended", "flask-jwt-extended"),
    ("flask_migrate", "flask-migrate"),
    ("sqlalchemy", "sqlalchemy"),
    ("paho.mqtt.client", "paho-mqtt"),
    ("dotenv", "python-dotenv"),
    ("pydantic", "pydantic"),
    ("requests", "requests"),
    ("matplotlib", "matplotlib"),
    ("seaborn", "seaborn"),
    ("jupyterlab", "jupyterlab"),
    ("pytest", "pytest"),
    ("pytest_cov", "pytest-cov"),
    ("ruff", "ruff"),
)


class CheckFailed(RuntimeError):
    pass


def require(condition: bool, message: str) -> None:
    if not condition:
        raise CheckFailed(message)


def relative(path: str | Path) -> str:
    # abspath, not resolve(): .venv/bin/python is a symlink to the Homebrew interpreter.
    absolute = Path(os.path.abspath(path))
    try:
        return str(absolute.relative_to(PROJECT_ROOT))
    except ValueError:
        return str(path)


def check_interpreter() -> dict[str, Any]:
    in_venv = Path(sys.prefix).resolve() == VENV_DIR.resolve()
    version_ok = sys.version_info[:2] == REQUIRED_PYTHON
    return {
        "executable": relative(sys.executable),
        "version": platform.python_version(),
        "implementation": platform.python_implementation(),
        "required": ".".join(map(str, REQUIRED_PYTHON)),
        "in_project_venv": in_venv,
        "passed": in_venv and version_ok,
    }


def check_imports() -> list[dict[str, Any]]:
    results = []
    for module_name, distribution in REQUIRED_MODULES:
        started = time.perf_counter()
        entry: dict[str, Any] = {"module": module_name, "distribution": distribution}
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                importlib.import_module(module_name)
            entry["version"] = metadata.version(distribution)
            entry["passed"] = True
        except Exception as exc:  # noqa: BLE001 - every failure is reported, not raised
            entry["passed"] = False
            entry["error"] = f"{type(exc).__name__}: {exc}"
        entry["import_seconds"] = round(time.perf_counter() - started, 3)
        results.append(entry)
    return results


def check_pip() -> dict[str, Any]:
    completed = subprocess.run(  # noqa: S603 - fixed arguments, current interpreter
        [sys.executable, "-m", "pip", "check"], capture_output=True, text=True, check=False
    )
    output = (completed.stdout + completed.stderr).strip()
    return {"exit_code": completed.returncode, "output": output, "passed": completed.returncode == 0}


def smoke_signal_filter() -> dict[str, Any]:
    import numpy as np
    from scipy import signal

    fs = 100.0
    t = np.arange(0, 10, 1 / fs)
    wander = 0.8 * np.sin(2 * np.pi * 0.1 * t)
    waveform = np.sin(2 * np.pi * 5.0 * t) + wander
    sos = signal.butter(2, [0.5, 40.0], btype="bandpass", fs=fs, output="sos")
    filtered = signal.sosfiltfilt(sos, waveform)
    residual_wander = float(np.corrcoef(filtered, wander)[0, 1])
    require(filtered.shape == waveform.shape and np.isfinite(filtered).all(), "filter output invalid")
    require(abs(residual_wander) < 0.2, f"0.1 Hz component not attenuated (r={residual_wander:.3f})")
    return {"sampling_rate_hz": fs, "samples": int(filtered.size), "band_hz": [0.5, 40.0]}


def _synthetic_classification():
    from sklearn.datasets import make_classification

    return make_classification(n_samples=300, n_features=8, n_informative=5, weights=[0.85], random_state=SEED)


def smoke_models_and_resampling() -> dict[str, Any]:
    from imblearn.over_sampling import SMOTE
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.exceptions import ConvergenceWarning
    from sklearn.linear_model import LogisticRegression
    from sklearn.neural_network import MLPClassifier
    from xgboost import XGBClassifier

    features, labels = _synthetic_classification()
    resampled_x, resampled_y = SMOTE(random_state=SEED).fit_resample(features, labels)
    require(len(set(resampled_y.tolist())) == 2, "SMOTE output lost a class")
    require(int((resampled_y == 0).sum()) == int((resampled_y == 1).sum()), "SMOTE did not balance the classes")
    models = {
        "logistic_regression": LogisticRegression(max_iter=500),
        "random_forest": RandomForestClassifier(n_estimators=25, random_state=SEED),
        "xgboost": XGBClassifier(n_estimators=25, max_depth=3, random_state=SEED, n_jobs=2),
        "mlp": MLPClassifier(hidden_layer_sizes=(16,), max_iter=300, random_state=SEED),
    }
    for name, model in models.items():
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", ConvergenceWarning)
            model.fit(resampled_x, resampled_y)
        probabilities = model.predict_proba(features[:5])
        require(probabilities.shape == (5, 2), f"{name} predict_proba returned {probabilities.shape}")
    return {"models_fitted": list(models), "smote": "balanced two-class synthetic sample"}


def smoke_explainability() -> dict[str, Any]:
    import shap
    from lime.lime_tabular import LimeTabularExplainer
    from xgboost import XGBClassifier

    features, labels = _synthetic_classification()
    model = XGBClassifier(n_estimators=25, max_depth=3, random_state=SEED, n_jobs=2).fit(features, labels)
    shap_values = shap.TreeExplainer(model).shap_values(features[:10])
    require(getattr(shap_values, "shape", None) == (10, features.shape[1]), "unexpected SHAP output shape")
    explainer = LimeTabularExplainer(features, mode="classification", random_state=SEED)
    explanation = explainer.explain_instance(features[0], model.predict_proba, num_features=5, num_samples=500)
    require(len(explanation.as_list()) == 5, "LIME did not return five feature weights")
    return {"shap": "TreeExplainer on XGBoost", "shap_values_shape": list(shap_values.shape), "lime_features": 5}


def smoke_neurokit() -> dict[str, Any]:
    import neurokit2 as nk

    sampling_rate, heart_rate, duration = 100, 70, 10
    ecg = nk.ecg_simulate(duration=duration, sampling_rate=sampling_rate, heart_rate=heart_rate, random_state=SEED)
    cleaned = nk.ecg_clean(ecg, sampling_rate=sampling_rate)
    _, info = nk.ecg_peaks(cleaned, sampling_rate=sampling_rate)
    peaks = len(info["ECG_R_Peaks"])
    require(8 <= peaks <= 15, f"unexpected R-peak count {peaks} for a simulated 70 bpm, 10 s signal")
    return {"simulated_heart_rate_bpm": heart_rate, "duration_s": duration, "r_peaks_detected": peaks}


def check_ptbxl_record() -> dict[str, Any]:
    import pandas as pd
    import wfdb

    database = PTBXL_DIR / "ptbxl_database.csv"
    if not database.is_file():
        return {"skipped": True, "reason": f"{relative(database)} not downloaded"}
    frame = pd.read_csv(database, index_col="ecg_id")
    first = frame.iloc[0]
    record_path = PTBXL_DIR / str(first["filename_lr"])
    if not record_path.with_suffix(".hea").is_file():
        return {"skipped": True, "reason": f"{relative(record_path)}.hea not downloaded"}
    # wfdb 6 deprecates rdrecord(); read_record() returns physical values plus channel metadata.
    record = wfdb.read_record(record_path, layout="uniform")
    values = record.signals.values
    channels = [channel.logical for channel in record.metadata.channels]
    require(record.metadata.fs == 100, f"expected 100 Hz, found {record.metadata.fs}")
    require(values.shape == (1000, 12), f"expected 1000 samples x 12 leads, found {values.shape}")
    return {
        "dataset": "PTB-XL 1.0.3 (real recorded data)",
        "records_in_database_csv": int(len(frame)),
        "patients_in_database_csv": int(frame["patient_id"].nunique()),
        "strat_folds": sorted(int(fold) for fold in frame["strat_fold"].unique()),
        "record_read": str(first["filename_lr"]),
        "reader": "wfdb.read_record(layout='uniform')",
        "sampling_rate_hz": int(record.metadata.fs),
        "samples_per_lead": int(values.shape[0]),
        "leads": [channel.name for channel in channels],
        "units": sorted({channel.units for channel in channels}),
        "value_kind": record.signals.kind,
    }


def smoke_plotting() -> dict[str, Any]:
    import matplotlib
    import matplotlib.pyplot as plt
    import seaborn as sns

    figure, axis = plt.subplots(figsize=(3, 2))
    sns.lineplot(x=[0, 1, 2], y=[0, 1, 0], ax=axis)
    buffer = io.BytesIO()
    figure.savefig(buffer, format="png")
    plt.close(figure)
    require(buffer.getvalue().startswith(b"\x89PNG"), "figure was not rendered as PNG")
    return {"backend": matplotlib.get_backend(), "png_bytes": len(buffer.getvalue())}


SMOKE_TESTS: tuple[tuple[str, Callable[[], dict[str, Any]], bool], ...] = (
    ("signal_filtering_scipy", smoke_signal_filter, True),
    ("models_and_smote", smoke_models_and_resampling, True),
    ("explainability_shap_lime", smoke_explainability, True),
    ("ecg_processing_neurokit2", smoke_neurokit, True),
    ("ptbxl_wfdb_read", check_ptbxl_record, False),
    ("plotting_matplotlib_seaborn", smoke_plotting, True),
)


def run_smoke_tests() -> list[dict[str, Any]]:
    results = []
    for name, function, synthetic in SMOKE_TESTS:
        started = time.perf_counter()
        entry: dict[str, Any] = {"name": name}
        try:
            details = function()
            entry["passed"] = True
            entry["skipped"] = bool(details.pop("skipped", False))
            entry["details"] = details
        except Exception as exc:  # noqa: BLE001 - every failure is reported, not raised
            entry["passed"] = False
            entry["error"] = f"{type(exc).__name__}: {exc}"
        if synthetic:
            entry["note"] = SYNTHETIC_NOTE
        entry["seconds"] = round(time.perf_counter() - started, 3)
        results.append(entry)
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--output", type=Path, help="write the JSON report to this file")
    args = parser.parse_args(argv)

    interpreter = check_interpreter()
    imports = check_imports()
    pip_check = check_pip()
    smoke = run_smoke_tests()
    passed = (
        interpreter["passed"]
        and all(item["passed"] for item in imports)
        and pip_check["passed"]
        and all(item["passed"] for item in smoke)
    )
    report = {
        "generated_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "platform": {"system": platform.platform(), "machine": platform.machine()},
        "interpreter": interpreter,
        "imports": imports,
        "pip_check": pip_check,
        "smoke_tests": smoke,
        "passed": passed,
    }

    status = {True: "PASS", False: "FAIL"}
    print(f"[{status[interpreter['passed']]}] Python {interpreter['version']} ({interpreter['executable']})")
    for item in imports:
        detail = item.get("version") or item.get("error")
        print(f"[{status[item['passed']]}] import {item['module']:<20} {detail}")
    print(f"[{status[pip_check['passed']]}] pip check: {pip_check['output']}")
    for item in smoke:
        label = "SKIP" if item.get("skipped") else status[item["passed"]]
        print(f"[{label}] {item['name']:<28} {item['seconds']:.2f}s {item.get('error', '')}".rstrip())
    print(f"Overall: {status[passed]}")

    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(f"Report written to {relative(args.output)}")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
