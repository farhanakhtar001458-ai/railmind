"""WCR Bhopal-Itarsi-Jabalpur (BIJ) 21-station corridor infrastructure model.

Note: Coordinates for BPL, RKMP, ET, and JBP are verified public reference points;
intermediate station coordinates are linearly interpolated by chainage for research
simulation and tagged ``coord_source="synthetic_interpolated"``.
"""

from __future__ import annotations

from typing import Any

from app.core.state import (
    BlockSection,
    Direction,
    Junction,
    LineType,
    Platform,
    PointPosition,
    PointSwitch,
    Signal,
    SignalAspect,
    Station,
    TrackCircuit,
    TrackCircuitStatus,
    TrackSection,
    TrainCategory,
    TrainProfile,
)

# Verified anchor coordinates: (lat, lon, chainage_km)
_ANCHORS: dict[str, tuple[float, float, float]] = {
    "BPL": (23.2672, 77.4130, 0.0),
    "RKMP": (23.2216, 77.4401, 6.2),
    "ET": (22.6081, 77.7669, 98.2),
    "JBP": (23.1647, 79.9511, 344.0),
}

# (code, name, chainage_km, elevation_m, division, is_junction, is_terminal, platform_count)
CORRIDOR_STATIONS_SPEC: list[tuple[str, str, float, float, str, bool, bool, int]] = [
    ("BPL", "Bhopal Jn", 0.0, 499.0, "Bhopal", True, True, 6),
    ("RKMP", "Rani Kamalapati", 6.2, 495.0, "Bhopal", True, False, 5),
    ("MSO", "Misrod", 14.0, 485.0, "Bhopal", False, False, 2),
    ("MDDP", "Mandideep", 23.5, 470.0, "Bhopal", False, False, 2),
    ("ODG", "Obaidullaganj", 35.0, 455.0, "Bhopal", False, False, 2),
    ("BKA", "Barkhera", 54.5, 465.0, "Bhopal", False, False, 2),
    ("MDG", "Midghat", 64.0, 400.0, "Bhopal", False, False, 2),
    ("BNI", "Budni", 73.5, 318.0, "Bhopal", False, False, 2),
    ("NDPM", "Narmadapuram", 80.5, 312.0, "Bhopal", False, False, 2),
    ("PRKD", "Powarkhera", 90.5, 320.0, "Bhopal", False, False, 2),
    ("ET", "Itarsi Jn", 98.2, 330.0, "Bhopal", True, False, 7),
    ("BGTA", "Bagratawa", 118.0, 338.0, "Jabalpur", False, False, 2),
    ("SGP", "Sohagpur", 147.0, 348.0, "Jabalpur", False, False, 2),
    ("PPI", "Pipariya", 165.0, 352.0, "Jabalpur", True, False, 3),
    ("BKH", "Bankhedi", 184.0, 358.0, "Jabalpur", False, False, 2),
    ("GAR", "Gadarwara", 215.0, 362.0, "Jabalpur", True, False, 3),
    ("KY", "Kareli", 243.0, 368.0, "Jabalpur", False, False, 2),
    ("NU", "Narsinghpur", 260.0, 372.0, "Jabalpur", True, False, 3),
    ("SRID", "Shridham", 291.0, 385.0, "Jabalpur", False, False, 2),
    ("MML", "Madan Mahal", 340.0, 405.0, "Jabalpur", False, False, 3),
    ("JBP", "Jabalpur Jn", 344.0, 411.0, "Jabalpur", True, True, 6),
]

# Segment pairs belonging to the Vindhya-Narmada ghat section
_GHAT_PAIRS: set[frozenset[str]] = {
    frozenset({"BKA", "MDG"}),
    frozenset({"MDG", "BNI"}),
}

# Relief/bypass BIDI corridors: (start_code, end_code, sec_id, length_overhead_km, speed_kmh, is_ghat, gradient_pct)
_RELIEF_SECTIONS: list[tuple[str, str, str, float, float, bool, float]] = [
    ("BKA", "BNI", "SEC-BKA-BNI-RLF", 0.8, 75.0, True, 1.10),
    ("PRKD", "ET", "SEC-PRKD-ET-RLF", 0.4, 90.0, False, 0.10),
    ("ET", "BGTA", "SEC-ET-BGTA-RLF", 0.5, 95.0, False, 0.05),
    ("SGP", "PPI", "SEC-SGP-PPI-RLF", 0.4, 100.0, False, 0.05),
    ("PPI", "BKH", "SEC-PPI-BKH-RLF", 0.4, 100.0, False, 0.05),
    ("KY", "NU", "SEC-KY-NU-RLF", 0.4, 100.0, False, 0.05),
    ("NU", "SRID", "SEC-NU-SRID-RLF", 0.5, 100.0, False, 0.08),
]

