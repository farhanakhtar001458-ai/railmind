"""Agent 5: Passenger Impact Agent quantifying load, waiting impact, and connection risks."""

from __future__ import annotations

import time
from datetime import UTC, datetime
from typing import Any

from app.core.contracts import AgentStepRecord
from app.core.state import SimulationState, TrainStatus


class PassengerImpactAgent:
    """Agent 5: Computes passenger-weighted delay, load factors, and missed/at-risk transfers."""

    agent_name = "passenger_agent"
    agent_index = 5

    def run(self, state: SimulationState) -> tuple[dict[str, Any], AgentStepRecord]:
        t0 = time.perf_counter()
        active_trains = [
            t
            for t in state.trains.values()
            if t.status not in (TrainStatus.COMPLETED, TrainStatus.CANCELLED)
        ]

        total_pax = sum(t.passenger_load for t in active_trains)
        total_capacity = sum(t.passenger_capacity for t in active_trains)
        pax_weighted_delay_k = round(
            sum(t.delay_min * max(t.passenger_load, 1) for t in active_trains) / 1000.0,
            2,
        )
        affected_pax = sum(t.passenger_load for t in active_trains if t.delay_min >= 2.0)

        missed_connections: list[dict[str, Any]] = []
        at_risk_connections: list[dict[str, Any]] = []
        seen: set[tuple[str, str, str]] = set()

        for feeder in active_trains:
            for stop in feeder.stops:
                if not stop.connection_train_id or stop.connection_train_id not in state.trains:
                    continue
                conn = state.trains[stop.connection_train_id]
                key = (feeder.id, conn.id, stop.station_id)
                if key in seen:
                    continue
                seen.add(key)
                c_stop = next((s for s in conn.stops if s.station_id == stop.station_id), None)
                if c_stop is None:
                    continue
                slack = (c_stop.scheduled_departure_min + conn.delay_min) - (
                    stop.scheduled_arrival_min + feeder.delay_min
                )
                min_buf = min(2.0, stop.connection_window_min or 2.0)
                item = {
                    "feeder_train_id": feeder.id,
                    "connecting_train_id": conn.id,
                    "station_id": stop.station_id,
                    "slack_min": round(slack, 2),
                    "affected_passengers": int(feeder.passenger_load * 0.15),
                }
                if slack < min_buf:
                    missed_connections.append(item)
                elif slack < min_buf + 5.0:
                    at_risk_connections.append(item)

        for rec in state.passenger_demand.values():
            if not rec.connection_train_id:
                continue
            if rec.train_id not in state.trains or rec.connection_train_id not in state.trains:
                continue
            key = (rec.train_id, rec.connection_train_id, rec.station_id)
            if key in seen:
                continue
            seen.add(key)
            feeder = state.trains[rec.train_id]
            conn = state.trains[rec.connection_train_id]
            f_stop = next((s for s in feeder.stops if s.station_id == rec.station_id), None)
            c_stop = next((s for s in conn.stops if s.station_id == rec.station_id), None)
            if f_stop is None or c_stop is None:
                continue
            slack = (c_stop.scheduled_departure_min + conn.delay_min) - (
                f_stop.scheduled_arrival_min + feeder.delay_min
            )
            item = {
                "feeder_train_id": feeder.id,
                "connecting_train_id": conn.id,
                "station_id": rec.station_id,
                "slack_min": round(slack, 2),
                "affected_passengers": int(rec.transfer_count),
            }
            if slack < 2.0:
                missed_connections.append(item)
            elif slack < 7.0:
                at_risk_connections.append(item)

        report = {
            "total_passengers_onboard": total_pax,
            "affected_passengers": affected_pax,
            "avg_load_factor": round(total_pax / max(total_capacity, 1), 3),
            "passenger_weighted_delay_k_pax_min": pax_weighted_delay_k,
            "missed_connections": missed_connections,
            "at_risk_connections": at_risk_connections,
            "missed_connection_count": len(missed_connections),
            "at_risk_connection_count": len(at_risk_connections),
        }
        duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        status = "WARN" if (missed_connections or at_risk_connections or pax_weighted_delay_k > 10.0) else "OK"
        step = AgentStepRecord(
            agent_name=self.agent_name,
            agent_index=self.agent_index,
            status=status,
            task="Quantify passenger loads, waiting burden, and missed/at-risk transfer connections.",
            input_summary={"active_trains": len(active_trains), "demand_records": len(state.passenger_demand)},
            output_summary={
                "pax_weighted_delay_k_pax_min": pax_weighted_delay_k,
                "missed_connections": len(missed_connections),
                "at_risk_connections": len(at_risk_connections),
            },
            duration_ms=duration_ms,
            timestamp=datetime.now(UTC).isoformat(),
        )
        return report, step
