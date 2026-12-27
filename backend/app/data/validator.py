"""Referential integrity, topology, and domain-bound validation for SimulationState datasets."""

from __future__ import annotations

import networkx as nx

from app.core.state import Direction, SimulationState


def validate_dataset(state: SimulationState) -> list[str]:
    """Validate corridor, interlocking references, timetables, and numeric invariants.

    Returns an empty list when the dataset is clean.
    """
    errors: list[str] = []

    station_count = len(state.stations)
    if not (15 <= station_count <= 25):
        errors.append(f"Station count {station_count} outside expected range [15, 25].")

    # Build undirected connectivity graph across all stations & track sections
    g = nx.Graph()
    for s_id in state.stations:
        g.add_node(s_id)

    for sec_id, sec in state.track_sections.items():
        if sec.length_km <= 0:
            errors.append(f"TrackSection {sec_id} has non-positive length_km={sec.length_km}.")
        if sec.permitted_speed_kmh <= 0:
            errors.append(
                f"TrackSection {sec_id} has non-positive permitted_speed_kmh={sec.permitted_speed_kmh}."
            )
        if sec.active_speed_cap_kmh is not None and sec.active_speed_cap_kmh <= 0:
            errors.append(f"TrackSection {sec_id} has non-positive active_speed_cap_kmh.")
        if sec.start_station_id not in state.stations:
            errors.append(f"TrackSection {sec_id} start_station_id={sec.start_station_id} missing.")
        if sec.end_station_id not in state.stations:
            errors.append(f"TrackSection {sec_id} end_station_id={sec.end_station_id} missing.")
        if sec.start_station_id in state.stations and sec.end_station_id in state.stations:
            g.add_edge(sec.start_station_id, sec.end_station_id, section_id=sec_id)

    if station_count > 0 and not nx.is_connected(g):
        comps = [sorted(c) for c in nx.connected_components(g)]
        errors.append(f"Station graph is disconnected into {len(comps)} components: {comps}.")

    # Block sections, track circuits, and signals 1:1 checks
    blocks_by_section: dict[str, list[str]] = {sid: [] for sid in state.track_sections}
    for blk_id, blk in state.block_sections.items():
        if blk.length_km <= 0 or blk.end_offset_km <= blk.start_offset_km:
            errors.append(f"BlockSection {blk_id} has invalid bounds ({blk.start_offset_km}, {blk.end_offset_km}).")
        if blk.track_section_id not in state.track_sections:
            errors.append(f"BlockSection {blk_id} references unknown track_section_id={blk.track_section_id}.")
        else:
            blocks_by_section[blk.track_section_id].append(blk_id)
        if blk.occupied_by_train_id and blk.occupied_by_train_id not in state.trains:
            errors.append(f"BlockSection {blk_id} occupied by unknown train {blk.occupied_by_train_id}.")
        if blk.reserved_by_train_id and blk.reserved_by_train_id not in state.trains:
            errors.append(f"BlockSection {blk_id} reserved by unknown train {blk.reserved_by_train_id}.")

    for sec_id, blk_ids in blocks_by_section.items():
        if not blk_ids:
            errors.append(f"TrackSection {sec_id} has zero BlockSections.")

    tc_blocks: set[str] = set()
    for tc_id, tc in state.track_circuits.items():
        if tc.block_section_id not in state.block_sections:
            errors.append(f"TrackCircuit {tc_id} references unknown block_section_id={tc.block_section_id}.")
        if tc.block_section_id in tc_blocks:
            errors.append(f"Duplicate TrackCircuit for block_section_id={tc.block_section_id}.")
        tc_blocks.add(tc.block_section_id)

    sig_blocks: set[str] = set()
    for sig_id, sig in state.signals.items():
        if sig.block_section_id not in state.block_sections:
            errors.append(f"Signal {sig_id} references unknown block_section_id={sig.block_section_id}.")
        if sig.block_section_id in sig_blocks:
            errors.append(f"Duplicate Signal for block_section_id={sig.block_section_id}.")
        sig_blocks.add(sig.block_section_id)

    for blk_id in state.block_sections:
        if blk_id not in tc_blocks:
            errors.append(f"BlockSection {blk_id} missing paired TrackCircuit.")
        if blk_id not in sig_blocks:
            errors.append(f"BlockSection {blk_id} missing paired Signal.")

    # Platforms
    for pf_id, pf in state.platforms.items():
        if pf.station_id not in state.stations:
            errors.append(f"Platform {pf_id} references unknown station_id={pf.station_id}.")
        if pf.length_m <= 0:
            errors.append(f"Platform {pf_id} has non-positive length_m={pf.length_m}.")
        if pf.occupied_by_train_id and pf.occupied_by_train_id not in state.trains:
            errors.append(f"Platform {pf_id} occupied by unknown train {pf.occupied_by_train_id}.")
        if pf.reserved_by_train_id and pf.reserved_by_train_id not in state.trains:
            errors.append(f"Platform {pf_id} reserved by unknown train {pf.reserved_by_train_id}.")

    # Junctions and points
    for j_id, jnc in state.junctions.items():
        if jnc.station_id not in state.stations:
            errors.append(f"Junction {j_id} references unknown station_id={jnc.station_id}.")
        for tid in jnc.connected_track_ids:
            if tid not in state.track_sections:
                errors.append(f"Junction {j_id} references unknown track_id={tid}.")
        for a_id, b_id in jnc.conflict_pairs:
            if a_id not in state.track_sections or b_id not in state.track_sections:
                errors.append(f"Junction {j_id} conflict_pair ({a_id}, {b_id}) references unknown track.")

    for p_id, pt in state.points.items():
        if pt.junction_id not in state.junctions:
            errors.append(f"PointSwitch {p_id} references unknown junction_id={pt.junction_id}.")
        for sid in pt.connected_section_ids:
            if sid not in state.track_sections:
                errors.append(f"PointSwitch {p_id} references unknown section_id={sid}.")

    # Train profiles
    for prof_id, prof in state.train_profiles.items():
        if prof.max_speed_kmh <= 0 or prof.length_m <= 0:
            errors.append(f"TrainProfile {prof_id} has non-positive speed or length.")

    # Trains and stops
    for tr_id, tr in state.trains.items():
        if tr.profile_id not in state.train_profiles:
            errors.append(f"Train {tr_id} references unknown profile_id={tr.profile_id}.")
        if tr.origin_station_id not in state.stations:
            errors.append(f"Train {tr_id} references unknown origin_station_id={tr.origin_station_id}.")
        if tr.dest_station_id not in state.stations:
            errors.append(f"Train {tr_id} references unknown dest_station_id={tr.dest_station_id}.")
        if tr.delay_min < 0:
            errors.append(f"Train {tr_id} has negative delay_min={tr.delay_min}.")
        if tr.max_speed_ms <= 0 or tr.length_m <= 0:
            errors.append(f"Train {tr_id} has non-positive max_speed_ms or length_m.")
        if tr.current_section_id and tr.current_section_id not in state.track_sections:
            errors.append(f"Train {tr_id} references unknown current_section_id={tr.current_section_id}.")
        if tr.current_block_id and tr.current_block_id not in state.block_sections:
            errors.append(f"Train {tr_id} references unknown current_block_id={tr.current_block_id}.")
        if tr.current_platform_id and tr.current_platform_id not in state.platforms:
            errors.append(f"Train {tr_id} references unknown current_platform_id={tr.current_platform_id}.")

        # Route contiguity check
        curr_station = tr.origin_station_id
        for sec_id in tr.route_section_ids:
            sec = state.track_sections.get(sec_id)
            if sec is None:
                errors.append(f"Train {tr_id} route references unknown section_id={sec_id}.")
                break
            if sec.direction in (Direction.BIDI, Direction.LOOP):
                if sec.start_station_id == curr_station:
                    curr_station = sec.end_station_id
                elif sec.end_station_id == curr_station:
                    curr_station = sec.start_station_id
                else:
                    errors.append(
                        f"Train {tr_id} route discontinuity at {sec_id} (expected station {curr_station})."
                    )
                    break
            else:
                if sec.start_station_id != curr_station:
                    errors.append(
                        f"Train {tr_id} route discontinuity at {sec_id} "
                        f"(expected start {curr_station}, got {sec.start_station_id})."
                    )
                    break
                curr_station = sec.end_station_id
        else:
            if tr.route_section_ids and curr_station != tr.dest_station_id:
                errors.append(
                    f"Train {tr_id} route ends at {curr_station}, expected dest_station_id={tr.dest_station_id}."
                )

        # Stops order, platform FK/compatibility, and cumulative times
        prev_seq = -1
        prev_dep = -1.0
        for stop in tr.stops:
            if stop.stop_sequence <= prev_seq:
                errors.append(f"Train {tr_id} stop_sequence {stop.stop_sequence} not strictly increasing.")
            prev_seq = stop.stop_sequence
            if stop.station_id not in state.stations:
                errors.append(f"Train {tr_id} stop references unknown station_id={stop.station_id}.")
            if stop.scheduled_arrival_min < prev_dep:
                errors.append(
                    f"Train {tr_id} stop {stop.stop_sequence} arrival ({stop.scheduled_arrival_min}) "
                    f"precedes previous departure ({prev_dep})."
                )
            if stop.scheduled_departure_min < stop.scheduled_arrival_min:
                errors.append(f"Train {tr_id} stop {stop.stop_sequence} departure precedes arrival.")
            prev_dep = stop.scheduled_departure_min
            if stop.dwell_overrun_min < 0:
                errors.append(f"Train {tr_id} stop {stop.stop_sequence} has negative dwell_overrun_min.")
            if stop.assigned_platform_id:
                pf = state.platforms.get(stop.assigned_platform_id)
                if pf is None:
                    errors.append(
                        f"Train {tr_id} stop {stop.stop_sequence} unknown platform {stop.assigned_platform_id}."
                    )
                else:
                    if pf.station_id != stop.station_id:
                        errors.append(
                            f"Train {tr_id} stop {stop.stop_sequence} platform {pf.id} belongs to "
                            f"{pf.station_id}, not {stop.station_id}."
                        )
                    if tr.category not in pf.compatible_categories:
                        errors.append(
                            f"Train {tr_id} ({tr.category.value}) incompatible with platform {pf.id}."
                        )
                    if pf.length_m < tr.length_m:
                        errors.append(
                            f"Train {tr_id} length ({tr.length_m}m) exceeds platform {pf.id} ({pf.length_m}m)."
                        )
            if stop.connection_train_id and stop.connection_train_id not in state.trains:
                errors.append(
                    f"Train {tr_id} stop {stop.stop_sequence} references unknown "
                    f"connection_train_id={stop.connection_train_id}."
                )

    # Passenger demand foreign keys
    for rec_id, rec in state.passenger_demand.items():
        if rec.train_id not in state.trains:
            errors.append(f"PassengerDemandRecord {rec_id} references unknown train_id={rec.train_id}.")
        if rec.station_id not in state.stations:
            errors.append(f"PassengerDemandRecord {rec_id} references unknown station_id={rec.station_id}.")
        if rec.connection_train_id and rec.connection_train_id not in state.trains:
            errors.append(
                f"PassengerDemandRecord {rec_id} references unknown "
                f"connection_train_id={rec.connection_train_id}."
            )

    return errors
