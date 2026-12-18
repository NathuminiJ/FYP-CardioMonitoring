"""Integration tests against the real PTB-XL 1.0.3 records and the full processed outputs (marker: dataset).

Skipped automatically when the dataset download or the processed outputs are not present on this machine.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from ml_engine.config import PTBXL_LEADS, ProcessingConfig
from ml_engine.features.extractor import extract_record
from ml_engine.features.registry import PATHWAY_A, PATHWAY_B, PATHWAYS, STAGE_BASELINE, STAGE_MORPHOLOGY
from ml_engine.pipeline.assemble import ML_READY_FILES, QUALITY_CLASS_COLUMN, column_roles, combine_features
from ml_engine.pipeline.feature_qa import FAIL, validate_table
from ml_engine.pipeline.io import read_json, sha256_file
from ml_engine.pipeline.runner import stage_cache_key
from ml_engine.ptbxl.labels import build_label_table, superclass_matrix
from ml_engine.ptbxl.metadata import load_database, load_statements
from ml_engine.ptbxl.records import load_record

pytestmark = pytest.mark.dataset

N_RECORDS = 21_799
PRIMARY_RECORDS = 19_920
SENSITIVITY_RECORDS = 13_042
# Deterministically selected representative records of the Phase 2-3 figures (normal, MI, noisy, filtered, ST,
# delineation); all are members of the primary cohort.
REPRESENTATIVE_IDS = (12140, 5024, 16055, 6982, 5645, 15345)


@pytest.fixture(scope="module")
def split_manifest(ptbxl_layout) -> pd.DataFrame:
    return pd.read_parquet(ptbxl_layout.splits_dir / "split_manifest.parquet")


@pytest.fixture(scope="module")
def ml_ready(ptbxl_layout) -> dict[str, pd.DataFrame]:
    return {
        pathway: pd.read_parquet(ptbxl_layout.ml_ready_dir / f"{name}.parquet")
        for pathway, name in ML_READY_FILES.items()
    }


@pytest.fixture(scope="module")
def schemas(ptbxl_layout) -> dict[str, dict]:
    return {
        pathway: read_json(ptbxl_layout.ml_ready_dir / f"schema_{name}.json")
        for pathway, name in ML_READY_FILES.items()
    }


def test_real_record_has_the_documented_format(ptbxl_layout, split_manifest):
    filename = split_manifest.set_index("ecg_id").loc[12140, "filename_lr"]
    record = load_record(ptbxl_layout.paths.raw_dir, filename, 12140)
    assert record.signal_mv.shape == (1000, 12) and record.fs_hz == 100.0 and record.duration_s == 10.0
    assert record.leads == PTBXL_LEADS and set(record.units) == {"mV"} and record.n_invalid_samples == 0
    assert np.isfinite(record.signal_mv).all() and 0.1 < np.ptp(record.lead("II")) < 10.0  # millivolt scale


def test_official_folds_give_patient_disjoint_partitions(split_manifest):
    assert len(split_manifest) == N_RECORDS and split_manifest["ecg_id"].is_unique
    expected = split_manifest["strat_fold"].map(
        lambda fold: "train" if fold <= 8 else ("validation" if fold == 9 else "test")
    )
    assert split_manifest["partition"].eq(expected).all()
    assert split_manifest.groupby("patient_id")["partition"].nunique().max() == 1
    train = split_manifest["partition"].eq("train")
    assert split_manifest.loc[train, "cv_fold"].eq(split_manifest.loc[train, "strat_fold"]).all()
    assert split_manifest.loc[~train, "cv_fold"].isna().all()  # held-out folds never enter cross-validation


def test_scp_parsing_reproduces_the_superclass_counts_published_for_ptbxl_1_0_3(ptbxl_layout):
    # Independent reference: the superclass table on the PhysioNet PTB-XL 1.0.3 page (statements at any likelihood).
    raw_dir = ptbxl_layout.paths.raw_dir
    labels = build_label_table(load_database(raw_dir), load_statements(raw_dir), ProcessingConfig().labels)
    counts = superclass_matrix(labels).drop(columns="ecg_id").sum().to_dict()
    assert counts == {"NORM": 9514, "MI": 5469, "STTC": 5235, "CD": 4898, "HYP": 2649}
    assert int(labels["label_mi_any"].eq(1).sum()) == 5469


@pytest.mark.parametrize("pathway", PATHWAYS)
def test_every_record_is_either_a_cohort_member_or_has_a_recorded_exclusion(ptbxl_layout, ml_ready, pathway):
    exclusions = pd.read_parquet(ptbxl_layout.exclusions_dir / "exclusion_manifest.parquet")
    table = ml_ready[pathway]
    for cohort, size in (("primary_mi_vs_rest", PRIMARY_RECORDS), ("sensitivity_mi_vs_norm", SENSITIVITY_RECORDS)):
        members = set(table.loc[table[f"in_{cohort}"], "ecg_id"])
        excluded = exclusions.loc[exclusions["pathway"].eq(pathway) & exclusions["cohort"].eq(cohort), "ecg_id"]
        assert len(members) == size and excluded.is_unique
        assert members.isdisjoint(excluded) and len(members) + len(excluded) == N_RECORDS
    assert table["in_primary_mi_vs_rest"].all() and table["primary_mi_vs_rest_label"].isin([0, 1]).all()


@pytest.mark.parametrize("pathway", PATHWAYS)
def test_ml_ready_tables_match_their_schema_and_pass_quality_assurance(ptbxl_layout, ml_ready, schemas, pathway):
    table, schema = ml_ready[pathway], schemas[pathway]
    assert schema["sha256"] == sha256_file(ptbxl_layout.ml_ready_dir / f"{ML_READY_FILES[pathway]}.parquet")
    assert schema["n_rows"] == len(table) == PRIMARY_RECORDS and table["ecg_id"].is_unique
    assert (
        schema["roles"] == column_roles(pathway) and schema["feature_count"] == {PATHWAY_A: 397, PATHWAY_B: 45}[pathway]
    )
    failed = [
        check["check"]
        for check in validate_table(table, pathway, schema, ProcessingConfig())
        if check["status"] == FAIL
    ]
    assert failed == []


def test_processed_outputs_were_produced_by_the_current_configuration_and_code(schemas):
    config = ProcessingConfig()
    expected = {stage: f"{stage}-{stage_cache_key(config, stage)}" for stage in (STAGE_BASELINE, STAGE_MORPHOLOGY)}
    for schema in schemas.values():
        assert schema["processing_cache_keys"] == expected  # cache directory names: <stage>-<configuration hash>


def test_re_extracting_real_records_reproduces_the_stored_rows(ptbxl_layout, split_manifest, ml_ready):
    config, filenames = ProcessingConfig(), split_manifest.set_index("ecg_id")["filename_lr"]
    outputs = {
        stage: [extract_record(ptbxl_layout.paths.raw_dir, filenames[i], i, config, stage) for i in REPRESENTATIVE_IDS]
        for stage in (STAGE_BASELINE, STAGE_MORPHOLOGY)
    }
    assert not any(output["failures"] for stage_outputs in outputs.values() for output in stage_outputs)
    rows = {}
    for stage, stage_outputs in outputs.items():
        tables = [table for table in stage_outputs[0] if table != "failures"]
        rows[stage] = {table: pd.DataFrame([row for out in stage_outputs for row in out[table]]) for table in tables}
    for pathway, suffix in ((PATHWAY_A, "A"), (PATHWAY_B, "B")):
        fresh = combine_features(
            rows[STAGE_BASELINE][f"features_{suffix}"], rows[STAGE_MORPHOLOGY][f"morph_{suffix}"], pathway
        )
        stored = ml_ready[pathway].set_index("ecg_id").loc[list(REPRESENTATIVE_IDS)].sort_index()
        features = column_roles(pathway)["feature"]
        np.testing.assert_array_equal(fresh[features].to_numpy(), stored[features].to_numpy())
        quality = rows[STAGE_BASELINE]["quality"].set_index("ecg_id").sort_index()[QUALITY_CLASS_COLUMN[pathway]]
        assert quality.tolist() == stored[QUALITY_CLASS_COLUMN[pathway]].tolist()
