"""Agent 8: Independent Safety Verification Agent wrapping deterministic engine/constraints.py."""

from __future__ import annotations

import time
from datetime import UTC, datetime

from app.core.contracts import (
    AgentStepRecord,
    CandidatePlan,
    InvariantCheck,
    SolverStatus,
    ValidationResult,
)
from app.core.events import DomainEvent, EventBusProtocol, EventType
from app.core.state import SimulationState
from app.engine.constraints import validate_plan


class SafetyVerificationAgent:
    """Agent 8: Independently enforces hard railway invariants before any state mutation."""

    agent_name = "verification_agent"
    agent_index = 8

    def run(
        self,
        state: SimulationState,
        plan: CandidatePlan,
        event_bus: EventBusProtocol | None = None,
    ) -> tuple[ValidationResult, AgentStepRecord]:
        t0 = time.perf_counter()
        result = validate_plan(state, plan)

        # Reject INFEASIBLE or UNKNOWN solver plans from executing as recovery actions
        if plan.solver_status in (SolverStatus.INFEASIBLE, SolverStatus.UNKNOWN):
            extra_msg = (
                f"Solver reported {plan.solver_status.value}; unverified/infeasible plan cannot be executed."
            )
            result.checks.append(
                InvariantCheck(
                    code="SOLVER_STATUS_EXECUTABLE",
                    name="Executable Solver Status",
                    passed=False,
                    message=extra_msg,
                    entity_id=plan.plan_id,
                )
            )
            result.rejection_reasons.append(f"[SOLVER_STATUS_EXECUTABLE] {extra_msg}")
            result.passed = False

        if not result.passed and event_bus is not None:
            event_bus.publish(
                DomainEvent(
                    event_type=EventType.RECOVERY_PLAN_REJECTED,
                    simulation_id=state.simulation_id,
                    entity_id=plan.plan_id,
                    sim_time_sec=state.sim_time_sec,
                    state_version=state.state_version,
                    payload={
                        "strategy": plan.strategy,
                        "solver_status": plan.solver_status.value,
                        "rejection_reasons": result.rejection_reasons,
                        "validator_version": result.validator_version,
                    },
                    source_agent=self.agent_name,
                )
            )

        duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        step = AgentStepRecord(
            agent_name=self.agent_name,
            agent_index=self.agent_index,
            status="OK" if result.passed else "REJECTED",
            task="Run independent deterministic safety invariant checks on candidate plan.",
            input_summary={
                "plan_id": plan.plan_id,
                "strategy": plan.strategy,
                "base_state_version": plan.base_state_version,
                "current_state_version": state.state_version,
                "action_count": len(plan.actions),
            },
            output_summary={
                "passed": result.passed,
                "checks_total": len(result.checks),
                "rejection_count": len(result.rejection_reasons),
                "rejection_reasons": result.rejection_reasons[:5],
            },
            error_message="; ".join(result.rejection_reasons) if not result.passed else None,
            duration_ms=duration_ms,
            timestamp=datetime.now(UTC).isoformat(),
        )
        return result, step
