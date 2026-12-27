"""SQLAlchemy persistence helpers (idempotent topology seeding & append-only run history)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.contracts import AgentStepRecord, CandidatePlan, ExecutionOutcome, ValidationResult
from app.core.events import DomainEvent
from app.core.state import Disruption, SimulationState
from app.database.models import (
    AgentLogModel,
    AgentRunModel,
    BlockSectionModel,
    DisruptionModel,
    JunctionModel,
    LearningModelRecord,
    ModelEvaluationRecord,
    PassengerDemandModel,
    PassengerProfileModel,
    PlatformModel,
    PointModel,
    RecoveryActionModel,
    ResearchExperimentModel,
    ScenarioMetricModel,
    ScenarioModel,
    SignalModel,
    SimulationEventModel,
    SimulationRunModel,
    SimulationSnapshotModel,
    StationModel,
    TrackCircuitModel,
    TrackSectionModel,
    TrainModel,
    TrainPositionModel,
    TrainProfileModel,
    TrainStopModel,
    ValidationModel,
)


def seed_infrastructure_idempotent(db: Session, state: SimulationState) -> None:
    """Persist static corridor topology idempotently (safe to run repeatedly)."""
    if not db.get(PassengerProfileModel, "pax-std"):
        db.add(
            PassengerProfileModel(
                id="pax-std",
                name="Regional Intercity Commuter & Express Mix (Synthetic)",
                value_of_time_weight=1.0,
                connection_sensitivity=1.25,
                peak_factor=1.15,
            )
        )
        db.flush()

    for st in state.stations.values():
        if not db.get(StationModel, st.id):
            db.add(
                StationModel(
                    id=st.id,
                    code=st.code,
                    name=st.name,
                    lat=st.lat,
                    lon=st.lon,
                    chainage_km=st.chainage_km,
                    elevation_m=st.elevation_m,
                    coord_source=st.coord_source,
                    division=st.division,
                    is_junction=st.is_junction,
                    data_origin=st.data_origin,
                )
            )
    db.flush()

    for ts in state.track_sections.values():
        if not db.get(TrackSectionModel, ts.id):
            db.add(
                TrackSectionModel(
                    id=ts.id,
                    start_station_id=ts.start_station_id,
                    end_station_id=ts.end_station_id,
                    length_km=ts.length_km,
                    direction=ts.direction.value,
                    line_type=ts.line_type.value,
                    permitted_speed_kmh=ts.permitted_speed_kmh,
                    capacity=ts.capacity,
                    is_ghat=ts.is_ghat,
                    electrified=ts.electrified,
                    available=ts.available,
                )
            )
    db.flush()

    for bs in state.block_sections.values():
        if not db.get(BlockSectionModel, bs.id):
            db.add(
                BlockSectionModel(
                    id=bs.id,
                    track_section_id=bs.track_section_id,
                    sequence_no=bs.sequence_no,
                    length_km=bs.length_km,
                    occupied_by_train_id=bs.occupied_by_train_id,
                    reserved_by_train_id=bs.reserved_by_train_id,
                    available=bs.available,
                )
            )
    db.flush()

    for tc in state.track_circuits.values():
        if not db.get(TrackCircuitModel, tc.id):
            db.add(
                TrackCircuitModel(
                    id=tc.id,
                    block_section_id=tc.block_section_id,
                    status=tc.status.value,
                    last_updated_sec=tc.last_updated_sec,
                )
            )
    for sig in state.signals.values():
        if not db.get(SignalModel, sig.id):
            db.add(
                SignalModel(
                    id=sig.id,
                    block_section_id=sig.block_section_id,
                    aspect=sig.aspect.value,
                    route_permitted=sig.route_permitted,
                    fault=sig.fault,
                )
            )
    for jn in state.junctions.values():
        if not db.get(JunctionModel, jn.id):
            db.add(
                JunctionModel(
                    id=jn.id,
                    station_id=jn.station_id,
                    name=jn.name,
                    connected_track_ids_json=jn.connected_track_ids,
                    conflict_pairs_json=[list(p) for p in jn.conflict_pairs],
                    available=jn.available,
                )
            )
    db.flush()

    for pt in state.points.values():
        if not db.get(PointModel, pt.id):
            db.add(
                PointModel(
                    id=pt.id,
                    junction_id=pt.junction_id,
                    code=pt.code,
                    position=pt.position.value,
                    locked=pt.locked,
                    available=pt.available,
                    failed=pt.failed,
                )
            )
    for pf in state.platforms.values():
        if not db.get(PlatformModel, pf.id):
            db.add(
                PlatformModel(
                    id=pf.id,
                    station_id=pf.station_id,
                    number=pf.number,
                    length_m=pf.length_m,
                    compatible_categories_json=[c.value for c in pf.compatible_categories],
                    occupied_by_train_id=pf.occupied_by_train_id,
                    reserved_by_train_id=pf.reserved_by_train_id,
                    available=pf.available,
                )
            )
    for prof in state.train_profiles.values():
        if not db.get(TrainProfileModel, prof.id):
            db.add(
                TrainProfileModel(
                    id=prof.id,
                    category=prof.category.value,
                    max_speed_kmh=prof.max_speed_kmh,
                    accel_ms2=prof.accel_ms2,
                    decel_ms2=prof.decel_ms2,
                    length_m=prof.length_m,
                    passenger_capacity=prof.passenger_capacity,
                    priority_weight=prof.priority_weight,
                )
            )
    db.flush()

    for tr in state.trains.values():
        if not db.get(TrainModel, tr.id):
            db.add(
                TrainModel(
                    id=tr.id,
                    service_code=tr.service_code,
                    name=tr.name,
                    profile_id=tr.profile_id,
                    direction=tr.direction.value,
                    origin_station_id=tr.origin_station_id,
                    dest_station_id=tr.dest_station_id,
                    route_section_ids_json=tr.route_section_ids,
                    passenger_load=tr.passenger_load,
                    data_origin=tr.data_origin,
                )
            )
            db.flush()
            for stop in tr.stops:
                db.add(
                    TrainStopModel(
                        train_id=tr.id,
                        station_id=stop.station_id,
                        stop_sequence=stop.stop_sequence,
                        scheduled_arrival_min=stop.scheduled_arrival_min,
                        scheduled_departure_min=stop.scheduled_departure_min,
                        planned_dwell_min=stop.planned_dwell_min,
                        assigned_platform_id=stop.assigned_platform_id,
                        connection_train_id=stop.connection_train_id,
                        connection_window_min=stop.connection_window_min,
                    )
                )
    db.flush()

    for pd in state.passenger_demand.values():
        if not db.get(PassengerDemandModel, pd.id):
            db.add(
                PassengerDemandModel(
                    id=pd.id,
                    train_id=pd.train_id,
                    station_id=pd.station_id,
                    profile_id="pax-std",
                    boarding_count=pd.boarding_count,
                    alighting_count=pd.alighting_count,
                    transfer_count=pd.transfer_count,
                    connection_train_id=pd.connection_train_id,
                    connection_window_min=pd.connection_window_min,
                )
            )
    db.commit()


def upsert_simulation_run(db: Session, state: SimulationState) -> SimulationRunModel:
    row = db.get(SimulationRunModel, state.simulation_id)
    if row is None:
        row = SimulationRunModel(
            id=state.simulation_id,
            name=state.name,
            status=state.status.value,
            seed=state.seed,
            dataset_version=state.dataset_version,
            state_version=state.state_version,
            sim_time_sec=state.sim_time_sec,
            step_size_sec=state.step_size_sec,
            speed_multiplier=state.speed_multiplier,
            active_policy_version=state.active_policy_version,
        )
        db.add(row)
    else:
        row.status = state.status.value
        row.state_version = state.state_version
        row.sim_time_sec = state.sim_time_sec
        row.speed_multiplier = state.speed_multiplier
        row.active_policy_version = state.active_policy_version
    db.commit()
    return row


def save_snapshot(db: Session, state: SimulationState) -> SimulationSnapshotModel:
    snap = SimulationSnapshotModel(
        simulation_run_id=state.simulation_id,
        state_version=state.state_version,
        sim_time_sec=state.sim_time_sec,
        snapshot_json=state.model_dump(mode="json"),
        checksum=state.compute_checksum(),
    )
    db.add(snap)
    for tr in state.trains.values():
        db.add(
            TrainPositionModel(
                simulation_run_id=state.simulation_id,
                train_id=tr.id,
                state_version=state.state_version,
                sim_time_sec=state.sim_time_sec,
                section_id=tr.current_section_id,
                block_id=tr.current_block_id,
                position_km=round(tr.position_km, 3),
                speed_kmh=round(tr.speed_ms * 3.6, 2),
                accel_ms2=round(tr.accel_ms2, 3),
                delay_min=round(tr.delay_min, 2),
                status=tr.status.value,
            )
        )
    db.commit()
    return snap


def save_events(db: Session, events: list[DomainEvent]) -> None:
    for ev in events:
        if not db.get(SimulationEventModel, ev.event_id):
            db.add(
                SimulationEventModel(
                    id=ev.event_id,
                    simulation_run_id=ev.simulation_id,
                    event_type=ev.event_type.value,
                    entity_id=ev.entity_id,
                    sim_time_sec=ev.sim_time_sec,
                    state_version=ev.state_version,
                    source_agent=ev.source_agent,
                    payload_json=ev.payload,
                )
            )
    db.commit()


def save_disruption(db: Session, simulation_id: str | None, d: Disruption) -> DisruptionModel:
    row = db.get(DisruptionModel, d.id)
    if row is None:
        row = DisruptionModel(
            id=d.id,
            simulation_run_id=simulation_id,
            category=d.category.value,
            disruption_type=d.disruption_type,
            title=d.title,
            severity=d.severity,
            start_time_sec=d.start_time_sec,
            duration_sec=d.duration_sec,
            affected_entities_json=d.affected_entities,
            uncertainty=d.uncertainty,
            source_type=d.source_type,
            assumptions=d.assumptions,
            recovery_status=d.recovery_status.value,
        )
        db.add(row)
    else:
        row.recovery_status = d.recovery_status.value
    db.commit()
    return row


def save_agent_audit(
    db: Session,
    simulation_id: str,
    state_version: int,
    steps: list[AgentStepRecord],
    duration_ms: float,
    retries: int,
    candidate_plan: CandidatePlan | None,
    validation: ValidationResult | None,
    outcome: ExecutionOutcome | None,
    trigger_event_id: str | None = None,
) -> str:
    agent_run_id = f"arun-{uuid.uuid4().hex[:10]}"
    status = "COMPLETED"
    if outcome and not outcome.executed:
        status = "REJECTED"
    run_row = AgentRunModel(
        id=agent_run_id,
        simulation_run_id=simulation_id,
        trigger_event_id=trigger_event_id,
        state_version=state_version,
        status=status,
        duration_ms=duration_ms,
        retries=retries,
    )
    db.add(run_row)
    db.flush()

    for s in steps:
        db.add(
            AgentLogModel(
                agent_run_id=agent_run_id,
                agent_name=s.agent_name,
                agent_index=s.agent_index,
                status=s.status,
                task=s.task,
                input_json=s.input_summary,
                output_json=s.output_summary,
                error_message=s.error_message,
                duration_ms=s.duration_ms,
            )
        )

    if candidate_plan is not None:
        action_id = candidate_plan.plan_id
        if db.get(RecoveryActionModel, action_id):
            action_id = f"{action_id}-{uuid.uuid4().hex[:6]}"
        db.add(
            RecoveryActionModel(
                id=action_id,
                simulation_run_id=simulation_id,
                agent_run_id=agent_run_id,
                strategy=candidate_plan.strategy,
                base_state_version=candidate_plan.base_state_version,
                action_type=(
                    candidate_plan.actions[0].action_type.value
                    if candidate_plan.actions
                    else "NO_OP"
                ),
                payload_json=candidate_plan.model_dump(mode="json"),
                solver_status=candidate_plan.solver_status.value,
                estimated_cost=candidate_plan.objective_cost,
                executed=bool(outcome.executed) if outcome else False,
            )
        )
        db.flush()
        if validation is not None:
            db.add(
                ValidationModel(
                    recovery_action_id=action_id,
                    passed=validation.passed,
                    checks_json=[c.model_dump(mode="json") for c in validation.checks],
                    rejection_reasons_json=validation.rejection_reasons,
                    validator_version=validation.validator_version,
                )
            )
    db.commit()
    return agent_run_id


def save_experiment_and_scenarios(
    db: Session,
    simulation_id: str,
    name: str,
    description: str,
    seed: int,
    dataset_version: str,
    disruption_spec: dict[str, Any],
    weights: dict[str, float],
    policy_version: str,
    scenario_results: list[dict[str, Any]],
) -> str:
    exp_id = f"exp-{uuid.uuid4().hex[:10]}"
    exp = ResearchExperimentModel(
        id=exp_id,
        name=name,
        description=description,
        seed=seed,
        dataset_version=dataset_version,
        disruption_spec_json=disruption_spec,
        strategies_json=[s["strategy"] for s in scenario_results],
        weights_json=weights,
        policy_version=policy_version,
        status="COMPLETED",
        summary_json={
            "scenarios": scenario_results,
            "completed_at": datetime.now(UTC).isoformat(),
        },
    )
    db.add(exp)
    db.flush()

    for res in scenario_results:
        scen_id = f"scen-{uuid.uuid4().hex[:10]}"
        db.add(
            ScenarioModel(
                id=scen_id,
                simulation_run_id=simulation_id,
                experiment_id=exp_id,
                strategy=res["strategy"],
                solver_status=res["solver_status"],
                base_state_version=res["base_state_version"],
                seed=seed,
                result_summary_json=res,
            )
        )
        db.flush()
        m = res["metrics"]
        db.add(
            ScenarioMetricModel(
                scenario_id=scen_id,
                total_delay_min=m["total_delay_min"],
                passenger_weighted_delay=m["passenger_weighted_delay"],
                missed_connections=m["missed_connections"],
                infra_conflicts=m["infra_conflicts"],
                platform_utilization_pct=m["platform_utilization_pct"],
                recovery_time_min=m["recovery_time_min"],
                objective_cost=m["objective_cost"],
                improvement_pct=m["improvement_pct"],
                runtime_ms=m["runtime_ms"],
            )
        )
    db.commit()
    return exp_id


def save_learning_model(
    db: Session,
    name: str,
    algorithm: str,
    policy_version: str,
    dataset_version: str,
    seed: int,
    hyperparams: dict[str, Any],
    training_episodes: int,
    artifact_path: str | None,
    eval_result: dict[str, Any],
) -> LearningModelRecord:
    existing = db.execute(
        select(LearningModelRecord).where(LearningModelRecord.policy_version == policy_version)
    ).scalar_one_or_none()
    if existing is None:
        existing = LearningModelRecord(
            id=f"mdl-{uuid.uuid4().hex[:10]}",
            name=name,
            algorithm=algorithm,
            policy_version=policy_version,
            dataset_version=dataset_version,
            seed=seed,
            hyperparams_json=hyperparams,
            training_episodes=training_episodes,
            is_active=False,  # Requires explicit approval before becoming active!
            artifact_path=artifact_path,
        )
        db.add(existing)
        db.flush()
    db.add(
        ModelEvaluationRecord(
            model_id=existing.id,
            eval_seed=eval_result.get("eval_seed", 1001),
            eval_episodes=eval_result.get("episodes", 10),
            mean_reward=eval_result.get("mean_reward", 0.0),
            mean_delay_reduction_pct=eval_result.get("mean_delay_reduction_pct", 0.0),
            constraint_violations=eval_result.get("constraint_violations", 0),
            baseline_comparison_json=eval_result,
            approved=False,
        )
    )
    db.commit()
    return existing


def list_recent_agent_runs(db: Session, simulation_id: str, limit: int = 10) -> list[dict[str, Any]]:
    runs = (
        db.execute(
            select(AgentRunModel)
            .where(AgentRunModel.simulation_run_id == simulation_id)
            .order_by(desc(AgentRunModel.created_at))
            .limit(limit)
        )
        .scalars()
        .all()
    )
    output: list[dict[str, Any]] = []
    for r in runs:
        logs = (
            db.execute(
                select(AgentLogModel)
                .where(AgentLogModel.agent_run_id == r.id)
                .order_by(AgentLogModel.agent_index)
            )
            .scalars()
            .all()
        )
        output.append(
            {
                "id": r.id,
                "agent_run_id": r.id,
                "state_version": r.state_version,
                "status": r.status,
                "duration_ms": r.duration_ms,
                "retries": r.retries,
                "created_at": r.created_at.isoformat(),
                "steps": [
                    {
                        "agent_name": lg.agent_name,
                        "agent_index": lg.agent_index,
                        "status": lg.status,
                        "task": lg.task,
                        "input_summary": lg.input_json,
                        "output_summary": lg.output_json,
                        "error_message": lg.error_message,
                        "duration_ms": lg.duration_ms,
                        "timestamp": lg.created_at.isoformat() if lg.created_at else r.created_at.isoformat(),
                    }
                    for lg in logs
                ],
            }
        )
    return output
