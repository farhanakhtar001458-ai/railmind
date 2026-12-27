"""Atomic infrastructure state transitions, abstract 4-aspect signalling, and disruptions."""

from __future__ import annotations

from typing import Any

from app.core.state import (
    BlockSection,
    Disruption,
    MaintenanceWindow,
    RecoveryStatus,
    Signal,
    SignalAspect,
    SimulationState,
    TrackCircuit,
    TrackCircuitStatus,
    TrainStatus,
)


def get_ordered_blocks(state: SimulationState, section_id: str) -> list[BlockSection]:
    """Return block sections for a track section sorted by ascending sequence_no."""
    blocks = [b for b in state.block_sections.values() if b.track_section_id == section_id]
    blocks.sort(key=lambda b: b.sequence_no)
    return blocks


def get_block_circuit(state: SimulationState, block_id: str) -> TrackCircuit | None:
    """Return the TrackCircuit paired 1:1 with a BlockSection."""
    for tc in state.track_circuits.values():
        if tc.block_section_id == block_id:
            return tc
    return None


def get_block_signal(state: SimulationState, block_id: str) -> Signal | None:
    """Return the abstract Signal paired 1:1 with a BlockSection."""
    for sig in state.signals.values():
        if sig.block_section_id == block_id:
            return sig
    return None


def propagate_section_signals(state: SimulationState, section_id: str) -> None:
    """Recompute abstract 4-aspect signal indications along a track section's blocks.

    Fail-safe rules (not certified interlocking logic):
    - RED: block occupied, unavailable, circuit FAILED/OCCUPIED, signal faulted, or section closed.
    - YELLOW: 1 block behind a stop indication.
    - DOUBLE_YELLOW: 2 blocks behind a stop indication.
    - GREEN: otherwise.
    """
    section = state.track_sections.get(section_id)
    if section is None:
        return
    blocks = get_ordered_blocks(state, section_id)
    if not blocks:
        return

    stop_flags: list[bool] = []
    block_sigs: list[Signal | None] = []
    for blk in blocks:
        tc = get_block_circuit(state, blk.id)
        sig = get_block_signal(state, blk.id)
        block_sigs.append(sig)
        is_stop = (
            not section.available
            or not blk.available
            or blk.occupied_by_train_id is not None
            or (tc is not None and tc.status in (TrackCircuitStatus.OCCUPIED, TrackCircuitStatus.FAILED))
            or (sig is not None and sig.fault)
        )
        stop_flags.append(is_stop)

    n = len(blocks)
    for i in range(n):
        sig = block_sigs[i]
        if sig is None:
            continue
        if stop_flags[i]:
            sig.aspect = SignalAspect.RED
            sig.route_permitted = False
        elif i + 1 < n and stop_flags[i + 1]:
            sig.aspect = SignalAspect.YELLOW
            sig.route_permitted = True
        elif i + 2 < n and stop_flags[i + 2]:
            sig.aspect = SignalAspect.DOUBLE_YELLOW
            sig.route_permitted = True
        else:
            sig.aspect = SignalAspect.GREEN
            sig.route_permitted = True


def is_block_entry_safe(state: SimulationState, block_id: str, train_id: str) -> bool:
    """Check whether train_id may safely occupy block_id without violating invariants."""
    blk = state.block_sections.get(block_id)
    if blk is None or not blk.available:
        return False
    sec = state.track_sections.get(blk.track_section_id)
    if sec is None or not sec.available:
        return False
    if blk.occupied_by_train_id not in (None, train_id):
        return False
    if blk.reserved_by_train_id not in (None, train_id):
        return False
    tc = get_block_circuit(state, block_id)
    if tc is not None and tc.status == TrackCircuitStatus.FAILED:
        return False
    sig = get_block_signal(state, block_id)
    return not (sig is not None and sig.fault)


def occupy_block(state: SimulationState, block_id: str, train_id: str) -> bool:
    """Atomically occupy a block section, update its track circuit, and propagate signals."""
    if not is_block_entry_safe(state, block_id, train_id):
        return False
    blk = state.block_sections[block_id]
    blk.occupied_by_train_id = train_id
    blk.reserved_by_train_id = None
    tc = get_block_circuit(state, block_id)
    if tc is not None:
        tc.status = TrackCircuitStatus.OCCUPIED
        tc.last_updated_sec = state.sim_time_sec
    propagate_section_signals(state, blk.track_section_id)
    return True


