"""Deterministic railway safety invariant validator (independent of LLM/RL/optimizer)."""

from __future__ import annotations

import math

from app.core.contracts import (
    AtomicRecoveryAction,
    CandidatePlan,
    InvariantCheck,
    RecoveryActionType,
    ValidationResult,
)
from app.core.state import (
    BlockSection,
    Direction,
    Junction,
    SimulationState,
    TrackCircuit,
    TrackCircuitStatus,
    TrackSection,
    TrainState,
    TrainStatus,
)

VALIDATOR_VERSION = "railmind-safety-v1.0"

ACTION_LABELS: dict[int, str] = {
    0: "no_op_hold",
    1: "prioritize_high_pax",
    2: "prioritize_express_slack",
    3: "reroute_relief",
    4: "headway_pace",
    5: "cp_sat_repair",
}


def blocks_for_section(state: SimulationState, section_id: str) -> list[BlockSection]:
    """Return all block sections belonging to a track section ordered by sequence_no."""
    blocks = [b for b in state.block_sections.values() if b.track_section_id == section_id]
    blocks.sort(key=lambda b: b.sequence_no)
    return blocks


def circuits_for_block(state: SimulationState, block_id: str) -> list[TrackCircuit]:
    """Return all track circuits linked to a block section."""
    return [tc for tc in state.track_circuits.values() if tc.block_section_id == block_id]


def is_block_usable(state: SimulationState, block: BlockSection) -> tuple[bool, str]:
    """Verify a block is available, has no FAILED track circuit, and no faulted signal."""
    if not block.available:
        return False, f"Block {block.id} is marked unavailable"
    for tc in circuits_for_block(state, block.id):
        if tc.status == TrackCircuitStatus.FAILED:
            return False, f"TrackCircuit {tc.id} on block {block.id} is FAILED"
    for sig in state.signals.values():
        if sig.block_section_id == block.id and sig.fault:
            return False, f"Signal {sig.id} on block {block.id} is faulted"
    return True, "OK"


def is_section_usable(state: SimulationState, section_id: str) -> tuple[bool, str]:
    """Verify a track section exists, is available, and has no unavailable block, failed circuit, faulted signal, or failed point/junction."""
    section = state.track_sections.get(section_id)
    if section is None:
        return False, f"TrackSection {section_id} does not exist"
    if not section.available:
        return False, f"TrackSection {section_id} is unavailable"
    for block in blocks_for_section(state, section_id):
        ok, msg = is_block_usable(state, block)
        if not ok:
            return False, f"TrackSection {section_id}: {msg}"
    for jn in state.junctions.values():
        if section_id in jn.connected_track_ids and not jn.available:
            return False, f"TrackSection {section_id}: Junction {jn.id} is unavailable"
    for pt in state.points.values():
        if section_id in pt.connected_section_ids and (pt.failed or not pt.available):
            return False, f"TrackSection {section_id}: PointSwitch {pt.id} failed/unavailable"
    return True, "OK"


def _direction_compatible(train_dir: Direction, section_dir: Direction) -> bool:
    if section_dir in (Direction.BIDI, Direction.LOOP):
        return True
    if train_dir == Direction.BIDI:
        return True
    return train_dir == section_dir


