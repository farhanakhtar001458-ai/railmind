"""Authoritative versioned SimulationState and Digital Twin entity models."""

from __future__ import annotations

import hashlib
import json
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field, field_validator


class Direction(StrEnum):
    UP = "UP"
    DN = "DN"
    BIDI = "BIDI"
    LOOP = "LOOP"


class LineType(StrEnum):
    MAIN = "MAIN"
    RELIEF = "RELIEF"
    LOOP = "LOOP"


class TrackCircuitStatus(StrEnum):
    CLEAR = "CLEAR"
    OCCUPIED = "OCCUPIED"
    FAILED = "FAILED"


class SignalAspect(StrEnum):
    GREEN = "GREEN"
    DOUBLE_YELLOW = "DOUBLE_YELLOW"
    YELLOW = "YELLOW"
    RED = "RED"


class PointPosition(StrEnum):
    NORMAL = "NORMAL"
    REVERSE = "REVERSE"


class TrainCategory(StrEnum):
    SHS = "SHS"  # Semi-High-Speed (Vande-style archetype)
    SF = "SF"  # Superfast Express
    EXP = "EXP"  # Mail/Express
    PASS = "PASS"  # Regional Passenger
    FRT = "FRT"  # Freight


class TrainStatus(StrEnum):
    SCHEDULED = "SCHEDULED"
    RUNNING = "RUNNING"
    DWELLING = "DWELLING"
    HELD = "HELD"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


class DisruptionCategory(StrEnum):
    OPERATIONAL = "OPERATIONAL"
    INFRASTRUCTURE = "INFRASTRUCTURE"
    EXTERNAL = "EXTERNAL"


class RecoveryStatus(StrEnum):
    PENDING = "PENDING"
    ACTIVE = "ACTIVE"
    MITIGATED = "MITIGATED"
    RESOLVED = "RESOLVED"


class SimulationStatus(StrEnum):
    CREATED = "CREATED"
    RUNNING = "RUNNING"
    PAUSED = "PAUSED"
    COMPLETED = "COMPLETED"


class Station(BaseModel):
    id: str
    code: str
    name: str
    lat: float
    lon: float
    chainage_km: float
    elevation_m: float = 350.0
    coord_source: str = "synthetic_interpolated"
    division: str = "Bhopal"
    is_junction: bool = False
    is_terminal: bool = False
    data_origin: str = "synthetic_research_v1"


class TrackSection(BaseModel):
    id: str
    start_station_id: str
    end_station_id: str
    length_km: float = Field(gt=0)
    direction: Direction
    line_type: LineType = LineType.MAIN
    permitted_speed_kmh: float = Field(gt=0, le=160)
    active_speed_cap_kmh: float | None = Field(default=None, gt=0)
    capacity: int = Field(default=1, ge=1)
    is_ghat: bool = False
    electrified: bool = True
    available: bool = True
    gradient_pct: float = 0.0
    data_origin: str = "synthetic_research_v1"


class BlockSection(BaseModel):
    id: str
    track_section_id: str
    sequence_no: int = Field(ge=0)
    start_offset_km: float = Field(ge=0)
    end_offset_km: float = Field(gt=0)
    length_km: float = Field(gt=0)
    occupied_by_train_id: str | None = None
    reserved_by_train_id: str | None = None
    available: bool = True
    is_abs: bool = True  # Abstract Automatic Block Signalling flag


class TrackCircuit(BaseModel):
    id: str
    block_section_id: str
    status: TrackCircuitStatus = TrackCircuitStatus.CLEAR
    last_updated_sec: float = 0.0
    fault_note: str | None = None


class Signal(BaseModel):
    id: str
    block_section_id: str
    aspect: SignalAspect = SignalAspect.GREEN
    route_permitted: bool = True
    fault: bool = False
    note: str = "Abstract simulation signal — not certified interlocking logic"


class PointSwitch(BaseModel):
    id: str
    junction_id: str
    code: str
    connected_section_ids: list[str]
    position: PointPosition = PointPosition.NORMAL
    locked: bool = False
    available: bool = True
    failed: bool = False


class Junction(BaseModel):
    id: str
    station_id: str
    name: str
    connected_track_ids: list[str]
    conflict_pairs: list[tuple[str, str]] = Field(default_factory=list)
    active_routes: list[str] = Field(default_factory=list)
    available: bool = True


class Platform(BaseModel):
    id: str
    station_id: str
    number: int = Field(ge=1)
    length_m: float = Field(gt=0)
    compatible_categories: list[TrainCategory] = Field(default_factory=list)
    occupied_by_train_id: str | None = None
    reserved_by_train_id: str | None = None
    available: bool = True