TRAIN_PROFILES_SPEC: list[TrainProfile] = [
    TrainProfile(
        id="PROF-SHS",
        category=TrainCategory.SHS,
        max_speed_kmh=145.0,
        accel_ms2=0.85,
        decel_ms2=0.95,
        length_m=430.0,
        passenger_capacity=1128,
        priority_weight=5.0,
    ),
    TrainProfile(
        id="PROF-SF",
        category=TrainCategory.SF,
        max_speed_kmh=130.0,
        accel_ms2=0.55,
        decel_ms2=0.70,
        length_m=540.0,
        passenger_capacity=1450,
        priority_weight=3.8,
    ),
    TrainProfile(
        id="PROF-EXP",
        category=TrainCategory.EXP,
        max_speed_kmh=110.0,
        accel_ms2=0.45,
        decel_ms2=0.65,
        length_m=520.0,
        passenger_capacity=1380,
        priority_weight=2.8,
    ),
    TrainProfile(
        id="PROF-PASS",
        category=TrainCategory.PASS,
        max_speed_kmh=90.0,
        accel_ms2=0.60,
        decel_ms2=0.75,
        length_m=320.0,
        passenger_capacity=1050,
        priority_weight=2.0,
    ),
    TrainProfile(
        id="PROF-FRT",
        category=TrainCategory.FRT,
        max_speed_kmh=75.0,
        accel_ms2=0.22,
        decel_ms2=0.40,
        length_m=580.0,
        passenger_capacity=0,
        priority_weight=1.0,
    ),
]


def _interpolate_coords(code: str, chainage_km: float) -> tuple[float, float, str]:
    if code in _ANCHORS:
        lat, lon, _ = _ANCHORS[code]
        return lat, lon, "verified_public"
    if chainage_km <= _ANCHORS["ET"][2]:
        a_lat, a_lon, a_ch = _ANCHORS["RKMP"]
        b_lat, b_lon, b_ch = _ANCHORS["ET"]
    else:
        a_lat, a_lon, a_ch = _ANCHORS["ET"]
        b_lat, b_lon, b_ch = _ANCHORS["JBP"]
    frac = (chainage_km - a_ch) / (b_ch - a_ch)
    lat = round(a_lat + (b_lat - a_lat) * frac, 5)
    lon = round(a_lon + (b_lon - a_lon) * frac, 5)
    return lat, lon, "synthetic_interpolated"


def _segment_speed_kmh(a: str, b: str, is_ghat: bool) -> float:
    if is_ghat:
        return 85.0
    pair = {a, b}
    if pair == {"BPL", "RKMP"}:
        return 110.0
    if pair == {"MML", "JBP"}:
        return 90.0
    if pair == {"PRKD", "ET"} or pair == {"BNI", "NDPM"}:
        return 120.0
    return 130.0


def _segment_gradient_pct(a_elev: float, b_elev: float, length_km: float, is_ghat: bool, up_dir: bool) -> float:
    if is_ghat:
        return -1.25 if up_dir else 1.25
    raw = ((b_elev - a_elev) / max(length_km * 1000.0, 1.0)) * 100.0
    return round(raw if up_dir else -raw, 3)


def _create_blocks_for_section(
    section: TrackSection,
) -> tuple[list[BlockSection], list[TrackCircuit], list[Signal]]:
    num_blocks = 3 if (section.length_km >= 10.0 or section.is_ghat) else 2
    block_len = section.length_km / num_blocks
    blocks: list[BlockSection] = []
    circuits: list[TrackCircuit] = []
    signals: list[Signal] = []

    cursor = 0.0
    for seq in range(num_blocks):
        end = section.length_km if seq == num_blocks - 1 else round(cursor + block_len, 4)
        length = round(end - cursor, 4)
        blk_id = f"BLK-{section.id}-{seq}"
        blocks.append(
            BlockSection(
                id=blk_id,
                track_section_id=section.id,
                sequence_no=seq,
                start_offset_km=round(cursor, 4),
                end_offset_km=end,
                length_km=length,
                available=True,
                is_abs=True,
            )
        )
        circuits.append(
            TrackCircuit(
                id=f"TC-{section.id}-{seq}",
                block_section_id=blk_id,
                status=TrackCircuitStatus.CLEAR,
                last_updated_sec=0.0,
            )
        )
        signals.append(
            Signal(
                id=f"SIG-{section.id}-{seq}",
                block_section_id=blk_id,
                aspect=SignalAspect.GREEN,
                route_permitted=True,
                fault=False,
            )
        )
        cursor = end
    return blocks, circuits, signals


