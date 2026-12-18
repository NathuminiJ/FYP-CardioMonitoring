"""Multimodal context interfaces: provenance-carrying windows of ECG output and wearable sensor context.

No multimodal model is trained in this project phase; see ``interfaces`` and ``pairing`` for the design decision.
"""

from ml_engine.multimodal.interfaces import (
    CONTEXT_SCHEMA,
    DISCLAIMER,
    ECG_MODALITIES,
    MODALITIES,
    SENSOR_MODALITIES,
    VITALS_SCHEMA,
    ActivityContext,
    ContextWindow,
    DataOrigin,
    DeliveryMode,
    EcgClassificationOutput,
    HeartRate,
    Measurement,
    MissingReason,
    ProvenanceError,
    PulseRate,
    QualityAssessment,
    SkinTemperature,
    SpO2,
)
from ml_engine.multimodal.pairing import (
    assert_supervised_multimodal_training_allowed,
    ensure_same_acquisition,
    merge_modalities,
)

__all__ = [
    "CONTEXT_SCHEMA",
    "DISCLAIMER",
    "ECG_MODALITIES",
    "MODALITIES",
    "SENSOR_MODALITIES",
    "VITALS_SCHEMA",
    "ActivityContext",
    "ContextWindow",
    "DataOrigin",
    "DeliveryMode",
    "EcgClassificationOutput",
    "HeartRate",
    "Measurement",
    "MissingReason",
    "ProvenanceError",
    "PulseRate",
    "QualityAssessment",
    "SkinTemperature",
    "SpO2",
    "assert_supervised_multimodal_training_allowed",
    "ensure_same_acquisition",
    "merge_modalities",
]
