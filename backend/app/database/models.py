"""Normalized 27-table SQLAlchemy ORM schema for RailMind (append-only simulation history)."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base


def _utcnow() -> datetime:
    return datetime.now(UTC)


# --- 1. Infrastructure & Topology (8 tables) ---


class StationModel(Base):
    __tablename__ = "stations"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    code: Mapped[str] = mapped_column(String(16), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    lat: Mapped[float] = mapped_column(Float, nullable=False)
    lon: Mapped[float] = mapped_column(Float, nullable=False)
    chainage_km: Mapped[float] = mapped_column(Float, nullable=False)
    elevation_m: Mapped[float] = mapped_column(Float, default=350.0)
    coord_source: Mapped[str] = mapped_column(String(32), default="synthetic_interpolated")
    division: Mapped[str] = mapped_column(String(64), default="Bhopal")
    is_junction: Mapped[bool] = mapped_column(Boolean, default=False)
    data_origin: Mapped[str] = mapped_column(String(64), default="synthetic_research_v1")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class TrackSectionModel(Base):
    __tablename__ = "track_sections"
    __table_args__ = (
        CheckConstraint("length_km > 0", name="ck_track_length_pos"),
        CheckConstraint("permitted_speed_kmh > 0", name="ck_track_speed_pos"),
    )
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    start_station_id: Mapped[str] = mapped_column(ForeignKey("stations.id"), index=True)
    end_station_id: Mapped[str] = mapped_column(ForeignKey("stations.id"), index=True)
    length_km: Mapped[float] = mapped_column(Float, nullable=False)
    direction: Mapped[str] = mapped_column(String(16), nullable=False)
    line_type: Mapped[str] = mapped_column(String(16), default="MAIN")
    permitted_speed_kmh: Mapped[float] = mapped_column(Float, nullable=False)
    capacity: Mapped[int] = mapped_column(Integer, default=1)
    is_ghat: Mapped[bool] = mapped_column(Boolean, default=False)
    electrified: Mapped[bool] = mapped_column(Boolean, default=True)
    available: Mapped[bool] = mapped_column(Boolean, default=True)


class BlockSectionModel(Base):
    __tablename__ = "block_sections"
    __table_args__ = (CheckConstraint("length_km > 0", name="ck_block_length_pos"),)
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    track_section_id: Mapped[str] = mapped_column(ForeignKey("track_sections.id"), index=True)
    sequence_no: Mapped[int] = mapped_column(Integer, nullable=False)
    length_km: Mapped[float] = mapped_column(Float, nullable=False)
    occupied_by_train_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reserved_by_train_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    available: Mapped[bool] = mapped_column(Boolean, default=True)


class JunctionModel(Base):
    __tablename__ = "junctions"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    station_id: Mapped[str] = mapped_column(ForeignKey("stations.id"), index=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    connected_track_ids_json: Mapped[list] = mapped_column(JSON, default=list)
    conflict_pairs_json: Mapped[list] = mapped_column(JSON, default=list)
    available: Mapped[bool] = mapped_column(Boolean, default=True)


class PlatformModel(Base):
    __tablename__ = "platforms"
    __table_args__ = (CheckConstraint("length_m > 0", name="ck_platform_len_pos"),)
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    station_id: Mapped[str] = mapped_column(ForeignKey("stations.id"), index=True)
    number: Mapped[int] = mapped_column(Integer, nullable=False)
    length_m: Mapped[float] = mapped_column(Float, nullable=False)
    compatible_categories_json: Mapped[list] = mapped_column(JSON, default=list)
    occupied_by_train_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reserved_by_train_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    available: Mapped[bool] = mapped_column(Boolean, default=True)


class PointModel(Base):
    __tablename__ = "points"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    junction_id: Mapped[str] = mapped_column(ForeignKey("junctions.id"), index=True)
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    position: Mapped[str] = mapped_column(String(16), default="NORMAL")
    locked: Mapped[bool] = mapped_column(Boolean, default=False)
    available: Mapped[bool] = mapped_column(Boolean, default=True)
    failed: Mapped[bool] = mapped_column(Boolean, default=False)


class TrackCircuitModel(Base):
    __tablename__ = "track_circuits"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    block_section_id: Mapped[str] = mapped_column(ForeignKey("block_sections.id"), index=True)
    status: Mapped[str] = mapped_column(String(16), default="CLEAR")
    last_updated_sec: Mapped[float] = mapped_column(Float, default=0.0)


class SignalModel(Base):
    __tablename__ = "signals"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    block_section_id: Mapped[str] = mapped_column(ForeignKey("block_sections.id"), index=True)
    aspect: Mapped[str] = mapped_column(String(24), default="GREEN")
    route_permitted: Mapped[bool] = mapped_column(Boolean, default=True)
    fault: Mapped[bool] = mapped_column(Boolean, default=False)


# --- 2. Rolling Stock, Timetable & Passengers (6 tables) ---


class TrainProfileModel(Base):
    __tablename__ = "train_profiles"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    category: Mapped[str] = mapped_column(String(16), unique=True, nullable=False)
    max_speed_kmh: Mapped[float] = mapped_column(Float, nullable=False)
    accel_ms2: Mapped[float] = mapped_column(Float, nullable=False)
    decel_ms2: Mapped[float] = mapped_column(Float, nullable=False)
    length_m: Mapped[float] = mapped_column(Float, nullable=False)
    passenger_capacity: Mapped[int] = mapped_column(Integer, nullable=False)
    priority_weight: Mapped[float] = mapped_column(Float, default=1.0)


class TrainModel(Base):
    __tablename__ = "trains"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    service_code: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    profile_id: Mapped[str] = mapped_column(ForeignKey("train_profiles.id"), index=True)
    direction: Mapped[str] = mapped_column(String(16), nullable=False)
    origin_station_id: Mapped[str] = mapped_column(ForeignKey("stations.id"))
    dest_station_id: Mapped[str] = mapped_column(ForeignKey("stations.id"))
    route_section_ids_json: Mapped[list] = mapped_column(JSON, default=list)
    passenger_load: Mapped[int] = mapped_column(Integer, default=0)
    data_origin: Mapped[str] = mapped_column(String(64), default="synthetic_research_v1")


class TrainStopModel(Base):
    __tablename__ = "train_stops"
    __table_args__ = (
        CheckConstraint(
            "scheduled_departure_min >= scheduled_arrival_min",
            name="ck_stop_seq_valid",
        ),
        Index("ix_train_stops_train_seq", "train_id", "stop_sequence"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    train_id: Mapped[str] = mapped_column(ForeignKey("trains.id"), index=True)
    station_id: Mapped[str] = mapped_column(ForeignKey("stations.id"), index=True)
    stop_sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    scheduled_arrival_min: Mapped[float] = mapped_column(Float, nullable=False)
    scheduled_departure_min: Mapped[float] = mapped_column(Float, nullable=False)
    planned_dwell_min: Mapped[float] = mapped_column(Float, default=2.0)
    assigned_platform_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    connection_train_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    connection_window_min: Mapped[float | None] = mapped_column(Float, nullable=True)


class SimulationRunModel(Base):
    __tablename__ = "simulation_runs"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="CREATED", index=True)
    seed: Mapped[int] = mapped_column(Integer, default=42)
    dataset_version: Mapped[str] = mapped_column(String(64), default="bij-synth-v1.0")
    state_version: Mapped[int] = mapped_column(Integer, default=1)
    sim_time_sec: Mapped[float] = mapped_column(Float, default=0.0)
    step_size_sec: Mapped[int] = mapped_column(Integer, default=10)
    speed_multiplier: Mapped[float] = mapped_column(Float, default=1.0)
    active_policy_version: Mapped[str] = mapped_column(String(64), default="deterministic-heuristic-v1")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class TrainPositionModel(Base):
    __tablename__ = "train_positions"
    __table_args__ = (
        CheckConstraint("delay_min >= 0", name="ck_pos_delay_nonneg"),
        Index("ix_train_pos_sim_ver", "simulation_run_id", "state_version"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    simulation_run_id: Mapped[str] = mapped_column(ForeignKey("simulation_runs.id"), index=True)
    train_id: Mapped[str] = mapped_column(ForeignKey("trains.id"), index=True)
    state_version: Mapped[int] = mapped_column(Integer, nullable=False)
    sim_time_sec: Mapped[float] = mapped_column(Float, nullable=False)
    section_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    block_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    position_km: Mapped[float] = mapped_column(Float, default=0.0)
    speed_kmh: Mapped[float] = mapped_column(Float, default=0.0)
    accel_ms2: Mapped[float] = mapped_column(Float, default=0.0)
    delay_min: Mapped[float] = mapped_column(Float, default=0.0)
    status: Mapped[str] = mapped_column(String(24), default="SCHEDULED")


class PassengerProfileModel(Base):
    __tablename__ = "passenger_profiles"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    value_of_time_weight: Mapped[float] = mapped_column(Float, default=1.0)
    connection_sensitivity: Mapped[float] = mapped_column(Float, default=1.0)
    peak_factor: Mapped[float] = mapped_column(Float, default=1.0)


class PassengerDemandModel(Base):
    __tablename__ = "passenger_demand"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    train_id: Mapped[str] = mapped_column(ForeignKey("trains.id"), index=True)
    station_id: Mapped[str] = mapped_column(ForeignKey("stations.id"), index=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey("passenger_profiles.id"), index=True)
    boarding_count: Mapped[int] = mapped_column(Integer, default=0)
    alighting_count: Mapped[int] = mapped_column(Integer, default=0)
    transfer_count: Mapped[int] = mapped_column(Integer, default=0)
    connection_train_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    connection_window_min: Mapped[float] = mapped_column(Float, default=15.0)


# --- 3. Disruptions, Events & Snapshots (3 tables) ---


class DisruptionModel(Base):
    __tablename__ = "disruptions"
    __table_args__ = (
        CheckConstraint("severity >= 1 AND severity <= 5", name="ck_disruption_severity"),
        CheckConstraint("duration_sec > 0", name="ck_disruption_duration_pos"),
    )
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    simulation_run_id: Mapped[str | None] = mapped_column(
        ForeignKey("simulation_runs.id"), index=True, nullable=True
    )
    category: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    disruption_type: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(160), default="")
    severity: Mapped[int] = mapped_column(Integer, nullable=False)
    start_time_sec: Mapped[float] = mapped_column(Float, default=0.0)
    duration_sec: Mapped[float] = mapped_column(Float, nullable=False)
    affected_entities_json: Mapped[list] = mapped_column(JSON, default=list)
    uncertainty: Mapped[float] = mapped_column(Float, default=0.15)
    source_type: Mapped[str] = mapped_column(String(64), default="synthetic_injection")
    assumptions: Mapped[str] = mapped_column(Text, default="")
    recovery_status: Mapped[str] = mapped_column(String(24), default="PENDING")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class SimulationEventModel(Base):
    __tablename__ = "simulation_events"
    __table_args__ = (Index("ix_sim_events_sim_type", "simulation_run_id", "event_type"),)
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    simulation_run_id: Mapped[str] = mapped_column(ForeignKey("simulation_runs.id"), index=True)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_id: Mapped[str] = mapped_column(String(64), nullable=False)
    sim_time_sec: Mapped[float] = mapped_column(Float, default=0.0)
    state_version: Mapped[int] = mapped_column(Integer, default=1)
    source_agent: Mapped[str] = mapped_column(String(64), default="simulation_engine")
    payload_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class SimulationSnapshotModel(Base):
    __tablename__ = "simulation_snapshots"
    __table_args__ = (Index("ix_sim_snap_sim_ver", "simulation_run_id", "state_version"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    simulation_run_id: Mapped[str] = mapped_column(ForeignKey("simulation_runs.id"), index=True)
    state_version: Mapped[int] = mapped_column(Integer, nullable=False)
    sim_time_sec: Mapped[float] = mapped_column(Float, default=0.0)
    snapshot_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    checksum: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


# --- 4. Counterfactual Scenarios, Agents, Audit & Research (10 tables) ---


class ResearchExperimentModel(Base):
    __tablename__ = "research_experiments"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    seed: Mapped[int] = mapped_column(Integer, default=42)
    dataset_version: Mapped[str] = mapped_column(String(64), default="bij-synth-v1.0")
    disruption_spec_json: Mapped[dict] = mapped_column(JSON, default=dict)
    strategies_json: Mapped[list] = mapped_column(JSON, default=list)
    weights_json: Mapped[dict] = mapped_column(JSON, default=dict)
    policy_version: Mapped[str] = mapped_column(String(64), default="deterministic-heuristic-v1")
    status: Mapped[str] = mapped_column(String(24), default="COMPLETED")
    summary_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class ScenarioModel(Base):
    __tablename__ = "scenarios"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    simulation_run_id: Mapped[str] = mapped_column(ForeignKey("simulation_runs.id"), index=True)
    experiment_id: Mapped[str | None] = mapped_column(
        ForeignKey("research_experiments.id"), index=True, nullable=True
    )
    strategy: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    solver_status: Mapped[str] = mapped_column(String(24), default="UNKNOWN")
    base_state_version: Mapped[int] = mapped_column(Integer, default=1)
    seed: Mapped[int] = mapped_column(Integer, default=42)
    result_summary_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class ScenarioMetricModel(Base):
    __tablename__ = "scenario_metrics"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    scenario_id: Mapped[str] = mapped_column(ForeignKey("scenarios.id"), index=True)
    total_delay_min: Mapped[float] = mapped_column(Float, default=0.0)
    passenger_weighted_delay: Mapped[float] = mapped_column(Float, default=0.0)
    missed_connections: Mapped[int] = mapped_column(Integer, default=0)
    infra_conflicts: Mapped[int] = mapped_column(Integer, default=0)
    platform_utilization_pct: Mapped[float] = mapped_column(Float, default=0.0)
    recovery_time_min: Mapped[float] = mapped_column(Float, default=0.0)
    objective_cost: Mapped[float] = mapped_column(Float, default=0.0)
    improvement_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    runtime_ms: Mapped[float] = mapped_column(Float, default=0.0)


class AgentRunModel(Base):
    __tablename__ = "agent_runs"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    simulation_run_id: Mapped[str] = mapped_column(ForeignKey("simulation_runs.id"), index=True)
    trigger_event_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    state_version: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(24), default="COMPLETED")
    duration_ms: Mapped[float] = mapped_column(Float, default=0.0)
    retries: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class AgentLogModel(Base):
    __tablename__ = "agent_logs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    agent_run_id: Mapped[str] = mapped_column(ForeignKey("agent_runs.id"), index=True)
    agent_name: Mapped[str] = mapped_column(String(64), nullable=False)
    agent_index: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    task: Mapped[str] = mapped_column(String(256), default="")
    input_json: Mapped[dict] = mapped_column(JSON, default=dict)
    output_json: Mapped[dict] = mapped_column(JSON, default=dict)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    duration_ms: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class RecoveryActionModel(Base):
    __tablename__ = "recovery_actions"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    simulation_run_id: Mapped[str] = mapped_column(ForeignKey("simulation_runs.id"), index=True)
    agent_run_id: Mapped[str | None] = mapped_column(ForeignKey("agent_runs.id"), nullable=True)
    strategy: Mapped[str] = mapped_column(String(32), nullable=False)
    base_state_version: Mapped[int] = mapped_column(Integer, nullable=False)
    action_type: Mapped[str] = mapped_column(String(64), nullable=False)
    payload_json: Mapped[dict] = mapped_column(JSON, default=dict)
    solver_status: Mapped[str] = mapped_column(String(24), default="UNKNOWN")
    estimated_cost: Mapped[float] = mapped_column(Float, default=0.0)
    executed: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class ValidationModel(Base):
    __tablename__ = "validations"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    recovery_action_id: Mapped[str] = mapped_column(ForeignKey("recovery_actions.id"), index=True)
    passed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    checks_json: Mapped[list] = mapped_column(JSON, default=list)
    rejection_reasons_json: Mapped[list] = mapped_column(JSON, default=list)
    validator_version: Mapped[str] = mapped_column(String(64), default="railmind-safety-v1.0")
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class LearningModelRecord(Base):
    __tablename__ = "learning_models"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    algorithm: Mapped[str] = mapped_column(String(64), nullable=False)
    policy_version: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    dataset_version: Mapped[str] = mapped_column(String(64), default="bij-synth-v1.0")
    seed: Mapped[int] = mapped_column(Integer, default=42)
    hyperparams_json: Mapped[dict] = mapped_column(JSON, default=dict)
    training_episodes: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False)
    artifact_path: Mapped[str | None] = mapped_column(String(256), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class ModelEvaluationRecord(Base):
    __tablename__ = "model_evaluations"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    model_id: Mapped[str] = mapped_column(ForeignKey("learning_models.id"), index=True)
    eval_seed: Mapped[int] = mapped_column(Integer, default=1001)
    eval_episodes: Mapped[int] = mapped_column(Integer, default=10)
    mean_reward: Mapped[float] = mapped_column(Float, default=0.0)
    mean_delay_reduction_pct: Mapped[float] = mapped_column(Float, default=0.0)
    constraint_violations: Mapped[int] = mapped_column(Integer, default=0)
    baseline_comparison_json: Mapped[dict] = mapped_column(JSON, default=dict)
    approved: Mapped[bool] = mapped_column(Boolean, default=False)
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
