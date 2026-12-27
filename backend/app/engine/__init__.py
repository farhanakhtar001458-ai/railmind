"""Deterministic railway digital twin engine modules (excludes constraints/optimizer/prediction)."""

from app.engine.graph import RailwayGraph
from app.engine.infrastructure import (
    apply_disruption,
    apply_maintenance_window,
    clear_disruption,
    clear_maintenance_window,
    detect_junction_conflicts,
    find_free_compatible_platform,
    get_block_circuit,
    get_block_signal,
    get_ordered_blocks,
    is_block_entry_safe,
    occupy_block,
    occupy_platform,
    propagate_section_signals,
    release_block,
    release_platform,
)
from app.engine.occupancy import detect_all_conflicts
from app.engine.passenger import compute_passenger_impact
from app.engine.physics import (
    advance_train,
    clamp_speed,
    step_kinematics,
    stopping_distance_m,
)
from app.engine.propagation import propagate_disruption_impacts
from app.engine.simulator import DigitalTwinSimulator
from app.engine.timetable import (
    check_headway_conflicts,
    compute_train_delay_min,
    detect_dwell_overruns,
    detect_missed_connections,
    schedule_deviation_summary,
)

__all__ = [
    "DigitalTwinSimulator",
    "RailwayGraph",
    "advance_train",
    "apply_disruption",
    "apply_maintenance_window",
    "check_headway_conflicts",
    "clamp_speed",
    "clear_disruption",
    "clear_maintenance_window",
    "compute_passenger_impact",
    "compute_train_delay_min",
    "detect_all_conflicts",
    "detect_dwell_overruns",
    "detect_junction_conflicts",
    "detect_missed_connections",
    "find_free_compatible_platform",
    "get_block_circuit",
    "get_block_signal",
    "get_ordered_blocks",
    "is_block_entry_safe",
    "occupy_block",
    "occupy_platform",
    "propagate_disruption_impacts",
    "propagate_section_signals",
    "release_block",
    "release_platform",
    "schedule_deviation_summary",
    "step_kinematics",
    "stopping_distance_m",
]
