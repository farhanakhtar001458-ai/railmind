"""Google OR-Tools CP-SAT multi-objective railway recovery optimizer."""

from __future__ import annotations

import time
from typing import Any

from ortools.sat.python import cp_model

from app.core.contracts import (
    AtomicRecoveryAction,
    CandidatePlan,
    RecoveryActionType,
    SolverStatus,
)
from app.core.state import (
    Platform,
    RecoveryStatus,
    SimulationState,
    TrainState,
    TrainStatus,
)
from app.engine.constraints import (
    _build_conflict_map,
    blocks_for_section,
    find_alternative_sections,
    is_section_usable,
)

# 0.1-minute integer scaling for CP-SAT precision without losing tractability.
TIME_SCALE = 10

DEFAULT_WEIGHTS: dict[str, float] = {
    "w_delay": 1.0,
    "w_pax": 0.6,
    "w_conflict": 10.0,
    "w_reroute": 4.0,
}

_WEIGHT_ALIASES = {
    "w1": "w_delay",
    "delay": "w_delay",
    "w_delay": "w_delay",
    "w2": "w_pax",
    "pax": "w_pax",
    "passenger": "w_pax",
    "w_pax": "w_pax",
    "w3": "w_conflict",
    "conflict": "w_conflict",
    "connection": "w_conflict",
    "w_conflict": "w_conflict",
    "w4": "w_reroute",
    "reroute": "w_reroute",
    "perturbation": "w_reroute",
    "w_reroute": "w_reroute",
}


def normalize_weights(weights: dict[str, float] | None) -> dict[str, float]:
    """Normalize objective weights into canonical {w_delay, w_pax, w_conflict, w_reroute}."""
    resolved = dict(DEFAULT_WEIGHTS)
    if not weights:
        return resolved
    for key, val in weights.items():
        canon = _WEIGHT_ALIASES.get(key.lower())
        if canon is not None and val >= 0.0:
            resolved[canon] = float(val)
    return resolved


def _section_traversal_min(state: SimulationState, train: TrainState, section_id: str) -> float:
    """Estimate deterministic traversal duration in minutes respecting permitted and active caps."""
    sec = state.track_sections.get(section_id)
    if sec is None:
        return 10.0
    max_kmh = min(train.max_speed_ms * 3.6, sec.permitted_speed_kmh)
    if sec.active_speed_cap_kmh is not None:
        max_kmh = min(max_kmh, sec.active_speed_cap_kmh)
    # Effective average speed accounts for acceleration/braking/gradient margin.
    grade_factor = max(0.75, 1.0 - max(0.0, sec.gradient_pct) * 0.08)
    eff_kmh = max(12.0, max_kmh * 0.85 * grade_factor)
    return max(1.0, (sec.length_km / eff_kmh) * 60.0)


def _active_disruption_wait_min(state: SimulationState, section_id: str) -> float:
    """Estimate remaining blocking/degradation wait minutes on a track section."""
    sec = state.track_sections.get(section_id)
    if sec is None:
        return 15.0
    sec_block_ids = {b.id for b in blocks_for_section(state, section_id)}
    usable, _ = is_section_usable(state, section_id)
    wait_min = 0.0
    for dis in state.disruptions.values():
        if dis.recovery_status in (RecoveryStatus.RESOLVED, RecoveryStatus.MITIGATED):
            continue
        end_sec = dis.start_time_sec + dis.duration_sec
        if end_sec < state.sim_time_sec:
            continue
        targets = set(dis.affected_entities)
        if section_id in targets or bool(targets & sec_block_ids):
            rem_min = max(0.0, (end_sec - state.sim_time_sec) / 60.0)
            if not usable:
                wait_min = max(wait_min, min(45.0, rem_min if rem_min > 0 else 15.0))
            else:
                wait_min = max(wait_min, dis.added_delay_min)
    if not usable and wait_min == 0.0:
        wait_min = 18.0
    return wait_min


