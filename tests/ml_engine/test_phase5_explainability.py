import numpy as np

from ml_engine.explainability.engine import (
    clinician_summary,
    contribution_rows,
    feature_meta,
    jaccard,
    patient_summary,
    rank_agreement,
)


class DummyLM:
    def __init__(self):
        self.transformed_names = ["f1", "missingindicator_f2", "f3"]
        self.feature_specs = {
            "f1": {
                "feature_id": "f1",
                "description": "Lead II ST level",
                "unit": "mV",
                "lead": "II",
                "group": "morphology",
            },
            "f2": {
                "feature_id": "f2",
                "description": "Lead V5 mean",
                "unit": "mV",
                "lead": "V5",
                "group": "time_domain",
            },
            "f3": {
                "feature_id": "f3",
                "description": "Global QTc",
                "unit": "ms",
                "lead": "global",
                "group": "morphology",
            },
        }
        self.threshold = 0.3
        self.model = type("M", (), {"model_version": "1.0.0"})()
        self.model_id = "dummy__v1"
        self.model_family = "xgboost"
        self.pathway = "A_multilead"
        self.role = "clinical"


def test_feature_meta_maps_missing_indicator():
    lm = DummyLM()
    m = feature_meta(lm, "missingindicator_f2")
    assert m["is_missingness_indicator"] is True
    assert m["raw_feature_name"] == "f2"
    assert m["lead"] == "V5"
    assert m["unit"] == "mV"


def test_contribution_rows_sorted_and_ranked():
    lm = DummyLM()
    top, all_rows = contribution_rows(lm, np.array([1.0, 0.0, 2.0]), np.array([0.1, -0.5, 0.2]), top_n=2)
    assert [r["rank"] for r in all_rows] == [1, 2, 3]
    assert top[0]["feature_name"] == "missingindicator_f2"
    assert top[0]["direction"] == "decreased_mi_score"
    assert len(top) == 2


def test_summaries_are_cautious():
    lm = DummyLM()
    top, _ = contribution_rows(lm, np.array([1.0, 0.0, 2.0]), np.array([0.1, -0.5, 0.2]), top_n=3)
    c = clinician_summary(top, 0.7, 0.3, 1)
    p = patient_summary(0.7, 0.3, 1)
    assert "not a clinical diagnosis" in c.lower()
    assert "model" in c.lower()
    assert "not a medical diagnosis" in p.lower()
    assert "cannot confirm" in p.lower() or "does not confirm" in p.lower()


def test_jaccard_and_rank_agreement():
    assert jaccard(["a", "b"], ["b", "c"]) == 1 / 3
    assert rank_agreement(["a", "b"], ["b", "c"]) == 0.5
