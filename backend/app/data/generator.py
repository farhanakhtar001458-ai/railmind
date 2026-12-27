"""Deterministic synthetic timetable, demand, and disruption preset generator for BIJ."""

from __future__ import annotations

import random
from typing import Any

from app.core.state import (
    Direction,
    DisruptionCategory,
    PassengerDemandRecord,
    SimulationState,
    TrainCategory,
    TrainState,
    TrainStatus,
    TrainStop,
)
from app.data.corridor_bij import CORRIDOR_STATIONS_SPEC, build_corridor_infrastructure

_ORDERED_STATIONS = [row[0] for row in CORRIDOR_STATIONS_SPEC]
_STATION_INDEX = {code: idx for idx, code in enumerate(_ORDERED_STATIONS)}

# (train_id, service_code, name, category, direction, origin, dest, start_sec, stop_codes, load_frac)
_TRAIN_SPECS: list[tuple[str, str, str, TrainCategory, Direction, str, str, float, list[str], float]] = [
    (
        "EXP-101", "12181", "Bhopal-Jabalpur Express", TrainCategory.EXP, Direction.UP,
        "BPL", "JBP", 0.0,
        ["BPL", "RKMP", "ODG", "BNI", "ET", "SGP", "PPI", "GAR", "NU", "MML", "JBP"],
        0.84,
    ),
    (
        "SHS-102", "20174", "Jabalpur-Bhopal Vande Shuttle", TrainCategory.SHS, Direction.DN,
        "JBP", "BPL", 0.0,
        ["JBP", "NU", "PPI", "ET", "RKMP", "BPL"],
        0.88,
    ),
    (
        "SF-103", "12192", "Itarsi-Jabalpur Superfast", TrainCategory.SF, Direction.UP,
        "ET", "JBP", 0.0,
        ["ET", "SGP", "PPI", "GAR", "NU", "MML", "JBP"],
        0.82,
    ),
    (
        "PASS-104", "51673", "Bhopal-Itarsi Passenger", TrainCategory.PASS, Direction.UP,
        "BPL", "ET", 60.0,
        ["BPL", "RKMP", "MSO", "MDDP", "ODG", "BKA", "MDG", "BNI", "NDPM", "PRKD", "ET"],
        0.74,
    ),
    (
        "FRT-105", "FRT-DN-01", "Satpura Coal Freight", TrainCategory.FRT, Direction.DN,
        "ET", "BPL", 120.0,
        ["ET", "BKA", "BPL"],
        0.0,
    ),
    (
        "EXP-107", "11271", "Vindhyachal Express", TrainCategory.EXP, Direction.DN,
        "JBP", "BPL", 180.0,
        ["JBP", "MML", "SRID", "NU", "GAR", "PPI", "BGTA", "ET", "NDPM", "RKMP", "BPL"],
        0.79,
    ),
    (
        "SHS-106", "20173", "Bhopal-Jabalpur Vande Shuttle", TrainCategory.SHS, Direction.UP,
        "BPL", "JBP", 240.0,
        ["BPL", "RKMP", "ET", "PPI", "NU", "JBP"],
        0.91,
    ),
    (
        "SF-108", "12061", "Jabalpur-Itarsi Jan Shatabdi", TrainCategory.SF, Direction.DN,
        "JBP", "ET", 300.0,
        ["JBP", "MML", "NU", "GAR", "PPI", "SGP", "ET"],
        0.86,
    ),
    (
        "PASS-109", "51674", "Pipariya-Itarsi Shuttle", TrainCategory.PASS, Direction.DN,
        "PPI", "ET", 360.0,
        ["PPI", "SGP", "BGTA", "ET"],
        0.68,
    ),
    (
        "FRT-110", "FRT-UP-02", "Mandideep Container Freight", TrainCategory.FRT, Direction.UP,
        "BPL", "ET", 480.0,
        ["BPL", "ODG", "ET"],
        0.0,
    ),
    (
        "EXP-111", "11703", "Narmada Valley Express", TrainCategory.EXP, Direction.UP,
        "ET", "JBP", 600.0,
        ["ET", "BGTA", "SGP", "PPI", "BKH", "GAR", "KY", "NU", "JBP"],
        0.76,
    ),
    (
        "PASS-112", "51675", "RKMP-Narsinghpur MEMU", TrainCategory.PASS, Direction.UP,
        "RKMP", "NU", 720.0,
        [
            "RKMP", "MSO", "MDDP", "ODG", "BKA", "MDG", "BNI", "NDPM", "PRKD",
            "ET", "BGTA", "SGP", "PPI", "BKH", "GAR", "KY", "NU",
        ],
        0.72,
    ),
    (
        "SF-113", "12141", "Bhopal-Jabalpur Intercity SF", TrainCategory.SF, Direction.UP,
        "BPL", "JBP", 900.0,
        ["BPL", "RKMP", "NDPM", "ET", "PPI", "GAR", "NU", "MML", "JBP"],
        0.83,
    ),
    (
        "FRT-114", "FRT-DN-03", "Narmada Cement Freight", TrainCategory.FRT, Direction.DN,
        "NU", "ET", 1080.0,
        ["NU", "GAR", "PPI", "ET"],
        0.0,
    ),
    (
        "EXP-115", "11272", "Pipariya-Bhopal Mail", TrainCategory.EXP, Direction.DN,
        "PPI", "BPL", 1320.0,
        ["PPI", "SGP", "ET", "PRKD", "BNI", "ODG", "RKMP", "BPL"],
        0.77,
    ),
    (
        "PASS-116", "51676", "Jabalpur-Pipariya MEMU", TrainCategory.PASS, Direction.DN,
        "JBP", "PPI", 1680.0,
        ["JBP", "MML", "SRID", "NU", "KY", "GAR", "BKH", "PPI"],
        0.66,
    ),
]