def _candidate_reroute_slot(
    state: SimulationState, train: TrainState
) -> tuple[int, str, list[str]] | None:
    """Find the first current/upcoming section for a train that has usable alternatives."""
    indices: list[int] = []
    if (
        train.status in (TrainStatus.SCHEDULED, TrainStatus.HELD, TrainStatus.DWELLING)
        and train.position_km <= 0.01
        and train.route_index < len(train.route_section_ids)
    ):
        indices.append(train.route_index)
    for offset in (1, 2):
        idx = train.route_index + offset
        if idx < len(train.route_section_ids):
            indices.append(idx)

    # Prefer unavailable or capped sections first.
    ranked: list[tuple[int, int, str, list[str]]] = []
    conflict_map = _build_conflict_map(state)
    active_routes = {r for jn in state.junctions.values() for r in jn.active_routes}
    for idx in indices:
        old_sec = train.route_section_ids[idx]
        alts = find_alternative_sections(state, old_sec, train=train, require_unoccupied_entry=True)
        safe_alts = [
            a.id
            for a in alts
            if not any(
                (a.id, r) in conflict_map
                for r in active_routes
                if r not in (a.id, old_sec, train.current_section_id)
            )
        ]
        if not safe_alts:
            continue
        usable, _ = is_section_usable(state, old_sec)
        sec_obj = state.track_sections.get(old_sec)
        capped = sec_obj is not None and sec_obj.active_speed_cap_kmh is not None
        priority = 0 if not usable else (1 if capped else 2)
        ranked.append((priority, idx, old_sec, safe_alts))
    if not ranked:
        return None
    ranked.sort(key=lambda item: (item[0], item[1]))
    _, idx, old_sec, safe_alts = ranked[0]
    return idx, old_sec, safe_alts


def _compatible_platforms(
    state: SimulationState, train: TrainState, station_id: str, include_current_plat_id: str | None
) -> list[Platform]:
    """Return available, length- and category-compatible platforms at a station."""
    plats: list[Platform] = []
    for plat in state.platforms.values():
        if plat.station_id != station_id or not plat.available:
            continue
        if plat.length_m < train.length_m:
            continue
        if train.category not in plat.compatible_categories:
            continue
        if plat.id != include_current_plat_id:
            if plat.occupied_by_train_id not in (None, train.id):
                continue
            if plat.reserved_by_train_id not in (None, train.id):
                continue
        plats.append(plat)
    plats.sort(key=lambda p: (p.number, p.id))
    return plats


def _find_connection_pairs(
    state: SimulationState, active_ids: set[str]
) -> list[tuple[str, str, str, float, float]]:
    """Return (feeder_id, conn_id, station_id, base_slack_min, min_window_min) pairs."""
    pairs: list[tuple[str, str, str, float, float]] = []
    seen: set[tuple[str, str, str]] = set()
    for tid in sorted(active_ids):
        feeder = state.trains[tid]
        for stop in feeder.stops:
            if not stop.connection_train_id or stop.connection_train_id not in active_ids:
                continue
            cid = stop.connection_train_id
            if cid == tid or (tid, cid, stop.station_id) in seen:
                continue
            conn = state.trains[cid]
            conn_stop = next((s for s in conn.stops if s.station_id == stop.station_id), None)
            if conn_stop is None:
                continue
            seen.add((tid, cid, stop.station_id))
            base_slack = (
                (conn_stop.scheduled_departure_min + conn.delay_min)
                - (stop.scheduled_arrival_min + feeder.delay_min)
            )
            window = stop.connection_window_min if stop.connection_window_min is not None else 2.0
            pairs.append((tid, cid, stop.station_id, base_slack, min(2.0, window)))

    for rec in state.passenger_demand.values():
        if rec.train_id not in active_ids or not rec.connection_train_id:
            continue
        if rec.connection_train_id not in active_ids or rec.connection_train_id == rec.train_id:
            continue
        key = (rec.train_id, rec.connection_train_id, rec.station_id)
        if key in seen:
            continue
        feeder = state.trains[rec.train_id]
        conn = state.trains[rec.connection_train_id]
        f_stop = next((s for s in feeder.stops if s.station_id == rec.station_id), None)
        c_stop = next((s for s in conn.stops if s.station_id == rec.station_id), None)
        if f_stop is None or c_stop is None:
            continue
        seen.add(key)
        base_slack = (
            (c_stop.scheduled_departure_min + conn.delay_min)
            - (f_stop.scheduled_arrival_min + feeder.delay_min)
        )
        pairs.append((rec.train_id, rec.connection_train_id, rec.station_id, base_slack, 2.0))
    return pairs


