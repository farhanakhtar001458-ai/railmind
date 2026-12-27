"""Agent 4: Timetable Agent analyzing schedule deviations, dwell overruns, and congestion."""

from __future__ import annotations

import time
from datetime import UTC, datetime
from typing import Any

from app.core.contracts import AgentStepRecord
from app.core.state import SimulationState, TrainStatus


class TimetableAgent:
    """Agent 4: Evaluates punctuality, delay distribution, headways, and section congestion."""

    agent_name = "timetable_agent"
    agent_index = 4

    def run(self, state: SimulationState) -> tuple[dict[str, Any], AgentStepRecord]:
        t0 = time.perf_counter()
        active_trains = [
            t
            for t in state.trains.values()
            if t.status not in (TrainStatus.COMPLETED, TrainStatus.CANCELLED)
        ]

        total_delay = round(sum(t.delay_min for t in active_trains), 2)
        max_delay = round(max((t.delay_min for t in active_trains), default=0.0), 2)
        delayed_trains = sorted(
            [
                {
                    "train_id": t.id,
                    "service_code": t.service_code,
                    "category": t.category.value,
                    "delay_min": round(t.delay_min, 2),
                    "status": t.status.value,
                }
                for t in active_trains
                if t.delay_min >= 2.0
            ],
            key=lambda item: (-item["delay_min"], item["train_id"]),
        )
        held_trains = sorted(t.id for t in active_trains if t.status == TrainStatus.HELD)
        total_dwell_overrun = round(
            sum(s.dwell_overrun_min for t in active_trains for s in t.stops), 2
        )

        # Compute train density per section (proxy for headway pressure)
        sec_loads: dict[str, list[str]] = {}
        for t in active_trains:
            if t.current_section_id:
                sec_loads.setdefault(t.current_section_id, []).append(t.id)
        congested_sections = {
            sid: sorted(tids)
            for sid, tids in sec_loads.items()
            if len(tids) >= 2
            or (sid in state.track_sections and len(tids) >= state.track_sections[sid].capacity)
        }

        report = {
            "active_train_count": len(active_trains),
            "delayed_train_count": len(delayed_trains),
            "held_train_ids": held_trains,
            "total_delay_min": total_delay,
            "avg_delay_min": round(total_delay / max(len(active_trains), 1), 2),
            "max_delay_min": max_delay,
            "total_dwell_overrun_min": total_dwell_overrun,
            "congested_sections": congested_sections,
            "punctuality_pct": round(
                ((len(active_trains) - len(delayed_trains)) / max(len(active_trains), 1)) * 100.0,
                1,
            ),
            "delayed_trains": delayed_trains,
        }
        duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        status = "WARN" if (delayed_trains or held_trains) else "OK"
        step = AgentStepRecord(
            agent_name=self.agent_name,
            agent_index=self.agent_index,
            status=status,
            task="Analyze timetable deviations, dwell overruns, and corridor headway congestion.",
            input_summary={"active_trains": len(active_trains)},
            output_summary={
                "total_delay_min": total_delay,
                "delayed_trains": len(delayed_trains),
                "congested_sections": len(congested_sections),
                "punctuality_pct": report["punctuality_pct"],
            },
            duration_ms=duration_ms,
            timestamp=datetime.now(UTC).isoformat(),
        )
        return report, step