def release_block(state: SimulationState, block_id: str, train_id: str) -> bool:
    """Release block occupancy/reservation owned by train_id and recompute section signals."""
    blk = state.block_sections.get(block_id)
    if blk is None:
        return False
    changed = False
    if blk.occupied_by_train_id == train_id:
        blk.occupied_by_train_id = None
        changed = True
    if blk.reserved_by_train_id == train_id:
        blk.reserved_by_train_id = None
        changed = True
    if not changed:
        return False

    tc = get_block_circuit(state, block_id)
    if tc is not None and tc.status != TrackCircuitStatus.FAILED:
        tc.status = TrackCircuitStatus.CLEAR if blk.available else TrackCircuitStatus.FAILED
        tc.last_updated_sec = state.sim_time_sec
    propagate_section_signals(state, blk.track_section_id)
    return True


def occupy_platform(state: SimulationState, platform_id: str, train_id: str) -> bool:
    """Atomically occupy a compatible, available station platform."""
    pf = state.platforms.get(platform_id)
    train = state.trains.get(train_id)
    if pf is None or train is None or not pf.available:
        return False
    if train.category not in pf.compatible_categories:
        return False
    if pf.length_m < train.length_m:
        return False
    if pf.occupied_by_train_id not in (None, train_id):
        return False
    if pf.reserved_by_train_id not in (None, train_id):
        return False
    pf.occupied_by_train_id = train_id
    pf.reserved_by_train_id = None
    return True


def release_platform(state: SimulationState, platform_id: str, train_id: str) -> bool:
    """Release platform occupancy/reservation owned by train_id."""
    pf = state.platforms.get(platform_id)
    if pf is None:
        return False
    changed = False
    if pf.occupied_by_train_id == train_id:
        pf.occupied_by_train_id = None
        changed = True
    if pf.reserved_by_train_id == train_id:
        pf.reserved_by_train_id = None
        changed = True
    return changed


def find_free_compatible_platform(
    state: SimulationState,
    station_id: str,
    train_id: str,
    preferred_platform_id: str | None = None,
) -> str | None:
    """Select preferred platform if available & compatible, else lowest-numbered free compatible one."""
    train = state.trains.get(train_id)
    if train is None:
        return None
    if preferred_platform_id:
        pf = state.platforms.get(preferred_platform_id)
        if (
            pf is not None
            and pf.station_id == station_id
            and pf.available
            and train.category in pf.compatible_categories
            and pf.length_m >= train.length_m
            and pf.occupied_by_train_id in (None, train_id)
            and pf.reserved_by_train_id in (None, train_id)
        ):
            return pf.id

    candidates = [
        pf
        for pf in state.platforms.values()
        if pf.station_id == station_id
        and pf.available
        and train.category in pf.compatible_categories
        and pf.length_m >= train.length_m
        and pf.occupied_by_train_id in (None, train_id)
        and pf.reserved_by_train_id in (None, train_id)
    ]
    candidates.sort(key=lambda p: p.number)
    return candidates[0].id if candidates else None


def detect_junction_conflicts(state: SimulationState) -> list[dict[str, Any]]:
    """Detect incompatible simultaneous route usage across junction conflict pairs."""
    section_trains: dict[str, set[str]] = {}
    for tr_id in sorted(state.trains):
        tr = state.trains[tr_id]
        if tr.status in (TrainStatus.RUNNING, TrainStatus.HELD) and tr.current_section_id:
            section_trains.setdefault(tr.current_section_id, set()).add(tr_id)

    conflicts: list[dict[str, Any]] = []
    for j_id in sorted(state.junctions):
        jnc = state.junctions[j_id]
        for sec_a, sec_b in jnc.conflict_pairs:
            trains_a = section_trains.get(sec_a, set())
            trains_b = section_trains.get(sec_b, set())
            if trains_a and trains_b:
                combined = sorted(trains_a | trains_b)
                if len(combined) >= 2:
                    conflicts.append(
                        {
                            "conflict_id": f"JNC-{j_id}-{sec_a}-{sec_b}",
                            "type": "JUNCTION_CONFLICT",
                            "severity": 4,
                            "entity_id": j_id,
                            "train_ids": combined,
                            "description": (
                                f"Junction {j_id} incompatible tracks {sec_a} & {sec_b} "
                                f"simultaneously occupied by {combined}."
                            ),
                        }
                    )
    return conflicts