class TrainProfile(BaseModel):
    id: str
    category: TrainCategory
    max_speed_kmh: float = Field(gt=0, le=160)
    accel_ms2: float = Field(gt=0, le=2.0)
    decel_ms2: float = Field(gt=0, le=2.0)
    length_m: float = Field(gt=0)
    passenger_capacity: int = Field(ge=0)
    priority_weight: float = Field(gt=0)


class TrainStop(BaseModel):
    stop_sequence: int = Field(ge=0)
    station_id: str
    scheduled_arrival_min: float = Field(ge=0)
    scheduled_departure_min: float = Field(ge=0)
    planned_dwell_min: float = Field(ge=0)
    assigned_platform_id: str | None = None
    actual_arrival_min: float | None = None
    actual_departure_min: float | None = None
    dwell_overrun_min: float = Field(default=0.0, ge=0.0)
    connection_train_id: str | None = None
    connection_window_min: float | None = Field(default=None, ge=0)

    @field_validator("scheduled_departure_min")
    @classmethod
    def check_departure_not_before_arrival(cls, v: float, info: Any) -> float:
        arr = info.data.get("scheduled_arrival_min")
        if arr is not None and v < arr:
            raise ValueError(
                f"scheduled_departure_min ({v}) cannot precede scheduled_arrival_min ({arr})"
            )
        return v


class TrainState(BaseModel):
    id: str
    service_code: str
    name: str
    profile_id: str
    category: TrainCategory
    direction: Direction
    origin_station_id: str
    dest_station_id: str
    route_section_ids: list[str]
    route_index: int = Field(default=0, ge=0)
    current_section_id: str | None = None
    current_block_id: str | None = None
    position_km: float = Field(default=0.0, ge=0.0)  # offset within current track section
    speed_ms: float = Field(default=0.0, ge=0.0)
    target_speed_ms: float = Field(default=0.0, ge=0.0)
    accel_ms2: float = 0.0
    max_speed_ms: float = Field(gt=0)
    braking_ms2: float = Field(gt=0)
    service_accel_ms2: float = Field(gt=0)
    length_m: float = Field(gt=0)
    passenger_capacity: int = Field(ge=0)
    passenger_load: int = Field(ge=0)
    status: TrainStatus = TrainStatus.SCHEDULED
    delay_min: float = Field(default=0.0, ge=0.0)
    dwell_remaining_sec: float = Field(default=0.0, ge=0.0)
    pending_hold_sec: float = Field(default=0.0, ge=0.0)
    current_platform_id: str | None = None
    next_stop_index: int = Field(default=0, ge=0)
    scheduled_start_sec: float = Field(default=0.0, ge=0.0)
    distance_covered_km: float = Field(default=0.0, ge=0.0)
    rerouted: bool = False
    priority_weight: float = 1.0
    stops: list[TrainStop] = Field(default_factory=list)
    data_origin: str = "synthetic_research_v1"

    @field_validator("delay_min")
    @classmethod
    def check_non_negative_delay(cls, v: float) -> float:
        if v < 0:
            raise ValueError("delay_min cannot be negative")
        return v


class PassengerDemandRecord(BaseModel):
    id: str
    train_id: str
    station_id: str
    boarding_count: int = Field(ge=0)
    alighting_count: int = Field(ge=0)
    transfer_count: int = Field(default=0, ge=0)
    connection_train_id: str | None = None
    connection_window_min: float = Field(default=15.0, ge=0)
    value_of_time_weight: float = Field(default=1.0, gt=0)
    data_origin: str = "synthetic_research_v1"


class Disruption(BaseModel):
    id: str
    category: DisruptionCategory
    disruption_type: str
    title: str
    severity: int = Field(ge=1, le=5)
    start_time_sec: float = Field(ge=0)
    duration_sec: float = Field(gt=0)
    affected_entities: list[str]
    speed_cap_kmh: float | None = Field(default=None, gt=0)
    added_delay_min: float = Field(default=0.0, ge=0.0)
    uncertainty: float = Field(default=0.15, ge=0.0, le=1.0)
    source_type: str = "synthetic_injection"
    assumptions: str = "Simulated disruption for research evaluation"
    recovery_status: RecoveryStatus = RecoveryStatus.PENDING


class MaintenanceWindow(BaseModel):
    id: str
    section_id: str
    start_time_sec: float = Field(ge=0)
    duration_sec: float = Field(gt=0)
    description: str
    active: bool = False