def find_alternative_sections(
    state: SimulationState,
    section_id: str,
    train: TrainState | None = None,
    require_unoccupied_entry: bool = True,
) -> list[TrackSection]:
    """Find available bypass/relief TrackSections connecting the same station endpoints."""
    base = state.track_sections.get(section_id)
    if base is None:
        return []
    candidates: list[TrackSection] = []
    for sec in state.track_sections.values():
        if sec.id == base.id:
            continue
        same_endpoints = (
            sec.start_station_id == base.start_station_id
            and sec.end_station_id == base.end_station_id
        )
        rev_bidi = (
            sec.direction == Direction.BIDI
            and sec.start_station_id == base.end_station_id
            and sec.end_station_id == base.start_station_id
        )
        if not (same_endpoints or rev_bidi):
            continue
        if train is not None and not _direction_compatible(train.direction, sec.direction):
            continue
        usable, _ = is_section_usable(state, sec.id)
        if not usable:
            continue
        if require_unoccupied_entry:
            sec_blocks = blocks_for_section(state, sec.id)
            train_id = train.id if train is not None else None
            if sec.capacity == 1:
                if any(
                    (b.occupied_by_train_id not in (None, train_id))
                    or (b.reserved_by_train_id not in (None, train_id))
                    for b in sec_blocks
                ):
                    continue
            elif sec_blocks:
                entry = sec_blocks[0]
                if entry.occupied_by_train_id not in (None, train_id):
                    continue
                if entry.reserved_by_train_id not in (None, train_id):
                    continue
        candidates.append(sec)
    candidates.sort(key=lambda s: (s.length_km / max(s.active_speed_cap_kmh or s.permitted_speed_kmh, 1.0), s.id))
    return candidates


def _build_conflict_map(state: SimulationState) -> dict[tuple[str, str], list[Junction]]:
    """Build symmetric lookup of conflicting section pairs mapped to their junctions."""
    conflicts: dict[tuple[str, str], list[Junction]] = {}
    for junction in state.junctions.values():
        for sec_a, sec_b in junction.conflict_pairs:
            conflicts.setdefault((sec_a, sec_b), []).append(junction)
            conflicts.setdefault((sec_b, sec_a), []).append(junction)
    return conflicts


def _stop_window_for_train(
    train: TrainState, station_id: str, extra_shift_min: float = 0.0
) -> tuple[float, float] | None:
    for stop in train.stops:
        if stop.station_id == station_id:
            arr = stop.scheduled_arrival_min + train.delay_min + extra_shift_min
            dep = stop.scheduled_departure_min + train.delay_min + extra_shift_min
            return (arr, max(dep, arr + 1.0))
    return None


def _is_finite_non_neg(value: float) -> bool:
    return math.isfinite(value) and value >= 0.0


def _check_state_version(state: SimulationState, plan: CandidatePlan) -> InvariantCheck:
    matched = plan.base_state_version == state.state_version
    return InvariantCheck(
        code="STATE_VERSION_MATCH",
        name="Authoritative State Version Match",
        passed=matched,
        message=(
            f"Plan targets authoritative v{state.state_version}."
            if matched
            else (
            f"Stale plan rejected: targets v{plan.base_state_version}, "
            f"current state is v{state.state_version}."
            )
        ),
        entity_id=state.simulation_id,
    )


def _check_timetable_integrity(
    state: SimulationState, plan: CandidatePlan
) -> list[InvariantCheck]:
    checks: list[InvariantCheck] = []
    errors: list[tuple[str, str | None]] = []

    for tid, train in state.trains.items():
        if not _is_finite_non_neg(train.delay_min):
            errors.append((f"Train {tid} has invalid negative/non-finite delay {train.delay_min}", tid))
        for stop in train.stops:
            if (
                not math.isfinite(stop.scheduled_arrival_min)
                or not math.isfinite(stop.scheduled_departure_min)
                or stop.scheduled_arrival_min < 0
                or stop.scheduled_departure_min < stop.scheduled_arrival_min
            ):
                errors.append(
                    (
                        (f"Train {tid} stop {stop.stop_sequence} has invalid times "
                        f"(arr={stop.scheduled_arrival_min}, dep={stop.scheduled_departure_min})"),
                        tid,
                    )
                )

    for action in plan.actions:
        train = state.trains.get(action.train_id)
        if train is None:
            errors.append((f"Action {action.action_id} references unknown train {action.train_id}", action.train_id))
            continue
        if action.action_type != RecoveryActionType.NO_OP and train.status in (
            TrainStatus.COMPLETED,
            TrainStatus.CANCELLED,
        ):
            errors.append(
                (
                    f"Action {action.action_type.value} cannot mutate {train.status.value} train {train.id}",
                    train.id,
                )
            )
        if action.target_station_id is not None and action.target_station_id not in state.stations:
            errors.append(
                (
                    f"Action {action.action_id} references unknown station {action.target_station_id}",
                    action.target_station_id,
                )
            )

    if not errors:
        checks.append(
            InvariantCheck(
                code="TIMETABLE_INTEGRITY",
                name="Timetable & Train Integrity",
                passed=True,
                message="All train IDs, delays, and stop arrival/departure windows are valid.",
            )
        )
    else:
        for msg, eid in errors:
            checks.append(
                InvariantCheck(
                    code="TIMETABLE_INTEGRITY",
                    name="Timetable & Train Integrity",
                    passed=False,
                    message=msg,
                    entity_id=eid,
                )
            )
    return checks


