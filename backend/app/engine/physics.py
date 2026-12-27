"""Bounded kinematic train movement engine with fail-safe block/platform entry enforcement."""

from __future__ import annotations

from app.core.events import DomainEvent, EventType
from app.core.state import SignalAspect, SimulationState, TrainState, TrainStatus
from app.engine.infrastructure import (
    find_free_compatible_platform,
    get_block_signal,
    get_ordered_blocks,
    is_block_entry_safe,
    occupy_block,
    occupy_platform,
    release_block,
    release_platform,
)

# Abstract 4-aspect signalling speed ceilings (m/s)
_ASPECT_SPEED_CAP_MS: dict[SignalAspect, float | None] = {
    SignalAspect.GREEN: None,
    SignalAspect.DOUBLE_YELLOW: 75.0 / 3.6,
    SignalAspect.YELLOW: 45.0 / 3.6,
    SignalAspect.RED: 0.0,
}


def clamp_speed(v_ms: float, v_max_ms: float) -> float:
    """Clamp velocity into [0, v_max_ms]."""
    return max(0.0, min(v_ms, max(0.0, v_max_ms)))


def stopping_distance_m(v_ms: float, decel_ms2: float) -> float:
    """Exact kinematic stopping distance v^2 / (2 * b)."""
    if v_ms <= 0.0:
        return 0.0
    return (v_ms * v_ms) / (2.0 * max(decel_ms2, 0.1))


def step_kinematics(
    v_ms: float,
    a_ms2: float,
    dt_sec: float,
    v_eff_ms: float,
) -> tuple[float, float]:
    """Advance speed and displacement over dt_sec using bounded constant-acceleration kinematics.

    Equations:
        v(t+dt) = clamp(v(t) + a*dt, 0, v_eff)
        dx      = v(t)*dt + 0.5*a*dt^2  (clamped so braking past 0 never reverses direction)
    """
    v_raw = v_ms + a_ms2 * dt_sec
    v_next = clamp_speed(v_raw, v_eff_ms)

    if a_ms2 < 0.0 and v_raw < 0.0:
        t_stop = v_ms / abs(a_ms2)
        dx_m = 0.5 * v_ms * t_stop
    else:
        dx_m = max(0.0, v_ms * dt_sec + 0.5 * a_ms2 * (dt_sec * dt_sec))
        # Prevent unrealistic displacement overshoot if speed hits the ceiling mid-step
        max_dx_m = max(v_ms, v_eff_ms) * dt_sec
        dx_m = min(dx_m, max_dx_m)

    return v_next, dx_m


def _emit(
    events: list[DomainEvent],
    state: SimulationState,
    event_type: EventType,
    entity_id: str,
    payload: dict,
) -> None:
    events.append(
        DomainEvent(
            event_type=event_type,
            simulation_id=state.simulation_id,
            entity_id=entity_id,
            sim_time_sec=state.sim_time_sec,
            state_version=state.state_version,
            payload=payload,
        )
    )


def _apply_passenger_exchange(state: SimulationState, train: TrainState, station_id: str) -> None:
    if train.passenger_capacity <= 0:
        return
    boarding = 0
    alighting = 0
    for rec in state.passenger_demand.values():
        if rec.train_id == train.id and rec.station_id == station_id:
            boarding += rec.boarding_count
            alighting += rec.alighting_count
    if boarding or alighting:
        train.passenger_load = max(0, min(train.passenger_capacity, train.passenger_load + boarding - alighting))


def _find_matching_stop_index(train: TrainState, station_id: str) -> int | None:
    for idx in range(train.next_stop_index, len(train.stops)):
        if train.stops[idx].station_id == station_id:
            return idx
    return None


def _next_expected_arrival_min(train: TrainState) -> float | None:
    if train.next_stop_index < len(train.stops):
        return train.stops[train.next_stop_index].scheduled_arrival_min
    if train.stops:
        return train.stops[-1].scheduled_arrival_min
    return None


def _update_running_delay(state: SimulationState, train: TrainState) -> None:
    now_min = state.sim_time_sec / 60.0
    exp_arr = _next_expected_arrival_min(train)
    if exp_arr is not None and now_min > exp_arr:
        train.delay_min = round(max(train.delay_min, now_min - exp_arr), 2)