class SimulationState(BaseModel):
    """Single source of truth for a running RailMind simulation."""

    simulation_id: str
    name: str
    seed: int = 42
    dataset_version: str = "bij-synth-v1.0"
    state_version: int = Field(default=1, ge=1)
    sim_time_sec: float = Field(default=0.0, ge=0.0)
    step_size_sec: int = Field(default=10, ge=1, le=60)
    status: SimulationStatus = SimulationStatus.CREATED
    speed_multiplier: float = Field(default=1.0, ge=0.25, le=20.0)
    active_policy_version: str = "deterministic-heuristic-v1"
    data_disclaimer: str = (
        "Synthetic research simulation on WCR Bhopal-Itarsi-Jabalpur geography. "
        "Not a live railway feed or certified signalling system."
    )

    stations: dict[str, Station] = Field(default_factory=dict)
    track_sections: dict[str, TrackSection] = Field(default_factory=dict)
    block_sections: dict[str, BlockSection] = Field(default_factory=dict)
    track_circuits: dict[str, TrackCircuit] = Field(default_factory=dict)
    signals: dict[str, Signal] = Field(default_factory=dict)
    junctions: dict[str, Junction] = Field(default_factory=dict)
    points: dict[str, PointSwitch] = Field(default_factory=dict)
    platforms: dict[str, Platform] = Field(default_factory=dict)
    train_profiles: dict[str, TrainProfile] = Field(default_factory=dict)
    trains: dict[str, TrainState] = Field(default_factory=dict)
    passenger_demand: dict[str, PassengerDemandRecord] = Field(default_factory=dict)
    disruptions: dict[str, Disruption] = Field(default_factory=dict)
    maintenance_windows: dict[str, MaintenanceWindow] = Field(default_factory=dict)

    # Audit tracking
    active_conflicts: list[dict[str, Any]] = Field(default_factory=list)
    missed_connections: list[dict[str, Any]] = Field(default_factory=list)
    total_delay_history: list[dict[str, float]] = Field(default_factory=list)

    def bump_version(self) -> int:
        """Increment authoritative state version on mutation."""
        self.state_version += 1
        return self.state_version

    def clone_snapshot(self) -> SimulationState:
        """Produce a deep, isolated clone for counterfactual evaluation or RL training."""
        return self.model_copy(deep=True)

    def compute_checksum(self) -> str:
        """Compute deterministic SHA-256 checksum of simulation state for reproducibility tests."""
        payload = self.model_dump(mode="json")
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]

    def summary_metrics(self) -> dict[str, Any]:
        """Compute live summary KPIs directly from authoritative state."""
        trains = list(self.trains.values())
        running = sum(1 for t in trains if t.status == TrainStatus.RUNNING)
        dwelling = sum(1 for t in trains if t.status == TrainStatus.DWELLING)
        held = sum(1 for t in trains if t.status == TrainStatus.HELD)
        completed = sum(1 for t in trains if t.status == TrainStatus.COMPLETED)
        delayed = sum(1 for t in trains if t.delay_min >= 2.0)
        total_delay = round(sum(t.delay_min for t in trains), 2)
        avg_delay = round(total_delay / len(trains), 2) if trains else 0.0
        pax_weighted_delay = round(
            sum(t.delay_min * max(t.passenger_load, 1) for t in trains) / 1000.0, 2
        )
        occupied_blocks = sum(
            1 for b in self.block_sections.values() if b.occupied_by_train_id is not None
        )
        failed_blocks = sum(1 for b in self.block_sections.values() if not b.available)
        occupied_platforms = sum(
            1 for p in self.platforms.values() if p.occupied_by_train_id is not None
        )
        active_disruptions = sum(
            1
            for d in self.disruptions.values()
            if d.recovery_status in (RecoveryStatus.ACTIVE, RecoveryStatus.PENDING)
            and d.start_time_sec <= self.sim_time_sec <= d.start_time_sec + d.duration_sec
        )
        return {
            "state_version": self.state_version,
            "sim_time_sec": self.sim_time_sec,
            "sim_time_min": round(self.sim_time_sec / 60.0, 2),
            "status": self.status.value,
            "station_count": len(self.stations),
            "section_count": len(self.track_sections),
            "block_count": len(self.block_sections),
            "train_count": len(trains),
            "running_trains": running,
            "dwelling_trains": dwelling,
            "held_trains": held,
            "completed_trains": completed,
            "delayed_trains": delayed,
            "total_delay_min": total_delay,
            "avg_delay_min": avg_delay,
            "passenger_weighted_delay_k_pax_min": pax_weighted_delay,
            "occupied_blocks": occupied_blocks,
            "failed_blocks": failed_blocks,
            "occupied_platforms": occupied_platforms,
            "total_platforms": len(self.platforms),
            "platform_utilization_pct": round(
                (occupied_platforms / len(self.platforms)) * 100.0, 1
            )
            if self.platforms
            else 0.0,
            "active_disruptions": active_disruptions,
            "active_conflicts": len(self.active_conflicts),
            "missed_connections": len(self.missed_connections),
            "checksum": self.compute_checksum(),
        }