def _check_infra_available(
    state: SimulationState, plan: CandidatePlan
) -> list[InvariantCheck]:
    errors: list[tuple[str, str | None]] = []

    for action in plan.actions:
        if action.action_type == RecoveryActionType.NO_OP:
            continue

        if action.target_section_id is not None:
            ok, msg = is_section_usable(state, action.target_section_id)
            if not ok:
                errors.append((f"Action {action.action_id}: {msg}", action.target_section_id))

        if action.action_type == RecoveryActionType.REROUTE_SECTION:
            if not action.target_section_id:
                errors.append((f"REROUTE_SECTION {action.action_id} missing target_section_id", action.train_id))
            elif action.old_section_id is not None:
                old_sec = state.track_sections.get(action.old_section_id)
                new_sec = state.track_sections.get(action.target_section_id)
                if old_sec is None:
                    errors.append(
                        (f"REROUTE_SECTION old_section_id {action.old_section_id} not found", action.old_section_id)
                    )
                elif new_sec is not None:
                    same_pair = (
                        new_sec.start_station_id == old_sec.start_station_id
                        and new_sec.end_station_id == old_sec.end_station_id
                    )
                    rev_pair = (
                        new_sec.direction == Direction.BIDI
                        and new_sec.start_station_id == old_sec.end_station_id
                        and new_sec.end_station_id == old_sec.start_station_id
                    )
                    if not (same_pair or rev_pair):
                        errors.append(
                            (
                                f"REROUTE_SECTION {action.target_section_id} does not connect same endpoints as {action.old_section_id}",
                                action.target_section_id,
                            )
                        )
                    train = state.trains.get(action.train_id)
                    if train is not None and not _direction_compatible(train.direction, new_sec.direction):
                        errors.append(
                            (
                                f"Train {train.id} direction {train.direction.value} incompatible with section {new_sec.id} ({new_sec.direction.value})",
                                new_sec.id,
                            )
                        )

        if action.action_type == RecoveryActionType.RELEASE_TRAIN:
            train = state.trains.get(action.train_id)
            if train is not None:
                release_sec_id = action.target_section_id or train.current_section_id
                if release_sec_id is not None:
                    ok, msg = is_section_usable(state, release_sec_id)
                    if not ok:
                        errors.append((f"RELEASE_TRAIN blocked: {msg}", release_sec_id))

        if action.target_platform_id is not None:
            plat = state.platforms.get(action.target_platform_id)
            if plat is None:
                errors.append(
                    (f"Action {action.action_id} references unknown platform {action.target_platform_id}", action.target_platform_id)
                )
            else:
                if not plat.available:
                    errors.append(
                        (f"Platform {plat.id} is marked unavailable", plat.id)
                    )
                if action.target_station_id is not None and plat.station_id != action.target_station_id:
                    errors.append(
                        (
                            f"Platform {plat.id} belongs to {plat.station_id}, not target station {action.target_station_id}",
                            plat.id,
                        )
                    )

    if not errors:
        return [
            InvariantCheck(
                code="INFRA_AVAILABLE",
                name="Infrastructure & Track Circuit Availability",
                passed=True,
                message="All target sections, blocks, track circuits, and platforms are available.",
            )
        ]
    return [
        InvariantCheck(
            code="INFRA_AVAILABLE",
            name="Infrastructure & Track Circuit Availability",
            passed=False,
            message=msg,
            entity_id=eid,
        )
        for msg, eid in errors
    ]


