"""Agent 10: Research & Evaluation Agent comparing strategies and updating ResearchMemory."""

from __future__ import annotations

import time
from datetime import UTC, datetime
from typing import Any

from app.core.contracts import (
    AgentStepRecord,
    CandidatePlan,
    ExecutionOutcome,
    ValidationResult,
)
from app.core.state import SimulationState
from app.learning.memory import ResearchMemory, extract_scenario_features


def _safe_improvement_pct(baseline: float, candidate: float) -> float:
    """Compute delay reduction percentage safely handling zero baseline without ZeroDivisionError."""
    if baseline <= 1e-6:
        return 0.0
    return round(((baseline - candidate) / baseline) * 100.0, 2)


class ResearchEvaluationAgent:
    """Agent 10: Computes comparative KPIs vs baseline/conservative and stores episodic memory."""

    agent_name = "research_agent"
    agent_index = 10

    def run(
        self,
        state: SimulationState,
        candidate_plans: list[CandidatePlan],
        selected_plan: CandidatePlan,
        validation_result: ValidationResult | None,
        execution_outcome: ExecutionOutcome | None,
        memory: ResearchMemory | None = None,
    ) -> tuple[dict[str, Any], AgentStepRecord]:
        t0 = time.perf_counter()
        by_strategy = {p.strategy: p for p in candidate_plans}
        baseline = by_strategy.get("baseline")
        conservative = by_strategy.get("conservative")

        base_delay = baseline.estimated_delay_min if baseline else selected_plan.estimated_delay_min
        base_pax = baseline.estimated_pax_weighted_delay if baseline else selected_plan.estimated_pax_weighted_delay
        base_missed = baseline.estimated_missed_connections if baseline else selected_plan.estimated_missed_connections

        sel_delay = selected_plan.estimated_delay_min
        improvement_pct = _safe_improvement_pct(base_delay, sel_delay)
        pax_improvement_pct = _safe_improvement_pct(base_pax, selected_plan.estimated_pax_weighted_delay)
        missed_saved = max(0, base_missed - selected_plan.estimated_missed_connections)

        comparison_rows = [
            {
                "strategy": p.strategy,
                "plan_id": p.plan_id,
                "solver_status": p.solver_status.value,
                "objective_cost": p.objective_cost,
                "estimated_delay_min": p.estimated_delay_min,
                "estimated_pax_weighted_delay": p.estimated_pax_weighted_delay,
                "estimated_missed_connections": p.estimated_missed_connections,
                "improvement_vs_baseline_pct": _safe_improvement_pct(base_delay, p.estimated_delay_min),
                "solver_runtime_ms": p.solver_runtime_ms,
                "action_count": len(p.actions),
            }
            for p in candidate_plans
        ]

        memory_entry = None
        recommended_weights = None
        if memory is not None:
            features = extract_scenario_features(state)
            memory_entry = memory.record_outcome(
                simulation_id=state.simulation_id,
                scenario_features=features,
                strategy=selected_plan.strategy,
                weights_used=selected_plan.weights_used,
                baseline_delay_min=base_delay,
                selected_delay_min=sel_delay,
                improvement_pct=improvement_pct,
                missed_connections=selected_plan.estimated_missed_connections,
                solver_status=selected_plan.solver_status.value,
                source="simulation_run",
                notes=(
                    f"validated={validation_result.passed if validation_result else False}; "
                    f"executed={execution_outcome.executed if execution_outcome else False}"
                ),
                persist=True,
            )
            recommended_weights = memory.recommend_weights(state)

        report = {
            "baseline_delay_min": base_delay,
            "conservative_delay_min": conservative.estimated_delay_min if conservative else None,
            "selected_strategy": selected_plan.strategy,
            "selected_solver_status": selected_plan.solver_status.value,
            "selected_delay_min": sel_delay,
            "delay_improvement_pct": improvement_pct,
            "pax_delay_improvement_pct": pax_improvement_pct,
            "missed_connections_saved": missed_saved,
            "validated": bool(validation_result.passed) if validation_result else False,
            "executed": bool(execution_outcome.executed) if execution_outcome else False,
            "comparison": comparison_rows,
            "memory_record_id": memory_entry["record_id"] if memory_entry else None,
            "recommended_next_weights": recommended_weights,
        }
        duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        step = AgentStepRecord(
            agent_name=self.agent_name,
            agent_index=self.agent_index,
            status="OK",
            task="Compare candidate strategies vs baseline, record outcome in ResearchMemory.",
            input_summary={"candidates": len(candidate_plans), "selected_plan_id": selected_plan.plan_id},
            output_summary={
                "delay_improvement_pct": improvement_pct,
                "pax_delay_improvement_pct": pax_improvement_pct,
                "missed_connections_saved": missed_saved,
                "recorded_in_memory": memory_entry is not None,
            },
            duration_ms=duration_ms,
            timestamp=datetime.now(UTC).isoformat(),
        )
        return report, step
