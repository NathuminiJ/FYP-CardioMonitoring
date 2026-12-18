"""Tests for the PTB-XL acquisition tooling (no network access)."""

from __future__ import annotations

import hashlib

import pytest

from ml_engine.data import downloader as downloader_module
from ml_engine.data.downloader import (
    PermanentDownloadError,
    ResumableDownloader,
    parse_sha256sums,
    safe_relative_path,
)
from ml_engine.data.ptbxl import (
    ALLOWED_HOSTS,
    METADATA_FILES,
    check_record_files,
    select_files,
    summarise_database,
)

DIGEST_A = "a" * 64
DIGEST_B = "b" * 64


def _downloader(tmp_path, **kwargs) -> ResumableDownloader:
    return ResumableDownloader(
        "https://physionet.org/files/ptb-xl/1.0.3/",
        tmp_path,
        user_agent="test-agent",
        allowed_hosts=ALLOWED_HOSTS,
        **kwargs,
    )


# --------------------------------------------------------------------------- checksum parsing
def test_parse_sha256sums_reads_paths_and_normalises_digests():
    text = f"# comment\n\n{DIGEST_A.upper()}  records100/00000/00001_lr.dat\n{DIGEST_B} *RECORDS\n"

    assert parse_sha256sums(text) == {"records100/00000/00001_lr.dat": DIGEST_A, "RECORDS": DIGEST_B}


@pytest.mark.parametrize(
    "line",
    [
        "not-a-digest records100/x.dat",
        f"{DIGEST_A}",
        f"{DIGEST_A} ../../etc/passwd",
        f"{DIGEST_A} /etc/passwd",
    ],
)
def test_parse_sha256sums_rejects_malformed_or_unsafe_lines(line):
    with pytest.raises(ValueError):
        parse_sha256sums(line)


@pytest.mark.parametrize("path", ["", "/abs/file", "../escape", "records100/../../escape", "records100\\x.dat"])
def test_safe_relative_path_rejects_traversal(path):
    with pytest.raises(ValueError):
        safe_relative_path(path)


# --------------------------------------------------------------------------- file selection
def _checksums() -> dict[str, str]:
    checksums = {name: DIGEST_A for name in METADATA_FILES}
    checksums.update(
        {
            "records100/00000/00001_lr.dat": DIGEST_A,
            "records100/00000/00001_lr.hea": DIGEST_A,
            "records500/00000/00001_hr.dat": DIGEST_B,
            "records500/00000/00001_hr.hea": DIGEST_B,
        }
    )
    return checksums


def test_metadata_scope_selects_only_metadata_files():
    selected = [path for path, _ in select_files(_checksums(), "metadata")]

    assert selected == list(METADATA_FILES)


def test_records100_scope_never_selects_500hz_files():
    selected = [path for path, _ in select_files(_checksums(), "records100")]

    assert "records100/00000/00001_lr.dat" in selected
    assert "records100/00000/00001_lr.hea" in selected
    assert not any(path.startswith("records500/") for path in selected)


def test_select_files_rejects_unknown_scope_and_incomplete_checksum_list():
    with pytest.raises(ValueError):
        select_files(_checksums(), "records500")
    incomplete = _checksums()
    del incomplete["ptbxl_database.csv"]
    with pytest.raises(ValueError):
        select_files(incomplete, "metadata")


# --------------------------------------------------------------------------- integrity checks
def _row(ecg_id: str, patient_id: str, fold: int) -> dict[str, str]:
    return {
        "ecg_id": ecg_id,
        "patient_id": patient_id,
        "strat_fold": str(fold),
        "filename_lr": f"records100/00000/{int(ecg_id):05d}_lr",
    }


def test_summarise_database_confirms_patient_level_separation():
    rows = [_row("1", "p1", 1), _row("2", "p1", 1), _row("3", "p2", 10)]

    summary = summarise_database(rows)

    assert summary["record_count"] == 3
    assert summary["unique_patients"] == 2
    assert summary["records_per_strat_fold"] == {"1": 2, "10": 1}
    assert summary["patient_level_separation_holds"] is True


def test_summarise_database_detects_patient_leakage_and_duplicates():
    rows = [_row("1", "p1", 1), _row("2", "p1", 10), _row("2", "p3", 3)]

    summary = summarise_database(rows)

    assert summary["patient_level_separation_holds"] is False
    assert summary["example_patients_spanning_folds"] == ["p1"]
    assert summary["duplicate_ecg_ids"] == 1