def _check_platform_compatibility(
    state: SimulationState, plan: CandidatePlan
) -> list[InvariantCheck]:
    errors: list[tuple[str, str | None]] = []
    for action in plan.actions:
        if action.target_platform_id is None:
            continue
        train = state.trains.get(action.train_id)
        plat = state.platforms.get(action.target_platform_id)
        if train is None or plat is None:
            continue
        if plat.length_m < train.length_m:
            errors.append(
                (
                    f"Platform {plat.id} length ({plat.length_m}m) is shorter than train {train.id} ({train.length_m}m)",
                    plat.id,
                )
            )
        if train.category not in plat.compatible_categories:
            errors.append(
                (
                    (f"Train {train.id} category {train.category.value} incompatible with platform {plat.id} "
                    f"(allowed: {[c.value for c in plat.compatible_categories]})"),
                    plat.id,
                )
            )

    if not errors:
        return [
            InvariantCheck(
                code="PLATFORM_COMPATIBILITY",
                name="Platform Length & Category Compatibility",
                passed=True,
                message="All proposed platform assignments match train length and category.",
            )
        ]
    return [
        InvariantCheck(
            code="PLATFORM_COMPATIBILITY",
            name="Platform Length & Category Compatibility",
            passed=False,
            message=msg,
            entity_id=eid,
        )
        for msg, eid in errors
    ]


def _check_platform_exclusion(
    state: SimulationState, plan: CandidatePlan
) -> list[InvariantCheck]:
    errors: list[tuple[str, str | None]] = []
    proposed_plat_by_id: dict[str, list[AtomicRecoveryAction]] = {}
    shift_by_train: dict[str, float] = {}

    for action in plan.actions:
        if action.action_type == RecoveryActionType.DEPARTURE_ADJUSTMENT:
            shift_by_train[action.train_id] = shift_by_train.get(action.train_id, 0.0) + action.departure_shift_min
        elif action.action_type == RecoveryActionType.HOLD_TRAIN:
            shift_by_train[action.train_id] = shift_by_train.get(action.train_id, 0.0) + action.hold_sec / 60.0
        if action.target_platform_id is not None and action.action_type != RecoveryActionType.NO_OP:
            proposed_plat_by_id.setdefault(action.target_platform_id, []).append(action)

    # Check against currently occupied/reserved platforms
    for plat_id, actions in proposed_plat_by_id.items():
        plat = state.platforms.get(plat_id)
        if plat is None:
            continue
        unique_trains = sorted({a.train_id for a in actions})
        if len(unique_trains) > 1:
            errors.append(
                (
                    f"Simultaneous assignment conflict on platform {plat_id} for trains {unique_trains}",
                    plat_id,
                )
            )
        for tid in unique_trains:
            if plat.occupied_by_train_id not in (None, tid):
                errors.append(
                    (
                        f"Platform {plat_id} is currently occupied by train {plat.occupied_by_train_id}; cannot assign to {tid}",
                        plat_id,
                    )
                )
            if plat.reserved_by_train_id not in (None, tid):
                errors.append(
                    (
                        f"Platform {plat_id} is currently reserved by train {plat.reserved_by_train_id}; cannot assign to {tid}",
                        plat_id,
                    )
                )
            # Time-window overlap against other active trains assigned to same platform
            train = state.trains.get(tid)
            if train is None:
                continue
            target_win = _stop_window_for_train(train, plat.station_id, shift_by_train.get(tid, 0.0))
            if target_win is None:
                continue
            for other_id, other in state.trains.items():
                if other_id == tid or other.status in (TrainStatus.COMPLETED, TrainStatus.CANCELLED):
                    continue
                other_reassigned_away = any(
                    a.train_id == other_id
                    and a.action_type == RecoveryActionType.REASSIGN_PLATFORM
                    and a.target_station_id == plat.station_id
                    and a.target_platform_id != plat_id
                    for a in plan.actions
                )
                if other_reassigned_away:
                    continue
                has_stop_on_plat = any(
                    s.station_id == plat.station_id and s.assigned_platform_id == plat_id
                    for s in other.stops
                )
                if not has_stop_on_plat:
                    continue
                other_win = _stop_window_for_train(other, plat.station_id, shift_by_train.get(other_id, 0.0))
                if other_win is not None and target_win[0] < other_win[1] and other_win[0] < target_win[1]:
                    errors.append(
                        (
                            (
                                f"Platform {plat_id} stop window overlap between {tid} ({target_win[0]:.1f}-{target_win[1]:.1f}m) "
                                f"and {other_id} ({other_win[0]:.1f}-{other_win[1]:.1f}m)"
                            ),
                            plat_id,
                        )
                    )

    if not errors:
        return [
            InvariantCheck(
                code="PLATFORM_EXCLUSION",
                name="Platform Mutual Exclusion",
                passed=True,
                message="No simultaneous or conflicting platform occupancy detected.",
            )
        ]
    return [
        InvariantCheck(
            code="PLATFORM_EXCLUSION",
            name="Platform Mutual Exclusion",
            passed=False,
            message=msg,
            entity_id=eid,
        )
        for msg, eid in errors
    ]


