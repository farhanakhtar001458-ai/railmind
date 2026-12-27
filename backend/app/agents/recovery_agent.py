"""Agent 7: Recovery Planning Agent generating CP-SAT and optional RL candidate plans."""

from __future__ import annotations

import re
import time
from datetime import UTC, datetime

from app.core.contracts import (
    AgentStepRecord,
    CandidatePlan,
    SolverStatus,
)
from app.core.events import DomainEvent, EventBusProtocol, EventType
from app.core.state import SimulationState
from app.engine.optimizer import optimize_recovery
from app.learning.environment import extract_rl_observation
from app.learning.memory import ResearchMemory
from app.learning.policies import (
    DeterministicFallbackPolicy,
    DispatchPolicy,
    policy_action_to_plan,
)


def _extract_excluded_entities(
    rejection_reasons: list[str], state: SimulationState
) -> tuple[set[str], set[str]]:
    """Parse rejected section/platform IDs so retries steer away from disallowed resources."""
    bad_secs: set[str] = set()
    bad_plats: set[str] = set()
    for reason in rejection_reasons:
        for token in re.findall(r"[A-Za-z0-9_:-]+", reason):
            if token in state.track_sections:
                bad_secs.add(token)
            if token in state.platforms:
                bad_plats.add(token)
    return bad_secs, bad_plats


class RecoveryPlanningAgent:
    """Agent 7: Generates ranked baseline/conservative/optimized/(optional RL) recovery plans."""

    agent_name = "recovery_agent"
    agent_index = 7

    def run(
        self,
        state: SimulationState,
        *,
        event_bus: EventBusProtocol | None = None,
        memory: ResearchMemory | None = None,
        custom_weights: dict[str, float] | None = None,
        strategy_preference: str = "optimized",
        use_rl_candidate: bool = False,
        rl_policy: DispatchPolicy | None = None,
        retry_count: int = 0,
        rejection_reasons: list[str] | None = None,
        rejected_plan_ids: list[str] | None = None,
        time_limit_sec: float = 2.0,
    ) -> tuple[list[CandidatePlan], CandidatePlan, AgentStepRecord]:
        t0 = time.perf_counter()
        reasons = rejection_reasons or []
        rejected_ids = set(rejected_plan_ids or [])
        excluded_secs, excluded_plats = _extract_excluded_entities(reasons, state)

        # Resolve weights: explicit caller weights > ResearchMemory recommendation > optimizer default
        weights = custom_weights
        weight_source = "custom" if custom_weights else "default"
        if weights is None and memory is not None:
            weights = memory.recommend_weights(state)
            weight_source = "research_memory"

        # Generate core trio of plans
        baseline = optimize_recovery(state, strategy="baseline", weights=weights)
        conservative = optimize_recovery(
            state,
            strategy="conservative",
            weights=weights,
            time_limit_sec=min(1.5, time_limit_sec),
            excluded_sections=excluded_secs,
            excluded_platforms=excluded_plats,
        )
        optimized = optimize_recovery(
            state,
            strategy="optimized",
            weights=weights,
            time_limit_sec=time_limit_sec,
            excluded_sections=excluded_secs,
            excluded_platforms=excluded_plats,
        )

        candidates: list[CandidatePlan] = [baseline, conservative, optimized]

        # Optional RL candidate proposal (still strictly verified by Agent 8!)
        if use_rl_candidate:
            policy: DispatchPolicy = rl_policy or DeterministicFallbackPolicy()
            obs = extract_rl_observation(state, step_idx=0, max_steps=6)
            action_idx = policy.select_action(obs, state=state, deterministic=True)
            rl_plan = policy_action_to_plan(state, action_idx, policy_version=policy.policy_version)
            candidates.append(rl_plan)

        # Select best feasible candidate respecting retry escalation
        feasible_non_base = [
            c
            for c in candidates
            if c.strategy != "baseline"
            and c.solver_status in (SolverStatus.OPTIMAL, SolverStatus.FEASIBLE)
            and c.plan_id not in rejected_ids
        ]

        if retry_count >= 2:
            # Final safe fallback on repeated rejection: conservative if feasible, else baseline NO_OP
            if conservative.solver_status in (SolverStatus.OPTIMAL, SolverStatus.FEASIBLE):
                selected = conservative
            else:
                selected = baseline
        elif retry_count == 1 and conservative.solver_status in (SolverStatus.OPTIMAL, SolverStatus.FEASIBLE):
            # First retry prefers tighter conservative plan unless optimized excluded rejected assets cleanly
            selected = min(
                feasible_non_base,
                key=lambda p: (0 if p.strategy == "conservative" else 1, p.objective_cost),
            ) if feasible_non_base else baseline
        elif feasible_non_base:
            pref = strategy_preference.lower().strip()
            preferred_match = [c for c in feasible_non_base if c.strategy == pref]
            if preferred_match and pref in ("conservative", "rl"):
                selected = preferred_match[0]
            else:
                selected = min(feasible_non_base, key=lambda p: (p.objective_cost, p.estimated_delay_min))
        else:
            selected = baseline

        if event_bus is not None:
            event_bus.publish(
                DomainEvent(
                    event_type=EventType.RECOVERY_PLAN_CREATED,
                    simulation_id=state.simulation_id,
                    entity_id=selected.plan_id,
                    sim_time_sec=state.sim_time_sec,
                    state_version=state.state_version,
                    payload={
                        "strategy": selected.strategy,
                        "solver_status": selected.solver_status.value,
                        "objective_cost": selected.objective_cost,
                        "estimated_delay_min": selected.estimated_delay_min,
                        "action_count": len(selected.actions),
                        "retry_count": retry_count,
                        "weight_source": weight_source,
                    },
                    source_agent=self.agent_name,
                )
            )

        duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        status = "OK" if selected.solver_status in (SolverStatus.OPTIMAL, SolverStatus.FEASIBLE) else "WARN"
        step = AgentStepRecord(
            agent_name=self.agent_name,
            agent_index=self.agent_index,
            status=status,
            task=f"Generate CP-SAT recovery candidates (attempt {retry_count + 1}).",
            input_summary={
                "retry_count": retry_count,
                "weight_source": weight_source,
                "excluded_sections": sorted(excluded_secs),
                "excluded_platforms": sorted(excluded_plats),
                "use_rl_candidate": use_rl_candidate,
            },
            output_summary={
                "candidate_count": len(candidates),
                "selected_plan_id": selected.plan_id,
                "selected_strategy": selected.strategy,
                "solver_status": selected.solver_status.value,
                "estimated_delay_min": selected.estimated_delay_min,
                "baseline_delay_min": baseline.estimated_delay_min,
                "action_count": len(selected.actions),
            },
            duration_ms=duration_ms,
            timestamp=datetime.now(UTC).isoformat(),
        )
        return candidates, selected, step
