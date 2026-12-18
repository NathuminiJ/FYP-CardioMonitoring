"""Report and figure helpers: summary statistics, Markdown tables, deterministic record selection and file output.

SYNTHETIC TEST FIXTURES: small hand-made tables and a trivial line plot; no PTB-XL data is used.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from matplotlib.figure import Figure

from ml_engine.pipeline.figures.common import (
    CLASS_COLOURS,
    SQI_COLOURS,
    SUPERCLASS_COLOURS,
    ConsistencyError,
    SkipFigure,
    binary_label,
    save_figure,
    select_representative,
    train_primary,
)
from ml_engine.pipeline.figures.phase2_signals import _lead_list
from ml_engine.pipeline.report import _class_counts, _describe
from ml_engine.pipeline.report_markdown import _pct, _table

# Okabe & Ito colour-universal-design palette (distinguishable with common colour-vision deficiencies), plus black.
OKABE_ITO = {"#E69F00", "#56B4E9", "#009E73", "#F0E442", "#0072B2", "#D55E00", "#CC79A7", "#000000"}


def test_describe_reports_robust_summary_statistics():
    summary = _describe(pd.Series([1, 2, 3, 4, 100, None, "n/a"]))
    assert summary == {"n": 5, "mean": 22.0, "sd": 43.62, "min": 1.0, "q1": 2.0,
                       "median": 3.0, "q3": 4.0, "max": 100.0}  # fmt: skip
    assert _describe(pd.Series([], dtype=float)) == {"n": 0}


def test_class_counts_count_records_and_patients_separately():
    frame = pd.DataFrame({"patient_id": [1, 1, 2, 3, 4], "label": pd.array([1, 1, 0, 0, None], dtype="Int8")})
    assert _class_counts(frame, "label") == {"records": 5, "patients": 4, "mi": 2, "non_mi": 3, "mi_fraction": 0.4}
    assert _class_counts(frame.iloc[:0], "label")["mi_fraction"] is None


def test_markdown_helpers():
    assert _table(["a", "b"], [[1, 2.5]]) == ["| a | b |", "|---|---|", "| 1 | 2.5 |", ""]
    assert (_pct(0.21234), _pct(0.5, digits=0), _pct(None)) == ("21.2%", "50%", "n/a")


def test_representative_selection_is_seeded_and_independent_of_input_order():
    pool = [5024, 12140, 77, 16055, 6982, 300]
    chosen, info = select_representative(pool, seed=42, stream="mi", rule="rule text")
    assert chosen in pool and info == {
        "stream": "mi",
        "rule": "rule text",
        "pool_size": 6,
        "seed": 42,
        "ecg_id": chosen,
    }
    shuffled = pd.Series([*reversed(pool), 77, None])  # order, duplicates and missing values do not matter
    assert select_representative(shuffled, seed=42, stream="mi", rule="rule text")[0] == chosen
    draws = {
        select_representative(range(1, 1001), seed=42, stream=stream, rule="")[0]
        for stream in ("normal", "mi", "noisy")
    }
    assert len(draws) == 3  # each figure uses its own random stream
    with pytest.raises(SkipFigure, match="empty"):
        select_representative([], seed=42, stream="mi", rule="")


def test_labels_used_by_figures_never_turn_missing_into_negative():
    assert binary_label(pd.Series(pd.array([1, 0, None], dtype="Int8"))).tolist() == [1, 0, -1]
    frame = pd.DataFrame(
        {
            "partition": ["train", "train", "validation", "train"],
            "in_primary_mi_vs_rest": [True, True, True, False],
            "primary_mi_vs_rest_label": pd.array([1, 0, 1, None], dtype="Int8"),
        }
    )
    assert train_primary(frame)["label"].tolist() == [1, 0]
    frame.loc[1, "primary_mi_vs_rest_label"] = None
    with pytest.raises(ConsistencyError):
        train_primary(frame)


def test_saved_figures_are_byte_reproducible(tmp_path):
    digests = []
    for name in ("first", "second"):
        fig = Figure(figsize=(3, 2), layout="constrained")
        ax = fig.add_subplot()
        ax.plot(np.linspace(0, 1, 50), np.sin(np.linspace(0, 6, 50)), label="synthetic")
        ax.set(xlabel="Time (s)", ylabel="Amplitude (mV)", title="Fixture")
        files = save_figure(fig, tmp_path / name, "fixture")
        assert [entry["path"].rsplit(".", 1)[1] for entry in files] == ["png", "svg"]
        digests.append([entry["sha256"] for entry in files])
    assert digests[0] == digests[1]


def test_figure_palettes_are_colour_vision_deficiency_safe():
    for palette in (CLASS_COLOURS, SQI_COLOURS, SUPERCLASS_COLOURS):
        assert {colour.upper() for colour in palette.values()} <= OKABE_ITO


def test_annotation_lead_lists_are_made_readable():
    assert _lead_list("alles, ") == "all leads ('alles')"
    assert _lead_list(" V1-V3, ") == "V1-V3"
