"""Isolated REINFORCE policy-gradient trainer saving safe JSON artifacts (zero pickle)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np

from app.config import get_settings
from app.core.state import SimulationState
from app.learning.environment import RailDispatchEnv
from app.learning.evaluation import evaluate_policy
from app.learning.memory import ResearchMemory
from app.learning.policies import ACTION_DIM, OBS_DIM, LinearPolicyAgent


def train_rl_policy(
    seed: int = 42,
    episodes: int = 60,
    eval_seed: int = 1001,
    max_steps: int = 5,
    lr: float = 0.04,
    gamma: float = 0.95,
    artifact_path: str | Path | None = None,
    initial_state_factory: Callable[[int], SimulationState] | None = None,
    eval_episodes: int = 12,
    memory: ResearchMemory | None = None,
) -> dict[str, Any]:
    """Train a pure-NumPy linear softmax REINFORCE agent strictly inside isolated snapshots."""
    rng = np.random.default_rng(seed)
    settings = get_settings()
    policy_version = f"rl-reinforce-s{seed}-e{episodes}"
    hyperparams = {
        "algorithm": "REINFORCE_with_running_baseline",
        "lr": lr,
        "gamma": gamma,
        "max_steps": max_steps,
        "episodes": episodes,
        "seed": seed,
        "eval_seed": eval_seed,
    }
    agent = LinearPolicyAgent(
        weights=rng.normal(0.0, 0.05, size=(OBS_DIM, ACTION_DIM)),
        bias=np.zeros((ACTION_DIM,), dtype=np.float64),
        policy_version=policy_version,
        dataset_version=settings.dataset_version,
        seed=seed,
        training_episodes=episodes,
        hyperparameters=hyperparams,
    )

    env = RailDispatchEnv(max_steps=max_steps, initial_state_factory=initial_state_factory)
    reward_curve: list[float] = []
    shield_blocks_curve: list[int] = []
    entropy_curve: list[float] = []
    running_baseline = 0.0
    total_executed_violations = 0

    for ep in range(episodes):
        ep_seed = seed * 100 + ep
        obs, _ = env.reset(seed=ep_seed)
        traj_obs: list[np.ndarray] = []
        traj_actions: list[int] = []
        traj_probs: list[np.ndarray] = []
        traj_rewards: list[float] = []
        ep_blocks = 0

        for _ in range(max_steps):
            _, probs = agent.action_probs(obs, state=env._state)
            action = int(rng.choice(ACTION_DIM, p=probs))
            next_obs, reward, terminated, truncated, info = env.step(action)
            if info.get("shield_blocked"):
                ep_blocks += 1
            if info.get("executed_violation"):
                total_executed_violations += 1
            traj_obs.append(obs.astype(np.float64))
            traj_actions.append(action)
            traj_probs.append(probs)
            traj_rewards.append(reward)
            obs = next_obs
            if terminated or truncated:
                break

        # Compute discounted returns G_t
        returns = np.zeros(len(traj_rewards), dtype=np.float64)
        g = 0.0
        for t in reversed(range(len(traj_rewards))):
            g = traj_rewards[t] + gamma * g
            returns[t] = g

        ep_return = float(np.sum(traj_rewards))
        reward_curve.append(round(ep_return, 3))
        shield_blocks_curve.append(ep_blocks)

        # Policy-gradient update with running-mean advantage baseline
        running_baseline = 0.9 * running_baseline + 0.1 * float(np.mean(returns))
        grad_w = np.zeros_like(agent.weights)
        grad_b = np.zeros_like(agent.bias)
        ep_entropies: list[float] = []

        for _x, _a, p in zip(traj_obs, traj_actions, traj_probs, strict=True):
            ep_entropies.append(float(-np.sum(p * np.log(np.clip(p, 1e-12, 1.0)))))
        for x, a, p, ret in zip(traj_obs, traj_actions, traj_probs, returns, strict=True):
            adv = float(np.clip(ret - running_baseline, -10.0, 10.0))
            grad_logits = -p.copy()
            grad_logits[a] += 1.0
            grad_w += adv * np.outer(x, grad_logits)
            grad_b += adv * grad_logits

        scale = lr / max(len(traj_obs), 1)
        agent.weights = np.clip(agent.weights + scale * grad_w, -4.0, 4.0)
        agent.bias = np.clip(agent.bias + scale * grad_b, -4.0, 4.0)
        entropy_curve.append(round(float(np.mean(ep_entropies)), 4) if ep_entropies else 0.0)

    # Save safe JSON artifact
    target = Path(artifact_path) if artifact_path else Path(settings.model_dir) / f"{policy_version}.json"
    saved_path = agent.save_json(target)

    # Evaluate on held-out seeds
    eval_report = evaluate_policy(
        agent,
        eval_seed=eval_seed,
        episodes=eval_episodes,
        max_steps=max_steps,
        initial_state_factory=initial_state_factory,
    )

    # Log to isolated rl_training channel if memory instance supplied (NEVER pollutes persistent production records)
    if memory is not None:
        memory.record_outcome(
            simulation_id=f"rl-train-s{seed}",
            scenario_features=[0.0] * 8,
            strategy="rl_training",
            weights_used={},
            baseline_delay_min=0.0,
            selected_delay_min=0.0,
            improvement_pct=eval_report["mean_delay_reduction_pct"],
            missed_connections=0,
            solver_status="COMPLETED",
            source="rl_training",
            notes=f"Trained {policy_version}; eval mean_reward={eval_report['mean_reward']}",
            persist=False,
        )

    return {
        "policy_version": policy_version,
        "dataset_version": settings.dataset_version,
        "seed": seed,
        "eval_seed": eval_seed,
        "hyperparameters": hyperparams,
        "training_episodes": episodes,
        "executed_violations_during_training": total_executed_violations,
        "artifact_path": str(saved_path),
        "artifact_format": "json_safe_no_pickle",
        "mean_reward_first_10": round(float(np.mean(reward_curve[: min(10, len(reward_curve))])), 3),
        "mean_reward_last_10": round(float(np.mean(reward_curve[max(0, len(reward_curve) - 10) :])), 3),
        "reward_curve": reward_curve,
        "entropy_curve": entropy_curve,
        "shield_blocks_curve": shield_blocks_curve,
        "evaluation": eval_report,
    }
