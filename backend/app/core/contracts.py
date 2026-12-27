"""Shared Pydantic contracts between Optimization, Validation, Multi-Agent, and Execution layers."""

from __future__ import annotations

import uuid
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class SolverStatus(StrEnum):
    OPTIMAL = "OPTIMAL"
    FEASIBLE = "FEASIBLE"
    INFEASIBLE = "INFEASIBLE"
    UNKNOWN = "UNKNOWN"


class RecoveryActionType(StrEnum):
    HOLD_TRAIN = "HOLD_TRAIN"
    RELEASE_TRAIN = "RELEASE_TRAIN"
    REASSIGN_PLATFORM = "REASSIGN_PLATFORM"
    REROUTE_SECTION = "REROUTE_SECTION"
    SET_SPEED_ADVISORY = "SET_SPEED_ADVISORY"
    DEPARTURE_ADJUSTMENT = "DEPARTURE_ADJUSTMENT"
    NO_OP = "NO_OP"


class AtomicRecoveryAction(BaseModel):
    """Single executable action inside a candidate recovery plan."""

    action_id: str = Field(default_factory=lambda: f"act-{uuid.uuid4().hex[:10]}")
    action_type: RecoveryActionType
    train_id: str
    target_station_id: str | None = None
    target_platform_id: str | None = None
    target_section_id: str | None = None
    old_section_id: str | None = None
    hold_sec: float = Field(default=0.0, ge=0.0, le=7200.0)
    departure_shift_min: float = Field(default=0.0, ge=0.0, le=180.0)
    speed_cap_kmh: float | None = Field(default=None, gt=0.0, le=160.0)
    rationale: str = ""


class CandidatePlan(BaseModel):
    """Complete recovery plan proposal bound to a specific base state version."""

    plan_id: str = Field(default_factory=lambda: f"plan-{uuid.uuid4().hex[:10]}")
    strategy: str  # baseline | conservative | optimized | rl
    base_state_version: int = Field(ge=1)
    solver_status: SolverStatus = SolverStatus.UNKNOWN
    actions: list[AtomicRecoveryAction] = Field(default_factory=list)
    objective_cost: float = 0.0
    estimated_delay_min: float = Field(default=0.0, ge=0.0)
    estimated_pax_weighted_delay: float = Field(default=0.0, ge=0.0)
    estimated_missed_connections: int = Field(default=0, ge=0)
    estimated_recovery_time_min: float = Field(default=0.0, ge=0.0)
    uncertainty: float = Field(default=0.15, ge=0.0, le=1.0)
    weights_used: dict[str, float] = Field(default_factory=dict)
    solver_runtime_ms: float = 0.0
    explanation: str = ""
    proposed_by: str = "recovery_agent"


class InvariantCheck(BaseModel):
    code: str
    name: str
    passed: bool
    message: str
    entity_id: str | None = None


class ValidationResult(BaseModel):
    """Deterministic safety validation output (Agent 8)."""

    plan_id: str
    passed: bool
    validator_version: str = "railmind-safety-v1.0"
    checks: list[InvariantCheck] = Field(default_factory=list)
    rejection_reasons: list[str] = Field(default_factory=list)
    checked_state_version: int = 1


class ExecutionOutcome(BaseModel):
    """Audit output of SimulationExecutionAgent (Agent 9)."""

    plan_id: str
    executed: bool
    base_state_version: int
    new_state_version: int
    applied_actions: list[str] = Field(default_factory=list)
    rejected_reason: str | None = None
    events_emitted: int = 0
    summary: str = ""


class AgentStepRecord(BaseModel):
    """Structured trace record emitted by each of the 10 specialist agents."""

    agent_name: str
    agent_index: int = Field(ge=1, le=10)
    status: str  # OK | WARN | REJECTED | ERROR | SKIPPED
    task: str
    input_summary: dict[str, Any] = Field(default_factory=dict)
    output_summary: dict[str, Any] = Field(default_factory=dict)
    error_message: str | None = None
    duration_ms: float = 0.0
    timestamp: str = ""