def _check_block_exclusion(
    state: SimulationState, plan: CandidatePlan
) -> list[InvariantCheck]:
    errors: list[tuple[str, str | None]] = []
    claimed_sections_cap1: dict[str, set[str]] = {}
    claimed_blocks: dict[str, set[str]] = {}

    for action in plan.actions:
        if action.action_type not in (
            RecoveryActionType.REROUTE_SECTION,
            RecoveryActionType.RELEASE_TRAIN,
        ):
            continue
        train = state.trains.get(action.train_id)
        if train is None:
            continue
        sec_id = action.target_section_id
        if action.action_type == RecoveryActionType.RELEASE_TRAIN and sec_id is None:
            sec_id = train.current_section_id
        if sec_id is None:
            continue
        section = state.track_sections.get(sec_id)
        if section is None:
            continue

        sec_blocks = blocks_for_section(state, sec_id)
        if section.capacity == 1:
            claimed_sections_cap1.setdefault(sec_id, set()).add(train.id)
            for block in sec_blocks:
                if block.occupied_by_train_id not in (None, train.id):
                    errors.append(
                        (
                            (
                                f"Capacity-1 section {sec_id} block {block.id} occupied by {block.occupied_by_train_id}; "
                                f"cannot route/release {train.id}"
                            ),
                            block.id,
                        )
                    )
                if block.reserved_by_train_id not in (None, train.id):
                    errors.append(
                        (
                            (
                                f"Capacity-1 section {sec_id} block {block.id} reserved by {block.reserved_by_train_id}; "
                                f"cannot route/release {train.id}"
                            ),
                            block.id,
                        )
                    )
        elif sec_blocks:
            entry = sec_blocks[0]
            claimed_blocks.setdefault(entry.id, set()).add(train.id)
            if entry.occupied_by_train_id not in (None, train.id):
                errors.append(
                    (
                        (
                            f"Entry block {entry.id} on section {sec_id} occupied by {entry.occupied_by_train_id}; "
                            f"cannot route/release {train.id}"
                        ),
                        entry.id,
                    )
                )
            if entry.reserved_by_train_id not in (None, train.id):
                errors.append(
                    (
                        (
                            f"Entry block {entry.id} on section {sec_id} reserved by {entry.reserved_by_train_id}; "
                            f"cannot route/release {train.id}"
                        ),
                        entry.id,
                    )
                )
            for tc in circuits_for_block(state, entry.id):
                if tc.status == TrackCircuitStatus.OCCUPIED and entry.occupied_by_train_id != train.id:
                    errors.append(
                        (
                            f"Entry block {entry.id} track circuit {tc.id} is OCCUPIED; cannot admit {train.id}",
                            entry.id,
                        )
                    )

    for sec_id, trains in claimed_sections_cap1.items():
        if len(trains) > 1:
            errors.append(
                (
                    f"Duplicate occupancy proposed on capacity-1 section {sec_id} for trains {sorted(trains)}",
                    sec_id,
                )
            )
    for block_id, trains in claimed_blocks.items():
        if len(trains) > 1:
            errors.append(
                (
                    f"Duplicate occupancy proposed on entry block {block_id} for trains {sorted(trains)}",
                    block_id,
                )
            )

    if not errors:
        return [
            InvariantCheck(
                code="BLOCK_EXCLUSION",
                name="Block & Track Section Mutual Exclusion",
                passed=True,
                message="No occupied-block intrusion or duplicate capacity-1 occupancy detected.",
            )
        ]
    return [
        InvariantCheck(
            code="BLOCK_EXCLUSION",
            name="Block & Track Section Mutual Exclusion",
            passed=False,
            message=msg,
            entity_id=eid,
        )
        for msg, eid in errors
    ]