def _try_enter_section_start(
    state: SimulationState,
    train: TrainState,
    section_index: int,
    events: list[DomainEvent],
    from_platform: bool = False,
) -> bool:
    if section_index >= len(train.route_section_ids):
        return False
    sec_id = train.route_section_ids[section_index]
    blocks = get_ordered_blocks(state, sec_id)
    if not blocks:
        return False
    first_blk = blocks[0]
    if not occupy_block(state, first_blk.id, train.id):
        return False

    if from_platform and train.current_platform_id:
        old_pf = train.current_platform_id
        if release_platform(state, old_pf, train.id):
            _emit(
                events, state, EventType.PLATFORM_RELEASED, old_pf,
                {"train_id": train.id, "platform_id": old_pf},
            )
        train.current_platform_id = None

    train.route_index = section_index
    train.current_section_id = sec_id
    train.current_block_id = first_blk.id
    train.position_km = 0.0
    train.status = TrainStatus.RUNNING
    _emit(
        events, state, EventType.BLOCK_OCCUPIED, first_blk.id,
        {"train_id": train.id, "section_id": sec_id, "block_id": first_blk.id},
    )
    return True


def _effective_speed_limit_ms(
    state: SimulationState,
    train: TrainState,
    section_id: str,
    next_block_id: str | None,
) -> float:
    sec = state.track_sections[section_id]
    eff_ms = min(train.max_speed_ms, sec.permitted_speed_kmh / 3.6)
    if sec.active_speed_cap_kmh is not None:
        eff_ms = min(eff_ms, sec.active_speed_cap_kmh / 3.6)
    if next_block_id is not None:
        sig = get_block_signal(state, next_block_id)
        if sig is not None:
            aspect_cap = _ASPECT_SPEED_CAP_MS.get(sig.aspect)
            if aspect_cap is not None:
                eff_ms = min(eff_ms, aspect_cap)
    return max(0.0, eff_ms)


