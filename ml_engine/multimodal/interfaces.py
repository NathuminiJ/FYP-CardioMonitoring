"""Typed interfaces for the multimodal context around the ECG classifier (Phase 2-3 preparation, TDR-041).

The models mirror the C4 (vitals), C5 (signal quality) and C7 (prediction) contracts and the provenance (section 1.5)
and missing-data (section 1.4) rules of documentation/architecture/api-data-contracts.md: a value is either present
or carries a ``missing_reason``; it is never replaced by a placeholder.

Scientific design decision: PTB-XL contains ECGs only. SpO2, skin temperature, pulse rate and activity were never
recorded with those ECGs, so a public-dataset window may carry ECG-derived context only, and the pairing guards in
``ml_engine.multimodal.pairing`` refuse to combine independently sourced data. No multimodal model is trained here;
the contextual early-warning engine (later phase) consumes ``ContextWindow`` objects with documented rules.
"""

from __future__ import annotations

import math
import uuid
from datetime import UTC, datetime
from enum import StrEnum
from typing import Annotated, Any, ClassVar, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator

CONTEXT_SCHEMA = "cardiomon.context.v1"
VITALS_SCHEMA = "cardiomon.vitals.v1"
DISCLAIMER = (
    "Experimental research output from a model trained on retrospective PTB-XL ECGs. It is not a clinically "
    "validated probability of future deterioration and must not be used for clinical decisions."
)
PATHWAY_MULTILEAD = "A_multilead"
PATHWAY_SINGLE_LEAD = "B_single_lead"
ECG_MODALITIES = ("heart_rate", "ecg_quality", "ecg_classification")
SENSOR_MODALITIES = ("pulse_rate", "spo2", "skin_temperature", "activity")
MODALITIES = ECG_MODALITIES + SENSOR_MODALITIES
DATASET_MODALITIES = {"PTB-XL": frozenset(ECG_MODALITIES)}


class ProvenanceError(ValueError):
    """Data from different subjects, sources or acquisitions would be combined as if paired."""


class DataOrigin(StrEnum):
    PHYSICAL_SENSOR = "physical_sensor"
    PUBLIC_DATASET = "public_dataset"
    SIMULATED = "simulated"
    MANUAL_ENTRY = "manual_entry"
    TEST_FIXTURE = "test_fixture"


class DeliveryMode(StrEnum):
    LIVE = "live"
    BACKFILL = "backfill"
    REPLAY = "replay"


class MissingReason(StrEnum):
    SENSOR_NOT_PRESENT = "sensor_not_present"
    SENSOR_ERROR = "sensor_error"
    LEAD_OFF = "lead_off"
    NO_CONTACT = "no_contact"
    WARMING_UP = "warming_up"
    MOTION_ARTIFACT = "motion_artifact"
    LOW_SIGNAL_QUALITY = "low_signal_quality"
    OUT_OF_RANGE = "out_of_range"
    NOT_MEASURED = "not_measured"


class _Model(BaseModel):
    model_config = ConfigDict(
        frozen=True, extra="forbid", validate_by_name=True, validate_by_alias=True, serialize_by_alias=True
    )


class QualityAssessment(_Model):
    """C5 signal-quality object. Quality describes the recording, not the patient's condition."""

    sqi: float | None = Field(default=None, ge=0.0, le=1.0)
    quality_class: Literal["good", "acceptable", "poor", "unusable"] = Field(alias="class")
    flags: tuple[Annotated[str, Field(pattern=r"^[a-z0-9_]+$")], ...] = ()
    method: str = "unspecified"
    computed_by: Literal["device", "server"] = "server"

    @property
    def usable(self) -> bool:
        return self.quality_class in ("good", "acceptable")

    @classmethod
    def from_payload(cls, payload: dict[str, Any] | None, computed_by: str = "device") -> QualityAssessment | None:
        if payload is None:
            return None
        return cls.model_validate({"computed_by": computed_by, **payload})