# Transfer connection links: (feeder_train_id, station_id, connecting_train_id, window_min)
# All links have positive scheduled slack (6..22 min) so baseline runs cleanly without false misses.
_CONNECTION_LINKS: list[tuple[str, str, str, float]] = [
    ("EXP-101", "RKMP", "SF-113", 18.0),
    ("PASS-112", "RKMP", "SF-113", 11.0),
    ("PASS-104", "ET", "PASS-112", 6.1),
    ("PASS-109", "ET", "EXP-101", 19.4),
    ("SHS-102", "ET", "SF-108", 17.0),
    ("SHS-106", "ET", "EXP-101", 15.1),
    ("EXP-115", "PPI", "SF-103", 21.7),
    ("SF-108", "PPI", "EXP-101", 17.5),
    ("PASS-112", "PPI", "PASS-116", 20.6),
    ("SF-108", "NU", "EXP-107", 12.0),
    ("SHS-102", "NU", "SF-108", 12.0),
]

PRESET_DISRUPTIONS: list[dict[str, Any]] = [
    {
        "id": "PRESET-OPS-DELAY-EXP101",
        "category": DisruptionCategory.OPERATIONAL.value,
        "disruption_type": "EXPRESS_DELAY",
        "title": "EXP-101 Loco Inspection Delay",
        "severity": 3,
        "start_time_sec": 0.0,
        "duration_sec": 1800.0,
        "affected_entities": ["EXP-101"],
        "speed_cap_kmh": None,
        "added_delay_min": 18.0,
        "uncertainty": 0.15,
        "source_type": "synthetic_preset",
        "assumptions": "Unscheduled rolling-stock check introduces 18 min primary hold on EXP-101.",
    },
    {
        "id": "PRESET-OPS-DWELL-SF103",
        "category": DisruptionCategory.OPERATIONAL.value,
        "disruption_type": "DWELL_OVERRUN",
        "title": "SF-103 Boarding Dwell Overrun at Itarsi",
        "severity": 2,
        "start_time_sec": 0.0,
        "duration_sec": 1500.0,
        "affected_entities": ["SF-103"],
        "speed_cap_kmh": None,
        "added_delay_min": 12.0,
        "uncertainty": 0.12,
        "source_type": "synthetic_preset",
        "assumptions": "Peak passenger boarding surge causes +12 min dwell overrun on SF-103.",
    },
    {
        "id": "PRESET-INFRA-MDG-TC-FAIL",
        "category": DisruptionCategory.INFRASTRUCTURE.value,
        "disruption_type": "TRACK_CIRCUIT_FAILURE",
        "title": "Midghat UP Track-Circuit Failure",
        "severity": 5,
        "start_time_sec": 0.0,
        "duration_sec": 1800.0,
        "affected_entities": ["BLK-SEC-BKA-MDG-UP-1", "TC-SEC-BKA-MDG-UP-1"],
        "speed_cap_kmh": None,
        "added_delay_min": 0.0,
        "uncertainty": 0.25,
        "source_type": "synthetic_preset",
        "assumptions": "Fail-safe RED aspect on Midghat ghat block; trains must hold or reroute via BKA-BNI relief.",
    },
    {
        "id": "PRESET-INFRA-ET-PF1-CLOSE",
        "category": DisruptionCategory.INFRASTRUCTURE.value,
        "disruption_type": "PLATFORM_CLOSURE",
        "title": "Itarsi Jn Platform 1 Closure",
        "severity": 4,
        "start_time_sec": 0.0,
        "duration_sec": 2400.0,
        "affected_entities": ["PF-ET-1"],
        "speed_cap_kmh": None,
        "added_delay_min": 0.0,
        "uncertainty": 0.18,
        "source_type": "synthetic_preset",
        "assumptions": "Overhead equipment inspection closes PF-ET-1; arrivals require reassignment to PF 2-7.",
    },
    {
        "id": "PRESET-INFRA-PPI-MAINT",
        "category": DisruptionCategory.INFRASTRUCTURE.value,
        "disruption_type": "MAINTENANCE_BLOCK",
        "title": "Pipariya UP Maintenance Possession",
        "severity": 4,
        "start_time_sec": 0.0,
        "duration_sec": 2700.0,
        "affected_entities": ["SEC-PPI-BKH-UP"],
        "speed_cap_kmh": None,
        "added_delay_min": 0.0,
        "uncertainty": 0.20,
        "source_type": "synthetic_preset",
        "assumptions": "Ballast tamping block closes SEC-PPI-BKH-UP; rerouting uses SEC-PPI-BKH-RLF.",
    },
    {
        "id": "PRESET-EXT-MONSOON-CAP",
        "category": DisruptionCategory.EXTERNAL.value,
        "disruption_type": "WEATHER_SPEED_CAP",
        "title": "Monsoon Rainfall Ghat Speed Restriction",
        "severity": 3,
        "start_time_sec": 0.0,
        "duration_sec": 3600.0,
        "affected_entities": [
            "SEC-BKA-MDG-UP", "SEC-MDG-BNI-UP",
            "SEC-MDG-BKA-DN", "SEC-BNI-MDG-DN",
            "SEC-BKA-BNI-RLF", "SEC-BNI-NDPM-UP", "SEC-NDPM-BNI-DN",
        ],
        "speed_cap_kmh": 55.0,
        "added_delay_min": 0.0,
        "uncertainty": 0.30,
        "source_type": "synthetic_preset",
        "assumptions": "Heavy Vindhya-Narmada rainfall enforces temporary 55 km/h caution order on ghat stretches.",
    },
    {
        "id": "PRESET-EXT-WINTER-FOG",
        "category": DisruptionCategory.EXTERNAL.value,
        "disruption_type": "FOG_SPEED_CAP",
        "title": "Winter Dense Fog Corridor Speed Cap",
        "severity": 4,
        "start_time_sec": 0.0,
        "duration_sec": 3600.0,
        "affected_entities": ["ALL"],
        "speed_cap_kmh": 60.0,
        "added_delay_min": 0.0,
        "uncertainty": 0.35,
        "source_type": "synthetic_preset",
        "assumptions": "Low visibility across BIJ corridor caps all trains at 60 km/h until fog clears.",
    },
]


