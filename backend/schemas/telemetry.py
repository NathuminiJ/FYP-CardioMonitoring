"""Pydantic validation of the existing C4 telemetry contract (documentation/architecture/api-data-contracts.md)."""

from __future__ import annotations

from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.errors import APIError


class Measurement(BaseModel):
    model_config = ConfigDict(extra="ignore")

    value: float | None = None
    unit: str | None = None
    method: str | None = None
    quality: dict | None = None
    missing_reason: str | None = None


class Activity(BaseModel):
    model_config = ConfigDict(extra="ignore")

    class_: str | None = Field(default=None, alias="class")
    movement_index: Measurement | None = None
    posture: str | None = None
    method: str | None = None
    missing_reason: str | None = None


class VitalsPayload(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    schema_: str = Field(alias="schema", pattern="^cardiomon\\.vitals\\.v1$")
    device_id: str = Field(min_length=1, max_length=64)
    boot_id: int = Field(ge=0)
    seq: int = Field(ge=0)
    window_start_ms: int | None = None
    window_s: float = Field(default=5, ge=1, le=60)
    time_source: str | None = None
    uptime_ms: int | None = None
    heart_rate: Measurement | None = None
    pulse_rate: Measurement | None = None
    spo2: Measurement | None = None
    skin_temperature: Measurement | None = None
    activity: Activity | None = None
    signal_quality: dict | None = None
    data_origin: str = "physical_sensor"
    delivery_mode: str = "live"
    firmware_version: str | None = None

    @model_validator(mode="after")
    def at_least_one_value(self):
        values = [
            self.heart_rate.value if self.heart_rate else None,
            self.pulse_rate.value if self.pulse_rate else None,
            self.spo2.value if self.spo2 else None,
            self.skin_temperature.value if self.skin_temperature else None,
            self.activity.movement_index.value if self.activity and self.activity.movement_index else None,
        ]
        if all(v is None for v in values):
            raise ValueError("empty_telemetry_message")
        return self

    def measured_at(self) -> datetime:
        if self.window_start_ms is not None:
            return datetime.fromtimestamp(self.window_start_ms / 1000, tz=UTC)
        return datetime.now(UTC)


def parse_vitals_payload(body: dict) -> VitalsPayload:
    from pydantic import ValidationError

    try:
        return VitalsPayload.model_validate(body)
    except ValidationError as exc:
        details = []
        for error in exc.errors(include_url=False):
            context = error.get("ctx", {})
            if "error" in context and isinstance(context["error"], Exception):
                context["error"] = str(context["error"])
            details.append(error)
        raise APIError("VALIDATION_ERROR", "Invalid telemetry payload.", 422, details) from exc