class Measurement(_Model):
    """Scalar measurement: a finite, plausible value or a missing_reason, never both (contract section 1.4)."""

    UNIT: ClassVar[str] = ""
    PLAUSIBLE: ClassVar[tuple[float, float]] = (-math.inf, math.inf)
    METHODS: ClassVar[frozenset[str]] = frozenset()

    value: float | None
    unit: str
    method: str
    quality: QualityAssessment | None = None
    missing_reason: MissingReason | None = None

    @model_validator(mode="before")
    @classmethod
    def _default_unit(cls, data: Any) -> Any:
        return {"unit": cls.UNIT, **data} if isinstance(data, dict) and "unit" not in data else data

    @model_validator(mode="after")
    def _check(self) -> Measurement:
        name = type(self).__name__
        if self.unit != self.UNIT:
            raise ValueError(f"{name} unit must be {self.UNIT!r}, got {self.unit!r}")
        if self.METHODS and self.method not in self.METHODS:
            raise ValueError(f"{name} method must be one of {sorted(self.METHODS)}, got {self.method!r}")
        if (self.value is None) == (self.missing_reason is None):
            raise ValueError(f"{name}: exactly one of value and missing_reason must be set")
        if self.value is not None:
            low, high = self.PLAUSIBLE
            if not math.isfinite(self.value) or not low <= self.value <= high:
                raise ValueError(f"{name} value {self.value} outside plausibility range {low}-{high} {self.UNIT}")
        return self

    @classmethod
    def from_raw(
        cls,
        value: float | None,
        method: str,
        quality: QualityAssessment | None = None,
        missing_reason: str | None = None,
    ) -> Measurement:
        """Contract rule: a non-finite or implausible raw value is stored as missing with reason out_of_range."""
        if value is None:
            return cls(value=None, method=method, quality=quality, missing_reason=missing_reason or "not_measured")
        if missing_reason is not None:
            raise ValueError(f"{cls.__name__}: a value and a missing_reason were both supplied")
        if not math.isfinite(value) or not cls.PLAUSIBLE[0] <= value <= cls.PLAUSIBLE[1]:
            return cls(value=None, method=method, quality=quality, missing_reason=MissingReason.OUT_OF_RANGE)
        return cls(value=float(value), method=method, quality=quality)

    @property
    def available(self) -> bool:
        return self.value is not None


class HeartRate(Measurement):
    UNIT: ClassVar[str] = "bpm"
    PLAUSIBLE: ClassVar[tuple[float, float]] = (20.0, 250.0)
    METHODS: ClassVar[frozenset[str]] = frozenset({"ecg_r_peak"})


class PulseRate(Measurement):
    UNIT: ClassVar[str] = "bpm"
    PLAUSIBLE: ClassVar[tuple[float, float]] = (20.0, 250.0)
    METHODS: ClassVar[frozenset[str]] = frozenset({"ppg_max30102"})


class SpO2(Measurement):
    UNIT: ClassVar[str] = "percent"
    PLAUSIBLE: ClassVar[tuple[float, float]] = (50.0, 100.0)
    METHODS: ClassVar[frozenset[str]] = frozenset({"ppg_max30102"})


class SkinTemperature(Measurement):
    UNIT: ClassVar[str] = "degC"
    PLAUSIBLE: ClassVar[tuple[float, float]] = (20.0, 45.0)
    METHODS: ClassVar[frozenset[str]] = frozenset({"ds18b20"})


class ActivityContext(_Model):
    activity_class: Literal["rest", "light", "moderate", "vigorous", "unknown"] = Field(alias="class")
    movement_index_milli_g: float | None = Field(default=None, ge=0.0, le=16000.0)
    posture: Literal["upright", "lying", "unknown"] | None = None
    method: str = "mpu6050_enmo_v1"
    missing_reason: MissingReason | None = None

    @model_validator(mode="after")
    def _check(self) -> ActivityContext:
        if self.missing_reason is not None and self.activity_class != "unknown":
            raise ValueError("activity with a missing_reason must have class 'unknown'")
        return self

    @property
    def available(self) -> bool:
        return self.activity_class != "unknown"


