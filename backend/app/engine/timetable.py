"""Timetable deviation metrics, dwell overruns, missed connections, and headway checks."""

from __future__ import annotations

from typing import Any

from app.core.state import SimulationState, TrainState, TrainStatus


def compute_train_delay_min(state: SimulationState, train: TrainState) -> float:
    """Return authoritative current delay estimate in minutes for a train."""
    delay = max(0.0, train.delay_min)
    now_min = state.sim_time_sec / 60.0
    if (
        train.status in (TrainStatus.SCHEDULED, TrainStatus.RUNNING, TrainStatus.DWELLING, TrainStatus.HELD)
        and train.next_stop_index < len(train.stops)
    ):
        nxt = train.stops[train.next_stop_index]
        if now_min > nxt.scheduled_arrival_min:
            delay = max(delay, now_min - nxt.scheduled_arrival_min)
    return round(delay, 2)


def detect_dwell_overruns(state: SimulationState) -> list[dict[str, Any]]:
    """List stops experiencing positive dwell overrun."""
    overruns: list[dict[str, Any]] = []
    for tr_id in sorted(state.trains):
        tr = state.trains[tr_id]
        for stop in tr.stops:
            overrun = stop.dwell_overrun_min
            if stop.actual_arrival_min is not None and stop.actual_departure_min is not None:
                actual_dwell = stop.actual_departure_min - stop.actual_arrival_min
                overrun = max(overrun, actual_dwell - stop.planned_dwell_min)
            if overrun > 0.25:
                overruns.append(
                    {
                        "train_id": tr_id,
                        "station_id": stop.station_id,
                        "stop_sequence": stop.stop_sequence,
                        "planned_dwell_min": stop.planned_dwell_min,
                        "dwell_overrun_min": round(overrun, 2),
                    }
                )
    return overruns


def estimate_stop_arrival_min(train: TrainState, station_id: str) -> float | None:
    """Estimate arrival time (actual if reached, else scheduled + current delay)."""
    for stop in train.stops:
        if stop.station_id == station_id:
            if stop.actual_arrival_min is not None:
                return stop.actual_arrival_min
            return round(stop.scheduled_arrival_min + train.delay_min, 2)
    return None


def estimate_stop_departure_min(train: TrainState, station_id: str) -> float | None:
    """Estimate departure time (actual if departed, else scheduled + current delay)."""
    for stop in train.stops:
        if stop.station_id == station_id:
            if stop.actual_departure_min is not None:
                return stop.actual_departure_min
            return round(stop.scheduled_departure_min + train.delay_min, 2)
    return None


def detect_missed_connections(state: SimulationState, min_transfer_margin_min: float = 2.0) -> list[dict[str, Any]]:
    """Detect passenger transfer connections projected or confirmed as missed."""
    missed: list[dict[str, Any]] = []
    for tr_id in sorted(state.trains):
        feeder = state.trains[tr_id]
        for stop in feeder.stops:
            if not stop.connection_train_id:
                continue
            conn = state.trains.get(stop.connection_train_id)
            if conn is None:
                continue
            feeder_arr = estimate_stop_arrival_min(feeder, stop.station_id)
            conn_dep = estimate_stop_departure_min(conn, stop.station_id)
            if feeder_arr is None or conn_dep is None:
                continue
            # Also treat feeder delay exceeding declared connection window as missed
            window = stop.connection_window_min if stop.connection_window_min is not None else 15.0
            slack_min = round(conn_dep - feeder_arr, 2)
            delay_exceeded = feeder.delay_min > window
            if slack_min < min_transfer_margin_min or delay_exceeded:
                transfers = sum(
                    rec.transfer_count
                    for rec in state.passenger_demand.values()
                    if rec.train_id == feeder.id
                    and rec.station_id == stop.station_id
                    and rec.connection_train_id == conn.id
                )
                missed.append(
                    {
                        "feeder_train_id": feeder.id,
                        "connecting_train_id": conn.id,
                        "station_id": stop.station_id,
                        "feeder_eta_min": feeder_arr,
                        "connecting_etd_min": conn_dep,
                        "connection_window_min": window,
                        "slack_min": slack_min,
                        "affected_transfers": transfers,
                        "reason": (
                            f"{feeder.id} delay ({feeder.delay_min:.1f}m) exceeds {window:.1f}m transfer window"
                            if delay_exceeded and slack_min >= min_transfer_margin_min
                            else f"Insufficient transfer slack ({slack_min:.1f}m < {min_transfer_margin_min:.1f}m)"
                        ),
                    }
                )
    return missed


def check_headway_conflicts(state: SimulationState, min_headway_sec: float = 90.0) -> list[dict[str, Any]]:
    """Estimate time-headway violations between consecutive active trains on the same section."""
    by_section: dict[str, list[TrainState]] = {}
    for tr_id in sorted(state.trains):
        tr = state.trains[tr_id]
        if tr.status in (TrainStatus.RUNNING, TrainStatus.HELD) and tr.current_section_id:
            by_section.setdefault(tr.current_section_id, []).append(tr)

    violations: list[dict[str, Any]] = []
    for sec_id, trains in sorted(by_section.items()):
        if len(trains) < 2:
            continue
        trains.sort(key=lambda t: (t.position_km, t.id))
        for i in range(len(trains) - 1):
            rear = trains[i]
            lead = trains[i + 1]
            gap_m = max(0.0, (lead.position_km - rear.position_km) * 1000.0)
            ref_speed_ms = max(rear.speed_ms, 8.0)
            headway_sec = gap_m / ref_speed_ms
            if headway_sec < min_headway_sec:
                violations.append(
                    {
                        "section_id": sec_id,
                        "rear_train_id": rear.id,
                        "lead_train_id": lead.id,
                        "gap_km": round(gap_m / 1000.0, 3),
                        "estimated_headway_sec": round(headway_sec, 1),
                        "min_headway_sec": min_headway_sec,
                    }
                )
    return violations


def schedule_deviation_summary(state: SimulationState) -> dict[str, Any]:
    """Summarize fleet punctuality buckets, average/max delay, overruns, and missed connections."""
    trains = [state.trains[tid] for tid in sorted(state.trains)]
    delays = [compute_train_delay_min(state, t) for t in trains]
    on_time = sum(1 for d in delays if d < 2.0)
    minor = sum(1 for d in delays if 2.0 <= d < 5.0)
    moderate = sum(1 for d in delays if 5.0 <= d < 15.0)
    severe = sum(1 for d in delays if d >= 15.0)
    overruns = detect_dwell_overruns(state)
    missed = detect_missed_connections(state)
    return {
        "train_count": len(trains),
        "on_time_count": on_time,
        "minor_delay_count": minor,
        "moderate_delay_count": moderate,
        "severe_delay_count": severe,
        "total_delay_min": round(sum(delays), 2),
        "avg_delay_min": round(sum(delays) / len(trains), 2) if trains else 0.0,
        "max_delay_min": round(max(delays), 2) if delays else 0.0,
        "dwell_overrun_count": len(overruns),
        "missed_connection_count": len(missed),
    }
