"""Binary myocardial-infarction (MI) label engineering and cohort definitions for PTB-XL.

Definitions (fixed before any model training; rationale in
``documentation/requirements/dataset-selection-and-justification.md``):

* An *MI statement* is any SCP statement whose ``diagnostic_class`` in ``scp_statements.csv`` is ``MI``
  (14 statements in v1.0.3, sub-classes AMI, IMI, LMI and PMI).
* A *diagnostic statement* is any statement with ``diagnostic == 1`` (44 statements). Form-only and rhythm-only
  statements are not diagnostic. Diagnostic statements with likelihood 0 ("likelihood unknown") still count as
  diagnostic statements.
* ``label_mi_primary`` (primary target):
    - 1 when the highest MI likelihood is >= 50 (at least "possible / probably / suspected", Wagner et al. 2020);
    - 0 when the record has at least one diagnostic statement and no MI statement at any likelihood;
    - missing (record ineligible) when every MI statement is below 50 (15 = "cannot be excluded",
      35 = "consider / suggest"), because such records are neither confidently positive nor negative, or when the
      record has no diagnostic statement at all.
* ``label_mi_any`` reproduces the published benchmark convention (any MI statement at any likelihood counts).
* ``label_mi_strict`` keeps only likelihood-100 MI statements as positives (sensitivity analysis).

A negative label means "no MI statement in this ECG report". It does not mean the patient is healthy, and it is not
clinical proof that MI is absent: many negatives carry other abnormal findings (``negative_subtype``).
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

from ml_engine.config import LabelConfig
from ml_engine.ptbxl.metadata import parse_scp_codes

NORM_CODE = "NORM"
PRIMARY_COHORT = "primary_mi_vs_rest"
SENSITIVITY_COHORT = "sensitivity_mi_vs_norm"
COHORTS = (PRIMARY_COHORT, SENSITIVITY_COHORT)

# Stable exclusion reason codes, in the order they are evaluated. A record is assigned the first reason that applies;
# every applicable reason is also kept in ``all_reasons``.
REASON_METADATA = "metadata_validation_error"
REASON_INTEGRITY = "signal_integrity_failure"
REASON_NO_DIAGNOSTIC = "no_diagnostic_statement"
REASON_MI_UNCERTAIN = "mi_uncertain_low_likelihood"
REASON_NOT_PURE_NORMAL = "control_not_pure_normal"
REASON_NORMAL_LOW_LIKELIHOOD = "control_normal_low_likelihood"
REASON_AGE = "age_under_18_outside_target_population"
REASON_AGE_UNKNOWN = "age_unknown"
REASON_QUALITY = "signal_quality_unusable"
REASON_PROCESSING = "feature_processing_failure"

STAGE_BY_REASON = {
    REASON_METADATA: "metadata_validation",
    REASON_INTEGRITY: "signal_integrity",
    REASON_NO_DIAGNOSTIC: "label_eligibility",
    REASON_MI_UNCERTAIN: "label_eligibility",
    REASON_NOT_PURE_NORMAL: "label_eligibility",
    REASON_NORMAL_LOW_LIKELIHOOD: "label_eligibility",
    REASON_AGE: "population_eligibility",
    REASON_AGE_UNKNOWN: "population_eligibility",
    REASON_QUALITY: "signal_quality",
    REASON_PROCESSING: "feature_extraction",
}


def mi_statements(statements: pd.DataFrame, config: LabelConfig) -> list[str]:
    diagnostic = statements[statements["diagnostic"]]
    return sorted(diagnostic.index[diagnostic["diagnostic_class"].eq(config.mi_diagnostic_class)])


def _join(values) -> str:
    return "|".join(sorted(values))


def build_label_table(database: pd.DataFrame, statements: pd.DataFrame, config: LabelConfig) -> pd.DataFrame:
    """Derive labels and descriptive diagnostic attributes for every record (no record is dropped here)."""
    diagnostic = statements[statements["diagnostic"]]
    code_class = diagnostic["diagnostic_class"].to_dict()
    code_subclass = diagnostic["diagnostic_subclass"].to_dict()
    mi_codes = set(mi_statements(statements, config))
    rows = []
    for ecg_id, text in zip(database["ecg_id"].astype(int), database["scp_codes"], strict=True):
        codes = parse_scp_codes(text)
        diag = {code: likelihood for code, likelihood in codes.items() if code in code_class}
        mi = {code: likelihood for code, likelihood in diag.items() if code in mi_codes}
        mi_max = max(mi.values()) if mi else math.nan
        has_diag = bool(diag)
        superclasses = {code_class[code] for code in diag}
        superclasses_confident = {code_class[code] for code, likelihood in diag.items() if likelihood >= 50}
        norm_likelihood = diag.get(NORM_CODE, math.nan)
        if mi:
            primary = 1 if mi_max >= config.mi_min_likelihood else pd.NA
            strict = 1 if mi_max >= config.strict_mi_min_likelihood else pd.NA
        elif has_diag:
            primary, strict = 0, 0
        else:
            primary, strict = pd.NA, pd.NA
        is_negative = has_diag and not mi
        if is_negative:
            others = superclasses - {NORM_CODE}
            if NORM_CODE in superclasses:
                negative_subtype = "normal_with_other" if others else "normal_only"
            else:
                negative_subtype = "other_abnormal"
        else:
            negative_subtype = None
        pure_normal = set(diag) == {NORM_CODE}
        rows.append(
            {
                "ecg_id": ecg_id,
                "n_statements": len(codes),
                "n_diagnostic_statements": len(diag),
                "has_diagnostic_statement": has_diag,
                "diagnostic_superclasses": _join(superclasses),
                "diagnostic_superclasses_ge50": _join(superclasses_confident),
                "diagnostic_subclasses": _join({code_subclass[code] for code in diag if code_subclass[code]}),
                "mi_codes": _join(mi),
                "mi_subclasses": _join({code_subclass[code] for code in mi}),
                "mi_max_likelihood": mi_max,
                "norm_likelihood": norm_likelihood,
                "pure_normal": pure_normal,
                "label_mi_any": int(bool(mi)) if (mi or has_diag) else pd.NA,
                "label_mi_primary": primary,
                "label_mi_strict": strict,
                "negative_subtype": negative_subtype,
            }
        )
    table = pd.DataFrame(rows)
    for column in ("label_mi_any", "label_mi_primary", "label_mi_strict"):
        table[column] = table[column].astype("Int8")
    return table


def cohort_reasons(row: pd.Series, cohort: str, config: LabelConfig) -> list[str]:
    """Every exclusion reason that applies to one record for one cohort, in evaluation order."""
    reasons: list[str] = []
    if row.get("metadata_error", False):
        reasons.append(REASON_METADATA)
    if not row.get("integrity_ok", True):
        reasons.append(REASON_INTEGRITY)
    if not row["has_diagnostic_statement"]:
        reasons.append(REASON_NO_DIAGNOSTIC)
    elif pd.isna(row["label_mi_primary"]):
        reasons.append(REASON_MI_UNCERTAIN)
    elif cohort == SENSITIVITY_COHORT and row["label_mi_primary"] == 0:
        if not row["pure_normal"]:
            reasons.append(REASON_NOT_PURE_NORMAL)
        elif not row["norm_likelihood"] >= config.normal_min_likelihood:
            reasons.append(REASON_NORMAL_LOW_LIKELIHOOD)
    age = row["age_years"]
    if pd.isna(age):
        reasons.append(REASON_AGE_UNKNOWN)
    elif age < config.min_age_years:
        reasons.append(REASON_AGE)
    if row.get("quality_unusable", False):
        reasons.append(REASON_QUALITY)
    if row.get("processing_failed", False):
        reasons.append(REASON_PROCESSING)
    return reasons


def apply_cohorts(frame: pd.DataFrame, config: LabelConfig) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Add ``in_<cohort>`` and ``<cohort>_label`` columns and return ``(frame, exclusion_manifest)``.

    ``frame`` must contain the label table merged with ``patient_id``, ``strat_fold``, ``age_years`` and,
    when available, ``metadata_error``, ``integrity_ok``, ``quality_unusable`` and ``processing_failed``.
    """
    frame = frame.copy()
    exclusions = []
    for cohort in COHORTS:
        reasons = frame.apply(lambda row, cohort=cohort: cohort_reasons(row, cohort, config), axis=1)
        eligible = reasons.map(len).eq(0)
        frame[f"in_{cohort}"] = eligible
        frame[f"{cohort}_label"] = frame["label_mi_primary"].where(eligible).astype("Int8")
        excluded = frame.loc[~eligible, ["ecg_id", "patient_id", "strat_fold", "label_mi_any", "mi_max_likelihood"]]
        excluded = excluded.assign(
            cohort=cohort,
            reason_code=reasons[~eligible].map(lambda values: values[0]),
            all_reasons=reasons[~eligible].map(lambda values: "|".join(values)),
        )
        excluded["stage"] = excluded["reason_code"].map(STAGE_BY_REASON)
        exclusions.append(excluded)
    manifest = pd.concat(exclusions, ignore_index=True)
    manifest["detail"] = manifest["reason_code"].map(_reason_detail)
    columns = [
        "ecg_id",
        "patient_id",
        "strat_fold",
        "cohort",
        "stage",
        "reason_code",
        "all_reasons",
        "detail",
        "label_mi_any",
        "mi_max_likelihood",
    ]
    return frame, manifest[columns].sort_values(["cohort", "ecg_id"]).reset_index(drop=True)


