"""Synthetic research dataset package for the WCR Bhopal-Itarsi-Jabalpur corridor."""

from app.data.corridor_bij import (
    CORRIDOR_STATIONS_SPEC,
    TRAIN_PROFILES_SPEC,
    build_corridor_infrastructure,
)
from app.data.generator import PRESET_DISRUPTIONS, build_initial_simulation_state
from app.data.validator import validate_dataset

__all__ = [
    "CORRIDOR_STATIONS_SPEC",
    "PRESET_DISRUPTIONS",
    "TRAIN_PROFILES_SPEC",
    "build_corridor_infrastructure",
    "build_initial_simulation_state",
    "validate_dataset",
]
