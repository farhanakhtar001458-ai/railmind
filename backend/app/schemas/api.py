"""Pydantic API request/response schemas for RailMind /api/v1 endpoints."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, model_validator

from app.core.state import DisruptionCategory


class ErrorDetail(BaseModel):
    code: str
    message: str
    request_id: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)


class ErrorResponse(BaseModel):
    error: ErrorDetail


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str
    database_ok: bool
    database_dialect: str
    dataset_version: str
    llm_mode: str
    disclaimer: str


class CreateSimulationRequest(BaseModel):
    name: str = Field(default="Bhopal-Itarsi-Jabalpur Research Run", min_length=2, max_length=160)
    seed: int = Field(default=42, ge=0, le=2_147_483_647)
    step_size_sec: int = Field(default=10, ge=1, le=60)
    speed_multiplier: float = Field(default=1.0, ge=0.25, le=20.0)


class StepSimulationRequest(BaseModel):
    steps: int = Field(default=1, ge=1, le=120)
    speed_multiplier: float | None = Field(default=None, ge=0.25, le=20.0)


class InjectDisruptionRequest(BaseModel):
    simulation_id: str | None = None
    preset_id: str | None = None
    category: DisruptionCategory = DisruptionCategory.INFRASTRUCTURE
    disruption_type: str = Field(default="TRACK_CIRCUIT_FAILURE", min_length=2, max_length=64)
    title: str = Field(default="Synthetic Disruption", min_length=2, max_length=160)
    severity: int = Field(default=3, ge=1, le=5)
    start_time_sec: float = Field(default=0.0, ge=0.0)
    duration_sec: float = Field(default=1800.0, gt=0.0, le=86400.0)
    affected_entities: list[str] = Field(default_factory=list)
    speed_cap_kmh: float | None = Field(default=None, gt=0.0, le=160.0)
    added_delay_min: float = Field(default=0.0, ge=0.0, le=360.0)
    uncertainty: float = Field(default=0.2, ge=0.0, le=1.0)
    assumptions: str = "Synthetic research disruption scenario"

    @model_validator(mode="after")
    def require_entities_without_preset(self) -> InjectDisruptionRequest:
        if not self.preset_id and not self.affected_entities:
            raise ValueError("affected_entities must be non-empty when preset_id is not provided.")
        return self


class ExecuteAgentsRequest(BaseModel):
    disruption_id: str | None = None
    strategy: str = Field(default="optimized", pattern="^(conservative|optimized|rl)$")
    weights: dict[str, float] | None = None
    auto_execute: bool = True


class CompareScenariosRequest(BaseModel):
    disruption_id: str | None = None
    horizon_steps: int = Field(default=30, ge=5, le=180)
    strategies: list[str] = Field(
        default_factory=lambda: ["baseline", "conservative", "optimized", "rl"]
    )
    weights: dict[str, float] | None = None
    seed: int | None = None
    save_as_experiment: bool = True
    experiment_name: str | None = None


class CreateExperimentRequest(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    description: str = ""
    simulation_id: str | None = None
    seed: int = Field(default=42, ge=0, le=2_147_483_647)
    preset_disruption_id: str | None = None
    horizon_steps: int = Field(default=30, ge=5, le=180)
    strategies: list[str] = Field(
        default_factory=lambda: ["baseline", "conservative", "optimized", "rl"]
    )
    weights: dict[str, float] = Field(
        default_factory=lambda: {"delay": 1.0, "pax": 0.4, "conflict": 5.0, "reroute": 2.0}
    )


class TrainRLRequest(BaseModel):
    name: str = Field(default="RailMind Linear Q-Policy", min_length=2, max_length=128)
    seed: int = Field(default=42, ge=0)
    eval_seed: int = Field(default=1001, ge=0)
    episodes: int = Field(default=40, ge=5, le=300)
    eval_episodes: int = Field(default=12, ge=2, le=100)
    learning_rate: float = Field(default=0.05, gt=0.0, le=1.0)