def _recompute_speed_caps(state: SimulationState) -> None:
    """Recompute active_speed_cap_kmh on all sections from currently active disruptions."""
    caps: dict[str, float] = {}
    for d in state.disruptions.values():
        if d.recovery_status != RecoveryStatus.ACTIVE or d.speed_cap_kmh is None:
            continue
        targets = (
            list(state.track_sections.keys())
            if ("ALL" in d.affected_entities or "CORRIDOR" in d.affected_entities)
            else d.affected_entities
        )
        for eid in targets:
            if eid in state.track_sections:
                caps[eid] = min(caps[eid], d.speed_cap_kmh) if eid in caps else d.speed_cap_kmh
            elif eid in state.block_sections:
                sid = state.block_sections[eid].track_section_id
                caps[sid] = min(caps[sid], d.speed_cap_kmh) if sid in caps else d.speed_cap_kmh

    for sec_id, sec in state.track_sections.items():
        sec.active_speed_cap_kmh = caps.get(sec_id)


def _entity_blocked_by_other(
    state: SimulationState, entity_id: str, exclude_disruption_id: str | None = None,
    exclude_window_id: str | None = None,
) -> bool:
    for d_id, d in state.disruptions.items():
        if d_id == exclude_disruption_id or d.recovery_status != RecoveryStatus.ACTIVE:
            continue
        if d.speed_cap_kmh is not None and d.disruption_type in ("WEATHER_SPEED_CAP", "FOG_SPEED_CAP", "MONSOON_RAIN", "DENSE_FOG"):
            continue
        if entity_id in d.affected_entities:
            return True
    for w_id, w in state.maintenance_windows.items():
        if w_id == exclude_window_id or not w.active:
            continue
        if entity_id == w.section_id:
            return True
        blk = state.block_sections.get(entity_id)
        if blk and blk.track_section_id == w.section_id:
            return True
    return False


def apply_disruption(state: SimulationState, disruption: Disruption) -> list[str]:
    """Apply a disruption's physical/operational effects deterministically onto SimulationState."""
    disruption.recovery_status = RecoveryStatus.ACTIVE
    state.disruptions[disruption.id] = disruption
    modified: list[str] = []
    touched_sections: set[str] = set()

    is_speed_only = disruption.speed_cap_kmh is not None and disruption.disruption_type.upper() in {
        "WEATHER_SPEED_CAP",
        "FOG_SPEED_CAP",
        "MONSOON_RAIN",
        "DENSE_FOG",
        "SPEED_RESTRICTION",
    }

    if is_speed_only:
        targets = (
            sorted(state.track_sections.keys())
            if ("ALL" in disruption.affected_entities or "CORRIDOR" in disruption.affected_entities)
            else disruption.affected_entities
        )
        for eid in targets:
            if eid in state.track_sections:
                modified.append(eid)
        _recompute_speed_caps(state)
        return modified

    for eid in disruption.affected_entities:
        if eid in state.block_sections:
            blk = state.block_sections[eid]
            blk.available = False
            tc = get_block_circuit(state, eid)
            if tc is not None:
                tc.status = TrackCircuitStatus.FAILED
                tc.fault_note = disruption.title
                tc.last_updated_sec = state.sim_time_sec
            sig = get_block_signal(state, eid)
            if sig is not None:
                sig.fault = True
            touched_sections.add(blk.track_section_id)
            modified.append(eid)
        elif eid in state.track_circuits:
            tc = state.track_circuits[eid]
            tc.status = TrackCircuitStatus.FAILED
            tc.fault_note = disruption.title
            tc.last_updated_sec = state.sim_time_sec
            blk = state.block_sections.get(tc.block_section_id)
            if blk is not None:
                blk.available = False
                touched_sections.add(blk.track_section_id)
            modified.append(eid)
        elif eid in state.signals:
            sig = state.signals[eid]
            sig.fault = True
            blk = state.block_sections.get(sig.block_section_id)
            if blk is not None:
                touched_sections.add(blk.track_section_id)
            modified.append(eid)
        elif eid in state.track_sections:
            sec = state.track_sections[eid]
            if disruption.speed_cap_kmh is not None and disruption.category.value == "EXTERNAL":
                modified.append(eid)
            else:
                sec.available = False
                for blk in get_ordered_blocks(state, eid):
                    blk.available = False
                touched_sections.add(eid)
                modified.append(eid)
        elif eid in state.platforms:
            state.platforms[eid].available = False
            modified.append(eid)
        elif eid in state.points:
            pt = state.points[eid]
            pt.available = False
            pt.failed = True
            modified.append(eid)
        elif eid in state.junctions:
            state.junctions[eid].available = False
            modified.append(eid)
        elif eid in state.trains:
            tr = state.trains[eid]
            if disruption.added_delay_min > 0:
                tr.delay_min = round(tr.delay_min + disruption.added_delay_min, 2)
                if tr.status == TrainStatus.DWELLING:
                    tr.dwell_remaining_sec += disruption.added_delay_min * 60.0
                    if tr.next_stop_index > 0:
                        prev_stop = tr.stops[tr.next_stop_index - 1]
                        prev_stop.dwell_overrun_min = round(
                            prev_stop.dwell_overrun_min + disruption.added_delay_min, 2
                        )
                elif tr.status in (TrainStatus.SCHEDULED, TrainStatus.RUNNING, TrainStatus.HELD):
                    tr.pending_hold_sec += disruption.added_delay_min * 60.0
            modified.append(eid)

    if disruption.speed_cap_kmh is not None:
        _recompute_speed_caps(state)

    for sec_id in sorted(touched_sections):
        propagate_section_signals(state, sec_id)

    return modified