class EcgClassificationOutput(_Model):
    """Subset of the C7 prediction result. The score is experimental and never a clinical probability."""

    status: Literal["completed", "insufficient_data", "rejected_low_quality", "error"]
    pathway: Literal["A_multilead", "B_single_lead"]
    model_id: str = Field(pattern=r"^[a-z0-9_]+$")
    model_version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    artifact_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    lead: str | None = None
    input_quality: QualityAssessment | None = None
    input_completeness: float | None = Field(default=None, ge=0.0, le=1.0)
    experimental_score: float | None = Field(default=None, ge=0.0, le=1.0)
    decision_threshold: float | None = Field(default=None, ge=0.0, le=1.0)
    predicted_label: Literal["abnormal_pattern_suspected", "no_abnormal_pattern_detected", "indeterminate"] | None = (
        None
    )
    inference_latency_ms: float | None = Field(default=None, ge=0.0)
    clinically_validated: Literal[False] = False
    disclaimer: str = DISCLAIMER

    @model_validator(mode="after")
    def _check(self) -> EcgClassificationOutput:
        completed = self.status == "completed"
        if completed != (self.experimental_score is not None):
            raise ValueError("a completed classification has an experimental_score; any other status has none")
        if not completed:
            if self.predicted_label not in (None, "indeterminate"):
                raise ValueError(f"status {self.status!r} cannot carry predicted_label {self.predicted_label!r}")
            return self
        if self.decision_threshold is None or self.predicted_label is None:
            raise ValueError("a completed classification needs decision_threshold and predicted_label")
        above = self.experimental_score >= self.decision_threshold
        expected = "abnormal_pattern_suspected" if above else "no_abnormal_pattern_detected"
        if self.predicted_label not in (expected, "indeterminate"):
            raise ValueError(f"predicted_label {self.predicted_label!r} contradicts score and threshold")
        return self