def _pick_compatible_platform(
    state: SimulationState,
    station_id: str,
    category: TrainCategory,
    length_m: float,
    preferred_offset: int,
) -> str | None:
    candidates = sorted(
        (
            pf
            for pf in state.platforms.values()
            if pf.station_id == station_id
            and category in pf.compatible_categories
            and pf.length_m >= length_m
        ),
        key=lambda p: p.number,
    )
    if not candidates:
        return None
    if category == TrainCategory.FRT:
        return candidates[-1].id
    return candidates[preferred_offset % len(candidates)].id


def _planned_dwell_min(category: TrainCategory, station_id: str, is_origin_or_dest: bool) -> float:
    if is_origin_or_dest:
        return 0.0
    if category == TrainCategory.FRT:
        return 5.0
    if station_id == "ET":
        return 6.0 if category in (TrainCategory.EXP, TrainCategory.SF) else 4.0
    if station_id in ("RKMP", "PPI", "GAR", "NU", "MML"):
        return 2.5 if category == TrainCategory.SHS else 3.0
    return 1.5 if category == TrainCategory.PASS else 2.0


def _estimate_leg_minutes(
    state: SimulationState, route_section_ids: list[str], from_station: str, to_station: str,
    train_max_kmh: float, stops_between: int,
) -> float:
    """Estimate realistic running time between two stations along route_section_ids."""
    total_min = 0.0
    active = False
    for sec_id in route_section_ids:
        sec = state.track_sections[sec_id]
        if sec.start_station_id == from_station:
            active = True
        if active:
            eff_kmh = min(train_max_kmh, sec.permitted_speed_kmh) * 0.84
            total_min += (sec.length_km / max(eff_kmh, 20.0)) * 60.0
            if sec.end_station_id == to_station:
                break
    # Add modest accel/decel overhead per stop
    total_min += max(1.0, 0.7 * (1 + stops_between))
    return round(total_min, 2)


