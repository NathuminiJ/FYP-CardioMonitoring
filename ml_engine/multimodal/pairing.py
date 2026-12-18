"""Guards that stop independently sourced measurements being treated as paired patient observations (TDR-041).

* ``ensure_same_acquisition``: windows may be analysed together (for example by a persistence rule over consecutive
  windows) only if they share subject, data origin, device and source.
* ``merge_modalities``: modalities computed separately for one acquisition window (server-side ECG output and device
  vitals) can be joined; windows from different subjects, sources or times cannot.
* ``assert_supervised_multimodal_training_allowed``: a supervised model whose inputs combine ECG and sensor context
  needs physical-sensor windows collected under an approved paired-data protocol. No such data exists in this
  project yet, so every multimodal training set is rejected; ECG-only models are trained on the PTB-XL tables.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence

from ml_engine.multimodal.interfaces import (
    MODALITIES,
    SENSOR_MODALITIES,
    ContextWindow,
    DataOrigin,
    ProvenanceError,
)

STUDY_PROTOCOL_KEY = "study_protocol"


def _source_key(window: ContextWindow) -> tuple:
    return tuple(sorted((window.source_ref or {}).items()))


def ensure_same_acquisition(windows: Sequence[ContextWindow]) -> None:
    if not windows:
        raise ValueError("no context windows supplied")
    identities = {(w.subject_ref, w.data_origin, w.device_id, _source_key(w)) for w in windows}
    if len(identities) > 1:
        fields = ("subject_ref", "data_origin", "device_id", "source_ref")
        differing = [f for i, f in enumerate(fields) if len({identity[i] for identity in identities}) > 1]
        raise ProvenanceError(f"windows come from different acquisitions (differing {differing})")
    starts = [w.window_start for w in windows]
    if len(set(starts)) != len(starts):
        raise ProvenanceError("duplicate window_start for one acquisition (de-duplicate before analysis)")


def merge_modalities(first: ContextWindow, second: ContextWindow, tolerance_s: float = 1.0) -> ContextWindow:
    """Join disjoint modalities measured in the same window of the same acquisition."""
    identity = ("subject_ref", "data_origin", "device_id", "delivery_mode")
    differing = [f for f in identity if getattr(first, f) != getattr(second, f)]
    if differing or _source_key(first) != _source_key(second):
        raise ProvenanceError(
            f"cannot merge windows from different acquisitions (differing {differing or ['source_ref']})"
        )
    offset = abs((first.window_start - second.window_start).total_seconds())
    if offset > tolerance_s or abs(first.window_s - second.window_s) > tolerance_s:
        raise ProvenanceError(f"windows do not cover the same time (start offset {offset:.3f} s)")
    both = [m for m in MODALITIES if getattr(first, m) is not None and getattr(second, m) is not None]
    if both:
        raise ProvenanceError(f"both windows define {both}; refusing to choose between measurements")
    update = {m: getattr(second, m) for m in MODALITIES if getattr(second, m) is not None}
    return ContextWindow.model_validate({**dict(first), **update})


def assert_supervised_multimodal_training_allowed(windows: Iterable[ContextWindow]) -> None:
    windows = list(windows)
    if not windows:
        raise ValueError("no context windows supplied")
    for window in windows:
        if window.data_origin is not DataOrigin.PHYSICAL_SENSOR:
            raise ProvenanceError(
                f"{window.data_origin.value!r} windows are not paired patient observations; supervised multimodal "
                "training needs physical-sensor data collected together under an approved protocol"
            )
        if not (window.source_ref or {}).get(STUDY_PROTOCOL_KEY):
            raise ProvenanceError(
                f"physical-sensor window without source_ref[{STUDY_PROTOCOL_KEY!r}]: no approved paired-data protocol "
                "is recorded, so it cannot be used for supervised training"
            )
        if not set(window.available_modalities()) & set(SENSOR_MODALITIES):
            raise ProvenanceError("window has no sensor modality; train ECG-only models on the ECG feature tables")
