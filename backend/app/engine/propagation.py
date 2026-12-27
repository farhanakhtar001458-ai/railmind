"""Cascading downstream delay propagation over shared tracks, junctions, and transfers."""

from __future__ import annotations

from collections import deque
from typing import Any

from app.core.state import RecoveryStatus, SimulationState, TrainStatus
from app.engine.graph import RailwayGraph


def propagate_disruption_impacts(
    state: SimulationState,
    disruption_id: str | None = None,
    max_depth: int = 3,
) -> dict[str, Any]:
    """Estimate primary and cascading secondary delays across tracks, junctions, and connections."""
    graph = RailwayGraph(state)
    primary_trains: dict[str, float] = {}
    affected_entities: list[str] = []

    if disruption_id is not None:
        disruption = state.disruptions.get(disruption_id)
        if disruption is None:
            return {
                "disruption_id": disruption_id,
                "primary_trains": [],
                "secondary_impacts": [],
                "affected_stations": [],
                "total_estimated_cascade_delay_min": 0.0,
                "cascade_depth": 0,
            }
        affected_entities = list(disruption.affected_entities)
        if "ALL" in affected_entities or "CORRIDOR" in affected_entities:
            target_tids = sorted(
                t_id
                for t_id, t in state.trains.items()
                if t.status not in (TrainStatus.COMPLETED, TrainStatus.CANCELLED)
            )
        else:
            target_tids = graph.affected_routes(affected_entities)

        base_penalty = max(
            disruption.added_delay_min,
            round(disruption.severity * 3.5, 1),
        )
        if disruption.speed_cap_kmh is not None:
            cap_factor = max(1.0, (100.0 - disruption.speed_cap_kmh) / 10.0)
            base_penalty = max(base_penalty, round(cap_factor * 2.5, 1))
        for tid in target_tids:
            tr = state.trains[tid]
            if tr.status not in (TrainStatus.COMPLETED, TrainStatus.CANCELLED):
                primary_trains[tid] = round(max(tr.delay_min, base_penalty), 1)
    else:
        for d in state.disruptions.values():
            if d.recovery_status == RecoveryStatus.ACTIVE:
                affected_entities.extend(d.affected_entities)
        affected_entities = sorted(set(affected_entities))
        if "ALL" in affected_entities or "CORRIDOR" in affected_entities:
            target_tids = sorted(
                t_id
                for t_id, t in state.trains.items()
                if t.status not in (TrainStatus.COMPLETED, TrainStatus.CANCELLED)
            )
        else:
            target_tids = graph.affected_routes(affected_entities) if affected_entities else []
        for tid in target_tids:
            tr = state.trains[tid]
            if tr.status not in (TrainStatus.COMPLETED, TrainStatus.CANCELLED):
                primary_trains[tid] = round(max(tr.delay_min, 5.0), 1)
        for tid, tr in sorted(state.trains.items()):
            if tr.delay_min >= 2.0 and tid not in primary_trains:
                primary_trains[tid] = round(tr.delay_min, 1)

    # Index remaining route sections & junction stations per active train
    active_trains = {
        tid: tr
        for tid, tr in sorted(state.trains.items())
        if tr.status not in (TrainStatus.COMPLETED, TrainStatus.CANCELLED)
    }
    remaining_sections: dict[str, set[str]] = {
        tid: set(tr.route_section_ids[tr.route_index :]) for tid, tr in active_trains.items()
    }
    remaining_stations: dict[str, set[str]] = {
        tid: {st.station_id for st in tr.stops[tr.next_stop_index :]} for tid, tr in active_trains.items()
    }

    # Map junction conflict pairs to neighbor lookup
    junction_conflicts: dict[str, set[tuple[str, str]]] = {}
    for jnc in state.junctions.values():
        pair_set: set[tuple[str, str]] = set()
        for a, b in jnc.conflict_pairs:
            pair_set.add((a, b))
            pair_set.add((b, a))
        junction_conflicts[jnc.station_id] = pair_set

    visited_delay: dict[str, float] = dict(primary_trains)
    secondary_impacts: dict[str, dict[str, Any]] = {}
    affected_stations: set[str] = set()
    queue: deque[tuple[str, float, int]] = deque(
        (tid, delay, 0) for tid, delay in sorted(primary_trains.items())
    )
    max_reached_depth = 0

    while queue:
        src_id, src_delay, depth = queue.popleft()
        src_train = active_trains.get(src_id)
        if src_train is None:
            continue
        affected_stations.update(remaining_stations.get(src_id, set()))
        if depth >= max_depth or src_delay < 1.5:
            continue

        src_secs = remaining_sections[src_id]

        # 1. Shared track section / headway cascade
        for dst_id, dst_train in active_trains.items():
            if dst_id == src_id:
                continue
            shared_secs = sorted(src_secs & remaining_sections[dst_id])
            if shared_secs and dst_train.direction == src_train.direction:
                est = round(src_delay * 0.55 * (1.0 / max(dst_train.priority_weight * 0.4, 0.7)), 1)
                if est >= 1.5 and est > visited_delay.get(dst_id, 0.0) and dst_id not in primary_trains:
                    visited_delay[dst_id] = est
                    next_depth = depth + 1
                    max_reached_depth = max(max_reached_depth, next_depth)
                    secondary_impacts[dst_id] = {
                        "train_id": dst_id,
                        "estimated_added_delay_min": est,
                        "cause": "shared_track_headway",
                        "via_entity": shared_secs[0],
                        "source_train_id": src_id,
                        "depth": next_depth,
                    }
                    queue.append((dst_id, est, next_depth))
                    continue

            # 2. Junction conflict-pair cascade
            conflict_found: tuple[str, str] | None = None
            for st_id, pairs in junction_conflicts.items():
                if st_id not in remaining_stations[src_id] and st_id not in remaining_stations[dst_id]:
                    continue
                for a_sec, b_sec in pairs:
                    if a_sec in src_secs and b_sec in remaining_sections[dst_id]:
                        conflict_found = (st_id, f"{a_sec}<>{b_sec}")
                        break
                if conflict_found is not None:
                    break
            if conflict_found is not None:
                est = round(src_delay * 0.40, 1)
                if est >= 1.5 and est > visited_delay.get(dst_id, 0.0) and dst_id not in primary_trains:
                    visited_delay[dst_id] = est
                    next_depth = depth + 1
                    max_reached_depth = max(max_reached_depth, next_depth)
                    secondary_impacts[dst_id] = {
                        "train_id": dst_id,
                        "estimated_added_delay_min": est,
                        "cause": "junction_throat_conflict",
                        "via_entity": conflict_found[0],
                        "source_train_id": src_id,
                        "depth": next_depth,
                    }
                    queue.append((dst_id, est, next_depth))

        # 3. Passenger transfer connection cascade
        for stop in src_train.stops[src_train.next_stop_index :]:
            if not stop.connection_train_id:
                continue
            conn_id = stop.connection_train_id
            if conn_id not in active_trains or conn_id in primary_trains:
                continue
            est = round(src_delay * 0.50, 1)
            if est >= 1.5 and est > visited_delay.get(conn_id, 0.0):
                visited_delay[conn_id] = est
                next_depth = depth + 1
                max_reached_depth = max(max_reached_depth, next_depth)
                secondary_impacts[conn_id] = {
                    "train_id": conn_id,
                    "estimated_added_delay_min": est,
                    "cause": "connecting_service_hold",
                    "via_entity": stop.station_id,
                    "source_train_id": src_id,
                    "depth": next_depth,
                }
                queue.append((conn_id, est, next_depth))

    secondary_list = sorted(
        secondary_impacts.values(),
        key=lambda item: (-item["estimated_added_delay_min"], item["train_id"]),
    )
    total_cascade = round(sum(item["estimated_added_delay_min"] for item in secondary_list), 2)

    return {
        "disruption_id": disruption_id,
        "affected_entities": affected_entities,
        "primary_trains": [
            {"train_id": tid, "estimated_delay_min": primary_trains[tid]}
            for tid in sorted(primary_trains)
        ],
        "secondary_impacts": secondary_list,
        "affected_stations": sorted(affected_stations),
        "total_estimated_cascade_delay_min": total_cascade,
        "cascade_depth": max_reached_depth,
    }