def _check_route_conflicts(
    state: SimulationState, plan: CandidatePlan
) -> list[InvariantCheck]:
    errors: list[tuple[str, str | None]] = []
    conflict_map = _build_conflict_map(state)
    if not conflict_map:
        return [
            InvariantCheck(
                code="ROUTE_CONFLICT",
                name="Junction Route Conflict Exclusion",
                passed=True,
                message="No junction conflict pairs configured; route check clear.",
            )
        ]

    # Gather active junction routes already set in the twin
    active_routes: set[str] = set()
    for junction in state.junctions.values():
        active_routes.update(junction.active_routes)

    proposed_routes: list[tuple[str, str, str | None]] = []  # (train_id, target_sec, old_sec)
    for action in plan.actions:
        if action.action_type in (
            RecoveryActionType.REROUTE_SECTION,
            RecoveryActionType.RELEASE_TRAIN,
        ) and action.target_section_id is not None:
            proposed_routes.append((action.train_id, action.target_section_id, action.old_section_id))

    # Pairwise conflict among proposed routes in this plan
    for i in range(len(proposed_routes)):
        tid_a, sec_a, _ = proposed_routes[i]
        for j in range(i + 1, len(proposed_routes)):
            tid_b, sec_b, _ = proposed_routes[j]
            if tid_a == tid_b:
                continue
            junctions = conflict_map.get((sec_a, sec_b))
            if junctions:
                j_ids = ", ".join(sorted({jn.id for jn in junctions}))
                errors.append(
                    (
                        f"Conflicting routes ({sec_a}, {sec_b}) proposed for {tid_a} & {tid_b} at junction(s) {j_ids}",
                        junctions[0].id,
                    )
                )

    # Conflict between proposed routes and currently active junction routes
    for tid, sec_a, old_sec in proposed_routes:
        train = state.trains.get(tid)
        for sec_b in sorted(active_routes):
            if sec_b in (sec_a, old_sec):
                continue
            if train is not None and sec_b == train.current_section_id:
                continue
            junctions = conflict_map.get((sec_a, sec_b))
            if junctions:
                j_ids = ", ".join(sorted({jn.id for jn in junctions}))
                errors.append(
                    (
                        f"Proposed route {sec_a} for {tid} conflicts with active route {sec_b} at junction(s) {j_ids}",
                        junctions[0].id,
                    )
                )

    if not errors:
        return [
            InvariantCheck(
                code="ROUTE_CONFLICT",
                name="Junction Route Conflict Exclusion",
                passed=True,
                message="All proposed routes are free of junction conflict-pair violations.",
            )
        ]
    return [
        InvariantCheck(
            code="ROUTE_CONFLICT",
            name="Junction Route Conflict Exclusion",
            passed=False,
            message=msg,
            entity_id=eid,
        )
        for msg, eid in errors
    ]