class ContextWindow(_Model):
    """All context for one subject and one acquisition window, with provenance on the window itself."""

    schema_version: Literal["cardiomon.context.v1"] = Field(default=CONTEXT_SCHEMA, alias="schema")
    subject_ref: str = Field(min_length=1, max_length=64, pattern=r"^\S+$")
    device_id: str | None = Field(default=None, pattern=r"^cm-(esp32|sim)-[0-9a-f]{6}$")
    data_origin: DataOrigin
    delivery_mode: DeliveryMode
    source_ref: dict[str, str | int | float] | None = None
    window_start: AwareDatetime
    window_s: float = Field(gt=0.0, le=60.0)
    timestamp_quality: Literal["device", "estimated"] = "device"
    heart_rate: HeartRate | None = None
    pulse_rate: PulseRate | None = None
    spo2: SpO2 | None = None
    skin_temperature: SkinTemperature | None = None
    activity: ActivityContext | None = None
    ecg_quality: QualityAssessment | None = None
    ecg_classification: EcgClassificationOutput | None = None

    @field_validator("window_start")
    @classmethod
    def _utc(cls, value: datetime) -> datetime:
        return value.astimezone(UTC)

    @model_validator(mode="after")
    def _provenance(self) -> ContextWindow:
        origin = self.data_origin
        if origin in (DataOrigin.PUBLIC_DATASET, DataOrigin.SIMULATED) and not self.source_ref:
            raise ValueError(f"source_ref is required for data_origin {origin.value!r}")
        if origin is DataOrigin.PUBLIC_DATASET:
            dataset = str(self.source_ref.get("dataset", ""))
            allowed = DATASET_MODALITIES.get(dataset, frozenset(ECG_MODALITIES))
            foreign = [m for m in MODALITIES if getattr(self, m) is not None and m not in allowed]
            if foreign:
                raise ValueError(
                    f"{dataset or 'the dataset'} did not record {foreign}; values from another source cannot be "
                    "attached to a public-dataset ECG as if they were paired observations (TDR-041)"
                )
            if self.delivery_mode is not DeliveryMode.REPLAY:
                raise ValueError("public-dataset records can only be replayed, never delivered as live data")
        else:
            try:
                parsed = uuid.UUID(self.subject_ref)
            except ValueError:
                raise ValueError("subject_ref must be the pseudonymous patient UUID for non-dataset data") from None
            if str(parsed) != self.subject_ref:
                raise ValueError("subject_ref must be a lowercase hyphenated UUID")
        physical_device = (self.device_id or "").startswith("cm-esp32-")
        if origin is DataOrigin.PHYSICAL_SENSOR and not physical_device:
            raise ValueError("physical_sensor data requires a cm-esp32-* device_id")
        if origin is not DataOrigin.PHYSICAL_SENSOR and physical_device:
            raise ValueError(f"a physical device cannot produce {origin.value!r} data")
        if self.delivery_mode is DeliveryMode.BACKFILL and origin is not DataOrigin.PHYSICAL_SENSOR:
            raise ValueError("backfill is late delivery of physical-sensor data only")
        output = self.ecg_classification
        if output is not None and output.pathway == PATHWAY_MULTILEAD and origin is not DataOrigin.PUBLIC_DATASET:
            raise ValueError("pathway A is a 12-lead clinical benchmark and is never applied to single-lead data")
        if not self.available_modalities() and output is None:
            raise ValueError("a context window must carry at least one available measurement")
        return self

    def available_modalities(self) -> tuple[str, ...]:
        names = []
        for name in MODALITIES:
            item = getattr(self, name)
            if item is None or (hasattr(item, "available") and not item.available):
                continue
            if isinstance(item, EcgClassificationOutput) and item.status != "completed":
                continue
            names.append(name)
        return tuple(names)

    def missing_modalities(self) -> dict[str, str]:
        """Modality -> reason for every modality without a usable value (absent objects are 'not_measured')."""
        missing = {}
        for name in MODALITIES:
            if name in self.available_modalities():
                continue
            item = getattr(self, name)
            reason = getattr(item, "missing_reason", None) or getattr(item, "status", None)
            missing[name] = str(reason or MissingReason.NOT_MEASURED)
        return missing

    def context_summary(self) -> dict[str, Any]:
        """Flat view for the contextual early-warning engine; missing values stay None."""

        def value(item: Measurement | None) -> float | None:
            return None if item is None else item.value

        output = self.ecg_classification
        return {
            "subject_ref": self.subject_ref,
            "window_start": self.window_start.isoformat().replace("+00:00", "Z"),
            "window_s": self.window_s,
            "data_origin": self.data_origin.value,
            "delivery_mode": self.delivery_mode.value,
            "heart_rate_bpm": value(self.heart_rate),
            "pulse_rate_bpm": value(self.pulse_rate),
            "spo2_percent": value(self.spo2),
            "skin_temperature_degc": value(self.skin_temperature),
            "activity_class": self.activity.activity_class if self.activity else "unknown",
            "ecg_quality_class": self.ecg_quality.quality_class if self.ecg_quality else None,
            "ecg_pathway": output.pathway if output else None,
            "experimental_score": output.experimental_score if output else None,
            "missing": self.missing_modalities(),
            "clinically_validated": False,
        }

    @classmethod
    def from_vitals_payload(
        cls, payload: dict[str, Any], subject_ref: str, received_at: datetime | None = None
    ) -> ContextWindow:
        """Parse a ``cardiomon.vitals.v1`` message. The patient is resolved by the backend, never sent over MQTT."""
        if payload.get("schema") != VITALS_SCHEMA:
            raise ValueError(f"expected schema {VITALS_SCHEMA!r}, got {payload.get('schema')!r}")

        def measurement(kind: type[Measurement], key: str) -> Measurement | None:
            raw = payload.get(key)
            if raw is None:
                return None
            if raw.get("unit", kind.UNIT) != kind.UNIT:
                raise ValueError(f"{key} unit must be {kind.UNIT!r}")
            quality = QualityAssessment.from_payload(raw.get("quality"))
            return kind.from_raw(raw.get("value"), raw["method"], quality, raw.get("missing_reason"))

        activity = payload.get("activity")
        if activity is not None:
            movement = activity.get("movement_index") or {}
            if movement and movement.get("unit") != "milli_g":
                raise ValueError("activity.movement_index unit must be 'milli_g'")
            activity = ActivityContext.model_validate(
                {k: activity.get(k) for k in ("class", "posture", "missing_reason")}
                | {"method": activity.get("method", "mpu6050_enmo_v1"), "movement_index_milli_g": movement.get("value")}
            )
        if payload.get("time_source") == "unsynced":
            if received_at is None:
                raise ValueError("unsynced device time: received_at is required to estimate the window start")
            start, quality = received_at, "estimated"
        else:
            start, quality = datetime.fromtimestamp(payload["window_start_ms"] / 1000, tz=UTC), "device"
        return cls(
            subject_ref=subject_ref,
            device_id=payload["device_id"],
            data_origin=payload["data_origin"],
            delivery_mode=payload["delivery_mode"],
            source_ref=payload.get("source_ref"),
            window_start=start,
            window_s=payload["window_s"],
            timestamp_quality=quality,
            heart_rate=measurement(HeartRate, "heart_rate"),
            pulse_rate=measurement(PulseRate, "pulse_rate"),
            spo2=measurement(SpO2, "spo2"),
            skin_temperature=measurement(SkinTemperature, "skin_temperature"),
            activity=activity,
        )
