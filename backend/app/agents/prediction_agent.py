"""Agent 6: Prediction Agent running deterministic & held-out ML risk forecasts."""

from __future__ import annotations

import time
from datetime import UTC, datetime
from typing import Any

from app.core.contracts import AgentStepRecord
from app.core.events import DomainEvent, EventBusProtocol, EventType
from app.core.state import SimulationState
from app.engine.prediction import predict_risks


class PredictionAgent:
    """Agent 6: Forecasts propagation delays and publishes structured RISK_PREDICTED events."""

    agent_name = "prediction_agent"
    agent_index = 6

    def run(
        self,
        state: SimulationState,
        event_bus: EventBusProtocol | None = None,
    ) -> tuple[dict[str, Any], AgentStepRecord]:
        t0 = time.perf_counter()
        report = predict_risks(state, seed=state.seed)
        risk_events = report.get("risk_events", [])

        published = 0
        if event_bus is not None:
            for risk in risk_events:
                event_bus.publish(
                    DomainEvent(
                        event_type=EventType.RISK_PREDICTED,
                        simulation_id=state.simulation_id,
                        entity_id=str(risk.get("entity_id", state.simulation_id)),
                        sim_time_sec=state.sim_time_sec,
                        state_version=state.state_version,
                        payload=risk,
                        source_agent=self.agent_name,
                    )
                )
                published += 1

        report["events_published"] = published
        duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        high_risk = sum(1 for r in risk_events if r.get("severity") == "HIGH")
        status = "WARN" if high_risk > 0 else "OK"
        ml_metrics = report.get("ml_summary", {}).get("metrics", {})
        step = AgentStepRecord(
            agent_name=self.agent_name,
            agent_index=self.agent_index,
            status=status,
            task="Predict delay propagation & conflict risks (deterministic baseline + held-out sklearn ML).",
            input_summary={"state_version": state.state_version, "seed": state.seed},
            output_summary={
                "risk_events": len(risk_events),
                "high_risk_events": high_risk,
                "ml_model": ml_metrics.get("model_type"),
                "ml_mae_min": ml_metrics.get("mae_min"),
                "events_published": published,
            },
            duration_ms=duration_ms,
            timestamp=datetime.now(UTC).isoformat(),
        )
        return report, step
