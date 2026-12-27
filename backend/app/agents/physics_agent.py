"""Agent 2: Train Physics Agent evaluating kinematics, braking distances, gradients, and ETAs."""

from __future__ import annotations

import time
from datetime import UTC, datetime
from typing import Any

from app.core.contracts import AgentStepRecord
from app.core.state import SimulationState, TrainStatus

GRAVITY_MS2 = 9.81


class TrainPhysicsAgent:
    """Agent 2: Deterministic kinematic safety-envelope, stopping-distance, and ETA assessment."""

    agent_name = "physics_agent"
    agent_index = 2

    def run(self, state: SimulationState) -> tuple[dict[str, Any], AgentStepRecord]:
        t0 = time.perf_counter()
        active_trains = [
            t
            for t in state.trains.values()
            if t.status not in (TrainStatus.COMPLETED, TrainStatus.CANCELLED)
        ]

        assessments: list[dict[str, Any]] = []
        speed_limit_alerts: list[str] = []
        ghat_trains: list[str] = []

        for train in sorted(active_trains, key=lambda tr: tr.id):
            sec = state.track_sections.get(train.current_section_id) if train.current_section_id else None
            permitted_ms = train.max_speed_ms
            grade_pct = 0.0
            is_ghat = False
            remaining_km = 0.0

            if sec is not None:
                sec_cap_kmh = sec.permitted_speed_kmh
                if sec.active_speed_cap_kmh is not None:
                    sec_cap_kmh = min(sec_cap_kmh, sec.active_speed_cap_kmh)
                permitted_ms = min(permitted_ms, sec_cap_kmh / 3.6)
                grade_pct = sec.gradient_pct
                is_ghat = sec.is_ghat or abs(grade_pct) >= 0.8
                remaining_km = max(0.0, sec.length_km - train.position_km)
                if is_ghat:
                    ghat_trains.append(train.id)

            # Effective braking deceleration adjusted for downhill/uphill grade
            grade_accel = GRAVITY_MS2 * (grade_pct / 100.0)
            eff_braking_ms2 = max(0.2, train.braking_ms2 + grade_accel)
            stopping_dist_m = (train.speed_ms**2) / (2.0 * eff_braking_ms2)

            eff_cruise_ms = max(2.0, min(train.max_speed_ms, permitted_ms) * 0.85)
            eta_sec_end_min = round(((remaining_km * 1000.0) / eff_cruise_ms) / 60.0, 2) if sec else 0.0

            overspeed = train.speed_ms > permitted_ms + 0.5
            if overspeed:
                speed_limit_alerts.append(train.id)

            assessments.append(
                {
                    "train_id": train.id,
                    "speed_kmh": round(train.speed_ms * 3.6, 1),
                    "permitted_kmh": round(permitted_ms * 3.6, 1),
                    "stopping_distance_m": round(stopping_dist_m, 1),
                    "eta_section_exit_min": eta_sec_end_min,
                    "on_ghat_section": is_ghat,
                    "overspeed_alert": overspeed,
                }
            )

        report = {
            "active_trains_checked": len(active_trains),
            "ghat_exposed_trains": sorted(ghat_trains),
            "overspeed_alerts": sorted(speed_limit_alerts),
            "assessments": assessments,
        }
        duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        status = "WARN" if speed_limit_alerts else "OK"
        step = AgentStepRecord(
            agent_name=self.agent_name,
            agent_index=self.agent_index,
            status=status,
            task="Assess kinematic speed compliance, grade-adjusted braking distance, and section ETAs.",
            input_summary={"active_trains": len(active_trains)},
            output_summary={
                "overspeed_alerts": len(speed_limit_alerts),
                "ghat_exposed_trains": len(ghat_trains),
            },
            duration_ms=duration_ms,
            timestamp=datetime.now(UTC).isoformat(),
        )
        return report, step