def _check_action_bounds(
    state: SimulationState, plan: CandidatePlan
) -> list[InvariantCheck]:
    errors: list[tuple[str, str | None]] = []
    for action in plan.actions:
        if not math.isfinite(action.hold_sec) or action.hold_sec < 0.0 or action.hold_sec > 7200.0:
            errors.append(
                (f"Action {action.action_id} hold_sec={action.hold_sec} out of bounds [0, 7200]", action.train_id)
            )
        if (
            not math.isfinite(action.departure_shift_min)
            or action.departure_shift_min < 0.0
            or action.departure_shift_min > 180.0
        ):
            errors.append(
                (
                    f"Action {action.action_id} departure_shift_min={action.departure_shift_min} out of bounds [0, 180]",
                    action.train_id,
                )
            )
        if action.speed_cap_kmh is not None:
            if not math.isfinite(action.speed_cap_kmh) or action.speed_cap_kmh <= 0.0:
                errors.append(
                    (f"Action {action.action_id} invalid speed_cap_kmh={action.speed_cap_kmh}", action.train_id)
                )
            else:
                train = state.trains.get(action.train_id)
                if train is not None:
                    train_max_kmh = train.max_speed_ms * 3.6
                    if action.speed_cap_kmh > train_max_kmh + 1e-6:
                        errors.append(
                            (
                                f"Speed advisory {action.speed_cap_kmh} km/h exceeds train {train.id} max {train_max_kmh:.1f} km/h",
                                train.id,
                            )
                        )
                    sec_id = action.target_section_id or train.current_section_id
                    if sec_id is not None and sec_id in state.track_sections:
                        sec = state.track_sections[sec_id]
                        permitted = sec.permitted_speed_kmh
                        if sec.active_speed_cap_kmh is not None:
                            permitted = min(permitted, sec.active_speed_cap_kmh)
                        if action.speed_cap_kmh > permitted + 1e-6:
                            errors.append(
                                (
                                    f"Speed advisory {action.speed_cap_kmh} km/h exceeds section {sec.id} permitted limit {permitted:.1f} km/h",
                                    sec.id,
                                )
                            )
        elif action.action_type == RecoveryActionType.SET_SPEED_ADVISORY:
            errors.append(
                (f"SET_SPEED_ADVISORY action {action.action_id} requires speed_cap_kmh", action.train_id)
            )

        if action.action_type == RecoveryActionType.REASSIGN_PLATFORM and not action.target_platform_id:
            errors.append(
                (f"REASSIGN_PLATFORM action {action.action_id} requires target_platform_id", action.train_id)
            )

    if not errors:
        return [
            InvariantCheck(
                code="ACTION_BOUNDS",
                name="Operational Action Bounds & Speed Limits",
                passed=True,
                message="All holds, departure shifts, and speed advisories lie within permitted bounds.",
            )
        ]
    return [
        InvariantCheck(
            code="ACTION_BOUNDS",
            name="Operational Action Bounds & Speed Limits",
            passed=False,
            message=msg,
            entity_id=eid,
        )
        for msg, eid in errors
    ]