def test_check_record_files_reports_missing_wfdb_files(tmp_path):
    record_dir = tmp_path / "records100" / "00000"
    record_dir.mkdir(parents=True)
    (record_dir / "00001_lr.hea").write_text("header")
    (record_dir / "00001_lr.dat").write_bytes(b"\x00")
    (record_dir / "00002_lr.hea").write_text("header")

    result = check_record_files([_row("1", "p1", 1), _row("2", "p2", 2)], tmp_path)

    assert result["files_expected"] == 4
    assert result["files_missing"] == 1
    assert result["example_missing_files"] == ["records100/00000/00002_lr.dat"]


# --------------------------------------------------------------------------- downloader behaviour
def test_downloader_rejects_insecure_or_unlisted_sources(tmp_path):
    with pytest.raises(ValueError):
        ResumableDownloader("http://physionet.org/files/", tmp_path, user_agent="t", allowed_hosts=ALLOWED_HOSTS)
    with pytest.raises(ValueError):
        ResumableDownloader("https://example.com/files/", tmp_path, user_agent="t", allowed_hosts=ALLOWED_HOSTS)


def test_downloader_refuses_redirect_to_unlisted_host(tmp_path):
    with pytest.raises(PermanentDownloadError):
        _downloader(tmp_path)._open("https://attacker.example/ptb-xl/RECORDS", {})


def test_fetch_writes_verified_file_atomically(tmp_path, monkeypatch):
    payload = b"wfdb-signal-bytes"
    downloader = _downloader(tmp_path)

    def fake_download(relative, part):
        part.write_bytes(payload)
        return len(payload)

    monkeypatch.setattr(downloader, "_download_to_part", fake_download)
    result = downloader.fetch("records100/00000/00001_lr.dat", hashlib.sha256(payload).hexdigest())

    target = tmp_path / "records100" / "00000" / "00001_lr.dat"
    assert result.status == "downloaded"
    assert target.read_bytes() == payload
    assert not target.with_name("00001_lr.dat.part").exists()


def test_fetch_skips_existing_file_with_matching_checksum(tmp_path, monkeypatch):
    payload = b"already-downloaded"
    (tmp_path / "RECORDS").write_bytes(payload)
    downloader = _downloader(tmp_path)
    monkeypatch.setattr(downloader, "_download_to_part", pytest.fail)

    result = downloader.fetch("RECORDS", hashlib.sha256(payload).hexdigest())

    assert result.status == "verified-existing"


def test_fetch_replaces_corrupt_existing_file(tmp_path, monkeypatch):
    good = b"correct-content"
    (tmp_path / "RECORDS").write_bytes(b"corrupted")
    downloader = _downloader(tmp_path)

    def fake_download(relative, part):
        part.write_bytes(good)
        return len(good)

    monkeypatch.setattr(downloader, "_download_to_part", fake_download)
    result = downloader.fetch("RECORDS", hashlib.sha256(good).hexdigest())

    assert result.status == "downloaded"
    assert (tmp_path / "RECORDS").read_bytes() == good


def test_fetch_never_keeps_file_that_fails_checksum(tmp_path, monkeypatch):
    downloader = _downloader(tmp_path, max_attempts=2, backoff_base=0.0)
    monkeypatch.setattr(downloader_module.random, "uniform", lambda a, b: 0.0)

    def fake_download(relative, part):
        part.write_bytes(b"tampered")
        return 8

    monkeypatch.setattr(downloader, "_download_to_part", fake_download)
    result = downloader.fetch("RECORDS", DIGEST_A)

    assert result.status == "failed"
    assert result.attempts == 2
    assert "SHA-256 mismatch" in result.error
    assert not (tmp_path / "RECORDS").exists()
    assert not (tmp_path / "RECORDS.part").exists()


def test_fetch_stops_retrying_after_permanent_error(tmp_path, monkeypatch):
    downloader = _downloader(tmp_path)
    calls = []

    def fake_download(relative, part):
        calls.append(relative)
        raise PermanentDownloadError("HTTP 404")

    monkeypatch.setattr(downloader, "_download_to_part", fake_download)
    result = downloader.fetch("RECORDS", DIGEST_A)

    assert result.status == "failed"
    assert len(calls) == 1
