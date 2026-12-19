#!/usr/bin/env python3
"""Phase 5 fast/extended explainability run for frozen Phase 4 selected models.

Generates real SHAP/LIME explanations, metrics, figures, and manifests.
No model retraining. Validation partition used for exploratory explanations.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import time
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ml_engine.explainability.engine import (  # noqa: E402
    EXPERIMENT_ID,
    calibrated_predict_proba,
    contribution_rows,
    estimator_predict_proba,
    explanation_record,
    feature_meta,
    lime_predict_fn,
    limitations,
    load_selected_model,
    make_lime_explainer,
    make_shap_explainer,
    patient_summary,
    shap_explain,
    transform_raw,
)
from ml_engine.models.data import load_pathway  # noqa: E402
from ml_engine.pipeline.io import read_json, sha256_file, utc_now  # noqa: E402

RES = ROOT / "results"
FIG = RES / "figures" / "phase5"
MET = RES / "metrics" / "phase5"
EXP = RES / "experiments" / "phase5"


def ensure_dirs():
    for p in [FIG, MET, EXP]:
        p.mkdir(parents=True, exist_ok=True)


def save_json(path: Path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def sample_df(df: pd.DataFrame, n: int, seed: int) -> pd.DataFrame:
    if len(df) <= n:
        return df.copy()
    return df.sample(n=n, random_state=seed).sort_index()


def pick_cases(lm, data, seed=42, per_bucket=2):
    X = data.X.reset_index(drop=True)
    y = np.asarray(data.y)
    probs = calibrated_predict_proba(lm, X)
    thr = lm.threshold
    pred = (probs >= thr).astype(int)
    buckets = {
        "true_positive": np.where((y == 1) & (pred == 1))[0],
        "true_negative": np.where((y == 0) & (pred == 0))[0],
        "false_positive": np.where((y == 0) & (pred == 1))[0],
        "false_negative": np.where((y == 1) & (pred == 0))[0],
        "near_threshold": np.where(np.abs(probs - thr) <= 0.05)[0],
        "high_confidence_positive": np.where(probs >= max(thr + 0.25, 0.85))[0],
        "high_confidence_negative": np.where(probs <= min(thr - 0.10, 0.05))[0],
        "has_missing_features": np.where(X.isna().any(axis=1).to_numpy())[0],
    }
    cases = []
    seen = set()
    for name, idxs in buckets.items():
        if len(idxs) == 0:
            continue
        if name == "near_threshold":
            order = idxs[np.argsort(np.abs(probs[idxs] - thr))]
        elif name == "high_confidence_positive":
            order = idxs[np.argsort(-probs[idxs])]
        elif name == "high_confidence_negative":
            order = idxs[np.argsort(probs[idxs])]
        elif name == "false_positive":
            order = idxs[np.argsort(-(probs[idxs] - thr))]
        elif name == "false_negative":
            order = idxs[np.argsort(-(thr - probs[idxs]))]
        else:
            order = idxs[np.argsort(np.abs(probs[idxs] - thr))[::-1]]
        if len(order) > per_bucket:
            pos = np.linspace(0, len(order) - 1, per_bucket, dtype=int)
            picked = [int(order[i]) for i in pos]
        else:
            picked = [int(i) for i in order]
        for idx in picked:
            if idx in seen:
                continue
            seen.add(idx)
            cases.append(
                {
                    "case_type": name,
                    "row_index": idx,
                    "y_true": int(y[idx]),
                    "score_calibrated": float(probs[idx]),
                    "pred": int(pred[idx]),
                }
            )
    return buckets, cases


def plot_global_bar(df: pd.DataFrame, title: str, out: Path, top_n=20):
    d = df.nsmallest(top_n, "rank").sort_values("mean_abs_shap", ascending=True)
    labels = []
    for _, r in d.iterrows():
        name = str(r["raw_feature_name"])
        if bool(r.get("is_missingness_indicator")):
            name = f"{name} [missing]"
        labels.append(name)
    plt.figure(figsize=(10, max(4, 0.35 * len(d))))
    plt.barh(labels, d["mean_abs_shap"].astype(float))
    plt.xlabel("Mean |SHAP value| (uncalibrated positive-class probability space)")
    plt.title(title)
    plt.tight_layout()
    plt.savefig(out.with_suffix(".png"), dpi=200)
    plt.savefig(out.with_suffix(".svg"))
    plt.close()


def plot_beeswarm(shap_values, X_t, names, title, out: Path, max_display=20):
    import shap

    expl = shap.Explanation(values=shap_values, data=X_t, feature_names=names)
    plt.figure(figsize=(10, 6))
    shap.plots.beeswarm(expl, max_display=max_display, show=False)
    plt.title(title)
    plt.tight_layout()
    plt.savefig(out.with_suffix(".png"), dpi=200, bbox_inches="tight")
    plt.savefig(out.with_suffix(".svg"), bbox_inches="tight")
    plt.close()


def plot_waterfall(values_row, base, x_row, names, title, out: Path, max_display=12):
    import shap

    expl = shap.Explanation(values=values_row, base_values=base, data=x_row, feature_names=names)
    plt.figure(figsize=(10, 6))
    shap.plots.waterfall(expl, max_display=max_display, show=False)
    plt.title(title)
    plt.tight_layout()
    plt.savefig(out.with_suffix(".png"), dpi=200, bbox_inches="tight")
    plt.savefig(out.with_suffix(".svg"), bbox_inches="tight")
    plt.close()


def plot_lime(exp, title, out: Path):
    fig = exp.as_pyplot_figure(label=1 if 1 in exp.available_labels() else exp.available_labels()[0])
    fig.set_size_inches(10, 5)
    plt.title(title)
    plt.tight_layout()
    fig.savefig(out.with_suffix(".png"), dpi=200, bbox_inches="tight")
    fig.savefig(out.with_suffix(".svg"), bbox_inches="tight")
    plt.close(fig)


def plot_agreement(agreement_df: pd.DataFrame, out: Path):
    if agreement_df.empty:
        return
    d = agreement_df.groupby(["model_role", "top_k"])["jaccard"].mean().reset_index()
    fig, ax = plt.subplots(figsize=(7, 4))
    for role, g in d.groupby("model_role"):
        g = g.sort_values("top_k")
        ax.plot(g["top_k"], g["jaccard"], marker="o", label=role)
    ax.set_xlabel("Top-k features")
    ax.set_ylabel("Mean Jaccard overlap")
    ax.set_ylim(0, 1)
    ax.set_title("SHAP vs LIME top-feature overlap (validation cases)")
    ax.legend()
    fig.tight_layout()
    fig.savefig(out.with_suffix(".png"), dpi=200)
    fig.savefig(out.with_suffix(".svg"))
    plt.close(fig)


def plot_latency(bench: dict, out: Path):
    rows = []
    for _mid, b in bench["models"].items():
        rows.append({"model_role": b["model_role"], "method": "SHAP", "ms": b["shap_single_ms_mean"]})
        rows.append({"model_role": b["model_role"], "method": "LIME", "ms": b["lime_single_ms_mean"]})
    d = pd.DataFrame(rows)
    fig, ax = plt.subplots(figsize=(7, 4))
    roles = list(d["model_role"].unique())
    x = np.arange(len(roles))
    width = 0.35
    for i, method in enumerate(["SHAP", "LIME"]):
        vals = [float(d[(d.model_role == r) & (d.method == method)]["ms"].mean()) for r in roles]
        ax.bar(x + i * width, vals, width, label=method)
    ax.set_xticks(x + width / 2)
    ax.set_xticklabels(roles)
    ax.set_ylabel("Mean single-explanation latency (ms)")
    ax.set_title("Explanation latency (model explanation only; not end-to-end alert latency)")
    ax.legend()
    fig.tight_layout()
    fig.savefig(out.with_suffix(".png"), dpi=200)
    fig.savefig(out.with_suffix(".svg"))
    plt.close(fig)


def plot_stability(stab_df: pd.DataFrame, out: Path):
    d = stab_df[stab_df["metric"] == "mean_pairwise_jaccard_top5"]
    if d.empty:
        return
    fig, ax = plt.subplots(figsize=(6, 4))
    ax.bar(d["model_role"], d["value"].astype(float))
    ax.set_ylim(0, 1)
    ax.set_ylabel("Mean pairwise Jaccard (top-5)")
    ax.set_title("LIME stability across repeated seeds (same case)")
    fig.tight_layout()
    fig.savefig(out.with_suffix(".png"), dpi=200)
    fig.savefig(out.with_suffix(".svg"))
    plt.close(fig)


def plot_fidelity(fid_df: pd.DataFrame, out: Path):
    fig, ax = plt.subplots(figsize=(7, 4))
    for (role, method), g in fid_df.groupby(["model_role", "method"]):
        ax.scatter([f"{role}\n{method}"] * len(g), g["abs_error"].astype(float), alpha=0.7)
    ax.set_ylabel("Absolute reconstruction/surrogate error")
    ax.set_title("Explanation fidelity checks (lower is better)")
    fig.tight_layout()
    fig.savefig(out.with_suffix(".png"), dpi=200)
    fig.savefig(out.with_suffix(".svg"))
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", choices=["fast", "extended"], default="fast")
    args = ap.parse_args()
    ensure_dirs()
    random.seed(42)
    np.random.seed(42)

    profiles = {
        "fast": dict(
            background=100, global_eval=150, local_cases_per_bucket=2, lime_cases=6, lime_samples=500, lime_repeats=3
        ),
        "extended": dict(
            background=200, global_eval=300, local_cases_per_bucket=3, lime_cases=10, lime_samples=1000, lime_repeats=5
        ),
    }
    p = profiles[args.profile]

    manifest = read_json(RES / "experiments" / EXPERIMENT_ID / "experiment_manifest.json")
    selected = manifest["model_selection"]["preferred"]
    model_specs = []
    for role, pathway in [("clinical", "A_multilead"), ("wearable", "B_single_lead")]:
        model_specs.append((role, pathway, selected[pathway]["model_id"]))

    global_rows = []
    shap_local = []
    lime_local = []
    agreement_rows = []
    fidelity_rows = []
    stability_rows = []
    representative = {}
    benchmark = {
        "phase": "phase5",
        "profile": args.profile,
        "experiment_id": EXPERIMENT_ID,
        "generated_at": utc_now(),
        "models": {},
    }

    for role, _pathway, _model_id in model_specs:
        lm = load_selected_model(role)
        print(f"[phase5] model={lm.model_id} role={role}")
        bg = pd.read_parquet(
            RES / "experiments" / EXPERIMENT_ID / "explainability" / f"background_{lm.pathway}.parquet"
        )
        bg = sample_df(bg[list(lm.model.feature_names)], p["background"], 42)
        val = load_pathway(lm.pathway, partitions=("validation",))
        val_X = val.X.reset_index(drop=True)
        eval_X = sample_df(val_X, p["global_eval"], 42)
        bg_t = transform_raw(lm, bg)
        eval_t = transform_raw(lm, eval_X)

        t0 = time.perf_counter()
        explainer = make_shap_explainer(lm, bg_t)
        shap_init_ms = (time.perf_counter() - t0) * 1000
        t0 = time.perf_counter()
        shap_vals, shap_base = shap_explain(lm, explainer, eval_t)
        shap_batch_ms = (time.perf_counter() - t0) * 1000

        mean_abs = np.abs(shap_vals).mean(axis=0)
        mean_signed = shap_vals.mean(axis=0)
        for name, ma, ms in zip(lm.transformed_names, mean_abs, mean_signed, strict=False):
            meta = feature_meta(lm, name)
            global_rows.append(
                {
                    "model_role": role,
                    "model_id": lm.model_id,
                    "pathway": lm.pathway,
                    **meta,
                    "mean_abs_shap": float(ma),
                    "mean_signed_shap": float(ms),
                    "direction_tendency": "higher_value_increases_mi_score"
                    if ms > 0
                    else ("higher_value_decreases_mi_score" if ms < 0 else "mixed_or_neutral"),
                }
            )
        gdf = pd.DataFrame(global_rows)
        gdf = gdf[gdf["model_id"] == lm.model_id].copy().sort_values("mean_abs_shap", ascending=False)
        gdf["rank"] = np.arange(1, len(gdf) + 1)
        gdf.to_csv(MET / f"shap_global_importance_{role}.csv", index=False)
        # replace rows for this model with ranked
        global_rows = [r for r in global_rows if r["model_id"] != lm.model_id] + gdf.to_dict("records")
        plot_global_bar(
            gdf, f"{role.title()} SHAP global importance ({lm.model_id})", FIG / f"shap_global_bar_{role}", top_n=20
        )
        try:
            plot_beeswarm(
                shap_vals,
                eval_t,
                lm.transformed_names,
                f"{role.title()} SHAP beeswarm ({lm.model_id})",
                FIG / f"shap_beeswarm_{role}",
                max_display=20,
            )
        except Exception as e:  # noqa: BLE001
            print("beeswarm failed", role, e)

        buckets, cases = pick_cases(lm, val, seed=42, per_bucket=p["local_cases_per_bucket"])
        representative[role] = {
            "model_id": lm.model_id,
            "pathway": lm.pathway,
            "threshold": lm.threshold,
            "cases": cases,
            "bucket_counts": {k: int(len(v)) for k, v in buckets.items()},
        }

        lime_bg_t = bg_t
        lime_explainer = make_lime_explainer(lm, lime_bg_t, seed=42)
        lime_fn = lime_predict_fn(lm)

        model_shap_rows = []
        for case in cases[:12]:
            idx = case["row_index"]
            raw = val_X.iloc[[idx]].copy()
            x_t = transform_raw(lm, raw)[0]
            t0 = time.perf_counter()
            vals, base = shap_explain(lm, explainer, x_t.reshape(1, -1))
            dt = (time.perf_counter() - t0) * 1000
            vals = vals[0]
            base = float(base[0])
            uncal = float(estimator_predict_proba(lm, x_t.reshape(1, -1))[0])
            cal = float(calibrated_predict_proba(lm, raw)[0])
            pred = int(cal >= lm.threshold)
            top, all_rows = contribution_rows(lm, x_t, vals, top_n=10)
            rec = explanation_record(
                lm,
                method="SHAP",
                row_index=idx,
                case_type=case["case_type"],
                partition="validation",
                score_uncalibrated=uncal,
                score_calibrated=cal,
                pred=pred,
                top_rows=top,
                all_rows=all_rows,
                base_value=base,
                output_space="positive_class_probability_uncalibrated",
                duration_ms=dt,
                extra={
                    "y_true": case["y_true"],
                    "additivity": {
                        "base_value": base,
                        "sum_shap": float(vals.sum()),
                        "reconstructed": float(base + vals.sum()),
                        "model_score_uncalibrated": uncal,
                        "abs_error": float(abs((base + vals.sum()) - uncal)),
                    },
                },
            )
            # include values for local-only detail
            rec["all_contributions_compact"] = [
                {
                    "feature_name": r["feature_name"],
                    "contribution": r["contribution"],
                    "value": r["value"],
                    "rank": r["rank"],
                }
                for r in all_rows[:50]
            ]
            shap_local.append(rec)
            model_shap_rows.append(rec)
            fidelity_rows.append(
                {
                    "model_role": role,
                    "model_id": lm.model_id,
                    "method": "SHAP",
                    "case_type": case["case_type"],
                    "row_index": idx,
                    "abs_error": rec["additivity"]["abs_error"],
                    "model_score": uncal,
                    "reconstructed_score": rec["additivity"]["reconstructed"],
                    "note": "uncalibrated probability space",
                }
            )
            if case["case_type"] in {
                "true_positive",
                "true_negative",
                "false_positive",
                "false_negative",
                "near_threshold",
            }:
                safe = case["case_type"]
                try:
                    plot_waterfall(
                        vals,
                        base,
                        x_t,
                        lm.transformed_names,
                        f"{role.title()} SHAP waterfall ({safe}, row {idx})",
                        FIG / f"shap_waterfall_{role}_{safe}_{idx}",
                    )
                except Exception as e:  # noqa: BLE001
                    print("waterfall failed", role, safe, e)

        # LIME on subset
        lime_subset = cases[: p["lime_cases"]]
        model_lime_rows = []
        for case in lime_subset:
            idx = case["row_index"]
            raw = val_X.iloc[[idx]].copy()
            x_t = transform_raw(lm, raw)[0]
            t0 = time.perf_counter()
            exp = lime_explainer.explain_instance(
                x_t, lime_fn, num_features=10, num_samples=p["lime_samples"], top_labels=1
            )
            dt = (time.perf_counter() - t0) * 1000
            label = 1 if 1 in exp.available_labels() else exp.available_labels()[0]
            pairs = exp.as_list(label=label)
            fmap = exp.as_map().get(label, [])
            intercept = float(exp.intercept[label]) if hasattr(exp, "intercept") else None
            surrogate = float(intercept + sum(w for _, w in fmap)) if intercept is not None else None
            uncal = float(estimator_predict_proba(lm, x_t.reshape(1, -1))[0])
            cal = float(calibrated_predict_proba(lm, raw)[0])
            pred = int(cal >= lm.threshold)
            top = []
            for rank, (cond, weight) in enumerate(pairs, start=1):
                # parse name
                name = cond
                for sep in [" <= ", " >= ", " < ", " > ", "="]:
                    if sep in cond:
                        name = cond.split(sep)[0].strip()
                        break
                name = name.strip()
                meta = feature_meta(lm, name)
                top.append(
                    {
                        **meta,
                        "feature_condition": cond,
                        "contribution": float(weight),
                        "abs_contribution": abs(float(weight)),
                        "direction": "increased_mi_score" if weight > 0 else "decreased_mi_score",
                        "rank": rank,
                    }
                )
            rec = {
                "explanation_id": f"{lm.model_id}__lime__validation__{idx}",
                "prediction_id": f"{lm.model_id}__validation__row{idx}",
                "case_type": case["case_type"],
                "partition": "validation",
                "row_index": int(idx),
                "model_id": lm.model_id,
                "model_role": role,
                "model_version": lm.model.model_version,
                "model_family": lm.model_family,
                "pathway": lm.pathway,
                "method": "LIME",
                "prediction_score_uncalibrated": uncal,
                "prediction_score_calibrated": cal,
                "prediction_score": cal,
                "classification_threshold": float(lm.threshold),
                "predicted_class": pred,
                "predicted_label": "mi_proxy_positive" if pred == 1 else "mi_proxy_negative",
                "explanation_status": "completed",
                "output_space": "positive_class_probability_uncalibrated_local_surrogate",
                "top_features": top,
                "local_surrogate_intercept": intercept,
                "local_surrogate_prediction": surrogate,
                "local_fidelity_abs_error": None if surrogate is None else abs(surrogate - uncal),
                "num_features": 10,
                "num_samples": p["lime_samples"],
                "random_seed": 42,
                "explanation_duration_ms": float(dt),
                "generated_at": utc_now(),
                "clinician_summary": "Research MI-proxy model score {:.3f} {} threshold {:.3f}. Top LIME local attributions: {}. Model attribution only; not diagnosis.".format(  # noqa: E501
                    cal,
                    "above" if pred == 1 else "below",
                    lm.threshold,
                    "; ".join(
                        [
                            f"{t['feature_condition']} {'increased' if t['contribution'] > 0 else 'decreased'} score"
                            for t in top[:3]
                        ]
                    ),
                ),
                "patient_summary": patient_summary(cal, lm.threshold, pred),
                "limitations": limitations()
                + [
                    "LIME fits a local surrogate on perturbed tabular samples; correlated ECG features can make perturbations unrealistic."  # noqa: E501
                ],
                "y_true": case["y_true"],
            }
            lime_local.append(rec)
            model_lime_rows.append(rec)
            fidelity_rows.append(
                {
                    "model_role": role,
                    "model_id": lm.model_id,
                    "method": "LIME",
                    "case_type": case["case_type"],
                    "row_index": idx,
                    "abs_error": rec["local_fidelity_abs_error"],
                    "model_score": uncal,
                    "reconstructed_score": surrogate,
                    "note": "LIME surrogate vs uncalibrated model probability",
                }
            )
        if model_lime_rows:
            # plot first available case
            first_case = lime_subset[0]
            raw = val_X.iloc[[first_case["row_index"]]].copy()
            x_t = transform_raw(lm, raw)[0]
            exp = lime_explainer.explain_instance(
                x_t, lime_fn, num_features=10, num_samples=p["lime_samples"], top_labels=1
            )
            try:
                plot_lime(
                    exp,
                    f"{role.title()} LIME explanation ({first_case['case_type']}, row {first_case['row_index']})",
                    FIG / f"lime_{role}",
                )
            except Exception as e:  # noqa: BLE001
                print("lime plot failed", role, e)

        # agreement
        lime_by_row = {r["row_index"]: r for r in model_lime_rows}
        for srec in model_shap_rows:
            row = srec["row_index"]
            if row not in lime_by_row:
                continue
            lrec = lime_by_row[row]
            shap_names = (
                [r["feature_name"] for r in srec["top_features_detailed"] if "top_features_detailed" in srec]
                if False
                else [r["feature_name"] for r in srec["top_features"]]
            )
            lime_names = []
            for t in lrec["top_features"]:
                cond = t["feature_condition"]
                name = cond
                for sep in [" <= ", " >= ", " < ", " > ", "="]:
                    if sep in cond:
                        name = cond.split(sep)[0].strip()
                        break
                lime_names.append(name.strip())
            for k in (5, 10):
                sa = shap_names[:k]
                lb = lime_names[:k]
                inter = set(sa) & set(lb)
                union = set(sa) | set(lb)
                # direction agreement on overlap
                sdir = {r["feature_name"]: r["direction"] for r in srec["top_features"][:k]}
                ldir = {}
                for t in lrec["top_features"][:k]:
                    cond = t["feature_condition"]
                    name = cond
                    for sep in [" <= ", " >= ", " < ", " > ", "="]:
                        if sep in cond:
                            name = cond.split(sep)[0].strip()
                            break
                    ldir[name.strip()] = t["direction"]
                matched = set(sdir) & set(ldir)
                agree = sum(1 for m in matched if sdir[m] == ldir[m]) / len(matched) if matched else None
                agreement_rows.append(
                    {
                        "model_role": role,
                        "model_id": lm.model_id,
                        "row_index": row,
                        "case_type": srec["case_type"],
                        "top_k": k,
                        "jaccard": (len(inter) / len(union) if union else 1.0),
                        "overlap_count": len(inter),
                        "direction_agreement": agree,
                        "n_overlap": len(matched),
                    }
                )

        # stability
        # SHAP determinism
        test_row = val_X.iloc[[cases[0]["row_index"]]]
        xt = transform_raw(lm, test_row)
        v1, b1 = shap_explain(lm, explainer, xt)
        v2, b2 = shap_explain(lm, explainer, xt)
        stability_rows.append(
            {
                "model_role": role,
                "model_id": lm.model_id,
                "method": "SHAP",
                "metric": "max_abs_difference_repeated_identical_input",
                "value": float(np.max(np.abs(v1 - v2))),
                "n_repeats": 2,
                "notes": "TreeExplainer deterministic for identical input/model/background",
            }
        )
        # LIME seed stability
        lime_top_sets = []
        for s in range(p["lime_repeats"]):
            lexp = make_lime_explainer(lm, lime_bg_t, seed=42 + s)
            exp = lexp.explain_instance(xt[0], lime_fn, num_features=10, num_samples=p["lime_samples"], top_labels=1)
            label = 1 if 1 in exp.available_labels() else exp.available_labels()[0]
            names = []
            for cond, _ in exp.as_list(label=label)[:5]:
                name = cond
                for sep in [" <= ", " >= ", " < ", " > ", "="]:
                    if sep in cond:
                        name = cond.split(sep)[0].strip()
                        break
                names.append(name.strip())
            lime_top_sets.append(names)
        jaccs = []
        for i in range(len(lime_top_sets)):
            for j in range(i + 1, len(lime_top_sets)):
                a, b = set(lime_top_sets[i]), set(lime_top_sets[j])
                jaccs.append(len(a & b) / len(a | b) if (a | b) else 1.0)
        stability_rows.append(
            {
                "model_role": role,
                "model_id": lm.model_id,
                "method": "LIME",
                "metric": "mean_pairwise_jaccard_top5",
                "value": float(np.mean(jaccs)) if jaccs else None,
                "n_repeats": p["lime_repeats"],
                "notes": json.dumps(lime_top_sets),
            }
        )

        # latency
        one = transform_raw(lm, val_X.iloc[[0]])
        shap_times = []
        for _ in range(10):
            t0 = time.perf_counter()
            shap_explain(lm, explainer, one)
            shap_times.append((time.perf_counter() - t0) * 1000)
        lime_times = [r["explanation_duration_ms"] for r in model_lime_rows]
        benchmark["models"][lm.model_id] = {
            "model_role": role,
            "pathway": lm.pathway,
            "background_n": len(bg),
            "global_eval_n": len(eval_X),
            "shap_init_ms": shap_init_ms,
            "shap_batch_global_ms": shap_batch_ms,
            "shap_single_ms_mean": float(np.mean(shap_times)),
            "shap_single_ms_median": float(np.median(shap_times)),
            "shap_single_ms_p95": float(np.percentile(shap_times, 95)),
            "lime_single_ms_mean": float(np.mean(lime_times)) if lime_times else None,
            "lime_single_ms_median": float(np.median(lime_times)) if lime_times else None,
            "lime_single_ms_p95": float(np.percentile(lime_times, 95)) if lime_times else None,
            "lime_num_samples": p["lime_samples"],
            "n_lime_cases": len(lime_times),
            "notes": "Explanation latency only; not end-to-end alert latency. SHAP TreeExplainer in probability space.",
        }

    # save
    global_df = pd.DataFrame(global_rows)
    global_df.to_csv(MET / "shap_global_importance.csv", index=False)
    save_json(
        MET / "shap_local_explanations.json",
        {"generated_at": utc_now(), "experiment_id": EXPERIMENT_ID, "profile": args.profile, "records": shap_local},
    )
    save_json(
        MET / "lime_local_explanations.json",
        {"generated_at": utc_now(), "experiment_id": EXPERIMENT_ID, "profile": args.profile, "records": lime_local},
    )
    pd.DataFrame(agreement_rows).to_csv(MET / "explanation_agreement.csv", index=False)
    pd.DataFrame(fidelity_rows).to_csv(MET / "explanation_fidelity.csv", index=False)
    pd.DataFrame(stability_rows).to_csv(MET / "explanation_stability.csv", index=False)
    save_json(MET / "explanation_benchmark.json", benchmark)
    save_json(
        MET / "representative_cases.json",
        {"generated_at": utc_now(), "experiment_id": EXPERIMENT_ID, "cases": representative},
    )
    # agreement/latency/stability figures
    try:
        plot_agreement(pd.DataFrame(agreement_rows), FIG / "explanation_agreement")
    except Exception as e:  # noqa: BLE001
        print("agreement plot failed", e)
    try:
        plot_latency(benchmark, FIG / "explanation_latency")
    except Exception as e:  # noqa: BLE001
        print("latency plot failed", e)
    try:
        plot_stability(pd.DataFrame(stability_rows), FIG / "explanation_stability")
    except Exception as e:  # noqa: BLE001
        print("stability plot failed", e)
    try:
        plot_fidelity(pd.DataFrame(fidelity_rows), FIG / "explanation_fidelity")
    except Exception as e:  # noqa: BLE001
        print("fidelity plot failed", e)

    manifest_out = {
        "schema_version": "1.0.0",
        "phase": "phase5",
        "profile": args.profile,
        "experiment_id": EXPERIMENT_ID,
        "generated_at": utc_now(),
        "source_experiment_manifest": str(RES / "experiments" / EXPERIMENT_ID / "experiment_manifest.json"),
        "source_experiment_manifest_sha256": sha256_file(
            RES / "experiments" / EXPERIMENT_ID / "experiment_manifest.json"
        ),
        "models": {role: {"model_id": mid, "pathway": pathway} for role, pathway, mid in model_specs},
        "config": p,
        "artifacts": {
            "global_importance": str(MET / "shap_global_importance.csv"),
            "shap_local": str(MET / "shap_local_explanations.json"),
            "lime_local": str(MET / "lime_local_explanations.json"),
            "agreement": str(MET / "explanation_agreement.csv"),
            "fidelity": str(MET / "explanation_fidelity.csv"),
            "stability": str(MET / "explanation_stability.csv"),
            "benchmark": str(MET / "explanation_benchmark.json"),
            "representative_cases": str(MET / "representative_cases.json"),
        },
        "notes": limitations()
        + [
            "Global/local explanations generated on validation fold 9 only; no threshold/model selection changed.",
            "SHAP values are in uncalibrated model probability space; calibrated deployed score is also reported.",
        ],
    }
    save_json(EXP / "explainability_manifest.json", manifest_out)
    save_json(MET / "explainability_manifest.json", manifest_out)
    print("[phase5] complete")
    print("  global rows:", len(global_df))
    print("  shap local:", len(shap_local))
    print("  lime local:", len(lime_local))


if __name__ == "__main__":
    main()
