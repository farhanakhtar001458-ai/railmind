"""LangGraph StateGraph orchestrating all 10 RailMind specialist agents offline."""

from __future__ import annotations

import time
import uuid
from datetime import UTC, datetime
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from app.agents.execution_agent import SimulationExecutionAgent
from app.agents.infrastructure_agent import InfrastructureAgent
from app.agents.network_agent import NetworkAnalysisAgent
from app.agents.passenger_agent import PassengerImpactAgent
from app.agents.physics_agent import TrainPhysicsAgent
from app.agents.prediction_agent import PredictionAgent
from app.agents.recovery_agent import RecoveryPlanningAgent
from app.agents.research_agent import ResearchEvaluationAgent
from app.agents.timetable_agent import TimetableAgent
from app.agents.verification_agent import SafetyVerificationAgent
from app.config import get_settings
from app.core.contracts import (
    AgentStepRecord,
    CandidatePlan,
    ExecutionOutcome,
    ValidationResult,
)
from app.core.events import DomainEvent, EventBusProtocol, EventType
from app.core.state import SimulationState
from app.learning.memory import ResearchMemory
from app.learning.policies import DispatchPolicy


class OrchestratorState(TypedDict, total=False):
    workflow_id: str
    started_at_monotonic: float
    timeout_sec: float
    sim_state: SimulationState
    event_bus: EventBusProtocol | None
    memory: ResearchMemory | None
    max_retries: int
    retry_count: int
    strategy_preference: str
    custom_weights: dict[str, float] | None
    use_rl_candidate: bool
    rl_policy: DispatchPolicy | None
    auto_execute: bool
    rejected_plan_ids: list[str]
    rejection_reasons: list[str]
    network_report: dict[str, Any]
    physics_report: dict[str, Any]
    infra_report: dict[str, Any]
    timetable_report: dict[str, Any]
    passenger_report: dict[str, Any]
    prediction_report: dict[str, Any]
    candidate_plans: list[CandidatePlan]
    selected_plan: CandidatePlan
    validation_result: ValidationResult
    execution_outcome: ExecutionOutcome | None
    research_report: dict[str, Any]
    agent_trace: list[AgentStepRecord]
    errors: list[str]
    llm_mode: str
    narrative_summary: str


def _deterministic_narrative(state: OrchestratorState) -> str:
    """Produce a clear, offline deterministic executive summary (zero external LLM required)."""
    sel = state.get("selected_plan")
    val = state.get("validation_result")
    exe = state.get("execution_outcome")
    res = state.get("research_report", {})
    infra = state.get("infra_report", {})
    pax = state.get("passenger_report", {})

    if sel is None:
        return "RailMind workflow completed with no candidate recovery plan produced."

    status_txt = "PASSED safety verification" if (val and val.passed) else "REJECTED by safety verification"
    exec_txt = (
        f"executed ({len(exe.applied_actions)} action(s), state v{exe.base_state_version} -> v{exe.new_state_version})"
        if (exe and exe.executed)
        else "not executed"
    )
    return (
        f"Offline deterministic analysis detected {infra.get('fault_count', 0)} infra fault(s) and "
        f"{pax.get('missed_connection_count', 0)} missed connection(s). "
        f"Selected '{sel.strategy}' plan ({sel.solver_status.value}, est delay {sel.estimated_delay_min:.1f} min, "
        f"{res.get('delay_improvement_pct', 0.0):.1f}% vs baseline). "
        f"Plan {status_txt} and was {exec_txt}."
    )


def _optional_llm_enrichment(deterministic_text: str) -> tuple[str, str]:
    """Cleanly guarded optional LLM narrative stub — never calls external APIs when unconfigured."""
    settings = get_settings()
    if settings.llm_api_key and settings.llm_provider:
        # Guarded stub: callers may plug an approved provider SDK here without affecting core safety.
        return deterministic_text, "llm_enhanced_stub_offline"
    return deterministic_text, "offline_deterministic"


