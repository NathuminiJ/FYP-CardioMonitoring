# Datasets

| Directory | Contents | In Git? |
|---|---|---|
| `raw/` | Original downloads, unmodified. PTB-XL 1.0.3 is in `raw/ptb-xl/1.0.3/`. | **No** (git-ignored) |
| `processed/` | Derived data produced by `ml_engine/` (Phase 2) | **No** (git-ignored; only `.gitkeep` is tracked) |
| `metadata/` | Provenance and verification records (`ptbxl_provenance.json`, `ptbxl_verification_report.json`) | Yes |

Datasets are never committed, so download them on each machine.

## PTB-XL 1.0.3 (primary dataset)

| | |
|---|---|
| Source | <https://physionet.org/content/ptb-xl/1.0.3/> |
| Licence | Creative Commons Attribution 4.0 International (CC BY 4.0) |
| DOI | [10.13026/kfzx-aw45](https://doi.org/10.13026/kfzx-aw45) |
| Downloaded | Metadata files and all 100 Hz records (`records100/`). The 500 Hz records are deliberately not downloaded. |
| Verified | 43,605 / 43,605 files match the official `SHA256SUMS.txt`. 21,799 records and 18,869 patients. No patient spans more than one stratified fold. |
| Size on disk | About 611 MB |

The full citations are in the [root README](../README.md#dataset).

Download and verify from the repository root:

```bash
scripts/download_ptbxl.sh                    # metadata + records100; resumable and safe to rerun
scripts/download_ptbxl.sh --scope metadata   # metadata only (~3 MB)
scripts/download_ptbxl.sh --background       # detached; follow logs/ptbxl_download.log
scripts/verify_ptbxl.sh                      # full SHA-256 verification (~1 min)
scripts/verify_ptbxl.sh --quick              # presence and record counts only
```

## Rules for every experiment

Each rule protects the validity of the results:

- **Patient-level separation.** Use the recommended stratified folds: train on folds 1–8, validate on fold 9 and test on fold 10. All records of a patient share a fold.
- **No leakage.** Fit filters, scalers, feature selection and imputation on the training partition only.
- **Oversampling** (for example SMOTE) is applied **inside the training partition only**, never before splitting.
- **Fixed random seeds** are recorded with every experiment.
- Additional datasets (for example MIT-BIH or Cleveland Heart Disease) may be used only in **separate, justified experiments**. They are never merged with PTB-XL or the wearable data as if they were synchronised records of the same patients.
- PTB-XL is a 12-lead clinical ECG dataset, but the wearable records a single lead. The single-lead pathway and its limitations are described in [data-flow.md](../documentation/architecture/data-flow.md) and [research-limitations.md](../documentation/requirements/research-limitations.md).
- An MI classification on PTB-XL is **not** a validated prediction of post-discharge ACS deterioration.

## National Hospital Kandy data

Access to National Hospital Kandy data is **pending**. No local clinical data exists in this repository, and none is assumed or simulated. Identifiable data must never be stored here until the following are in place:

- ethics approval
- an approved data-handling plan
- full-disk encryption (see [PROJECT_STATUS.md](../PROJECT_STATUS.md), U2)