def _compute_baseline_kpis(
    state: SimulationState,
    active_trains: list[TrainState],
    conn_pairs: list[tuple[str, str, str, float, float]],
) -> tuple[float, float, int, float, dict[str, float]]:
    """Compute unmitigated baseline delay, pax-weighted delay, missed connections, and recovery time."""
    per_train_delay: dict[str, float] = {}
    for train in active_trains:
        extra = 0.0
        # Evaluate current (if not running inside) or next upcoming section disruption impact.
        check_secs: list[str] = []
        if train.current_section_id:
            check_secs.append(train.current_section_id)
        if train.route_index + 1 < len(train.route_section_ids):
            check_secs.append(train.route_section_ids[train.route_index + 1])
        checked: set[str] = set()
        for sec_id in check_secs:
            if sec_id in checked:
                continue
            checked.add(sec_id)
            extra = max(extra, _active_disruption_wait_min(state, sec_id))
            sec = state.track_sections.get(sec_id)
            if sec is not None and sec.active_speed_cap_kmh is not None and sec.active_speed_cap_kmh < sec.permitted_speed_kmh:
                normal_min = (sec.length_km / max(sec.permitted_speed_kmh * 0.85, 12.0)) * 60.0
                capped_min = (sec.length_km / max(sec.active_speed_cap_kmh * 0.85, 12.0)) * 60.0
                extra += max(0.0, capped_min - normal_min)
        per_train_delay[train.id] = max(0.0, train.delay_min + extra)

    total_delay = round(sum(per_train_delay.values()), 2)
    pax_delay = round(
        sum(per_train_delay[t.id] * max(t.passenger_load, 1) for t in active_trains) / 1000.0,
        2,
    )
    missed = sum(1 for _, _, _, base_slack, min_win in conn_pairs if base_slack < min_win)
    rec_time = round(max(per_train_delay.values(), default=0.0), 2)
    return total_delay, pax_delay, missed, rec_time, per_train_delay


def _objective_value(
    weights: dict[str, float],
    total_delay: float,
    pax_delay: float,
    missed_conn: int,
    reroute_count: int,
) -> float:
    return round(
        weights["w_delay"] * total_delay
        + weights["w_pax"] * pax_delay
        + weights["w_conflict"] * missed_conn
        + weights["w_reroute"] * reroute_count,
        3,
    )


def _train_entry_time_min(
    state: SimulationState, train: TrainState, sec_id: str, target_idx: int | None = None
) -> float:
    """Estimate earliest minutes from sim_time_sec when a train enters sec_id."""
    if train.current_section_id == sec_id:
        return 0.0

    # Determine starting time until the train finishes its current section / scheduled departure
    if train.status == TrainStatus.SCHEDULED and train.current_section_id is None:
        eta = max(0.0, (train.scheduled_start_sec - state.sim_time_sec) / 60.0 + train.delay_min)
        start_idx = train.route_index
    elif train.current_section_id and train.current_section_id in state.track_sections:
        cur_sec = state.track_sections[train.current_section_id]
        rem_km = max(0.0, cur_sec.length_km - train.position_km)
        speed_kmh = max(
            15.0,
            min(train.max_speed_ms * 3.6, cur_sec.active_speed_cap_kmh or cur_sec.permitted_speed_kmh)
            * 0.85,
        )
        eta = max(0.0, train.dwell_remaining_sec / 60.0) + (rem_km / speed_kmh) * 60.0
        start_idx = train.route_index + 1
    else:
        eta = max(0.0, train.dwell_remaining_sec / 60.0)
        start_idx = train.route_index

    end_idx = target_idx
    if end_idx is None:
        for idx in range(train.route_index, len(train.route_section_ids)):
            if train.route_section_ids[idx] == sec_id:
                end_idx = idx
                break
    if end_idx is None:
        return eta

    # Accumulate traversal times for intermediate sections prior to target section
    for idx in range(start_idx, end_idx):
        if 0 <= idx < len(train.route_section_ids):
            inter_sec_id = train.route_section_ids[idx]
            eta += _section_traversal_min(state, train, inter_sec_id) + 2.0
    return eta


def _build_infeasible_or_unknown_plan(
    state: SimulationState,
    strategy: str,
    status: SolverStatus,
    weights: dict[str, float],
    runtime_ms: float,
    explanation: str,
) -> CandidatePlan:
    return CandidatePlan(
        strategy=strategy,
        base_state_version=state.state_version,
        solver_status=status,
        actions=[],
        objective_cost=0.0,
        estimated_delay_min=0.0,
        estimated_pax_weighted_delay=0.0,
        estimated_missed_connections=0,
        estimated_recovery_time_min=0.0,
        uncertainty=0.35 if status == SolverStatus.UNKNOWN else 0.0,
        weights_used=weights,
        solver_runtime_ms=round(runtime_ms, 2),
        explanation=explanation,
        proposed_by="cp_sat_optimizer",
    )


