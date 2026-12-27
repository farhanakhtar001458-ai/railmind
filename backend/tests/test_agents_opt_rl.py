"""Tests for safety invariants, OR-Tools CP-SAT optimizer, 10-agent LangGraph orchestrator, and RL shield."""

from __future__ import annotations

from app.agents.execution_agent import SimulationExecutionAgent
from app.agents.orchestrator import RailMindOrchestrator
from app.core.contracts import (
    AtomicRecoveryAction,
    CandidatePlan,
    RecoveryActionType,
    SolverStatus,
)
from app.core.events import InProcessEventBus
from app.core.state import TrainCategory
from app.engine.constraints import validate_plan, validate_rl_action
from app.engine.optimizer import optimize_recovery
from app.engine.prediction import MLDelayPredictor
from app.learning.environment import RailDispatchEnv
from app.learning.memory import ResearchMemory
from app.learning.training import train_rl_policy


def test_invalid_train_id_rejected(fresh_state):
    plan = CandidatePlan(
        strategy="optimized",
        base_state_version=fresh_state.state_version,
        solver_status=SolverStatus.FEASIBLE,
        actions=[
            AtomicRecoveryAction(
                action_type=RecoveryActionType.HOLD_TRAIN,
                train_id="TRAIN-DOES-NOT-EXIST",
                hold_sec=60.0,
            )
        ],
    )
    res = validate_plan(fresh_state, plan)
    assert not res.passed
    assert any(not c.passed for c in res.checks)


def test_stale_state_version_rejected(fresh_state):
    tr = next(iter(fresh_state.trains.values()))
    plan = CandidatePlan(
        strategy="optimized",
        base_state_version=fresh_state.state_version,
        solver_status=SolverStatus.FEASIBLE,
        actions=[
            AtomicRecoveryAction(
                action_type=RecoveryActionType.HOLD_TRAIN,
                train_id=tr.id,
                hold_sec=30.0,
            )
        ],
    )
    fresh_state.bump_version()
    res = validate_plan(fresh_state, plan)
    assert not res.passed
    assert any(c.code == "STATE_VERSION_MATCH" and not c.passed for c in res.checks)
    outcome, step = SimulationExecutionAgent().run(fresh_state, plan, res, InProcessEventBus())
    assert not outcome.executed
    assert step.status == "REJECTED"


def test_incompatible_platform_allocation_rejected(fresh_state):
    tr = next(iter(fresh_state.trains.values()))
    pf = next(iter(fresh_state.platforms.values()))
    pf.compatible_categories = [TrainCategory.FRT] if tr.category != TrainCategory.FRT else [TrainCategory.SHS]
    plan = CandidatePlan(
        strategy="optimized",
        base_state_version=fresh_state.state_version,
        solver_status=SolverStatus.FEASIBLE,
        actions=[
            AtomicRecoveryAction(
                action_type=RecoveryActionType.REASSIGN_PLATFORM,
                train_id=tr.id,
                target_station_id=pf.station_id,
                target_platform_id=pf.id,
            )
        ],
    )
    res = validate_plan(fresh_state, plan)
    assert not res.passed
    assert any(c.code == "PLATFORM_COMPATIBILITY" and not c.passed for c in res.checks)


def test_unavailable_section_reroute_rejected(fresh_state):
    tr = next(iter(fresh_state.trains.values()))
    sec = next(iter(fresh_state.track_sections.values()))
    sec.available = False
    plan = CandidatePlan(
        strategy="optimized",
        base_state_version=fresh_state.state_version,
        solver_status=SolverStatus.FEASIBLE,
        actions=[
            AtomicRecoveryAction(
                action_type=RecoveryActionType.REROUTE_SECTION,
                train_id=tr.id,
                old_section_id=tr.route_section_ids[0],
                target_section_id=sec.id,
            )
        ],
    )
    res = validate_plan(fresh_state, plan)
    assert not res.passed
    assert any(c.code in ("INFRA_AVAILABLE", "BLOCK_EXCLUSION") and not c.passed for c in res.checks)


def test_duplicate_platform_assignment_in_same_plan_rejected(fresh_state):
    trains = list(fresh_state.trains.values())[:2]
    pf = next(iter(fresh_state.platforms.values()))
    pf.length_m = max(t.length_m for t in trains) + 100.0
    pf.compatible_categories = list(TrainCategory)
    plan = CandidatePlan(
        strategy="optimized",
        base_state_version=fresh_state.state_version,
        solver_status=SolverStatus.FEASIBLE,
        actions=[
            AtomicRecoveryAction(
                action_type=RecoveryActionType.REASSIGN_PLATFORM,
                train_id=trains[0].id,
                target_station_id=pf.station_id,
                target_platform_id=pf.id,
            ),
            AtomicRecoveryAction(
                action_type=RecoveryActionType.REASSIGN_PLATFORM,
                train_id=trains[1].id,
                target_station_id=pf.station_id,
                target_platform_id=pf.id,
            ),
        ],
    )
    res = validate_plan(fresh_state, plan)
    assert not res.passed
    assert any(c.code == "PLATFORM_EXCLUSION" and not c.passed for c in res.checks)


def test_optimizer_returns_honest_status(fresh_state):
    tr = next(iter(fresh_state.trains.values()))
    tr.delay_min = 18.0
    plan = optimize_recovery(fresh_state, strategy="optimized", time_limit_sec=2.0)
    assert plan.solver_status in {
        SolverStatus.OPTIMAL,
        SolverStatus.FEASIBLE,
        SolverStatus.INFEASIBLE,
        SolverStatus.UNKNOWN,
    }
    assert plan.base_state_version == fresh_state.state_version


def test_ten_agent_langgraph_orchestrator_offline(fresh_state):
    bus = InProcessEventBus()
    mem = ResearchMemory()
    tr = next(iter(fresh_state.trains.values()))
    tr.delay_min = 12.0
    orch = RailMindOrchestrator()
    result = orch.run(
        sim_state=fresh_state,
        event_bus=bus,
        memory=mem,
        auto_execute=True,
        strategy_preference="optimized",
        max_retries=2,
    )
    trace = result["agent_trace"]
    agent_indices = {s["agent_index"] for s in trace}
    assert agent_indices == set(range(1, 11)), f"Missing agents: {set(range(1, 11)) - agent_indices}"
    assert result["llm_mode"] == "offline_deterministic"
    assert result["validation_result"] is not None
    assert result["execution_outcome"] is not None


def test_ml_predictor_reports_held_out_metrics():
    bench = MLDelayPredictor(seed=42).train()
    assert bench["baseline_mae_min"] >= 0.0
    assert bench["ridge_mae_min"] >= 0.0
    assert bench["test_samples"] == 80


def test_rl_environment_and_safety_shield(fresh_state, tmp_path):
    env = RailDispatchEnv()
    obs, _ = env.reset(seed=42)
    assert env.observation_space.contains(obs)
    _, reward, _, _, info = env.step(5)
    assert isinstance(reward, float)
    assert "shield_blocked" in info

    ok, _reason = validate_rl_action(fresh_state, 3)
    assert isinstance(ok, bool)

    meta = train_rl_policy(
        seed=42,
        episodes=8,
        eval_seed=1001,
        lr=0.05,
        eval_episodes=4,
        artifact_path=tmp_path / "test_policy.json",
    )
    assert meta["training_episodes"] == 8
    assert meta["evaluation"]["constraint_violations"] == 0
    assert meta["executed_violations_during_training"] == 0
