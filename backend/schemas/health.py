"""Pydantic models for the health endpoint."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ComponentStatus = Literal["up", "down", "disabled"]
OverallStatus = Literal["healthy", "degraded", "unhealthy"]


class ComponentCheck(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: ComponentStatus
    critical: bool
    check: str = Field(description="How the component was checked, e.g. 'sql_select_1' or 'tcp_connect'.")
    latency_ms: float | None = Field(default=None, ge=0)
    detail: str | None = None


class HealthReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: OverallStatus
    service: str
    version: str
    api_version: str
    environment: str
    timestamp: datetime
    uptime_seconds: float = Field(ge=0)
    checks: dict[str, ComponentCheck]