def _reason_detail(reason: str) -> str:
    return {
        REASON_METADATA: "Metadata failed validation (identifier, path, fold or SCP parsing error).",
        REASON_INTEGRITY: "WFDB record unreadable or failed header/checksum/shape validation.",
        REASON_NO_DIAGNOSTIC: "No diagnostic SCP statement (form/rhythm only), so MI status cannot be assigned.",
        REASON_MI_UNCERTAIN: "All MI statements have likelihood < 50 ('cannot be excluded' or 'consider').",
        REASON_NOT_PURE_NORMAL: "Non-MI record with diagnostic statements other than NORM (MI-vs-normal cohort).",
        REASON_NORMAL_LOW_LIKELIHOOD: "NORM statement likelihood < 50 (MI-vs-normal cohort).",
        REASON_AGE: "Age < 18 years; outside the adult post-ACS target population.",
        REASON_AGE_UNKNOWN: "Age missing or implausible.",
        REASON_QUALITY: "Signal quality hard failure in the leads required by the pathway.",
        REASON_PROCESSING: "Feature extraction raised an error for this record (see the processing failure log).",
    }[reason]


def label_report(frame: pd.DataFrame, statements: pd.DataFrame, config: LabelConfig) -> dict:
    """Actual counts behind every label decision, for the label-mapping report."""
    mi_frame = frame[frame["mi_codes"].ne("")]
    likelihood_counts = mi_frame["mi_max_likelihood"].value_counts().sort_index()
    statement_counts = {}
    for code in mi_statements(statements, config):
        statement_counts[code] = int(frame["mi_codes"].str.split("|").map(lambda codes, c=code: c in codes).sum())

    def label_counts(column: str) -> dict:
        counts = frame[column].value_counts(dropna=False)
        return {
            "positive": int(counts.get(1, 0)),
            "negative": int(counts.get(0, 0)),
            "unassigned": int(frame[column].isna().sum()),
        }

    report = {
        "mi_statements": mi_statements(statements, config),
        "mi_min_likelihood_primary": config.mi_min_likelihood,
        "records_total": int(len(frame)),
        "records_with_any_mi_statement": int(len(mi_frame)),
        "records_without_diagnostic_statement": int((~frame["has_diagnostic_statement"]).sum()),
        "records_with_only_likelihood0_diagnostic": None,
        "max_mi_likelihood_distribution": {str(int(k)): int(v) for k, v in likelihood_counts.items()},
        "records_per_mi_statement": statement_counts,
        "label_mi_primary": label_counts("label_mi_primary"),
        "label_mi_any": label_counts("label_mi_any"),
        "label_mi_strict": label_counts("label_mi_strict"),
        "negative_subtypes": {
            str(k): int(v) for k, v in frame["negative_subtype"].value_counts(dropna=True).sort_index().items()
        },
        "mi_subclass_combinations": {
            str(k): int(v) for k, v in mi_frame["mi_subclasses"].value_counts().sort_index().items()
        },
    }
    return report


def superclass_matrix(frame: pd.DataFrame) -> pd.DataFrame:
    """One boolean column per diagnostic superclass (any likelihood), for EDA of multi-label combinations."""
    classes = sorted({c for value in frame["diagnostic_superclasses"] for c in value.split("|") if c})
    matrix = pd.DataFrame({"ecg_id": frame["ecg_id"]})
    for name in classes:
        matrix[name] = frame["diagnostic_superclasses"].str.split("|").map(lambda values, n=name: n in values)
    return matrix


def likelihood_zero_only(database: pd.DataFrame, statements: pd.DataFrame) -> np.ndarray:
    """ECG ids whose diagnostic statements all have likelihood 0 (still diagnostic, likelihood unknown)."""
    diagnostic = set(statements.index[statements["diagnostic"]])
    ids = []
    for ecg_id, text in zip(database["ecg_id"].astype(int), database["scp_codes"], strict=True):
        diag = [likelihood for code, likelihood in parse_scp_codes(text).items() if code in diagnostic]
        if diag and max(diag) == 0:
            ids.append(ecg_id)
    return np.array(ids, dtype=int)
