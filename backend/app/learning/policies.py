"""Deterministic fallback policy, JSON-serializable linear RL policy, and action-to-plan bridge."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

import numpy as np

from app.core.contracts import (
    AtomicRecoveryAction,
    CandidatePlan,
    RecoveryActionType,
    SolverStatus,
)
from app.core.state import SimulationState, TrainStatus
from app.engine.constraints import (
    ACTION_LABELS,
    find_alternative_sections,
    is_section_usable,
    validate_rl_action,
)
from app.engine.optimizer import optimize_recovery

OBS_DIM = 10
ACTION_DIM = 6


class DispatchPolicy(Protocol):
    policy_version: str
    policy_type: str

    def select_action(
        self,
        obs: np.ndarray,
        state: SimulationState | None = None,
        deterministic: bool = True,
    ) -> int: ...


def _softmax(logits: np.ndarray) -> np.ndarray:
    shifted = logits - np.max(logits)
    exp = np.exp(np.clip(shifted, -30.0, 30.0))
    return exp / np.maximum(np.sum(exp), 1e-12)


class DeterministicFallbackPolicy:
    """Rule-based safe dispatch policy requiring zero training or external weights."""

    policy_version: str = "deterministic-heuristic-v1"
    policy_type: str = "deterministic_fallback"

    def select_action(
        self,
        obs: np.ndarray,
        state: SimulationState | None = None,
        deterministic: bool = True,
    ) -> int:
        # obs: [delayed_ratio, avg_d, max_d, pax_d, failed_infra, occ_block, plat_util, active_dis, missed_conn, step]
        failed_infra = float(obs[4])
        active_dis = float(obs[7])
        pax_delay = float(obs[3])
        avg_delay = float(obs[1])
        occ_block = float(obs[5])

        preference: list[int]
        if failed_infra > 0.05 or active_dis > 0.35:
            preference = [3, 5, 1, 4, 0]
        elif pax_delay > 0.25:
            preference = [1, 5, 3, 2, 4, 0]
        elif avg_delay > 0.15:
            preference = [5, 2, 4, 1, 0]
        elif occ_block > 0.35:
            preference = [4, 2, 0]
        else:
            preference = [0, 4]

        if state is None:
            return preference[0]
        for action_idx in preference:
            ok, _ = validate_rl_action(state, action_idx)
            if ok:
                return action_idx
        return 0


class LinearPolicyAgent:
    """Pure-NumPy linear softmax policy with safe JSON persistence (no unsafe pickle)."""

    def __init__(
        self,
        weights: np.ndarray | None = None,
        bias: np.ndarray | None = None,
        *,
        policy_version: str = "rl-linear-untrained-v0",
        dataset_version: str = "bij-synth-v1.0",
        seed: int = 42,
        training_episodes: int = 0,
        hyperparameters: dict[str, Any] | None = None,
    ) -> None:
        self.policy_type = "linear_softmax_reinforce"
        self.policy_version = policy_version
        self.dataset_version = dataset_version
        self.seed = seed
        self.training_episodes = training_episodes
        self.hyperparameters = dict(hyperparameters or {})
        self.weights = (
            np.asarray(weights, dtype=np.float64).reshape(OBS_DIM, ACTION_DIM)
            if weights is not None
            else np.zeros((OBS_DIM, ACTION_DIM), dtype=np.float64)
        )
        self.bias = (
            np.asarray(bias, dtype=np.float64).reshape(ACTION_DIM)
            if bias is not None
            else np.zeros((ACTION_DIM,), dtype=np.float64)
        )

    def action_probs(
        self, obs: np.ndarray, state: SimulationState | None = None
    ) -> tuple[np.ndarray, np.ndarray]:
        """Compute raw and safety-masked probability vectors over the 6 discrete actions."""
        x = np.asarray(obs, dtype=np.float64).reshape(OBS_DIM)
        logits = x @ self.weights + self.bias
        raw_probs = _softmax(logits)
        if state is None:
            return raw_probs, raw_probs.copy()
        mask = np.array(
            [1.0 if validate_rl_action(state, i)[0] else 0.0 for i in range(ACTION_DIM)],
            dtype=np.float64,
        )
        if mask.sum() <= 0.0:
            mask[0] = 1.0
        masked_logits = np.where(mask > 0.0, logits, -1e9)
        return raw_probs, _softmax(masked_logits)

    def select_action(
        self,
        obs: np.ndarray,
        state: SimulationState | None = None,
        deterministic: bool = True,
        rng: np.random.Generator | None = None,
    ) -> int:
        _, probs = self.action_probs(obs, state=state)
        if deterministic:
            return int(np.argmax(probs))
        generator = rng or np.random.default_rng(self.seed)
        return int(generator.choice(ACTION_DIM, p=probs))

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": "railmind-policy-json-v1.0",
            "saved_at": datetime.now(UTC).isoformat(),
            "policy_type": self.policy_type,
            "policy_version": self.policy_version,
            "dataset_version": self.dataset_version,
            "seed": self.seed,
            "training_episodes": self.training_episodes,
            "hyperparameters": self.hyperparameters,
            "obs_dim": OBS_DIM,
            "action_dim": ACTION_DIM,
            "action_labels": ACTION_LABELS,
            "weights": [[round(float(v), 6) for v in row] for row in self.weights.tolist()],
            "bias": [round(float(v), 6) for v in self.bias.tolist()],
        }

    def save_json(self, path: str | Path) -> Path:
        """Persist weights & provenance metadata strictly as safe JSON."""
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")
        return target

    @classmethod
    def load_json(cls, path: str | Path) -> LinearPolicyAgent:
        """Load policy safely from JSON artifact without executing arbitrary code."""
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        if payload.get("obs_dim") != OBS_DIM or payload.get("action_dim") != ACTION_DIM:
            raise ValueError(
                f"Incompatible policy dimensions: expected ({OBS_DIM}, {ACTION_DIM}), "
                f"got ({payload.get('obs_dim')}, {payload.get('action_dim')})"
            )
        return cls(
            weights=np.asarray(payload["weights"], dtype=np.float64),
            bias=np.asarray(payload["bias"], dtype=np.float64),
            policy_version=str(payload.get("policy_version", "rl-linear-loaded")),
            dataset_version=str(payload.get("dataset_version", "bij-synth-v1.0")),
            seed=int(payload.get("seed", 42)),
            training_episodes=int(payload.get("training_episodes", 0)),
            hyperparameters=dict(payload.get("hyperparameters", {})),
        )


def policy_action_to_plan(
    state: SimulationState,
    action_idx: int,
    policy_version: str = "rl-policy",
) -> CandidatePlan:
    """Translate a discrete RL action into a CandidatePlan (still requires validate_plan!)."""
    active_trains = [
        t for t in state.trains.values() if t.status not in (TrainStatus.COMPLETED, TrainStatus.CANCELLED)
    ]
    base_plan = optimize_recovery(state, strategy="baseline")
    base_delay = base_plan.estimated_delay_min
    base_pax = base_plan.estimated_pax_weighted_delay
    base_missed = base_plan.estimated_missed_connections

    if action_idx == 0 or not active_trains:
        return CandidatePlan(
            strategy="rl",
            base_state_version=state.state_version,
            solver_status=SolverStatus.FEASIBLE,
            actions=(
                [
                    AtomicRecoveryAction(
                        action_type=RecoveryActionType.NO_OP,
                        train_id=active_trains[0].id,
                        rationale=f"RL action 0 ({ACTION_LABELS[0]}): hold current plan.",
                    )
                ]
                if active_trains
                else []
            ),
            objective_cost=base_plan.objective_cost,
            estimated_delay_min=base_delay,
            estimated_pax_weighted_delay=base_pax,
            estimated_missed_connections=base_missed,
            estimated_recovery_time_min=base_plan.estimated_recovery_time_min,
            uncertainty=0.2,
            weights_used=base_plan.weights_used,
            explanation=f"RL policy ({policy_version}) selected {ACTION_LABELS[0]}.",
            proposed_by=policy_version,
        )

    if action_idx == 1:
        # Prioritize highest passenger-weighted delay using CP-SAT with elevated pax weight
        plan = optimize_recovery(
            state,
            strategy="optimized",
            weights={"w_delay": 0.8, "w_pax": 2.4, "w_conflict": 14.0, "w_reroute": 4.0},
            time_limit_sec=0.8,
        )
        plan.strategy = "rl"
        plan.proposed_by = policy_version
        plan.explanation = f"RL ({ACTION_LABELS[1]}) -> {plan.explanation}"
        return plan

    if action_idx == 2:
        # Prioritize express/SHS/SF slack recovery with tighter perturbation penalty
        plan = optimize_recovery(
            state,
            strategy="conservative",
            weights={"w_delay": 2.0, "w_pax": 0.8, "w_conflict": 10.0, "w_reroute": 8.0},
            time_limit_sec=0.6,
        )
        plan.strategy = "rl"
        plan.proposed_by = policy_version
        plan.explanation = f"RL ({ACTION_LABELS[2]}) -> {plan.explanation}"
        return plan

    if action_idx == 3:
        # Reroute first affected/delayed train with an available conflict-free bypass
        reroute_actions: list[AtomicRecoveryAction] = []
        est_saving = 0.0
        for train in sorted(active_trains, key=lambda t: (-t.delay_min, -t.passenger_load, t.id)):
            indices: list[int] = []
            if (
                train.status in (TrainStatus.SCHEDULED, TrainStatus.HELD, TrainStatus.DWELLING)
                and train.position_km <= 0.01
                and train.route_index < len(train.route_section_ids)
            ):
                indices.append(train.route_index)
            for offset in (1, 2):
                if train.route_index + offset < len(train.route_section_ids):
                    indices.append(train.route_index + offset)
            chosen = None
            for idx in indices:
                old_sec = train.route_section_ids[idx]
                alts = find_alternative_sections(state, old_sec, train=train, require_unoccupied_entry=True)
                if alts:
                    usable, _ = is_section_usable(state, old_sec)
                    chosen = (old_sec, alts[0].id, 0 if not usable else 1)
                    if not usable:
                        break
            if chosen is not None:
                old_sec, new_sec, sev = chosen
                reroute_actions.append(
                    AtomicRecoveryAction(
                        action_type=RecoveryActionType.REROUTE_SECTION,
                        train_id=train.id,
                        old_section_id=old_sec,
                        target_section_id=new_sec,
                        rationale=f"RL bypass {old_sec} -> {new_sec}.",
                    )
                )
                est_saving += 10.0 if sev == 0 else 2.5
                break
        if reroute_actions:
            est_delay = round(max(0.0, base_delay - est_saving), 2)
            return CandidatePlan(
                strategy="rl",
                base_state_version=state.state_version,
                solver_status=SolverStatus.FEASIBLE,
                actions=reroute_actions,
                objective_cost=round(max(0.0, base_plan.objective_cost - est_saving + 4.0), 3),
                estimated_delay_min=est_delay,
                estimated_pax_weighted_delay=round(base_pax * (est_delay / max(base_delay, 0.1)), 2),
                estimated_missed_connections=base_missed,
                estimated_recovery_time_min=max(0.0, round(base_plan.estimated_recovery_time_min - est_saving * 0.5, 2)),
                uncertainty=0.18,
                weights_used=base_plan.weights_used,
                explanation=f"RL ({ACTION_LABELS[3]}) proposed safe bypass reroute.",
                proposed_by=policy_version,
            )
        return policy_action_to_plan(state, 0, policy_version=policy_version)

    if action_idx == 4:
        # Compliant headway pacing speed advisories on active trains
        pace_actions: list[AtomicRecoveryAction] = []
        for train in sorted(active_trains, key=lambda t: (-t.delay_min, t.id)):
            sec_id = train.current_section_id
            if not sec_id or not is_section_usable(state, sec_id)[0]:
                continue
            sec = state.track_sections[sec_id]
            permitted = sec.permitted_speed_kmh
            if sec.active_speed_cap_kmh is not None:
                permitted = min(permitted, sec.active_speed_cap_kmh)
            advisory = round(min(train.max_speed_ms * 3.6, permitted) * 0.88, 1)
            if advisory > 5.0:
                pace_actions.append(
                    AtomicRecoveryAction(
                        action_type=RecoveryActionType.SET_SPEED_ADVISORY,
                        train_id=train.id,
                        target_section_id=sec_id,
                        speed_cap_kmh=advisory,
                        rationale=f"RL headway pacing advisory {advisory} km/h (permitted {permitted} km/h).",
                    )
                )
            if len(pace_actions) >= 2:
                break
        if pace_actions:
            est_delay = round(max(0.0, base_delay - 1.5 * len(pace_actions)), 2)
            return CandidatePlan(
                strategy="rl",
                base_state_version=state.state_version,
                solver_status=SolverStatus.FEASIBLE,
                actions=pace_actions,
                objective_cost=round(max(0.0, base_plan.objective_cost - 1.5 * len(pace_actions)), 3),
                estimated_delay_min=est_delay,
                estimated_pax_weighted_delay=round(base_pax * (est_delay / max(base_delay, 0.1)), 2),
                estimated_missed_connections=base_missed,
                estimated_recovery_time_min=max(0.0, round(base_plan.estimated_recovery_time_min - 1.5, 2)),
                uncertainty=0.16,
                weights_used=base_plan.weights_used,
                explanation=f"RL ({ACTION_LABELS[4]}) issued {len(pace_actions)} compliant speed advisory(ies).",
                proposed_by=policy_version,
            )
        return policy_action_to_plan(state, 0, policy_version=policy_version)

    # action_idx == 5: cp_sat_repair
    plan = optimize_recovery(state, strategy="optimized", time_limit_sec=0.8)
    plan.strategy = "rl"
    plan.proposed_by = policy_version
    plan.explanation = f"RL ({ACTION_LABELS[5]}) -> {plan.explanation}"
    return plan
