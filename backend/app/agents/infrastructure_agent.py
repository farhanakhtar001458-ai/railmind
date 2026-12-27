"""Agent 3: Infrastructure Agent auditing blocks, track circuits, signals, platforms, and junctions."""

from __future__ import annotations

import time
from datetime import UTC, datetime
from typing import Any

from app.core.contracts import AgentStepRecord
from app.core.state import SignalAspect, SimulationState, TrackCircuitStatus


class InfrastructureAgent:
    """Agent 3: Audits rail asset availability, track-circuit faults, signal states, and points."""

    agent_name = "infrastructure_agent"
    agent_index = 3

    def run(self, state: SimulationState) -> tuple[dict[str, Any], AgentStepRecord]:
        t0 = time.perf_counter()

        unavailable_sections = sorted(s.id for s in state.track_sections.values() if not s.available)
        speed_restricted_sections = sorted(
            s.id
            for s in state.track_sections.values()
            if s.active_speed_cap_kmh is not None and s.active_speed_cap_kmh < s.permitted_speed_kmh
        )
        unavailable_blocks = sorted(b.id for b in state.block_sections.values() if not b.available)
        occupied_blocks = sorted(
            b.id for b in state.block_sections.values() if b.occupied_by_train_id is not None
        )
        failed_circuits = sorted(
            tc.id for tc in state.track_circuits.values() if tc.status == TrackCircuitStatus.FAILED
        )
        faulty_signals = sorted(sig.id for sig in state.signals.values() if sig.fault)
        red_signals = sorted(
            sig.id for sig in state.signals.values() if sig.aspect == SignalAspect.RED
        )
        failed_points = sorted(
            pt.id for pt in state.points.values() if pt.failed or not pt.available
        )
        unavailable_platforms = sorted(
            p.id for p in state.platforms.values() if not p.available
        )
        occupied_platforms = sorted(
            p.id for p in state.platforms.values() if p.occupied_by_train_id is not None
        )
        unavailable_junctions = sorted(
            j.id for j in state.junctions.values() if not j.available
        )
        active_maintenance = sorted(
            mw.id
            for mw in state.maintenance_windows.values()
            if mw.active
            or (mw.start_time_sec <= state.sim_time_sec <= mw.start_time_sec + mw.duration_sec)
        )

        fault_count = (
            len(unavailable_sections)
            + len(unavailable_blocks)
            + len(failed_circuits)
            + len(faulty_signals)
            + len(failed_points)
            + len(unavailable_platforms)
            + len(unavailable_junctions)
        )
        report = {
            "fault_count": fault_count,
            "unavailable_sections": unavailable_sections,
            "speed_restricted_sections": speed_restricted_sections,
            "unavailable_blocks": unavailable_blocks,
            "occupied_blocks": occupied_blocks,
            "failed_track_circuits": failed_circuits,
            "faulty_signals": faulty_signals,
            "red_signals": red_signals,
            "failed_points": failed_points,
            "unavailable_platforms": unavailable_platforms,
            "occupied_platforms": occupied_platforms,
            "unavailable_junctions": unavailable_junctions,
            "active_maintenance_windows": active_maintenance,
            "asset_health_score": round(
                max(
                    0.0,
                    1.0
                    - fault_count
                    / max(
                        len(state.track_sections)
                        + len(state.block_sections)
                        + len(state.platforms),
                        1,
                    ),
                ),
                3,
            ),
        }
        duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        status = "WARN" if fault_count > 0 or speed_restricted_sections else "OK"
        step = AgentStepRecord(
            agent_name=self.agent_name,
            agent_index=self.agent_index,
            status=status,
            task="Audit block availability, track circuits, signals, points, platforms, and maintenance.",
            input_summary={
                "blocks": len(state.block_sections),
                "circuits": len(state.track_circuits),
                "platforms": len(state.platforms),
            },
            output_summary={
                "fault_count": fault_count,
                "failed_circuits": len(failed_circuits),
                "speed_restricted_sections": len(speed_restricted_sections),
                "asset_health_score": report["asset_health_score"],
            },
            duration_ms=duration_ms,
            timestamp=datetime.now(UTC).isoformat(),
        )
        return report, step