def validate_plan(state: SimulationState, plan: CandidatePlan) -> ValidationResult:
    """Deterministically validate all 8 hard railway safety invariants for a CandidatePlan."""
    checks: list[InvariantCheck] = [_check_state_version(state, plan)]
    checks.extend(_check_timetable_integrity(state, plan))
    checks.extend(_check_infra_available(state, plan))
    checks.extend(_check_platform_compatibility(state, plan))
    checks.extend(_check_platform_exclusion(state, plan))
    checks.extend(_check_block_exclusion(state, plan))
    checks.extend(_check_route_conflicts(state, plan))
    checks.extend(_check_action_bounds(state, plan))

    rejection_reasons = [f"[{c.code}] {c.message}" for c in checks if not c.passed]
    return ValidationResult(
        plan_id=plan.plan_id,
        passed=len(rejection_reasons) == 0,
        validator_version=VALIDATOR_VERSION,
        checks=checks,
        rejection_reasons=rejection_reasons,
        checked_state_version=state.state_version,
    )


def validate_rl_action(state: SimulationState, action_idx: int) -> tuple[bool, str]:
    """Deterministic safety shield validating discrete RL actions before plan conversion/execution."""
    if action_idx not in ACTION_LABELS:
        return False, f"Invalid action index {action_idx}; expected integer in 0..5."

    active_trains = [
        t for t in state.trains.values() if t.status not in (TrainStatus.COMPLETED, TrainStatus.CANCELLED)
    ]

    if action_idx == 0:  # no-op / hold
        return True, "NO_OP/hold baseline action is safe."

    if action_idx == 1:  # prioritize_high_pax
        pax_trains = [t for t in active_trains if t.passenger_load > 0]
        if not pax_trains:
            return False, "No active passenger trains available to prioritize."
        return True, f"{len(pax_trains)} active passenger train(s) eligible for prioritization."

    if action_idx == 2:  # prioritize_express_slack
        express = [t for t in active_trains if t.category.value in ("SHS", "SF", "EXP")]
        if not express:
            return False, "No active express/SHS/SF trains available for slack recovery."
        return True, f"{len(express)} express train(s) eligible for slack recovery."

    if action_idx == 3:  # reroute_relief
        conflict_map = _build_conflict_map(state)
        active_routes = {r for jn in state.junctions.values() for r in jn.active_routes}
        for train in active_trains:
            # Candidate sections eligible for rerouting (current if stationary, or upcoming)
            candidate_indices: list[int] = []
            if (
                train.status in (TrainStatus.SCHEDULED, TrainStatus.HELD, TrainStatus.DWELLING)
                and train.position_km <= 0.01
                and train.route_index < len(train.route_section_ids)
            ):
                candidate_indices.append(train.route_index)
            for offset in (1, 2):
                idx = train.route_index + offset
                if idx < len(train.route_section_ids):
                    candidate_indices.append(idx)
            for idx in candidate_indices:
                old_sec_id = train.route_section_ids[idx]
                alts = find_alternative_sections(state, old_sec_id, train=train, require_unoccupied_entry=True)
                for alt in alts:
                    has_conflict = any(
                        (alt.id, r) in conflict_map
                        for r in active_routes
                        if r not in (alt.id, old_sec_id, train.current_section_id)
                    )
                    if not has_conflict:
                        return True, f"Safe bypass {alt.id} available for train {train.id} replacing {old_sec_id}."
        return False, "No safe available, unoccupied, conflict-free bypass/relief section exists."

    if action_idx == 4:  # headway_pace
        paceable = [
            t
            for t in active_trains
            if t.current_section_id is not None
            and is_section_usable(state, t.current_section_id)[0]
        ]
        if not paceable:
            return False, "No active train on an available track section for safe headway pacing."
        return True, f"{len(paceable)} train(s) eligible for compliant headway pacing advisory."

    # action_idx == 5: cp_sat_repair
    if not active_trains:
        return False, "No active trains available for CP-SAT repair."
    return True, "CP-SAT repair delegates to full constrained optimizer and safety validator."
