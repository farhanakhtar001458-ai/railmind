"""Comprehensive tests for dataset validation, physics, timetable, occupancy, and determinism."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.core.events import InProcessEventBus
from app.core.state import (
    Disruption,
    DisruptionCategory,
    RecoveryStatus,
    TrainStop,
)
from app.data.generator import build_initial_simulation_state
from app.data.validator import validate_dataset
from app.engine.occupancy import detect_all_conflicts
from app.engine.physics import advance_train, clamp_speed, stopping_distance_m
from app.engine.simulator import DigitalTwinSimulator


def test_corridor_dataset_valid_and_scale(fresh_state):
    errors = validate_dataset(fresh_state)
    assert errors == [], f"Dataset errors: {errors}"
    assert 15 <= len(fresh_state.stations) <= 25
    assert len(fresh_state.track_sections) >= 20
    assert len(fresh_state.block_sections) >= 40
    assert len(fresh_state.trains) >= 10
    total_stops = sum(len(t.stops) for t in fresh_state.trains.values())
    assert total_stops >= 100
    # Verify data provenance labeling
    verified = [s for s in fresh_state.stations.values() if s.coord_source == "verified_public"]
    assert {"BPL", "RKMP", "ET", "JBP"}.issubset({s.code for s in verified})


def test_negative_delay_rejected(fresh_state):
    tr = next(iter(fresh_state.trains.values()))
    payload = tr.model_dump()
    payload["delay_min"] = -5.0
    with pytest.raises(ValidationError):
        type(tr)(**payload)


def test_invalid_timetable_sequence_rejected():
    with pytest.raises(ValidationError):
        TrainStop(
            stop_sequence=1,
            station_id="ET",
            scheduled_arrival_min=50.0,
            scheduled_departure_min=40.0,
            planned_dwell_min=2.0,
        )


def test_physics_speed_clamp_and_movement(fresh_state):
    bus = InProcessEventBus()
    sim = DigitalTwinSimulator(fresh_state, bus)
    sim.start()
    sim.step(n=15)
    for tr in sim.state.trains.values():
        assert tr.speed_ms >= 0.0
        assert tr.speed_ms <= tr.max_speed_ms + 1e-6
        assert tr.delay_min >= 0.0
    moving = [t for t in sim.state.trains.values() if t.distance_covered_km > 0]
    assert len(moving) > 0, "Expected at least one train to advance after 15 steps"


def test_pause_and_resume_preserves_state(fresh_state):
    bus = InProcessEventBus()
    sim = DigitalTwinSimulator(fresh_state, bus)
    sim.start()
    sim.step(n=5)
    sim.pause()
    paused_time = sim.state.sim_time_sec
    paused_checksum = sim.state.compute_checksum()
    assert sim.state.status.value == "PAUSED"
    assert sim.state.sim_time_sec == paused_time
    assert sim.state.compute_checksum() == paused_checksum
    sim.resume()
    sim.step(n=5)
    assert sim.state.sim_time_sec > paused_time


def test_identical_seed_produces_deterministic_checksum():
    s1 = build_initial_simulation_state("sim-det-1", "Det 1", seed=42, step_size_sec=10)
    s2 = build_initial_simulation_state("sim-det-1", "Det 1", seed=42, step_size_sec=10)
    sim1 = DigitalTwinSimulator(s1, InProcessEventBus())
    sim2 = DigitalTwinSimulator(s2, InProcessEventBus())
    sim1.start()
    sim2.start()
    sim1.step(n=20)
    sim2.step(n=20)
    assert sim1.state.compute_checksum() == sim2.state.compute_checksum()


def test_unavailable_section_cannot_be_entered(fresh_state):
    # Pick first train's first route section and mark unavailable
    tr = next(iter(fresh_state.trains.values()))
    tr.scheduled_start_sec = 0.0
    sec_id = tr.route_section_ids[0]
    fresh_state.track_sections[sec_id].available = False
    for b in fresh_state.block_sections.values():
        if b.track_section_id == sec_id:
            b.available = False
    advance_train(fresh_state, tr, dt_sec=10.0)
    # Train must NOT enter unavailable block
    for b in fresh_state.block_sections.values():
        if b.track_section_id == sec_id:
            assert b.occupied_by_train_id != tr.id
    # Direct kinematic guard checks
    assert clamp_speed(50.0, 30.0) == 30.0
    assert clamp_speed(-5.0, 30.0) == 0.0
    assert abs(stopping_distance_m(20.0, 0.5) - 400.0) < 1e-6


def test_disruption_injection_and_occupancy_detection(fresh_state):
    bus = InProcessEventBus()
    sim = DigitalTwinSimulator(fresh_state, bus)
    sec_id = next(iter(fresh_state.track_sections.keys()))
    d = Disruption(
        id="disr-test-1",
        category=DisruptionCategory.INFRASTRUCTURE,
        disruption_type="TRACK_CIRCUIT_FAILURE",
        title="Test TC fault",
        severity=4,
        start_time_sec=0.0,
        duration_sec=1200.0,
        affected_entities=[sec_id],
        recovery_status=RecoveryStatus.ACTIVE,
    )
    sim.inject_disruption(d)
    assert not sim.state.track_sections[sec_id].available
    # Duplicate manual occupancy check
    blk = next(iter(sim.state.block_sections.values()))
    blk.occupied_by_train_id = "TR-FAKE-1"
    # Second train placed in same block triggers conflict detection
    t_ids = list(sim.state.trains.keys())[:2]
    sim.state.trains[t_ids[0]].current_block_id = blk.id
    sim.state.trains[t_ids[1]].current_block_id = blk.id
    conflicts = detect_all_conflicts(sim.state)
    assert any(c.get("type") in ("BLOCK_OVERLAP", "BLOCK_CONFLICT", "DUPLICATE_BLOCK_OCCUPANCY") for c in conflicts)