def build_corridor_infrastructure() -> dict[str, Any]:
    """Construct complete BIJ corridor infrastructure dictionaries keyed by entity ID."""
    stations: dict[str, Station] = {}
    platforms: dict[str, Platform] = {}
    track_sections: dict[str, TrackSection] = {}
    block_sections: dict[str, BlockSection] = {}
    track_circuits: dict[str, TrackCircuit] = {}
    signals: dict[str, Signal] = {}
    junctions: dict[str, Junction] = {}
    points: dict[str, PointSwitch] = {}
    train_profiles: dict[str, TrainProfile] = {p.id: p.model_copy(deep=True) for p in TRAIN_PROFILES_SPEC}

    station_chainage: dict[str, float] = {}
    station_elev: dict[str, float] = {}
    junction_codes: list[str] = []

    for code, name, ch_km, elev_m, division, is_jnc, is_term, pf_count in CORRIDOR_STATIONS_SPEC:
        lat, lon, coord_src = _interpolate_coords(code, ch_km)
        stations[code] = Station(
            id=code,
            code=code,
            name=name,
            lat=lat,
            lon=lon,
            chainage_km=ch_km,
            elevation_m=elev_m,
            coord_source=coord_src,
            division=division,
            is_junction=is_jnc,
            is_terminal=is_term,
        )
        station_chainage[code] = ch_km
        station_elev[code] = elev_m
        if is_jnc:
            junction_codes.append(code)

        for pf_no in range(1, pf_count + 1):
            if pf_count >= 5:
                length_m = 680.0 if pf_no in (1, 2) else (640.0 if pf_no <= 4 else 620.0)
            elif pf_count == 3:
                length_m = 650.0 if pf_no == 1 else (620.0 if pf_no == 2 else 600.0)
            else:
                length_m = 620.0 if pf_no == 1 else 600.0

            compat: list[TrainCategory] = [
                TrainCategory.SF,
                TrainCategory.EXP,
                TrainCategory.PASS,
            ]
            # High-priority SHS compatible on main platforms
            if pf_no <= max(1, min(3, pf_count - 1)) or pf_count == 2:
                compat.insert(0, TrainCategory.SHS)
            # Outer/goods-loop compatible platforms accommodate freight
            if pf_no == pf_count:
                compat.append(TrainCategory.FRT)

            pf_id = f"PF-{code}-{pf_no}"
            platforms[pf_id] = Platform(
                id=pf_id,
                station_id=code,
                number=pf_no,
                length_m=length_m,
                compatible_categories=compat,
            )

    # Adjacent main-line UP & DN sections
    ordered_codes = [row[0] for row in CORRIDOR_STATIONS_SPEC]
    for idx in range(len(ordered_codes) - 1):
        a = ordered_codes[idx]
        b = ordered_codes[idx + 1]
        length_km = round(station_chainage[b] - station_chainage[a], 2)
        is_ghat = frozenset({a, b}) in _GHAT_PAIRS
        spd = _segment_speed_kmh(a, b, is_ghat)

        up_sec = TrackSection(
            id=f"SEC-{a}-{b}-UP",
            start_station_id=a,
            end_station_id=b,
            length_km=length_km,
            direction=Direction.UP,
            line_type=LineType.MAIN,
            permitted_speed_kmh=spd,
            capacity=1,
            is_ghat=is_ghat,
            electrified=True,
            gradient_pct=_segment_gradient_pct(station_elev[a], station_elev[b], length_km, is_ghat, True),
        )
        dn_sec = TrackSection(
            id=f"SEC-{b}-{a}-DN",
            start_station_id=b,
            end_station_id=a,
            length_km=length_km,
            direction=Direction.DN,
            line_type=LineType.MAIN,
            permitted_speed_kmh=spd,
            capacity=1,
            is_ghat=is_ghat,
            electrified=True,
            gradient_pct=_segment_gradient_pct(station_elev[a], station_elev[b], length_km, is_ghat, False),
        )
        for sec in (up_sec, dn_sec):
            track_sections[sec.id] = sec
            blks, tcs, sigs = _create_blocks_for_section(sec)
            for blk in blks:
                block_sections[blk.id] = blk
            for tc in tcs:
                track_circuits[tc.id] = tc
            for sig in sigs:
                signals[sig.id] = sig

    # BIDI relief/bypass sections for rerouting around blocked stretches
    for start_code, end_code, sec_id, overhead_km, spd, is_ghat, grad in _RELIEF_SECTIONS:
        length_km = round(station_chainage[end_code] - station_chainage[start_code] + overhead_km, 2)
        rlf_sec = TrackSection(
            id=sec_id,
            start_station_id=start_code,
            end_station_id=end_code,
            length_km=length_km,
            direction=Direction.BIDI,
            line_type=LineType.RELIEF,
            permitted_speed_kmh=spd,
            capacity=1,
            is_ghat=is_ghat,
            electrified=True,
            gradient_pct=grad,
        )
        track_sections[rlf_sec.id] = rlf_sec
        blks, tcs, sigs = _create_blocks_for_section(rlf_sec)
        for blk in blks:
            block_sections[blk.id] = blk
        for tc in tcs:
            track_circuits[tc.id] = tc
        for sig in sigs:
            signals[sig.id] = sig

    # Junctions and point switches at hubs
    for j_code in junction_codes:
        incident_tracks = sorted(
            sec.id
            for sec in track_sections.values()
            if sec.start_station_id == j_code or sec.end_station_id == j_code
        )
        up_tracks = [t for t in incident_tracks if track_sections[t].direction == Direction.UP]
        dn_tracks = [t for t in incident_tracks if track_sections[t].direction == Direction.DN]
        rlf_tracks = [t for t in incident_tracks if track_sections[t].direction == Direction.BIDI]

        # Conflict pairs represent incompatible throat crossover movements
        # (relief/BIDI turnouts converging across main-line UP/DN tracks at the same throat side)
        conflict_pairs: list[tuple[str, str]] = []
        for r_id in rlf_tracks:
            r_sec = track_sections[r_id]
            r_ends = {r_sec.start_station_id, r_sec.end_station_id}
            for m_id in up_tracks + dn_tracks:
                m_sec = track_sections[m_id]
                m_ends = {m_sec.start_station_id, m_sec.end_station_id}
                # Same throat leg crossover, or multi-station relief loop converging at this hub
                if r_ends == m_ends or (j_code in r_ends and j_code in m_ends):
                    conflict_pairs.append((m_id, r_id))
        # Ensure terminal/hub junctions without relief tracks still record throat crossing pairs
        if not conflict_pairs and up_tracks and dn_tracks:
            conflict_pairs.append((up_tracks[0], dn_tracks[0]))

        # Deduplicate deterministically
        seen_pairs: set[tuple[str, str]] = set()
        dedup_conflicts: list[tuple[str, str]] = []
        for a_id, b_id in conflict_pairs:
            pair = (a_id, b_id) if a_id < b_id else (b_id, a_id)
            if pair[0] != pair[1] and pair not in seen_pairs:
                seen_pairs.add(pair)
                dedup_conflicts.append(pair)

        j_id = f"JNC-{j_code}"
        junctions[j_id] = Junction(
            id=j_id,
            station_id=j_code,
            name=f"{stations[j_code].name} Throat Junction",
            connected_track_ids=incident_tracks,
            conflict_pairs=dedup_conflicts,
        )

        # Create 2-4 deterministic point switches per junction
        chunk_size = 2
        switch_idx = 1
        for i in range(0, len(incident_tracks), chunk_size):
            subset = incident_tracks[i : i + chunk_size]
            if len(subset) == 1 and i > 0:
                subset = incident_tracks[i - 1 : i + 1]
            p_id = f"PNT-{j_code}-{switch_idx:02d}"
            points[p_id] = PointSwitch(
                id=p_id,
                junction_id=j_id,
                code=f"{j_code}-P{switch_idx:02d}",
                connected_section_ids=subset,
                position=PointPosition.NORMAL,
            )
            switch_idx += 1
            if switch_idx > 4:
                break

    return {
        "stations": stations,
        "track_sections": track_sections,
        "block_sections": block_sections,
        "track_circuits": track_circuits,
        "signals": signals,
        "junctions": junctions,
        "points": points,
        "platforms": platforms,
        "train_profiles": train_profiles,
    }