def advance_train(
    state: SimulationState,
    train: TrainState,
    dt_sec: float,
) -> list[DomainEvent]:
    """Advance a single train by dt_sec following bounded kinematic physics and safety invariants."""
    events: list[DomainEvent] = []
    if train.status in (TrainStatus.COMPLETED, TrainStatus.CANCELLED):
        return events

    now_min = round(state.sim_time_sec / 60.0, 2)

    # 1. SCHEDULED -> start departure when time arrives
    if train.status == TrainStatus.SCHEDULED:
        if state.sim_time_sec < train.scheduled_start_sec:
            return events
        if not train.route_section_ids:
            train.status = TrainStatus.COMPLETED
            return events

        # Record origin stop arrival/departure metadata once
        if train.next_stop_index < len(train.stops):
            first_stop = train.stops[train.next_stop_index]
            if first_stop.station_id == train.origin_station_id:
                first_stop.actual_arrival_min = now_min
                if train.pending_hold_sec <= 0.0:
                    first_stop.actual_departure_min = now_min
                    train.next_stop_index += 1

        if train.pending_hold_sec > 0.0:
            train.pending_hold_sec = max(0.0, train.pending_hold_sec - dt_sec)
            train.status = TrainStatus.HELD
            train.speed_ms = 0.0
            train.accel_ms2 = 0.0
            _update_running_delay(state, train)
            return events

        if _try_enter_section_start(state, train, 0, events, from_platform=False):
            return events

        train.status = TrainStatus.HELD
        train.speed_ms = 0.0
        train.accel_ms2 = 0.0
        train.delay_min = round(train.delay_min + dt_sec / 60.0, 2)
        return events

    # 2. DWELLING at a station platform
    if train.status == TrainStatus.DWELLING:
        train.speed_ms = 0.0
        train.accel_ms2 = 0.0
        if train.pending_hold_sec > 0.0:
            train.pending_hold_sec = max(0.0, train.pending_hold_sec - dt_sec)
            if train.next_stop_index > 0:
                prev_stop = train.stops[train.next_stop_index - 1]
                prev_stop.dwell_overrun_min = round(prev_stop.dwell_overrun_min + dt_sec / 60.0, 2)
            _update_running_delay(state, train)
            return events

        train.dwell_remaining_sec = max(0.0, train.dwell_remaining_sec - dt_sec)
        if train.dwell_remaining_sec > 0.0:
            return events

        # Dwell finished — depart or complete if at final section
        next_idx = train.route_index + 1
        if next_idx >= len(train.route_section_ids):
            if train.next_stop_index > 0:
                train.stops[train.next_stop_index - 1].actual_departure_min = now_min
            if train.current_platform_id:
                old_pf = train.current_platform_id
                if release_platform(state, old_pf, train.id):
                    _emit(
                        events, state, EventType.PLATFORM_RELEASED, old_pf,
                        {"train_id": train.id, "platform_id": old_pf},
                    )
                train.current_platform_id = None
            train.status = TrainStatus.COMPLETED
            return events

        if _try_enter_section_start(state, train, next_idx, events, from_platform=True):
            if train.next_stop_index > 0:
                departed = train.stops[train.next_stop_index - 1]
                departed.actual_departure_min = now_min
                if departed.actual_departure_min > departed.scheduled_departure_min:
                    over = max(
                        departed.dwell_overrun_min,
                        round(
                            (departed.actual_departure_min - departed.scheduled_departure_min)
                            - max(0.0, (departed.actual_arrival_min or departed.scheduled_arrival_min) - departed.scheduled_arrival_min),
                            2,
                        ),
                    )
                    departed.dwell_overrun_min = max(0.0, over)
            return events

        # Next section blocked — hold safely at platform
        train.status = TrainStatus.HELD
        train.delay_min = round(train.delay_min + dt_sec / 60.0, 2)
        return events

    # 3. HELD (either awaiting pending hold timer, platform departure, or block clearance)
    if train.status == TrainStatus.HELD:
        train.speed_ms = 0.0
        train.accel_ms2 = 0.0
        if train.pending_hold_sec > 0.0:
            train.pending_hold_sec = max(0.0, train.pending_hold_sec - dt_sec)
            train.delay_min = round(max(train.delay_min, train.delay_min), 2)
            _update_running_delay(state, train)
            return events

        # Case A: Never entered route yet
        if train.current_section_id is None and train.current_platform_id is None:
            if _try_enter_section_start(state, train, 0, events, from_platform=False):
                if train.next_stop_index == 0 and train.stops and train.stops[0].station_id == train.origin_station_id:
                    train.stops[0].actual_departure_min = now_min
                    train.next_stop_index = 1
                return events
            train.delay_min = round(train.delay_min + dt_sec / 60.0, 2)
            return events

        # Case B: Held at a platform waiting for next section entry
        if train.current_platform_id is not None and train.current_block_id is None:
            next_idx = train.route_index + 1
            if next_idx >= len(train.route_section_ids):
                old_pf = train.current_platform_id
                release_platform(state, old_pf, train.id)
                _emit(
                    events, state, EventType.PLATFORM_RELEASED, old_pf,
                    {"train_id": train.id, "platform_id": old_pf},
                )
                train.current_platform_id = None
                train.status = TrainStatus.COMPLETED
                return events
            if _try_enter_section_start(state, train, next_idx, events, from_platform=True):
                if train.next_stop_index > 0:
                    train.stops[train.next_stop_index - 1].actual_departure_min = now_min
                return events
            train.delay_min = round(train.delay_min + dt_sec / 60.0, 2)
            return events

        # Case C: Held inside a block — transition back to RUNNING to test forward clearance
        if train.current_section_id and train.current_block_id:
            train.status = TrainStatus.RUNNING
        else:
            train.delay_min = round(train.delay_min + dt_sec / 60.0, 2)
            return events

    # 4. RUNNING kinematic step
    sec_id = train.current_section_id
    blk_id = train.current_block_id
    if not sec_id or not blk_id or sec_id not in state.track_sections or blk_id not in state.block_sections:
        train.status = TrainStatus.HELD
        train.speed_ms = 0.0
        train.accel_ms2 = 0.0
        return events

    sec = state.track_sections[sec_id]
    blocks = get_ordered_blocks(state, sec_id)
    curr_idx = next((i for i, b in enumerate(blocks) if b.id == blk_id), 0)
    curr_blk = blocks[curr_idx]

    is_last_block_in_sec = curr_idx == len(blocks) - 1
    stop_match_idx = _find_matching_stop_index(train, sec.end_station_id) if is_last_block_in_sec else None
    must_stop_at_sec_end = stop_match_idx is not None

    next_block_id: str | None = None
    next_sec_id: str | None = None
    if not is_last_block_in_sec:
        next_block_id = blocks[curr_idx + 1].id
    elif not must_stop_at_sec_end and train.route_index + 1 < len(train.route_section_ids):
        next_sec_id = train.route_section_ids[train.route_index + 1]
        nxt_blocks = get_ordered_blocks(state, next_sec_id)
        if nxt_blocks:
            next_block_id = nxt_blocks[0].id

    # If a pending hold was injected mid-run, decelerate to stop and transition to HELD
    if train.pending_hold_sec > 0.0:
        train.pending_hold_sec = max(0.0, train.pending_hold_sec - dt_sec)
        train.accel_ms2 = -train.braking_ms2
        v_next, dx_m = step_kinematics(train.speed_ms, train.accel_ms2, dt_sec, train.max_speed_ms)
        max_pos_km = max(train.position_km, curr_blk.end_offset_km - 0.001)
        new_pos_km = min(max_pos_km, train.position_km + dx_m / 1000.0)
        moved_km = max(0.0, new_pos_km - train.position_km)
        train.position_km = round(new_pos_km, 4)
        train.distance_covered_km = round(train.distance_covered_km + moved_km, 4)
        train.speed_ms = round(v_next, 3)
        if train.speed_ms <= 0.1:
            train.speed_ms = 0.0
            train.accel_ms2 = 0.0
            train.status = TrainStatus.HELD
        _update_running_delay(state, train)
        return events

    # Determine if forward movement beyond curr_blk is blocked
    forward_blocked = False
    if next_block_id is not None and not is_block_entry_safe(state, next_block_id, train.id):
        forward_blocked = True

    v_eff_ms = _effective_speed_limit_ms(
        state, train, sec_id, None if (must_stop_at_sec_end or forward_blocked) else next_block_id
    )
    train.target_speed_ms = round(v_eff_ms, 3)

    # Compute stopping distance target
    must_brake = False
    dist_to_blk_end_m = max(0.0, (curr_blk.end_offset_km - train.position_km) * 1000.0)
    stop_dist_m = stopping_distance_m(train.speed_ms, train.braking_ms2)
    if (must_stop_at_sec_end or forward_blocked) and dist_to_blk_end_m <= stop_dist_m + train.speed_ms * dt_sec * 0.6 + 20.0:
        must_brake = True

    if must_brake:
        accel = -train.braking_ms2
    elif train.speed_ms < v_eff_ms - 0.05:
        accel = train.service_accel_ms2
    elif train.speed_ms > v_eff_ms + 0.05:
        accel = -train.braking_ms2
    else:
        accel = 0.0

    train.accel_ms2 = round(accel, 3)
    v_next, dx_m = step_kinematics(train.speed_ms, accel, dt_sec, max(v_eff_ms, 0.0))
    # Ensure a stopped train whose forward block is safe can still roll forward under slow creep
    if dx_m == 0.0 and not forward_blocked and v_eff_ms > 0.0 and accel > 0.0:
        dx_m = 0.5 * accel * dt_sec * dt_sec

    candidate_pos_km = train.position_km + dx_m / 1000.0

    # Stay inside current block
    if candidate_pos_km < curr_blk.end_offset_km:
        train.position_km = round(candidate_pos_km, 4)
        train.distance_covered_km = round(train.distance_covered_km + dx_m / 1000.0, 4)
        train.speed_ms = round(v_next, 3)
        # If stopped short of a blocked signal, record HELD state
        if forward_blocked and train.speed_ms <= 0.05 and dist_to_blk_end_m <= 50.0:
            train.speed_ms = 0.0
            train.accel_ms2 = 0.0
            train.status = TrainStatus.HELD
            train.delay_min = round(train.delay_min + dt_sec / 60.0, 2)
        _update_running_delay(state, train)
        return events

    # Reaching or crossing end of current block
    if not is_last_block_in_sec and next_block_id is not None:
        if occupy_block(state, next_block_id, train.id):
            release_block(state, curr_blk.id, train.id)
            _emit(
                events, state, EventType.BLOCK_RELEASED, curr_blk.id,
                {"train_id": train.id, "block_id": curr_blk.id},
            )
            nxt_blk = state.block_sections[next_block_id]
            train.current_block_id = next_block_id
            new_pos = min(candidate_pos_km, nxt_blk.end_offset_km - 0.001)
            moved_km = max(0.0, new_pos - train.position_km)
            train.position_km = round(new_pos, 4)
            train.distance_covered_km = round(train.distance_covered_km + moved_km, 4)
            train.speed_ms = round(v_next, 3)
            _emit(
                events, state, EventType.BLOCK_OCCUPIED, next_block_id,
                {"train_id": train.id, "section_id": sec_id, "block_id": next_block_id},
            )
        else:
            # Fail-safe hold at end of current block
            clamped_pos = max(train.position_km, curr_blk.end_offset_km - 0.001)
            moved_km = max(0.0, clamped_pos - train.position_km)
            train.position_km = round(clamped_pos, 4)
            train.distance_covered_km = round(train.distance_covered_km + moved_km, 4)
            train.speed_ms = 0.0
            train.accel_ms2 = 0.0
            train.status = TrainStatus.HELD
            train.delay_min = round(train.delay_min + dt_sec / 60.0, 2)
        _update_running_delay(state, train)
        return events

    # Reaching end of the track section
    if must_stop_at_sec_end and stop_match_idx is not None:
        stop = train.stops[stop_match_idx]
        pf_id = find_free_compatible_platform(
            state, sec.end_station_id, train.id, preferred_platform_id=stop.assigned_platform_id
        )
        if pf_id is None or not occupy_platform(state, pf_id, train.id):
            # Hold at end of approach block until platform frees
            clamped_pos = max(train.position_km, curr_blk.end_offset_km - 0.001)
            moved_km = max(0.0, clamped_pos - train.position_km)
            train.position_km = round(clamped_pos, 4)
            train.distance_covered_km = round(train.distance_covered_km + moved_km, 4)
            train.speed_ms = 0.0
            train.accel_ms2 = 0.0
            train.status = TrainStatus.HELD
            train.delay_min = round(train.delay_min + dt_sec / 60.0, 2)
            _update_running_delay(state, train)
            return events

        # Berth cleanly at platform and release arriving block
        moved_km = max(0.0, sec.length_km - train.position_km)
        train.distance_covered_km = round(train.distance_covered_km + moved_km, 4)
        release_block(state, curr_blk.id, train.id)
        _emit(
            events, state, EventType.BLOCK_RELEASED, curr_blk.id,
            {"train_id": train.id, "block_id": curr_blk.id},
        )
        _emit(
            events, state, EventType.PLATFORM_RESERVED, pf_id,
            {"train_id": train.id, "platform_id": pf_id, "station_id": sec.end_station_id},
        )

        train.current_block_id = None
        train.current_platform_id = pf_id
        train.position_km = sec.length_km
        train.speed_ms = 0.0
        train.accel_ms2 = 0.0
        stop.assigned_platform_id = pf_id
        stop.actual_arrival_min = now_min
        train.delay_min = round(max(train.delay_min, max(0.0, now_min - stop.scheduled_arrival_min)), 2)
        train.next_stop_index = stop_match_idx + 1
        _apply_passenger_exchange(state, train, sec.end_station_id)

        if train.route_index + 1 >= len(train.route_section_ids):
            stop.actual_departure_min = now_min
            release_platform(state, pf_id, train.id)
            _emit(
                events, state, EventType.PLATFORM_RELEASED, pf_id,
                {"train_id": train.id, "platform_id": pf_id},
            )
            train.current_platform_id = None
            train.status = TrainStatus.COMPLETED
        else:
            train.dwell_remaining_sec = max(stop.planned_dwell_min * 60.0, float(dt_sec))
            train.status = TrainStatus.DWELLING
        return events

    # Pass-through station into next track section
    if train.route_index + 1 >= len(train.route_section_ids):
        moved_km = max(0.0, sec.length_km - train.position_km)
        train.distance_covered_km = round(train.distance_covered_km + moved_km, 4)
        release_block(state, curr_blk.id, train.id)
        _emit(
            events, state, EventType.BLOCK_RELEASED, curr_blk.id,
            {"train_id": train.id, "block_id": curr_blk.id},
        )
        train.current_block_id = None
        train.speed_ms = 0.0
        train.accel_ms2 = 0.0
        train.status = TrainStatus.COMPLETED
        return events

    if next_sec_id and next_block_id and occupy_block(state, next_block_id, train.id):
        release_block(state, curr_blk.id, train.id)
        _emit(
            events, state, EventType.BLOCK_RELEASED, curr_blk.id,
            {"train_id": train.id, "block_id": curr_blk.id},
        )
        nxt_blk = state.block_sections[next_block_id]
        carry_km = max(0.0, candidate_pos_km - sec.length_km)
        new_pos = min(carry_km, nxt_blk.end_offset_km - 0.001)
        moved_km = max(0.0, (sec.length_km - train.position_km) + new_pos)
        train.route_index += 1
        train.current_section_id = next_sec_id
        train.current_block_id = next_block_id
        train.position_km = round(new_pos, 4)
        train.distance_covered_km = round(train.distance_covered_km + moved_km, 4)
        train.speed_ms = round(v_next, 3)
        _emit(
            events, state, EventType.BLOCK_OCCUPIED, next_block_id,
            {"train_id": train.id, "section_id": next_sec_id, "block_id": next_block_id},
        )
    else:
        clamped_pos = max(train.position_km, curr_blk.end_offset_km - 0.001)
        moved_km = max(0.0, clamped_pos - train.position_km)
        train.position_km = round(clamped_pos, 4)
        train.distance_covered_km = round(train.distance_covered_km + moved_km, 4)
        train.speed_ms = 0.0
        train.accel_ms2 = 0.0
        train.status = TrainStatus.HELD
        train.delay_min = round(train.delay_min + dt_sec / 60.0, 2)

    _update_running_delay(state, train)
    return events
