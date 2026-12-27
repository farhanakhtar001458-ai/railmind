"""Held-out evaluation comparing RL policy vs deterministic fallback vs NO_OP baseline."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import numpy as np

from app.core.state import SimulationState
from app.learning.environment import RailDispatchEnv
from app.learning.policies import DeterministicFallbackPolicy, DispatchPolicy


def _run_eval_episodes(
    policy: DispatchPolicy | None,
    *,
    eval_seed: int,
    episodes: int,
    max_steps: int,
    initial_state_factory: Callable[[int], SimulationState] | None,
) -> dict[str, Any]:
    env = RailDispatchEnv(max_steps=max_steps, initial_state_factory=initial_state_factory)
    rewards: list[float] = []
    delay_red_min: list[float] = []
    delay_red_pct: list[float] = []
    pax_red_pct: list[float] = []
    shield_blocks = 0
    executed_violations = 0

    for ep in range(episodes):
        ep_seed = eval_seed + ep
        obs, reset_info = env.reset(seed=ep_seed)
        init_delay = float(reset_info["initial_total_delay_min"])
        init_pax = float(reset_info["initial_pax_delay_k"])
        ep_reward = 0.0
        final_delay = init_delay
        final_pax = init_pax

        for _ in range(max_steps):
            action = 0 if policy is None else policy.select_action(obs, state=env._state, deterministic=True)
            obs, r, terminated, truncated, info = env.step(action)
            ep_reward += r
            final_delay = float(info.get("total_delay_min", final_delay))
            final_pax = float(info.get("pax_delay_k", final_pax))
            if info.get("shield_blocked"):
                shield_blocks += 1
            if info.get("executed_violation"):
                executed_violations += 1
            if terminated or truncated:
                break

        d_red = init_delay - final_delay
        d_pct = (d_red / init_delay * 100.0) if init_delay > 1e-6 else 0.0
        p_pct = ((init_pax - final_pax) / init_pax * 100.0) if init_pax > 1e-6 else 0.0
        rewards.append(ep_reward)
        delay_red_min.append(d_red)
        delay_red_pct.append(d_pct)
        pax_red_pct.append(p_pct)

    return {
        "policy_version": "baseline-noop" if policy is None else policy.policy_version,
        "policy_type": "baseline" if policy is None else policy.policy_type,
        "episodes": episodes,
        "mean_reward": round(float(np.mean(rewards)), 3) if rewards else 0.0,
        "std_reward": round(float(np.std(rewards)), 3) if rewards else 0.0,
        "mean_delay_reduction_min": round(float(np.mean(delay_red_min)), 2) if delay_red_min else 0.0,
        "mean_delay_reduction_pct": round(float(np.mean(delay_red_pct)), 2) if delay_red_pct else 0.0,
        "mean_pax_delay_reduction_pct": round(float(np.mean(pax_red_pct)), 2) if pax_red_pct else 0.0,
        "proposed_unsafe_actions": shield_blocks,
        "constraint_violations": executed_violations,  # MUST be 0!
        "_episode_rewards": rewards,
    }


def evaluate_policy(
    policy: DispatchPolicy,
    eval_seed: int = 1001,
    episodes: int = 20,
    max_steps: int = 6,
    initial_state_factory: Callable[[int], SimulationState] | None = None,
) -> dict[str, Any]:
    """Compare trained policy vs deterministic fallback vs NO_OP baseline on held-out seeds."""
    fallback = DeterministicFallbackPolicy()

    rl_res = _run_eval_episodes(
        policy,
        eval_seed=eval_seed,
        episodes=episodes,
        max_steps=max_steps,
        initial_state_factory=initial_state_factory,
    )
    fb_res = _run_eval_episodes(
        fallback,
        eval_seed=eval_seed,
        episodes=episodes,
        max_steps=max_steps,
        initial_state_factory=initial_state_factory,
    )
    base_res = _run_eval_episodes(
        None,
        eval_seed=eval_seed,
        episodes=episodes,
        max_steps=max_steps,
        initial_state_factory=initial_state_factory,
    )

    rl_r = rl_res.pop("_episode_rewards")
    fb_r = fb_res.pop("_episode_rewards")
    base_r = base_res.pop("_episode_rewards")

    win_vs_base = sum(1 for a, b in zip(rl_r, base_r, strict=True) if a > b) / max(len(rl_r), 1)
    win_vs_fb = sum(1 for a, b in zip(rl_r, fb_r, strict=True) if a >= b - 1e-6) / max(len(rl_r), 1)

    return {
        "eval_seed": eval_seed,
        "episodes": episodes,
        "constraint_violations": rl_res["constraint_violations"],
        "mean_reward": rl_res["mean_reward"],
        "mean_delay_reduction_pct": rl_res["mean_delay_reduction_pct"],
        "trained_policy": rl_res,
        "deterministic_fallback": fb_res,
        "baseline_noop": base_res,
        "win_rate_vs_baseline_pct": round(win_vs_base * 100.0, 1),
        "win_or_tie_rate_vs_fallback_pct": round(win_vs_fb * 100.0, 1),
        "promotion_recommended": (
            rl_res["constraint_violations"] == 0
            and rl_res["mean_reward"] > base_res["mean_reward"]
        ),
    }
