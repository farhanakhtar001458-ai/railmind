"""Passenger impact analytics: loads, weighted delay, waiting exposure, and transfer risks."""

from __future__ import annotations

from typing import Any

from app.core.state import SimulationState, TrainStatus
from app.engine.timetable import (
    detect_missed_connections,
    estimate_stop_arrival_min,
    estimate_stop_departure_min,
)


def compute_passenger_impact(state: SimulationState) -> dict[str, Any]:
    """Compute corridor-wide passenger impact metrics from authoritative SimulationState."""
    total_boarding = 0
    total_alighting = 0
    total_transfers = 0
    total_waiting_pax_min = 0.0
    station_exposure: dict[str, float] = {}

    for rec in state.passenger_demand.values():
        total_boarding += rec.boarding_count
        total_alighting += rec.alighting_count
        total_transfers += rec.transfer_count
        tr = state.trains.get(rec.train_id)
        if tr is None:
            continue
        wait_exposure = tr.delay_min * (rec.boarding_count + rec.transfer_count) * rec.value_of_time_weight
        total_waiting_pax_min += wait_exposure
        station_exposure[rec.station_id] = station_exposure.get(rec.station_id, 0.0) + wait_exposure

    total_pax_load = 0
    pax_weighted_delay_min = 0.0
    for tr_id in sorted(state.trains):
        tr = state.trains[tr_id]
        if tr.status not in (TrainStatus.COMPLETED, TrainStatus.CANCELLED):
            total_pax_load += tr.passenger_load
        pax_weighted_delay_min += tr.delay_min * tr.passenger_load

    missed_connections = detect_missed_connections(state)
    missed_keys = {
        (m["feeder_train_id"], m["connecting_train_id"], m["station_id"])
        for m in missed_connections
    }

    connection_risks: list[dict[str, Any]] = []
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
            slack_min = round(conn_dep - feeder_arr, 2)
            window = stop.connection_window_min if stop.connection_window_min is not None else 15.0
            transfers = sum(
                rec.transfer_count
                for rec in state.passenger_demand.values()
                if rec.train_id == feeder.id
                and rec.station_id == stop.station_id
                and rec.connection_train_id == conn.id
            )
            key = (feeder.id, conn.id, stop.station_id)
            if key in missed_keys:
                risk = "MISSED"
            elif slack_min < 5.0 or feeder.delay_min >= window * 0.75:
                risk = "HIGH"
            elif slack_min < 12.0 or feeder.delay_min >= window * 0.4:
                risk = "MEDIUM"
            else:
                risk = "LOW"
            connection_risks.append(
                {
                    "feeder_train_id": feeder.id,
                    "connecting_train_id": conn.id,
                    "station_id": stop.station_id,
                    "transfer_count": transfers,
                    "slack_min": slack_min,
                    "connection_window_min": window,
                    "risk_level": risk,
                }
            )

    top_stations = sorted(
        station_exposure.items(),
        key=lambda item: (-round(item[1], 2), item[0]),
    )[:5]
    most_impacted_stations = [
        {
            "station_id": st_id,
            "station_name": state.stations[st_id].name if st_id in state.stations else st_id,
            "waiting_exposure_pax_min": round(val, 1),
        }
        for st_id, val in top_stations
    ]

    return {
        "total_boarding": total_boarding,
        "total_alighting": total_alighting,
        "total_transfers": total_transfers,
        "total_passenger_load": total_pax_load,
        "passenger_weighted_delay_min": round(pax_weighted_delay_min, 1),
        "passenger_weighted_delay_k_pax_min": round(pax_weighted_delay_min / 1000.0, 2),
        "total_waiting_time_pax_min": round(total_waiting_pax_min, 1),
        "connection_risks": connection_risks,
        "missed_connections": missed_connections,
        "missed_connection_count": len(missed_connections),
        "most_impacted_stations": most_impacted_stations,
    }