def clear_disruption(state: SimulationState, disruption_id: str) -> list[str]:
    """Resolve an active disruption and restore entities not blocked by remaining incidents."""
    disruption = state.disruptions.get(disruption_id)
    if disruption is None:
        return []
    disruption.recovery_status = RecoveryStatus.RESOLVED
    restored: list[str] = []
    touched_sections: set[str] = set()

    for eid in disruption.affected_entities:
        if _entity_blocked_by_other(state, eid, exclude_disruption_id=disruption_id):
            continue
        if eid in state.block_sections:
            blk = state.block_sections[eid]
            blk.available = True
            tc = get_block_circuit(state, eid)
            if tc is not None:
                tc.status = (
                    TrackCircuitStatus.OCCUPIED if blk.occupied_by_train_id else TrackCircuitStatus.CLEAR
                )
                tc.fault_note = None
                tc.last_updated_sec = state.sim_time_sec
            sig = get_block_signal(state, eid)
            if sig is not None:
                sig.fault = False
            touched_sections.add(blk.track_section_id)
            restored.append(eid)
        elif eid in state.track_circuits:
            tc = state.track_circuits[eid]
            blk = state.block_sections.get(tc.block_section_id)
            tc.status = (
                TrackCircuitStatus.OCCUPIED
                if (blk and blk.occupied_by_train_id)
                else TrackCircuitStatus.CLEAR
            )
            tc.fault_note = None
            tc.last_updated_sec = state.sim_time_sec
            if blk is not None:
                blk.available = True
                touched_sections.add(blk.track_section_id)
            restored.append(eid)
        elif eid in state.signals:
            sig = state.signals[eid]
            sig.fault = False
            blk = state.block_sections.get(sig.block_section_id)
            if blk is not None:
                touched_sections.add(blk.track_section_id)
            restored.append(eid)
        elif eid in state.track_sections:
            sec = state.track_sections[eid]
            sec.available = True
            for blk in get_ordered_blocks(state, eid):
                if not _entity_blocked_by_other(state, blk.id, exclude_disruption_id=disruption_id):
                    blk.available = True
            touched_sections.add(eid)
            restored.append(eid)
        elif eid in state.platforms:
            state.platforms[eid].available = True
            restored.append(eid)
        elif eid in state.points:
            pt = state.points[eid]
            pt.available = True
            pt.failed = False
            restored.append(eid)
        elif eid in state.junctions:
            state.junctions[eid].available = True
            restored.append(eid)

    _recompute_speed_caps(state)
    for sec_id in sorted(touched_sections):
        propagate_section_signals(state, sec_id)
    return restored


def apply_maintenance_window(state: SimulationState, window: MaintenanceWindow) -> list[str]:
    """Activate a track section maintenance possession."""
    sec = state.track_sections.get(window.section_id)
    if sec is None:
        return []
    window.active = True
    state.maintenance_windows[window.id] = window
    sec.available = False
    modified = [sec.id]
    for blk in get_ordered_blocks(state, sec.id):
        blk.available = False
        modified.append(blk.id)
    propagate_section_signals(state, sec.id)
    return modified


def clear_maintenance_window(state: SimulationState, window_id: str) -> list[str]:
    """Deactivate a maintenance possession and restore track if no other block applies."""
    window = state.maintenance_windows.get(window_id)
    if window is None:
        return []
    window.active = False
    sec = state.track_sections.get(window.section_id)
    if sec is None:
        return []
    restored: list[str] = []
    if not _entity_blocked_by_other(state, sec.id, exclude_window_id=window_id):
        sec.available = True
        restored.append(sec.id)
    for blk in get_ordered_blocks(state, sec.id):
        if not _entity_blocked_by_other(state, blk.id, exclude_window_id=window_id):
            blk.available = True
            restored.append(blk.id)
    propagate_section_signals(state, sec.id)
    return restored
