"""Gymnasium 1.4.0 RailDispatchEnv with isolated twin snapshots and deterministic safety shield."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, ClassVar

import gymnasium as gym
import numpy as np
from gymnasium import spaces

from app.core.contracts import RecoveryActionType, SolverStatus
from app.core.state import (
    BlockSection,
    Direction,
    Disruption,
    DisruptionCategory,
    Junction,
    LineType,
    Platform,
    RecoveryStatus,
    SimulationState,
    SimulationStatus,
    Station,
    TrackCircuit,
    TrackCircuitStatus,
    TrackSection,
    TrainCategory,
    TrainState,
    TrainStatus,
    TrainStop,
)
from app.engine.constraints import ACTION_LABELS, validate_plan, validate_rl_action
from app.learning.policies import ACTION_DIM, OBS_DIM, policy_action_to_plan


def build_synthetic_rl_state(seed: int = 42) -> SimulationState:
    """Build a self-contained synthetic Bhopal-Itarsi corridor snapshot for isolated RL training/eval."""
    rng = np.random.default_rng(seed)

    stations = {
        "BPL": Station(id="BPL", code="BPL", name="Bhopal Jn", lat=23.267, lon=77.413, chainage_km=0.0, is_junction=True, is_terminal=True),
        "RKMP": Station(id="RKMP", code="RKMP", name="Rani Kamalapati", lat=23.220, lon=77.438, chainage_km=6.2),
        "ET": Station(id="ET", code="ET", name="Itarsi Jn", lat=22.616, lon=77.764, chainage_km=92.0, is_junction=True, is_terminal=True),
        "PPL": Station(id="PPL", code="PPL", name="Pipariya", lat=22.761, lon=78.352, chainage_km=160.0),
    }

    block_main_down = int(rng.random() < 0.55) == 1
    relief_available = int(rng.random() < 0.72) == 1

    track_sections = {
        "SEC_BPL_RKMP_M": TrackSection(
            id="SEC_BPL_RKMP_M",
            start_station_id="BPL",
            end_station_id="RKMP",
            length_km=6.2,
            direction=Direction.DN,
            line_type=LineType.MAIN,
            permitted_speed_kmh=110.0,
            capacity=1,
            available=not block_main_down,
        ),
        "SEC_BPL_RKMP_R": TrackSection(
            id="SEC_BPL_RKMP_R",
            start_station_id="BPL",
            end_station_id="RKMP",
            length_km=7.4,
            direction=Direction.BIDI,
            line_type=LineType.RELIEF,
            permitted_speed_kmh=90.0,
            capacity=1,
            available=relief_available,
        ),
        "SEC_RKMP_ET_M": TrackSection(
            id="SEC_RKMP_ET_M",
            start_station_id="RKMP",
            end_station_id="ET",
            length_km=85.8,
            direction=Direction.DN,
            line_type=LineType.MAIN,
            permitted_speed_kmh=120.0,
            active_speed_cap_kmh=float(rng.choice([65.0, 80.0, 120.0])),
            capacity=1,
            is_ghat=True,
            gradient_pct=1.1,
            available=True,
        ),
        "SEC_ET_PPL_M": TrackSection(
            id="SEC_ET_PPL_M",
            start_station_id="ET",
            end_station_id="PPL",
            length_km=68.0,
            direction=Direction.DN,
            line_type=LineType.MAIN,
            permitted_speed_kmh=110.0,
            capacity=1,
            available=True,
        ),
    }

    block_sections = {
        "BLK_1": BlockSection(id="BLK_1", track_section_id="SEC_BPL_RKMP_M", sequence_no=0, start_offset_km=0.0, end_offset_km=6.2, length_km=6.2, available=not block_main_down),
        "BLK_2": BlockSection(id="BLK_2", track_section_id="SEC_BPL_RKMP_R", sequence_no=0, start_offset_km=0.0, end_offset_km=7.4, length_km=7.4, available=relief_available),
        "BLK_3": BlockSection(id="BLK_3", track_section_id="SEC_RKMP_ET_M", sequence_no=0, start_offset_km=0.0, end_offset_km=42.9, length_km=42.9, occupied_by_train_id="T_EXP", available=True),
        "BLK_4": BlockSection(id="BLK_4", track_section_id="SEC_RKMP_ET_M", sequence_no=1, start_offset_km=42.9, end_offset_km=85.8, length_km=42.9, available=True),
        "BLK_5": BlockSection(id="BLK_5", track_section_id="SEC_ET_PPL_M", sequence_no=0, start_offset_km=0.0, end_offset_km=68.0, length_km=68.0, available=True),
    }

    track_circuits = {
        "TC_1": TrackCircuit(id="TC_1", block_section_id="BLK_1", status=TrackCircuitStatus.FAILED if block_main_down else TrackCircuitStatus.CLEAR),
        "TC_2": TrackCircuit(id="TC_2", block_section_id="BLK_2", status=TrackCircuitStatus.CLEAR if relief_available else TrackCircuitStatus.FAILED),
        "TC_3": TrackCircuit(id="TC_3", block_section_id="BLK_3", status=TrackCircuitStatus.OCCUPIED),
    }

    platforms = {
        "RKMP_P1": Platform(id="RKMP_P1", station_id="RKMP", number=1, length_m=560.0, compatible_categories=[TrainCategory.SHS, TrainCategory.SF, TrainCategory.EXP, TrainCategory.PASS]),
        "RKMP_P2": Platform(id="RKMP_P2", station_id="RKMP", number=2, length_m=560.0, compatible_categories=[TrainCategory.SHS, TrainCategory.SF, TrainCategory.EXP, TrainCategory.PASS]),
        "ET_P1": Platform(id="ET_P1", station_id="ET", number=1, length_m=620.0, compatible_categories=[TrainCategory.SHS, TrainCategory.SF, TrainCategory.EXP, TrainCategory.PASS, TrainCategory.FRT]),
        "ET_P2": Platform(id="ET_P2", station_id="ET", number=2, length_m=580.0, compatible_categories=[TrainCategory.SF, TrainCategory.EXP, TrainCategory.PASS]),
    }

    junctions = {
        "JN_BPL": Junction(id="JN_BPL", station_id="BPL", name="Bhopal South", connected_track_ids=["SEC_BPL_RKMP_M", "SEC_BPL_RKMP_R"]),
        "JN_ET": Junction(id="JN_ET", station_id="ET", name="Itarsi Yard", connected_track_ids=["SEC_RKMP_ET_M", "SEC_ET_PPL_M"]),
    }

    d_shs = float(rng.uniform(4.0, 26.0))
    d_exp = float(rng.uniform(2.0, 18.0))
    d_pass = float(rng.uniform(0.0, 14.0))

    trains = {
        "T_SHS": TrainState(
            id="T_SHS",
            service_code="20171",
            name="RKMP SHS Express",
            profile_id="PROF_SHS",
            category=TrainCategory.SHS,
            direction=Direction.DN,
            origin_station_id="BPL",
            dest_station_id="ET",
            route_section_ids=["SEC_BPL_RKMP_M", "SEC_RKMP_ET_M"],
            route_index=0,
            current_section_id="SEC_BPL_RKMP_M",
            current_block_id="BLK_1",
            position_km=0.0,
            max_speed_ms=36.0,
            braking_ms2=0.8,
            service_accel_ms2=0.6,
            length_m=380.0,
            passenger_capacity=900,
            passenger_load=int(rng.integers(520, 880)),
            status=TrainStatus.HELD if block_main_down else TrainStatus.SCHEDULED,
            delay_min=round(d_shs, 2),
            priority_weight=3.0,
            stops=[
                TrainStop(stop_sequence=0, station_id="BPL", scheduled_arrival_min=0.0, scheduled_departure_min=3.0, planned_dwell_min=3.0),
                TrainStop(stop_sequence=1, station_id="RKMP", scheduled_arrival_min=10.0, scheduled_departure_min=13.0, planned_dwell_min=3.0, assigned_platform_id="RKMP_P1", connection_train_id="T_PASS", connection_window_min=8.0),
                TrainStop(stop_sequence=2, station_id="ET", scheduled_arrival_min=65.0, scheduled_departure_min=70.0, planned_dwell_min=5.0, assigned_platform_id="ET_P1"),
            ],
        ),
        "T_EXP": TrainState(
            id="T_EXP",
            service_code="12155",
            name="Bhopal-Itarsi Express",
            profile_id="PROF_EXP",
            category=TrainCategory.EXP,
            direction=Direction.DN,
            origin_station_id="RKMP",
            dest_station_id="PPL",
            route_section_ids=["SEC_RKMP_ET_M", "SEC_ET_PPL_M"],
            route_index=0,
            current_section_id="SEC_RKMP_ET_M",
            current_block_id="BLK_3",
            position_km=12.0,
            speed_ms=22.0,
            max_speed_ms=30.0,
            braking_ms2=0.6,
            service_accel_ms2=0.45,
            length_m=480.0,
            passenger_capacity=1200,
            passenger_load=int(rng.integers(680, 1150)),
            status=TrainStatus.RUNNING,
            delay_min=round(d_exp, 2),
            priority_weight=2.0,
            stops=[
                TrainStop(stop_sequence=0, station_id="ET", scheduled_arrival_min=58.0, scheduled_departure_min=64.0, planned_dwell_min=6.0, assigned_platform_id="ET_P2"),
                TrainStop(stop_sequence=1, station_id="PPL", scheduled_arrival_min=112.0, scheduled_departure_min=115.0, planned_dwell_min=3.0),
            ],
        ),
        "T_PASS": TrainState(
            id="T_PASS",
            service_code="01661",
            name="Local Passenger",
            profile_id="PROF_PASS",
            category=TrainCategory.PASS,
            direction=Direction.DN,
            origin_station_id="RKMP",
            dest_station_id="ET",
            route_section_ids=["SEC_RKMP_ET_M"],
            route_index=0,
            current_section_id=None,
            position_km=0.0,
            max_speed_ms=24.0,
            braking_ms2=0.55,
            service_accel_ms2=0.4,
            length_m=320.0,
            passenger_capacity=800,
            passenger_load=int(rng.integers(320, 720)),
            status=TrainStatus.SCHEDULED,
            delay_min=round(d_pass, 2),
            scheduled_start_sec=600.0,
            priority_weight=1.0,
            stops=[
                TrainStop(stop_sequence=0, station_id="RKMP", scheduled_arrival_min=16.0, scheduled_departure_min=20.0, planned_dwell_min=4.0, assigned_platform_id="RKMP_P2"),
                TrainStop(stop_sequence=1, station_id="ET", scheduled_arrival_min=95.0, scheduled_departure_min=98.0, planned_dwell_min=3.0, assigned_platform_id="ET_P2"),
            ],
        ),
    }

    disruptions: dict[str, Disruption] = {}
    if block_main_down:
        disruptions["DIS_TC1"] = Disruption(
            id="DIS_TC1",
            category=DisruptionCategory.INFRASTRUCTURE,
            disruption_type="TRACK_CIRCUIT_FAILURE",
            title="Track circuit failure on BPL-RKMP Main",
            severity=int(rng.integers(3, 6)),
            start_time_sec=0.0,
            duration_sec=float(rng.uniform(900.0, 2100.0)),
            affected_entities=["SEC_BPL_RKMP_M", "BLK_1"],
            added_delay_min=float(rng.uniform(8.0, 18.0)),
            recovery_status=RecoveryStatus.ACTIVE,
        )

    return SimulationState(
        simulation_id=f"rl-synth-{seed}",
        name=f"RL Synthetic Scenario {seed}",
        seed=seed,
        status=SimulationStatus.RUNNING,
        sim_time_sec=60.0,
        stations=stations,
        track_sections=track_sections,
        block_sections=block_sections,
        track_circuits=track_circuits,
        junctions=junctions,
        platforms=platforms,
        trains=trains,
        disruptions=disruptions,
    )


def extract_rl_observation(state: SimulationState, step_idx: int, max_steps: int) -> np.ndarray:
    """Compute normalized Box(0, 1, (10,)) observation vector from SimulationState."""
    trains = list(state.trains.values())
    n_trains = max(len(trains), 1)
    delayed_ratio = sum(1 for t in trains if t.delay_min >= 2.0) / n_trains
    avg_delay = sum(t.delay_min for t in trains) / n_trains
    max_delay = max((t.delay_min for t in trains), default=0.0)
    pax_delay = sum(t.delay_min * max(t.passenger_load, 1) for t in trains) / 1000.0
    n_blocks = max(len(state.block_sections), 1)
    failed_infra = sum(1 for b in state.block_sections.values() if not b.available) / n_blocks
    occ_blocks = sum(1 for b in state.block_sections.values() if b.occupied_by_train_id is not None) / n_blocks
    n_plats = max(len(state.platforms), 1)
    plat_util = sum(1 for p in state.platforms.values() if p.occupied_by_train_id is not None) / n_plats
    active_dis = sum(
        1
        for d in state.disruptions.values()
        if d.recovery_status in (RecoveryStatus.ACTIVE, RecoveryStatus.PENDING)
    )
    obs = np.array(
        [
            delayed_ratio,
            avg_delay / 60.0,
            max_delay / 90.0,
            pax_delay / 100.0,
            failed_infra,
            occ_blocks,
            plat_util,
            active_dis / 4.0,
            len(state.missed_connections) / 5.0,
            step_idx / max(max_steps, 1),
        ],
        dtype=np.float32,
    )
    return np.clip(obs, 0.0, 1.0)


class RailDispatchEnv(gym.Env):
    """Isolated Gymnasium environment wrapping cloned RailMind states with safety shielding."""

    metadata: ClassVar[dict[str, list[str]]] = {"render_modes": ["ansi"]}

    def __init__(
        self,
        max_steps: int = 6,
        initial_state_factory: Callable[[int], SimulationState] | None = None,
    ) -> None:
        super().__init__()
        self.max_steps = max_steps
        self._state_factory = initial_state_factory or build_synthetic_rl_state
        self.observation_space = spaces.Box(
            low=0.0, high=1.0, shape=(OBS_DIM,), dtype=np.float32
        )
        self.action_space = spaces.Discrete(ACTION_DIM)
        self._state: SimulationState = self._state_factory(42).clone_snapshot()
        self._step_idx = 0
        self._initial_delay = 0.0
        self._initial_pax_delay = 0.0
        self._episode_seed = 42
        self._shield_blocked_count = 0
        self._executed_violations = 0

    def reset(
        self,
        *,
        seed: int | None = None,
        options: dict[str, Any] | None = None,
    ) -> tuple[np.ndarray, dict[str, Any]]:
        super().reset(seed=seed)
        if seed is not None:
            self._episode_seed = int(seed)
        if options and "initial_state" in options and isinstance(options["initial_state"], SimulationState):
            # Always deep clone to maintain strict RL/production isolation.
            self._state = options["initial_state"].clone_snapshot()
        else:
            self._state = self._state_factory(self._episode_seed).clone_snapshot()
        self._step_idx = 0
        self._shield_blocked_count = 0
        self._executed_violations = 0
        m = self._state.summary_metrics()
        self._initial_delay = float(m["total_delay_min"])
        self._initial_pax_delay = float(m["passenger_weighted_delay_k_pax_min"])
        obs = extract_rl_observation(self._state, self._step_idx, self.max_steps)
        return obs, {
            "seed": self._episode_seed,
            "state_version": self._state.state_version,
            "initial_total_delay_min": self._initial_delay,
            "initial_pax_delay_k": self._initial_pax_delay,
        }

    def step(self, action: int) -> tuple[np.ndarray, float, bool, bool, dict[str, Any]]:
        action_idx = int(action)
        self._step_idx += 1
        before_metrics = self._state.summary_metrics()
        before_delay = float(before_metrics["total_delay_min"])
        before_pax = float(before_metrics["passenger_weighted_delay_k_pax_min"])
        before_missed = int(before_metrics["missed_connections"])

        # Layer 1 deterministic safety shield on discrete action
        shield_ok, shield_msg = validate_rl_action(self._state, action_idx)
        if not shield_ok:
            self._shield_blocked_count += 1
            reward = -5.0 - 0.05
            self._advance_isolated_clock()
            obs = extract_rl_observation(self._state, self._step_idx, self.max_steps)
            done = self._step_idx >= self.max_steps
            return obs, float(reward), done, False, {
                "action_idx": action_idx,
                "action_label": ACTION_LABELS.get(action_idx, "invalid"),
                "shield_blocked": True,
                "shield_reason": shield_msg,
                "executed_violation": False,
                "delay_reduction_min": 0.0,
                "total_delay_min": float(self._state.summary_metrics()["total_delay_min"]),
            }

        # Convert discrete action into CandidatePlan and validate Layer 2 hard invariants
        plan = policy_action_to_plan(self._state, action_idx, policy_version="rl-env-step")
        validation = validate_plan(self._state, plan)
        if not validation.passed or plan.solver_status == SolverStatus.INFEASIBLE:
            self._shield_blocked_count += 1
            reward = -5.0 - 0.05
            self._advance_isolated_clock()
            obs = extract_rl_observation(self._state, self._step_idx, self.max_steps)
            done = self._step_idx >= self.max_steps
            return obs, float(reward), done, False, {
                "action_idx": action_idx,
                "action_label": ACTION_LABELS[action_idx],
                "shield_blocked": True,
                "shield_reason": "; ".join(validation.rejection_reasons) or plan.explanation,
                "executed_violation": False,
                "delay_reduction_min": 0.0,
                "total_delay_min": float(self._state.summary_metrics()["total_delay_min"]),
            }

        # Apply validated plan effects cleanly inside the isolated RL snapshot
        reroutes = 0
        for act in plan.actions:
            train = self._state.trains.get(act.train_id)
            if train is None:
                continue
            if act.action_type == RecoveryActionType.REROUTE_SECTION and act.target_section_id:
                reroutes += 1
                if act.old_section_id in train.route_section_ids:
                    idx = train.route_section_ids.index(act.old_section_id)
                    train.route_section_ids[idx] = act.target_section_id
                    if train.current_section_id == act.old_section_id:
                        train.current_section_id = act.target_section_id
                train.rerouted = True
                # Bypassing a blocked/degraded section yields realistic recovery in RL dynamics
                train.delay_min = max(0.0, train.delay_min - 6.0)
                if train.status == TrainStatus.HELD:
                    train.status = TrainStatus.RUNNING
            elif act.action_type == RecoveryActionType.SET_SPEED_ADVISORY and act.speed_cap_kmh:
                train.target_speed_ms = min(train.max_speed_ms, act.speed_cap_kmh / 3.6)
                train.delay_min = max(0.0, train.delay_min - 1.5)
            elif act.action_type == RecoveryActionType.HOLD_TRAIN and act.hold_sec > 0:
                train.pending_hold_sec += act.hold_sec
                train.delay_min = max(0.0, train.delay_min + min(2.0, act.hold_sec / 600.0))
            elif act.action_type == RecoveryActionType.REASSIGN_PLATFORM and act.target_platform_id:
                for stop in train.stops:
                    if stop.station_id == act.target_station_id:
                        stop.assigned_platform_id = act.target_platform_id
                train.delay_min = max(0.0, train.delay_min - 1.0)
        # Apply proportional optimizer improvement estimate when cp_sat_repair actions succeeded
        if action_idx in (1, 2, 5) and any(a.action_type != RecoveryActionType.NO_OP for a in plan.actions):
            relief_factor = 0.22 if action_idx == 5 else (0.18 if action_idx == 1 else 0.12)
            for train in self._state.trains.values():
                if train.delay_min > 0.5:
                    weight = 1.15 if (action_idx == 1 and train.passenger_load >= 700) else 1.0
                    train.delay_min = max(0.0, round(train.delay_min * (1.0 - relief_factor * weight), 2))
        self._state.bump_version()
        self._advance_isolated_clock()

        after_metrics = self._state.summary_metrics()
        after_delay = float(after_metrics["total_delay_min"])
        after_pax = float(after_metrics["passenger_weighted_delay_k_pax_min"])
        after_missed = int(after_metrics["missed_connections"])

        delta_delay = before_delay - after_delay
        delta_pax = before_pax - after_pax
        delta_missed = before_missed - after_missed

        reward = (
            0.5 * delta_delay
            + 0.4 * delta_pax
            + 2.0 * delta_missed
            - 0.8 * reroutes
            - 0.05
        )
        obs = extract_rl_observation(self._state, self._step_idx, self.max_steps)
        terminated = self._step_idx >= self.max_steps or after_delay <= 0.5
        return obs, float(round(reward, 4)), terminated, False, {
            "action_idx": action_idx,
            "action_label": ACTION_LABELS[action_idx],
            "shield_blocked": False,
            "shield_reason": "OK",
            "executed_violation": False,
            "delay_reduction_min": round(delta_delay, 2),
            "reroutes": reroutes,
            "total_delay_min": after_delay,
            "pax_delay_k": after_pax,
            "state_version": self._state.state_version,
            "shield_blocked_total": self._shield_blocked_count,
            "executed_violations_total": self._executed_violations,
        }

    def _advance_isolated_clock(self) -> None:
        """Advance isolated RL simulation clock and simulate slight congestion drift on unmitigated blocked trains."""
        self._state.sim_time_sec += 180.0
        for train in self._state.trains.values():
            if train.status == TrainStatus.HELD and train.current_section_id:
                sec = self._state.track_sections.get(train.current_section_id)
                if sec is not None and not sec.available:
                    train.delay_min = round(train.delay_min + 2.5, 2)