def _build_mainline_route(
    state: SimulationState, orig: str, dest: str, direction: Direction
) -> list[str]:
    start_idx = _STATION_INDEX[orig]
    end_idx = _STATION_INDEX[dest]
    route: list[str] = []
    if direction == Direction.UP and start_idx < end_idx:
        for i in range(start_idx, end_idx):
            sec_id = f"SEC-{_ORDERED_STATIONS[i]}-{_ORDERED_STATIONS[i + 1]}-UP"
            if sec_id in state.track_sections:
                route.append(sec_id)
    elif direction == Direction.DN and start_idx > end_idx:
        for i in range(start_idx, end_idx, -1):
            sec_id = f"SEC-{_ORDERED_STATIONS[i]}-{_ORDERED_STATIONS[i - 1]}-DN"
            if sec_id in state.track_sections:
                route.append(sec_id)
    return route


def build_initial_simulation_state(
    simulation_id: str = "sim-default",
    name: str = "Bhopal-Itarsi-Jabalpur Corridor",
    seed: int = 42,
    step_size_sec: int = 10,
) -> SimulationState:
    """Create a fully populated, deterministic initial SimulationState for the BIJ corridor."""
    rng = random.Random(seed)
    infra = build_corridor_infrastructure()

    state = SimulationState(
        simulation_id=simulation_id,
        name=name,
        seed=seed,
        step_size_sec=step_size_sec,
        stations=infra["stations"],
        track_sections=infra["track_sections"],
        block_sections=infra["block_sections"],
        track_circuits=infra["track_circuits"],
        signals=infra["signals"],
        junctions=infra["junctions"],
        points=infra["points"],
        platforms=infra["platforms"],
        train_profiles=infra["train_profiles"],
    )

    pf_cursor: dict[str, int] = {}

    for tr_id, svc_code, tr_name, cat, direction, orig, dest, start_sec, stop_codes, load_frac in _TRAIN_SPECS:
        prof = state.train_profiles[f"PROF-{cat.value}"]
        route = _build_mainline_route(state, orig, dest, direction)

        # Build cumulative stops timetable
        stops: list[TrainStop] = []
        cursor_min = round(start_sec / 60.0, 2)
        for seq, st_code in enumerate(stop_codes):
            is_end = seq == 0 or seq == len(stop_codes) - 1
            if seq == 0:
                arr_min = cursor_min
                dwell_min = 0.0
                dep_min = cursor_min
            else:
                prev_code = stop_codes[seq - 1]
                leg_min = _estimate_leg_minutes(
                    state, route, prev_code, st_code, prof.max_speed_kmh, stops_between=0
                )
                arr_min = round(cursor_min + leg_min, 2)
                dwell_min = _planned_dwell_min(cat, st_code, is_end)
                dep_min = round(arr_min + dwell_min, 2)
                cursor_min = dep_min

            offset = pf_cursor.get(st_code, 0)
            pf_id = _pick_compatible_platform(state, st_code, cat, prof.length_m, offset)
            pf_cursor[st_code] = offset + 1

            stops.append(
                TrainStop(
                    stop_sequence=seq,
                    station_id=st_code,
                    scheduled_arrival_min=arr_min,
                    scheduled_departure_min=dep_min,
                    planned_dwell_min=dwell_min,
                    assigned_platform_id=pf_id,
                )
            )

        jitter = rng.uniform(-0.04, 0.04) if prof.passenger_capacity > 0 else 0.0
        pax_load = (
            int(max(0, min(prof.passenger_capacity, round(prof.passenger_capacity * (load_frac + jitter)))))
            if prof.passenger_capacity > 0
            else 0
        )

        state.trains[tr_id] = TrainState(
            id=tr_id,
            service_code=svc_code,
            name=tr_name,
            profile_id=prof.id,
            category=cat,
            direction=direction,
            origin_station_id=orig,
            dest_station_id=dest,
            route_section_ids=route,
            route_index=0,
            position_km=0.0,
            speed_ms=0.0,
            target_speed_ms=round(prof.max_speed_kmh / 3.6, 3),
            accel_ms2=0.0,
            max_speed_ms=round(prof.max_speed_kmh / 3.6, 3),
            braking_ms2=prof.decel_ms2,
            service_accel_ms2=prof.accel_ms2,
            length_m=prof.length_m,
            passenger_capacity=prof.passenger_capacity,
            passenger_load=pax_load,
            status=TrainStatus.SCHEDULED,
            delay_min=0.0,
            scheduled_start_sec=start_sec,
            priority_weight=prof.priority_weight,
            stops=stops,
        )

    # Wire deterministic transfer connection links
    for feeder_id, st_id, conn_id, win_min in _CONNECTION_LINKS:
        feeder = state.trains.get(feeder_id)
        if feeder is None or conn_id not in state.trains:
            continue
        for stop in feeder.stops:
            if stop.station_id == st_id:
                stop.connection_train_id = conn_id
                stop.connection_window_min = win_min
                break

    # Populate synthetic PassengerDemandRecords per stop
    for tr_id in sorted(state.trains):
        tr = state.trains[tr_id]
        if tr.passenger_capacity == 0:
            continue
        is_high_priority = tr.category in (TrainCategory.SHS, TrainCategory.SF)
        base_vot = 1.6 if tr.category == TrainCategory.SHS else (1.3 if is_high_priority else 1.0)
        for stop in tr.stops:
            is_origin = stop.stop_sequence == 0
            is_dest = stop.stop_sequence == len(tr.stops) - 1
            is_hub = state.stations[stop.station_id].is_junction
            scale = 2.0 if is_hub else 1.0

            if is_origin:
                boarding = int(max(120, round(tr.passenger_load * rng.uniform(0.55, 0.72))))
                alighting = 0
            elif is_dest:
                boarding = 0
                alighting = int(max(100, round(tr.passenger_load * rng.uniform(0.60, 0.80))))
            else:
                boarding = round(rng.randint(35, 110) * scale)
                alighting = round(rng.randint(30, 95) * scale)

            transfers = 0
            if stop.connection_train_id:
                transfers = round(rng.randint(40, 120) * (1.2 if is_hub else 1.0))

            rec_id = f"PAX-{tr_id}-{stop.station_id}-{stop.stop_sequence}"
            state.passenger_demand[rec_id] = PassengerDemandRecord(
                id=rec_id,
                train_id=tr_id,
                station_id=stop.station_id,
                boarding_count=boarding,
                alighting_count=alighting,
                transfer_count=transfers,
                connection_train_id=stop.connection_train_id,
                connection_window_min=stop.connection_window_min or 15.0,
                value_of_time_weight=round(base_vot * (1.1 if is_hub else 1.0), 2),
            )

    # Seed initial delay history point at t=0
    state.total_delay_history.append(
        {
            "sim_time_sec": 0.0,
            "sim_time_min": 0.0,
            "total_delay_min": 0.0,
            "avg_delay_min": 0.0,
            "delayed_trains": 0.0,
            "active_conflicts": 0.0,
        }
    )

    return state