class RailMindOrchestrator:
    """Compiles and executes the 10-agent LangGraph recovery workflow with bounded retries."""

    def __init__(self) -> None:
        self.network_agent = NetworkAnalysisAgent()
        self.physics_agent = TrainPhysicsAgent()
        self.infra_agent = InfrastructureAgent()
        self.timetable_agent = TimetableAgent()
        self.passenger_agent = PassengerImpactAgent()
        self.prediction_agent = PredictionAgent()
        self.recovery_agent = RecoveryPlanningAgent()
        self.verification_agent = SafetyVerificationAgent()
        self.execution_agent = SimulationExecutionAgent()
        self.research_agent = ResearchEvaluationAgent()
        self.graph = self._compile_graph()

    def _check_budget(self, state: OrchestratorState, agent_name: str) -> bool:
        elapsed = time.perf_counter() - state.get("started_at_monotonic", time.perf_counter())
        return elapsed <= state.get("timeout_sec", 15.0)

    def _append_trace(
        self, state: OrchestratorState, step: AgentStepRecord
    ) -> list[AgentStepRecord]:
        return [*state.get("agent_trace", []), step]

    def _node_network(self, state: OrchestratorState) -> dict[str, Any]:
        try:
            report, step = self.network_agent.run(state["sim_state"])
            return {"network_report": report, "agent_trace": self._append_trace(state, step)}
        except Exception as exc:  # noqa: BLE001 — isolate analytical failure from safety gate
            return self._error_patch(state, "network_agent", 1, exc)

    def _node_physics(self, state: OrchestratorState) -> dict[str, Any]:
        try:
            report, step = self.physics_agent.run(state["sim_state"])
            return {"physics_report": report, "agent_trace": self._append_trace(state, step)}
        except Exception as exc:  # noqa: BLE001 — isolate analytical failure from safety gate
            return self._error_patch(state, "physics_agent", 2, exc)

    def _node_infrastructure(self, state: OrchestratorState) -> dict[str, Any]:
        try:
            report, step = self.infra_agent.run(state["sim_state"])
            return {"infra_report": report, "agent_trace": self._append_trace(state, step)}
        except Exception as exc:  # noqa: BLE001 — isolate analytical failure from safety gate
            return self._error_patch(state, "infrastructure_agent", 3, exc)

    def _node_timetable(self, state: OrchestratorState) -> dict[str, Any]:
        try:
            report, step = self.timetable_agent.run(state["sim_state"])
            return {"timetable_report": report, "agent_trace": self._append_trace(state, step)}
        except Exception as exc:  # noqa: BLE001 — isolate analytical failure from safety gate
            return self._error_patch(state, "timetable_agent", 4, exc)

    def _node_passenger(self, state: OrchestratorState) -> dict[str, Any]:
        try:
            report, step = self.passenger_agent.run(state["sim_state"])
            return {"passenger_report": report, "agent_trace": self._append_trace(state, step)}
        except Exception as exc:  # noqa: BLE001 — isolate analytical failure from safety gate
            return self._error_patch(state, "passenger_agent", 5, exc)

    def _node_prediction(self, state: OrchestratorState) -> dict[str, Any]:
        try:
            report, step = self.prediction_agent.run(
                state["sim_state"], event_bus=state.get("event_bus")
            )
            return {"prediction_report": report, "agent_trace": self._append_trace(state, step)}
        except Exception as exc:  # noqa: BLE001 — isolate analytical failure from safety gate
            return self._error_patch(state, "prediction_agent", 6, exc)

    def _node_recovery(self, state: OrchestratorState) -> dict[str, Any]:
        candidates, selected, step = self.recovery_agent.run(
            state["sim_state"],
            event_bus=state.get("event_bus"),
            memory=state.get("memory"),
            custom_weights=state.get("custom_weights"),
            strategy_preference=state.get("strategy_preference", "optimized"),
            use_rl_candidate=bool(state.get("use_rl_candidate", False)),
            rl_policy=state.get("rl_policy"),
            retry_count=int(state.get("retry_count", 0)),
            rejection_reasons=list(state.get("rejection_reasons", [])),
            rejected_plan_ids=list(state.get("rejected_plan_ids", [])),
        )
        return {
            "candidate_plans": candidates,
            "selected_plan": selected,
            "agent_trace": self._append_trace(state, step),
        }

    def _node_verification(self, state: OrchestratorState) -> dict[str, Any]:
        val_result, step = self.verification_agent.run(
            state["sim_state"],
            state["selected_plan"],
            event_bus=state.get("event_bus"),
        )
        patch: dict[str, Any] = {
            "validation_result": val_result,
            "agent_trace": self._append_trace(state, step),
        }
        if not val_result.passed:
            patch["retry_count"] = int(state.get("retry_count", 0)) + 1
            patch["rejected_plan_ids"] = [
                *state.get("rejected_plan_ids", []),
                state["selected_plan"].plan_id,
            ]
            patch["rejection_reasons"] = [
                *state.get("rejection_reasons", []),
                *val_result.rejection_reasons,
            ]
        return patch

    def _route_after_verification(self, state: OrchestratorState) -> str:
        val = state.get("validation_result")
        if val is not None and val.passed:
            return "execution" if state.get("auto_execute", True) else "research"
        # Retry loop strictly bounded by max_retries (and timeout budget)
        if (
            int(state.get("retry_count", 0)) <= int(state.get("max_retries", 2))
            and self._check_budget(state, "recovery_agent")
        ):
            return "recovery"
        # Fail closed: NEVER route an invalid plan to execution!
        return "research"

    def _node_execution(self, state: OrchestratorState) -> dict[str, Any]:
        outcome, step = self.execution_agent.run(
            state["sim_state"],
            state["selected_plan"],
            state["validation_result"],
            event_bus=state.get("event_bus"),
        )
        return {
            "execution_outcome": outcome,
            "agent_trace": self._append_trace(state, step),
        }

    def _node_research(self, state: OrchestratorState) -> dict[str, Any]:
        report, step = self.research_agent.run(
            state["sim_state"],
            candidate_plans=state.get("candidate_plans", []),
            selected_plan=state["selected_plan"],
            validation_result=state.get("validation_result"),
            execution_outcome=state.get("execution_outcome"),
            memory=state.get("memory"),
        )
        summary, mode = _optional_llm_enrichment(
            _deterministic_narrative({**state, "research_report": report})
        )
        event_bus = state.get("event_bus")
        if event_bus is not None:
            event_bus.publish(
                DomainEvent(
                    event_type=EventType.AGENT_WORKFLOW_COMPLETED,
                    simulation_id=state["sim_state"].simulation_id,
                    entity_id=state.get("workflow_id", "workflow"),
                    sim_time_sec=state["sim_state"].sim_time_sec,
                    state_version=state["sim_state"].state_version,
                    payload={
                        "workflow_id": state.get("workflow_id"),
                        "selected_strategy": state["selected_plan"].strategy,
                        "validated": report["validated"],
                        "executed": report["executed"],
                        "delay_improvement_pct": report["delay_improvement_pct"],
                        "llm_mode": mode,
                    },
                    source_agent="orchestrator",
                )
            )
        return {
            "research_report": report,
            "narrative_summary": summary,
            "llm_mode": mode,
            "agent_trace": self._append_trace(state, step),
        }

    def _error_patch(
        self, state: OrchestratorState, agent_name: str, agent_index: int, exc: Exception
    ) -> dict[str, Any]:
        step = AgentStepRecord(
            agent_name=agent_name,
            agent_index=agent_index,
            status="ERROR",
            task=f"Execute {agent_name}",
            error_message=str(exc),
            timestamp=datetime.now(UTC).isoformat(),
        )
        return {
            "agent_trace": self._append_trace(state, step),
            "errors": [*state.get("errors", []), f"{agent_name}: {exc}"],
        }

    def _compile_graph(self) -> Any:
        builder = StateGraph(OrchestratorState)
        builder.add_node("network", self._node_network)
        builder.add_node("physics", self._node_physics)
        builder.add_node("infrastructure", self._node_infrastructure)
        builder.add_node("timetable", self._node_timetable)
        builder.add_node("passenger", self._node_passenger)
        builder.add_node("prediction", self._node_prediction)
        builder.add_node("recovery", self._node_recovery)
        builder.add_node("verification", self._node_verification)
        builder.add_node("execution", self._node_execution)
        builder.add_node("research", self._node_research)

        builder.add_edge(START, "network")
        builder.add_edge("network", "physics")
        builder.add_edge("physics", "infrastructure")
        builder.add_edge("infrastructure", "timetable")
        builder.add_edge("timetable", "passenger")
        builder.add_edge("passenger", "prediction")
        builder.add_edge("prediction", "recovery")
        builder.add_edge("recovery", "verification")
        builder.add_conditional_edges(
            "verification",
            self._route_after_verification,
            {"recovery": "recovery", "execution": "execution", "research": "research"},
        )
        builder.add_edge("execution", "research")
        builder.add_edge("research", END)
        return builder.compile()

    def run(
        self,
        sim_state: SimulationState,
        *,
        event_bus: EventBusProtocol | None = None,
        memory: ResearchMemory | None = None,
        auto_execute: bool = True,
        strategy_preference: str = "optimized",
        custom_weights: dict[str, float] | None = None,
        use_rl_candidate: bool = False,
        rl_policy: DispatchPolicy | None = None,
        max_retries: int | None = None,
        timeout_sec: float | None = None,
    ) -> dict[str, Any]:
        """Run the full 10-agent LangGraph recovery pipeline and return JSON-ready output."""
        settings = get_settings()
        workflow_id = f"wf-{uuid.uuid4().hex[:10]}"
        retries = settings.agent_max_retries if max_retries is None else max(0, int(max_retries))
        budget = settings.agent_timeout_sec if timeout_sec is None else max(1.0, float(timeout_sec))

        initial_state: OrchestratorState = {
            "workflow_id": workflow_id,
            "started_at_monotonic": time.perf_counter(),
            "timeout_sec": budget,
            "sim_state": sim_state,
            "event_bus": event_bus,
            "memory": memory,
            "max_retries": retries,
            "retry_count": 0,
            "strategy_preference": strategy_preference,
            "custom_weights": custom_weights,
            "use_rl_candidate": use_rl_candidate,
            "rl_policy": rl_policy,
            "auto_execute": auto_execute,
            "rejected_plan_ids": [],
            "rejection_reasons": [],
            "execution_outcome": None,
            "agent_trace": [],
            "errors": [],
            "llm_mode": settings.llm_mode,
        }
        final_state = self.graph.invoke(initial_state)

        candidates = final_state.get("candidate_plans", [])
        selected = final_state.get("selected_plan")
        validation = final_state.get("validation_result")
        execution = final_state.get("execution_outcome")
        trace = final_state.get("agent_trace", [])

        return {
            "workflow_id": workflow_id,
            "simulation_id": sim_state.simulation_id,
            "llm_mode": final_state.get("llm_mode", "offline_deterministic"),
            "retry_count": int(final_state.get("retry_count", 0)),
            "narrative_summary": final_state.get("narrative_summary", ""),
            "errors": final_state.get("errors", []),
            "agent_trace": [step.model_dump(mode="json") for step in trace],
            "reports": {
                "network": final_state.get("network_report", {}),
                "physics": final_state.get("physics_report", {}),
                "infrastructure": final_state.get("infra_report", {}),
                "timetable": final_state.get("timetable_report", {}),
                "passenger": final_state.get("passenger_report", {}),
                "prediction": final_state.get("prediction_report", {}),
                "research": final_state.get("research_report", {}),
            },
            "candidate_plans": [p.model_dump(mode="json") for p in candidates],
            "selected_plan": selected.model_dump(mode="json") if selected else None,
            "validation_result": validation.model_dump(mode="json") if validation else None,
            "execution_outcome": execution.model_dump(mode="json") if execution else None,
            "research_report": final_state.get("research_report", {}),
        }