def optimize_recovery(
    state: SimulationState,
    strategy: str = "optimized",
    weights: dict[str, float] | None = None,
    time_limit_sec: float = 2.5,
    excluded_sections: set[str] | None = None,
    excluded_platforms: set[str] | None = None,
) -> CandidatePlan:
    """Solve railway disruption recovery using Google OR-Tools CP-SAT.

    Strategies:
      - ``baseline``: NO_OP reference plan measuring unmitigated cost.
      - ``conservative``: Tight hold/shift bounds, zero rerouting, minimal perturbation.
      - ``optimized``: Full CP-SAT sequencing + rerouting + platform reassignment + pacing.
    """
    t0 = time.perf_counter()
    norm_strategy = strategy.lower().strip()
    norm_weights = normalize_weights(weights)
    excluded_secs = excluded_sections or set()
    excluded_plats = excluded_platforms or set()

    active_trains = sorted(
        [
            t
            for t in state.trains.values()
            if t.status not in (TrainStatus.COMPLETED, TrainStatus.CANCELLED)
        ],
        key=lambda t: (-t.delay_min, -t.passenger_load, t.id),
    )[:40]
    active_ids = {t.id for t in active_trains}
    conn_pairs = _find_connection_pairs(state, active_ids)
    base_delay, base_pax, base_missed, base_rec, per_train_base = _compute_baseline_kpis(
        state, active_trains, conn_pairs
    )

    if norm_strategy == "baseline" or not active_trains:
        runtime_ms = (time.perf_counter() - t0) * 1000.0
        actions = (
            [
                AtomicRecoveryAction(
                    action_type=RecoveryActionType.NO_OP,
                    train_id=active_trains[0].id,
                    rationale="Baseline unmitigated do-nothing benchmark.",
                )
            ]
            if active_trains
            else []
        )
        obj = _objective_value(norm_weights, base_delay, base_pax, base_missed, 0)
        return CandidatePlan(
            strategy=norm_strategy,
            base_state_version=state.state_version,
            solver_status=SolverStatus.OPTIMAL,
            actions=actions,
            objective_cost=obj,
            estimated_delay_min=base_delay,
            estimated_pax_weighted_delay=base_pax,
            estimated_missed_connections=base_missed,
            estimated_recovery_time_min=base_rec,
            uncertainty=0.22,
            weights_used=norm_weights,
            solver_runtime_ms=round(runtime_ms, 2),
            explanation=(
                f"Baseline NO_OP benchmark over {len(active_trains)} active trains: "
                f"total_delay={base_delay:.1f} min, pax_delay={base_pax:.2f} k pax-min, "
                f"missed_connections={base_missed}."
            ),
            proposed_by="cp_sat_optimizer",
        )

    # CP-SAT Model
    model = cp_model.CpModel()
    is_optimized = norm_strategy == "optimized"
    max_shift_min = 45 if is_optimized else 12
    max_shift_scaled = max_shift_min * TIME_SCALE
    horizon_scaled = 240 * TIME_SCALE
    headway_scaled = 1 * TIME_SCALE

    shift_vars: dict[str, cp_model.IntVar] = {}
    pace_saving_vars: dict[str, cp_model.IntVar] = {}
    reroute_vars: dict[tuple[str, int, str, str], cp_model.BoolVar] = {}
    reroute_delta_scaled: dict[tuple[str, int, str, str], int] = {}
    plat_vars: dict[tuple[str, int, str, str], cp_model.BoolVar] = {}
    plat_current: dict[tuple[str, int], str | None] = {}

    section_intervals: dict[str, list[cp_model.IntervalVar]] = {}
    platform_intervals: dict[str, list[cp_model.IntervalVar]] = {}
    junction_route_intervals: dict[tuple[str, str], list[cp_model.IntervalVar]] = {}
    conflict_map = _build_conflict_map(state)

    eff_delay_vars: dict[str, cp_model.IntVar] = {}
    train_rerouted_flags: dict[str, list[cp_model.BoolVar]] = {}
    train_plat_changed_flags: dict[str, list[cp_model.BoolVar]] = {}
    reroute_info_by_train: dict[str, tuple[int, str, list[str]]] = {}

    for train in active_trains:
        tid = train.id
        shift_vars[tid] = model.NewIntVar(0, max_shift_scaled, f"shift_{tid}")
        if is_optimized and train.delay_min >= 2.0 and train.current_section_id:
            sec = state.track_sections.get(train.current_section_id)
            if sec is not None and sec.available and sec.active_speed_cap_kmh is None:
                # Timetable recovery slack capped at 15% of current delay (max 2.0 min).
                max_save = min(20, round(train.delay_min * 0.15 * TIME_SCALE))
                pace_saving_vars[tid] = model.NewIntVar(0, max(0, max_save), f"pace_{tid}")

        # Optional rerouting (ONLY for optimized strategy)
        rr_slot = _candidate_reroute_slot(state, train) if is_optimized else None
        rr_list: list[cp_model.BoolVar] = []
        rr_saving_terms: list[Any] = []
        if rr_slot is not None:
            r_idx, old_sec_id, raw_alts = rr_slot
            alts = [a for a in raw_alts if a not in excluded_secs]
            if alts:
                reroute_info_by_train[tid] = (r_idx, old_sec_id, alts)
                old_wait = _active_disruption_wait_min(state, old_sec_id)
                old_trav = _section_traversal_min(state, train, old_sec_id)
                entry_min = _train_entry_time_min(state, train, old_sec_id, target_idx=r_idx)
                entry_scaled = min(horizon_scaled - 20, max(0, round(entry_min * TIME_SCALE)))
                old_dur = max(10, round((old_trav + old_wait) * TIME_SCALE))

                # Create optional interval on old_sec when NOT rerouted
                local_rr_vars: list[cp_model.BoolVar] = []
                for new_sec_id in alts:
                    bv = model.NewBoolVar(f"rr_{tid}_{old_sec_id}_to_{new_sec_id}")
                    reroute_vars[(tid, r_idx, old_sec_id, new_sec_id)] = bv
                    local_rr_vars.append(bv)
                    rr_list.append(bv)

                    new_trav = _section_traversal_min(state, train, new_sec_id)
                    # Delta relative to unmitigated traversal + disruption wait on old_sec.
                    delta_min = new_trav - (old_trav + old_wait)
                    delta_s = round(delta_min * TIME_SCALE)
                    reroute_delta_scaled[(tid, r_idx, old_sec_id, new_sec_id)] = delta_s
                    rr_saving_terms.append(delta_s * bv)

                    new_sec_obj = state.track_sections[new_sec_id]
                    new_dur = max(10, round(new_trav * TIME_SCALE)) + headway_scaled
                    if new_sec_obj.capacity == 1:
                        st = model.NewIntVar(0, horizon_scaled, f"st_rr_{tid}_{new_sec_id}")
                        model.Add(st == entry_scaled + shift_vars[tid]).OnlyEnforceIf(bv)
                        en = model.NewIntVar(0, horizon_scaled + new_dur, f"en_rr_{tid}_{new_sec_id}")
                        model.Add(en == st + new_dur).OnlyEnforceIf(bv)
                        iv = model.NewOptionalIntervalVar(st, new_dur, en, bv, f"iv_rr_{tid}_{new_sec_id}")
                        section_intervals.setdefault(new_sec_id, []).append(iv)
                        for (sa, _sb), jns in conflict_map.items():
                            if sa == new_sec_id:
                                for jn in jns:
                                    junction_route_intervals.setdefault((jn.id, new_sec_id), []).append(iv)

                model.Add(sum(local_rr_vars) <= 1)

                # Default old_sec interval active if NOT rerouted
                old_sec_obj = state.track_sections.get(old_sec_id)
                if old_sec_obj is not None and old_sec_obj.capacity == 1:
                    not_rr = model.NewBoolVar(f"stay_{tid}_{old_sec_id}")
                    model.Add(not_rr + sum(local_rr_vars) == 1)
                    st_old = model.NewIntVar(0, horizon_scaled, f"st_old_{tid}_{old_sec_id}")
                    model.Add(st_old == entry_scaled + shift_vars[tid]).OnlyEnforceIf(not_rr)
                    en_old = model.NewIntVar(0, horizon_scaled + old_dur + headway_scaled, f"en_old_{tid}_{old_sec_id}")
                    model.Add(en_old == st_old + old_dur + headway_scaled).OnlyEnforceIf(not_rr)
                    iv_old = model.NewOptionalIntervalVar(
                        st_old, old_dur + headway_scaled, en_old, not_rr, f"iv_old_{tid}_{old_sec_id}"
                    )
                    section_intervals.setdefault(old_sec_id, []).append(iv_old)

        train_rerouted_flags[tid] = rr_list

        # Mandatory occupancy interval on current capacity-1 section (when not rerouted away)
        if train.current_section_id and (
            tid not in reroute_info_by_train or reroute_info_by_train[tid][1] != train.current_section_id
        ):
            cur_sec = state.track_sections.get(train.current_section_id)
            if cur_sec is not None and cur_sec.capacity == 1:
                rem_km = max(0.1, cur_sec.length_km - train.position_km)
                spd = max(15.0, min(train.max_speed_ms * 3.6, cur_sec.active_speed_cap_kmh or cur_sec.permitted_speed_kmh) * 0.85)
                rem_dur = max(10, round((rem_km / spd) * 60.0 * TIME_SCALE)) + headway_scaled
                if train.status == TrainStatus.RUNNING:
                    iv_cur = model.NewFixedSizeIntervalVar(0, rem_dur, f"iv_fix_{tid}_{cur_sec.id}")
                else:
                    st_cur = model.NewIntVar(0, horizon_scaled, f"st_cur_{tid}_{cur_sec.id}")
                    model.Add(st_cur == shift_vars[tid])
                    iv_cur = model.NewFixedSizeIntervalVar(st_cur, rem_dur, f"iv_cur_{tid}_{cur_sec.id}")
                section_intervals.setdefault(cur_sec.id, []).append(iv_cur)

        # Optional platform reassignment on next stop (ONLY for optimized strategy)
        plat_change_list: list[cp_model.BoolVar] = []
        if train.stops and train.next_stop_index < len(train.stops):
            stop = train.stops[train.next_stop_index]
            cur_plat_id = stop.assigned_platform_id
            plat_current[(tid, stop.stop_sequence)] = cur_plat_id
            arr_min = max(0.0, stop.scheduled_arrival_min + train.delay_min - state.sim_time_sec / 60.0)
            dwell_min = max(1.0, stop.planned_dwell_min)
            arr_scaled = min(horizon_scaled - 20, max(0, round(arr_min * TIME_SCALE)))
            dwell_scaled = max(10, round(dwell_min * TIME_SCALE))

            if is_optimized:
                compat = [
                    p
                    for p in _compatible_platforms(state, train, stop.station_id, cur_plat_id)
                    if p.id not in excluded_plats or p.id == cur_plat_id
                ]
                # Only model platform choice when multiple options exist or current is unusable/excluded
                cur_plat_obj = state.platforms.get(cur_plat_id) if cur_plat_id else None
                cur_bad = (
                    cur_plat_obj is None
                    or not cur_plat_obj.available
                    or cur_plat_obj.id in excluded_plats
                    or cur_plat_obj.length_m < train.length_m
                    or train.category not in cur_plat_obj.compatible_categories
                    or cur_plat_obj.occupied_by_train_id not in (None, tid)
                    or cur_plat_obj.reserved_by_train_id not in (None, tid)
                )
                if compat and (len(compat) > 1 or cur_bad):
                    local_pvars: list[cp_model.BoolVar] = []
                    for plat in compat:
                        # Exclude cur_plat_id if it's unusable/occupied by another train.
                        if plat.id == cur_plat_id and cur_bad:
                            continue
                        pv = model.NewBoolVar(f"pl_{tid}_{stop.stop_sequence}_{plat.id}")
                        plat_vars[(tid, stop.stop_sequence, stop.station_id, plat.id)] = pv
                        local_pvars.append(pv)
                        if plat.id != cur_plat_id:
                            plat_change_list.append(pv)
                        st_p = model.NewIntVar(0, horizon_scaled, f"st_p_{tid}_{plat.id}")
                        model.Add(st_p == arr_scaled + shift_vars[tid]).OnlyEnforceIf(pv)
                        en_p = model.NewIntVar(0, horizon_scaled + dwell_scaled, f"en_p_{tid}_{plat.id}")
                        model.Add(en_p == st_p + dwell_scaled).OnlyEnforceIf(pv)
                        iv_p = model.NewOptionalIntervalVar(st_p, dwell_scaled, en_p, pv, f"iv_p_{tid}_{plat.id}")
                        platform_intervals.setdefault(plat.id, []).append(iv_p)
                    if local_pvars:
                        model.Add(sum(local_pvars) == 1)
                elif cur_plat_id and cur_plat_obj is not None and not cur_bad:
                    st_p = model.NewIntVar(0, horizon_scaled, f"st_p_fix_{tid}_{cur_plat_id}")
                    model.Add(st_p == arr_scaled + shift_vars[tid])
                    iv_p = model.NewFixedSizeIntervalVar(st_p, dwell_scaled, f"iv_p_fix_{tid}_{cur_plat_id}")
                    platform_intervals.setdefault(cur_plat_id, []).append(iv_p)
            elif cur_plat_id and cur_plat_id in state.platforms:
                st_p = model.NewIntVar(0, horizon_scaled, f"st_p_cons_{tid}_{cur_plat_id}")
                model.Add(st_p == arr_scaled + shift_vars[tid])
                iv_p = model.NewFixedSizeIntervalVar(st_p, dwell_scaled, f"iv_p_cons_{tid}_{cur_plat_id}")
                platform_intervals.setdefault(cur_plat_id, []).append(iv_p)

        train_plat_changed_flags[tid] = plat_change_list

        # Effective delay integer expression (clamped >= 0)
        base_d_s = round(per_train_base[tid] * TIME_SCALE)
        raw_expr = base_d_s + shift_vars[tid]
        for term in rr_saving_terms:
            raw_expr = raw_expr + term
        if tid in pace_saving_vars:
            raw_expr = raw_expr - pace_saving_vars[tid]
        eff_d = model.NewIntVar(0, base_d_s + max_shift_scaled + 1000, f"eff_delay_{tid}")
        model.Add(eff_d >= raw_expr)
        eff_delay_vars[tid] = eff_d

    # Hard AddNoOverlap on capacity-1 sections
    for ivs in section_intervals.values():
        if len(ivs) > 1:
            model.AddNoOverlap(ivs)

    # Hard AddNoOverlap on platforms
    for _plat_id, ivs in platform_intervals.items():
        if len(ivs) > 1:
            model.AddNoOverlap(ivs)

    # Hard AddNoOverlap for conflicting junction route pairs
    for (sa, sb), jns in conflict_map.items():
        if sa >= sb:
            continue
        for jn in jns:
            ivs_a = junction_route_intervals.get((jn.id, sa), [])
            ivs_b = junction_route_intervals.get((jn.id, sb), [])
            if ivs_a and ivs_b:
                model.AddNoOverlap(ivs_a + ivs_b)

    # Connection preservation variables (big-M)
    missed_conn_vars: list[cp_model.BoolVar] = []
    big_m = 2000
    for idx, (fid, cid, _st, base_slack, min_win) in enumerate(conn_pairs):
        mc = model.NewBoolVar(f"missed_{idx}_{fid}_{cid}")
        missed_conn_vars.append(mc)
        slack_s = round(base_slack * TIME_SCALE)
        win_s = round(min_win * TIME_SCALE)
        # (slack_s + shift[cid] - shift[fid]) + big_m * mc >= win_s
        model.Add(slack_s + shift_vars[cid] - shift_vars[fid] + big_m * mc >= win_s)

    # Integer-scaled objective: J(x) = w1*D(x) + w2*P(x) + w3*C(x) + w4*R(x)
    obj_terms: list[Any] = []
    w1 = norm_weights["w_delay"]
    w2 = norm_weights["w_pax"]
    w3 = norm_weights["w_conflict"]
    w4 = norm_weights["w_reroute"]

    for train in active_trains:
        tid = train.id
        pax_k = max(train.passenger_load, 1) / 1000.0
        # Multiply by 100 so weights keep fine precision inside integer domain.
        delay_coeff = max(1, round((w1 + w2 * pax_k) * 100.0 / TIME_SCALE))
        obj_terms.append(delay_coeff * eff_delay_vars[tid])

        # Small perturbation cost on shift so solver doesn't hold trains needlessly.
        shift_pen = max(1, round(max(0.05, w4 * 0.05) * 100.0 / TIME_SCALE))
        obj_terms.append(shift_pen * shift_vars[tid])

        # Reroute & platform-change penalties (w4 * R(x))
        rr_pen = round(w4 * 100.0)
        for bv in train_rerouted_flags[tid]:
            obj_terms.append(rr_pen * bv)
        pl_pen = round(w4 * 25.0)
        for pv in train_plat_changed_flags[tid]:
            obj_terms.append(pl_pen * pv)

    conn_pen = round(w3 * 100.0)
    for mc in missed_conn_vars:
        obj_terms.append(conn_pen * mc)

    model.Minimize(sum(obj_terms))

    # Deterministic single-worker CP-SAT solve
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = max(0.05, float(time_limit_sec))
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = int(state.seed)
    raw_status = solver.Solve(model)
    runtime_ms = (time.perf_counter() - t0) * 1000.0

    # Honest exact solver status reporting — NEVER claim OPTIMAL when FEASIBLE!
    if raw_status == cp_model.OPTIMAL:
        status = SolverStatus.OPTIMAL
    elif raw_status == cp_model.FEASIBLE:
        status = SolverStatus.FEASIBLE
    elif raw_status == cp_model.INFEASIBLE:
        status = SolverStatus.INFEASIBLE
        return _build_infeasible_or_unknown_plan(
            state=state,
            strategy=norm_strategy,
            status=status,
            weights=norm_weights,
            runtime_ms=runtime_ms,
            explanation=(
                f"CP-SAT proved strategy '{norm_strategy}' INFEASIBLE within shift bound "
                f"{max_shift_min} min due to non-overlapping track/platform or resource exclusion constraints."
            ),
        )
    else:
        status = SolverStatus.UNKNOWN
        return _build_infeasible_or_unknown_plan(
            state=state,
            strategy=norm_strategy,
            status=status,
            weights=norm_weights,
            runtime_ms=runtime_ms,
            explanation=(
                f"CP-SAT returned UNKNOWN ({solver.StatusName(raw_status)}) within "
                f"{time_limit_sec:.2f}s limit; no verified feasible schedule produced."
            ),
        )

    # Extract concrete AtomicRecoveryAction list
    actions: list[AtomicRecoveryAction] = []
    reroute_count = 0
    plat_change_count = 0
    hold_count = 0

    for train in active_trains:
        tid = train.id
        shift_min = solver.Value(shift_vars[tid]) / TIME_SCALE

        # Reroute actions
        for (r_tid, _r_idx, old_sec, new_sec), bv in reroute_vars.items():
            if r_tid == tid and solver.Value(bv) == 1:
                reroute_count += 1
                delta_min = reroute_delta_scaled[(r_tid, _r_idx, old_sec, new_sec)] / TIME_SCALE
                actions.append(
                    AtomicRecoveryAction(
                        action_type=RecoveryActionType.REROUTE_SECTION,
                        train_id=tid,
                        old_section_id=old_sec,
                        target_section_id=new_sec,
                        rationale=(
                            f"Bypass {old_sec} via {new_sec} (estimated delta {delta_min:+.1f} min)."
                        ),
                    )
                )

        # Platform reassignment actions
        for (p_tid, seq, st_id, plat_id), pv in plat_vars.items():
            if p_tid == tid and solver.Value(pv) == 1:
                cur_plat = plat_current.get((p_tid, seq))
                if plat_id != cur_plat:
                    plat_change_count += 1
                    actions.append(
                        AtomicRecoveryAction(
                            action_type=RecoveryActionType.REASSIGN_PLATFORM,
                            train_id=tid,
                            target_station_id=st_id,
                            target_platform_id=plat_id,
                            rationale=(
                                f"Reassign stop {seq} at {st_id} from {cur_plat or 'unassigned'} to {plat_id}."
                            ),
                        )
                    )

        # Hold / Departure shifts
        if shift_min >= 0.5:
            hold_count += 1
            if train.status == TrainStatus.SCHEDULED:
                actions.append(
                    AtomicRecoveryAction(
                        action_type=RecoveryActionType.DEPARTURE_ADJUSTMENT,
                        train_id=tid,
                        departure_shift_min=round(shift_min, 2),
                        rationale=f"CP-SAT departure shift {shift_min:.1f} min to resolve downstream conflict/connection.",
                    )
                )
            else:
                actions.append(
                    AtomicRecoveryAction(
                        action_type=RecoveryActionType.HOLD_TRAIN,
                        train_id=tid,
                        hold_sec=round(shift_min * 60.0, 1),
                        rationale=f"CP-SAT tactical hold {shift_min:.1f} min for conflict-free sequencing.",
                    )
                )

        # Compliant headway pacing / speed advisory
        if tid in pace_saving_vars and solver.Value(pace_saving_vars[tid]) >= 2 and train.current_section_id:
            sec = state.track_sections[train.current_section_id]
            permitted = sec.permitted_speed_kmh
            if sec.active_speed_cap_kmh is not None:
                permitted = min(permitted, sec.active_speed_cap_kmh)
            advisory = round(min(train.max_speed_ms * 3.6, permitted) * 0.92, 1)
            if advisory > 5.0:
                actions.append(
                    AtomicRecoveryAction(
                        action_type=RecoveryActionType.SET_SPEED_ADVISORY,
                        train_id=tid,
                        target_section_id=sec.id,
                        speed_cap_kmh=advisory,
                        rationale=f"Green-wave speed advisory {advisory:.1f} km/h within permitted {permitted:.1f} km/h.",
                    )
                )

    if not actions:
        actions.append(
            AtomicRecoveryAction(
                action_type=RecoveryActionType.NO_OP,
                train_id=active_trains[0].id,
                rationale="Corridor nominal under constraints; no intervention required.",
            )
        )

    est_delays = {t.id: solver.Value(eff_delay_vars[t.id]) / TIME_SCALE for t in active_trains}
    total_delay = round(sum(est_delays.values()), 2)
    pax_delay = round(
        sum(est_delays[t.id] * max(t.passenger_load, 1) for t in active_trains) / 1000.0,
        2,
    )
    missed_conn = sum(int(solver.Value(mc)) for mc in missed_conn_vars)
    rec_time = round(max(est_delays.values(), default=0.0), 2)
    obj = _objective_value(norm_weights, total_delay, pax_delay, missed_conn, reroute_count + plat_change_count)
    uncertainty = 0.08 if status == SolverStatus.OPTIMAL else 0.16

    return CandidatePlan(
        strategy=norm_strategy,
        base_state_version=state.state_version,
        solver_status=status,
        actions=actions,
        objective_cost=obj,
        estimated_delay_min=total_delay,
        estimated_pax_weighted_delay=pax_delay,
        estimated_missed_connections=missed_conn,
        estimated_recovery_time_min=rec_time,
        uncertainty=uncertainty,
        weights_used=norm_weights,
        solver_runtime_ms=round(runtime_ms, 2),
        explanation=(
            f"CP-SAT ({status.value}, {runtime_ms:.1f} ms) for '{norm_strategy}': "
            f"{hold_count} hold/shift, {reroute_count} reroute, {plat_change_count} platform change(s). "
            f"Est delay {total_delay:.1f} min (baseline {base_delay:.1f} min), "
            f"missed connections {missed_conn} (baseline {base_missed})."
        ),
        proposed_by="cp_sat_optimizer",
    )
