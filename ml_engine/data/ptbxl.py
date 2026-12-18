"""PTB-XL v1.0.3 acquisition, verification and provenance recording.

Run from the project root (works with the system ``python3`` or ``.venv``)::

    python3 -m ml_engine.data.ptbxl download --scope metadata
    python3 -m ml_engine.data.ptbxl download --scope records100 --workers 8
    python3 -m ml_engine.data.ptbxl verify --scope records100
    python3 -m ml_engine.data.ptbxl status

Design notes
------------
* Only the 100 Hz waveforms (``records100/``) are selected; the 500 Hz
  waveforms (``records500/``) are never requested.
* The canonical PhysioNet directory layout is preserved under
  ``datasets/raw/ptb-xl/1.0.3/`` so that ``filename_lr`` paths from
  ``ptbxl_database.csv`` resolve directly with ``wfdb.read_record``.
* Every file is verified against the official ``SHA256SUMS.txt``.
* Provenance (source, licence, citations, timestamps, counts, checksums) is
  written to ``datasets/metadata/`` so that every experiment can be traced back
  to an exact dataset release.
"""

from __future__ import annotations

import argparse
import csv
import json
import platform
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple
from urllib.parse import urlsplit

from ml_engine.data.downloader import (
    FileResult,
    ProgressSnapshot,
    ResumableDownloader,
    parse_sha256sums,
    sha256_of_file,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RAW_DIR = PROJECT_ROOT / "datasets" / "raw" / "ptb-xl" / "1.0.3"
DEFAULT_METADATA_DIR = PROJECT_ROOT / "datasets" / "metadata"

TOOL_NAME = "FYP-CardioMonitoring PTB-XL acquisition"
TOOL_VERSION = "1.0.0"
USER_AGENT = f"FYP-CardioMonitoring-PTBXL/{TOOL_VERSION} (academic research; resumable checksum-verified download)"

DATASET_INFO: Dict[str, object] = {
    "name": "PTB-XL, a large publicly available electrocardiography dataset",
    "short_name": "PTB-XL",
    "slug": "ptb-xl",
    "version": "1.0.3",
    "published": "2022-11-09",
    "landing_page": "https://physionet.org/content/ptb-xl/1.0.3/",
    "files_url": "https://physionet.org/files/ptb-xl/1.0.3/",
    "doi": "10.13026/kfzx-aw45",
    "license": "Creative Commons Attribution 4.0 International Public License (CC BY 4.0)",
    "access_policy": "Open Access",
    "data_category": "real-world retrospective clinical 12-lead ECG (de-identified, public)",
    # Both figures appear on the v1.0.3 landing page (abstract vs. page meta description).
    "published_record_counts": {"abstract": 21799, "meta_description": 21801},
    "published_patient_count": 18869,
    "citations": [
        "Wagner, P., Strodthoff, N., Bousseljot, R., Samek, W., & Schaeffter, T. (2022). PTB-XL, a large "
        "publicly available electrocardiography dataset (version 1.0.3). PhysioNet. RRID:SCR_007345. "
        "https://doi.org/10.13026/kfzx-aw45",
        "Wagner, P., Strodthoff, N., Bousseljot, R.-D., Kreiseler, D., Lunze, F.I., Samek, W., Schaeffter, T. "
        "(2020). PTB-XL: A Large Publicly Available ECG Dataset. Scientific Data. "
        "https://doi.org/10.1038/s41597-020-0495-6",
        "Pollard, T., Moody, B. E., Lehman, L., Gow, B., Fernandes, C., Xie, C., Johnson, A., Mark, R. G., & "
        "Heldt, T. (2026). PhysioNet as a global platform for biomedical research. Nature Health. "
        "https://doi.org/10.1038/s44360-026-00096-z",
    ],
}

CHECKSUM_FILE = "SHA256SUMS.txt"
METADATA_FILES: Tuple[str, ...] = (
    "LICENSE.txt",
    "RECORDS",
    "example_physionet.py",
    "ptbxl_database.csv",
    "scp_statements.csv",
    "ptbxl_v102_changelog.txt",
    "ptbxl_v103_changelog.txt",
)
SCOPES = ("metadata", "records100")
ALLOWED_HOSTS = ("physionet.org", "physionet-open.s3.amazonaws.com")
RECOMMENDED_SPLIT = {
    "train_folds": list(range(1, 9)),
    "validation_fold": 9,
    "test_fold": 10,
    "rationale": "Folds 9 and 10 contain records that underwent at least one human evaluation and are "
    "recommended by the dataset authors for validation and testing; all records of a patient share a fold.",
}


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def select_files(checksums: Dict[str, str], scope: str) -> List[Tuple[str, str]]:
    """Return ``(relative_path, sha256)`` pairs for a scope, never including 500 Hz data."""
    if scope not in SCOPES:
        raise ValueError(f"Unknown scope {scope!r}; expected one of {SCOPES}")
    missing = [name for name in METADATA_FILES if name not in checksums]
    if missing:
        raise ValueError(f"Checksum list is missing expected metadata files: {missing}")
    selected = [(name, checksums[name]) for name in METADATA_FILES]
    if scope == "records100":
        selected.extend((path, digest) for path, digest in sorted(checksums.items()) if path.startswith("records100/"))
    if any(path.startswith("records500/") for path, _ in selected):
        raise AssertionError("500 Hz files must never be selected")
    return selected


def read_database_csv(path: Path) -> List[Dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def summarise_database(rows: Sequence[Dict[str, str]]) -> Dict[str, object]:
    """Integrity statistics for ptbxl_database.csv, including a patient-level leakage check."""
    ecg_ids = [row["ecg_id"] for row in rows]
    patient_folds: Dict[str, set] = defaultdict(set)
    fold_counts: Counter = Counter()
    for row in rows:
        fold = int(row["strat_fold"])
        fold_counts[fold] += 1
        patient_folds[row["patient_id"]].add(fold)
    patients_in_multiple_folds = sorted(pid for pid, folds in patient_folds.items() if len(folds) > 1)
    return {
        "record_count": len(rows),
        "unique_ecg_ids": len(set(ecg_ids)),
        "duplicate_ecg_ids": len(ecg_ids) - len(set(ecg_ids)),
        "unique_patients": len(patient_folds),
        "records_per_strat_fold": {str(k): fold_counts[k] for k in sorted(fold_counts)},
        "patients_spanning_multiple_folds": len(patients_in_multiple_folds),
        "patient_level_separation_holds": not patients_in_multiple_folds,
        "example_patients_spanning_folds": patients_in_multiple_folds[:10],
    }


def check_record_files(rows: Sequence[Dict[str, str]], raw_dir: Path) -> Dict[str, object]:
    """Confirm every ``filename_lr`` record has both its WFDB header and signal file on disk."""
    missing: List[str] = []
    for row in rows:
        base = raw_dir / row["filename_lr"]
        for suffix in (".hea", ".dat"):
            if not base.with_name(base.name + suffix).exists():
                missing.append(row["filename_lr"] + suffix)
    return {
        "records_expected": len(rows),
        "files_expected": len(rows) * 2,
        "files_missing": len(missing),
        "example_missing_files": missing[:10],
    }


class PTBXLAcquisition:
    def __init__(self, raw_dir: Path, metadata_dir: Path, *, use_mirror: bool = True) -> None:
        self.raw_dir = Path(raw_dir)
        self.metadata_dir = Path(metadata_dir)
        self.use_mirror = use_mirror
        self.provenance_path = self.metadata_dir / "ptbxl_provenance.json"
        self.verification_path = self.metadata_dir / "ptbxl_verification_report.json"

    # ----------------------------------------------------------- provenance
    def _load_provenance(self) -> Dict[str, object]:
        if self.provenance_path.exists():
            return json.loads(self.provenance_path.read_text(encoding="utf-8"))
        return {"dataset": DATASET_INFO, "runs": []}

    def _save_json(self, path: Path, payload: Dict[str, object]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(json.dumps(payload, indent=2, sort_keys=False) + "\n", encoding="utf-8")
        tmp.replace(path)

    def _relative(self, path: Path) -> str:
        try:
            return str(path.resolve().relative_to(PROJECT_ROOT))
        except ValueError:
            return str(path)

    # ------------------------------------------------------------- download
    def _downloader(self, base_url: str) -> ResumableDownloader:
        return ResumableDownloader(base_url, self.raw_dir, user_agent=USER_AGENT, allowed_hosts=ALLOWED_HOSTS)

    def _resolve_base_url(self) -> str:
        """PhysioNet serves open-access files via its official AWS Open Data mirror (HTTP 302).

        Resolving the redirect once avoids two requests per file. The mirror URL is
        accepted only if it is allow-listed and preserves the ``ptb-xl/1.0.3/`` path.
        """
        official = str(DATASET_INFO["files_url"])
        if not self.use_mirror:
            return official
        try:
            target = self._downloader(official).resolve_redirect("RECORDS")
        except Exception as exc:  # noqa: BLE001 - fall back to the official URL on any probe failure
            print(f"[ptbxl] Mirror discovery failed ({exc}); using {official}")
            return official
        split = urlsplit(target)
        if split.scheme == "https" and split.netloc in ALLOWED_HOSTS and split.path.endswith("/ptb-xl/1.0.3/RECORDS"):
            return target[: -len("RECORDS")]
        return official

    def download(self, scope: str, workers: int) -> int:
        started_at = utc_now()
        base_url = self._resolve_base_url()
        print(f"[ptbxl] Source: {DATASET_INFO['files_url']} (served from {base_url})")
        print(f"[ptbxl] Destination: {self.raw_dir}")
        downloader = self._downloader(base_url)

        checksum_result = downloader.fetch(CHECKSUM_FILE, None)
        checksum_path = self.raw_dir / CHECKSUM_FILE
        if checksum_result.status == "failed" or not checksum_path.exists():
            print(f"[ptbxl] ERROR: could not obtain {CHECKSUM_FILE}: {checksum_result.error}", file=sys.stderr)
            return 2
        checksums = parse_sha256sums(checksum_path.read_text(encoding="utf-8"))
        items = select_files(checksums, scope)
        print(f"[ptbxl] Scope '{scope}': {len(items)} files selected (500 Hz data excluded)")

        def report(snapshot: ProgressSnapshot) -> None:
            rate = snapshot.completed / snapshot.elapsed_seconds if snapshot.elapsed_seconds else 0.0
            remaining = (snapshot.total - snapshot.completed) / rate if rate else float("nan")
            print(
                f"[ptbxl] {snapshot.completed}/{snapshot.total} files | downloaded={snapshot.downloaded} "
                f"already-verified={snapshot.verified_existing} failed={snapshot.failed} | "
                f"{snapshot.bytes_downloaded / 1e6:.1f} MB | {rate:.1f} files/s | ETA {remaining / 60:.1f} min",
                flush=True,
            )

        interrupted = False
        results: List[FileResult] = []
        try:
            results = downloader.fetch_many(items, workers=workers, progress=report, progress_every=1000)
        except KeyboardInterrupt:
            interrupted = True
            print("\n[ptbxl] Interrupted. Re-run the same command to resume; verified files are skipped.")

        status_counts = Counter(result.status for result in results)
        failures = [
            {"file": result.relative_path, "error": result.error, "attempts": result.attempts}
            for result in results
            if result.status == "failed"
        ]
        complete = not interrupted and not failures and len(results) == len(items)
        run = {
            "started_at": started_at,
            "finished_at": utc_now(),
            "scope": scope,
            "outcome": "complete" if complete else ("interrupted" if interrupted else "incomplete"),
            "official_source": DATASET_INFO["files_url"],
            "served_from": base_url,
            "files_selected": len(items),
            "files_downloaded": status_counts.get("downloaded", 0),
            "files_already_present_and_verified": status_counts.get("verified-existing", 0),
            "files_failed": len(failures),
            "bytes_downloaded": sum(result.bytes_downloaded for result in results),
            "failures": failures[:50],
            "sha256sums_digest": sha256_of_file(checksum_path),
            "tool": {"name": TOOL_NAME, "version": TOOL_VERSION},
            "python": platform.python_version(),
            "platform": platform.platform(),
        }
        provenance = self._load_provenance()
        provenance["dataset"] = DATASET_INFO
        provenance["local_path"] = self._relative(self.raw_dir)
        provenance["recommended_split"] = RECOMMENDED_SPLIT
        provenance.setdefault("runs", []).append(run)
        provenance["latest_status"] = {"scope": scope, "outcome": run["outcome"], "at": run["finished_at"]}
        self._save_json(self.provenance_path, provenance)

        print(
            f"[ptbxl] Outcome: {run['outcome']} | downloaded={run['files_downloaded']} "
            f"verified-existing={run['files_already_present_and_verified']} failed={run['files_failed']}"
        )
        print(f"[ptbxl] Provenance written to {self._relative(self.provenance_path)}")
        if interrupted:
            return 130
        return 0 if complete else 1

    # --------------------------------------------------------------- verify
    def verify(self, scope: str, *, hash_files: bool = True) -> int:
        report: Dict[str, object] = {
            "dataset": f"{DATASET_INFO['short_name']} {DATASET_INFO['version']}",
            "scope": scope,
            "verified_at": utc_now(),
            "checksums_verified": hash_files,
            "local_path": self._relative(self.raw_dir),
        }
        checksum_path = self.raw_dir / CHECKSUM_FILE
        if not checksum_path.exists():
            print(f"[ptbxl] {CHECKSUM_FILE} not found in {self.raw_dir}; run the download first.", file=sys.stderr)
            return 2
        checksums = parse_sha256sums(checksum_path.read_text(encoding="utf-8"))
        items = select_files(checksums, scope)

        missing: List[str] = []
        corrupt: List[str] = []
        for relative, digest in items:
            path = self.raw_dir / relative
            if not path.exists():
                missing.append(relative)
            elif hash_files and sha256_of_file(path) != digest:
                corrupt.append(relative)
        report["files"] = {
            "expected": len(items),
            "present": len(items) - len(missing),
            "missing": len(missing),
            "checksum_mismatches": len(corrupt),
            "example_missing": missing[:10],
            "example_mismatches": corrupt[:10],
        }

        database_path = self.raw_dir / "ptbxl_database.csv"
        statements_path = self.raw_dir / "scp_statements.csv"
        if database_path.exists():
            rows = read_database_csv(database_path)
            summary = summarise_database(rows)
            summary["published_record_counts"] = DATASET_INFO["published_record_counts"]
            summary["published_patient_count"] = DATASET_INFO["published_patient_count"]
            report["database"] = summary
            if scope == "records100":
                report["records100"] = check_record_files(rows, self.raw_dir)
        if statements_path.exists():
            with statements_path.open(newline="", encoding="utf-8") as handle:
                report["scp_statement_count"] = sum(1 for _ in csv.DictReader(handle))

        database = report.get("database", {})
        records100 = report.get("records100", {})
        ok = (
            not missing
            and not corrupt
            and bool(database)
            and database.get("duplicate_ecg_ids") == 0
            and database.get("patient_level_separation_holds") is True
            and (scope != "records100" or records100.get("files_missing") == 0)
        )
        report["passed"] = ok
        self._save_json(self.verification_path, report)
        print(json.dumps(report, indent=2))
        print(f"[ptbxl] Verification {'PASSED' if ok else 'FAILED'}; report: {self._relative(self.verification_path)}")
        return 0 if ok else 1

    # --------------------------------------------------------------- status
    def status(self) -> int:
        records100 = self.raw_dir / "records100"
        present = {name: (self.raw_dir / name).exists() for name in (CHECKSUM_FILE,) + METADATA_FILES}
        hea = dat = parts = 0
        if records100.exists():
            for path in records100.rglob("*"):
                if path.suffix == ".hea":
                    hea += 1
                elif path.suffix == ".dat":
                    dat += 1
                elif path.suffix == ".part":
                    parts += 1
        print(
            json.dumps(
                {
                    "raw_dir": self._relative(self.raw_dir),
                    "metadata_files_present": present,
                    "records100": {"hea_files": hea, "dat_files": dat, "partial_files": parts},
                    "records500_present": (self.raw_dir / "records500").exists(),
                },
                indent=2,
            )
        )
        return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="PTB-XL v1.0.3 acquisition and verification")
    parser.add_argument("--raw-dir", type=Path, default=DEFAULT_RAW_DIR)
    parser.add_argument("--metadata-dir", type=Path, default=DEFAULT_METADATA_DIR)
    sub = parser.add_subparsers(dest="command", required=True)

    download = sub.add_parser("download", help="Download (or resume) the selected scope")
    download.add_argument("--scope", choices=SCOPES, default="metadata")
    download.add_argument("--workers", type=int, default=8, help="Concurrent connections (default 8)")
    download.add_argument("--no-mirror", action="store_true", help="Always request via physionet.org")

    verify = sub.add_parser("verify", help="Verify presence, checksums and metadata integrity")
    verify.add_argument("--scope", choices=SCOPES, default="records100")
    verify.add_argument("--skip-checksums", action="store_true", help="Presence checks only (faster)")

    sub.add_parser("status", help="Quick, hash-free summary of what is on disk")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    acquisition = PTBXLAcquisition(args.raw_dir, args.metadata_dir, use_mirror=not getattr(args, "no_mirror", False))
    if args.command == "download":
        if not 1 <= args.workers <= 16:
            print("--workers must be between 1 and 16 (be considerate to the data provider)", file=sys.stderr)
            return 2
        started = time.monotonic()
        code = acquisition.download(args.scope, args.workers)
        print(f"[ptbxl] Elapsed: {(time.monotonic() - started) / 60:.1f} min")
        return code
    if args.command == "verify":
        return acquisition.verify(args.scope, hash_files=not args.skip_checksums)
    return acquisition.status()


if __name__ == "__main__":
    sys.exit(main())
