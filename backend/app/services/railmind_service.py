"""Core RailMind orchestration service managing live simulators, counterfactual comparisons, and research."""

from __future__ import annotations

import threading
import time
import uuid
from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.events import InProcessEventBus
from app.core.state import (
    Disruption,
    DisruptionCategory,
    RecoveryStatus,
    SimulationState,
)
from app.database.models import (
    LearningModelRecord,
    ModelEvaluationRecord,
    RecoveryActionModel,
    ResearchExperimentModel,
    ScenarioMetricModel,
    ScenarioModel,
    ValidationModel,
)
from app.repositories import rail_repo


def safe_improvement_pct(baseline_cost: float, candidate_cost: float) -> float | None:
    """Compute Improvement (%) = (Baseline - Candidate) / Baseline * 100 safely for zero baselines."""
    if baseline_cost <= 1e-9:
        return None
    return round(((baseline_cost - candidate_cost) / baseline_cost) * 100.0, 2)


class RailMindService:
    """In-memory simulation registry backed by SQLAlchemy append-only persistence."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self.event_bus = InProcessEventBus(max_history=3000)
        self._simulators: dict[str, Any] = {}  # simulation_id -> DigitalTwinSimulator
        self._default_sim_id = "sim-bij-default"
        self._research_memory: Any = None

    def _get_memory(self):
        if self._research_memory is None:
            from app.learning.memory import ResearchMemory

            self._research_memory = ResearchMemory()
        return self._research_memory

    def ensure_default_simulation(self, db: Session) -> str:
        """Create and seed the default Bhopal-Itarsi-Jabalpur simulation if absent."""
        with self._lock:
            if self._default_sim_id not in self._simulators:
                settings = get_settings()
                sim = self._build_simulator(
                    simulation_id=self._default_sim_id,
                    name="Bhopal-Itarsi-Jabalpur Corridor (Seed 42)",
                    seed=settings.default_seed,
                    step_size_sec=settings.default_step_size_sec,
                    speed_multiplier=1.0,
                )
                self._simulators[self._default_sim_id] = sim
                rail_repo.seed_infrastructure_idempotent(db, sim.state)
                rail_repo.upsert_simulation_run(db, sim.state)
                rail_repo.save_snapshot(db, sim.state)
            return self._default_sim_id

    def _build_simulator(
        self,
        simulation_id: str,
        name: str,
        seed: int,
        step_size_sec: int,
        speed_multiplier: float,
    ):
        from app.data.generator import build_initial_simulation_state
        from app.engine.simulator import DigitalTwinSimulator

        state = build_initial_simulation_state(
            simulation_id=simulation_id,
            name=name,
            seed=seed,
            step_size_sec=step_size_sec,
        )
        state.speed_multiplier = speed_multiplier
        return DigitalTwinSimulator(state=state, event_bus=self.event_bus)

    def create_simulation(
        self,
        db: Session,
        name: str,
        seed: int = 42,
        step_size_sec: int = 10,
        speed_multiplier: float = 1.0,
    ):
        with self._lock:
            sim_id = f"sim-{uuid.uuid4().hex[:8]}"
            sim = self._build_simulator(sim_id, name, seed, step_size_sec, speed_multiplier)
            self._simulators[sim_id] = sim
            rail_repo.seed_infrastructure_idempotent(db, sim.state)
            rail_repo.upsert_simulation_run(db, sim.state)
            rail_repo.save_snapshot(db, sim.state)
            return sim

    def get_simulator(self, db: Session, simulation_id: str | None = None):
        with self._lock:
            if simulation_id is None:
                simulation_id = self.ensure_default_simulation(db)
            if simulation_id == self._default_sim_id and simulation_id not in self._simulators:
                self.ensure_default_simulation(db)
            sim = self._simulators.get(simulation_id)
            if sim is None:
                raise KeyError(f"Simulation '{simulation_id}' not found.")
            return sim

    def list_simulations(self, db: Session) -> list[dict[str, Any]]:
        self.ensure_default_simulation(db)
        with self._lock:
            items = []
            for sim in self._simulators.values():
                st = sim.state
                items.append(
                    {
                        "simulation_id": st.simulation_id,
                        "name": st.name,
                        "status": st.status.value,
                        "seed": st.seed,
                        "dataset_version": st.dataset_version,
                        "state_version": st.state_version,
                        "sim_time_sec": st.sim_time_sec,
                        "metrics": st.summary_metrics(),
                    }
                )
            return items

    def serialize_simulation(self, state: SimulationState) -> dict[str, Any]:
        """Serialize complete authoritative state for API consumers."""
        from app.engine.passenger import compute_passenger_impact

        pax = compute_passenger_impact(state)
        return {
            "simulation_id": state.simulation_id,
            "name": state.name,
            "status": state.status.value,
            "seed": state.seed,
            "dataset_version": state.dataset_version,
            "state_version": state.state_version,
            "sim_time_sec": state.sim_time_sec,
            "step_size_sec": state.step_size_sec,
            "speed_multiplier": state.speed_multiplier,
            "active_policy_version": state.active_policy_version,
            "data_disclaimer": state.data_disclaimer,
            "metrics": state.summary_metrics(),
            "passenger_summary": pax,
            "stations": [s.model_dump(mode="json") for s in state.stations.values()],
            "track_sections": [t.model_dump(mode="json") for t in state.track_sections.values()],
            "block_sections": [b.model_dump(mode="json") for b in state.block_sections.values()],
            "track_circuits": [tc.model_dump(mode="json") for tc in state.track_circuits.values()],
            "signals": [sg.model_dump(mode="json") for sg in state.signals.values()],
            "junctions": [j.model_dump(mode="json") for j in state.junctions.values()],
            "points": [p.model_dump(mode="json") for p in state.points.values()],
            "platforms": [pf.model_dump(mode="json") for pf in state.platforms.values()],
            "trains": [tr.model_dump(mode="json") for tr in state.trains.values()],
            "disruptions": [d.model_dump(mode="json") for d in state.disruptions.values()],
            "active_conflicts": state.active_conflicts,
            "missed_connections": state.missed_connections,
            "total_delay_history": state.total_delay_history[-120:],
        }

    def step_simulation(
        self, db: Session, simulation_id: str, steps: int = 1, speed_multiplier: float | None = None
    ) -> dict[str, Any]:
        with self._lock:
            sim = self.get_simulator(db, simulation_id)
            if speed_multiplier is not None:
                sim.state.speed_multiplier = speed_multiplier
            before_ids = {e.event_id for e in self.event_bus.history(simulation_id, limit=2000)}
            sim.step(n=steps)
            new_events = [
                e for e in self.event_bus.history(simulation_id, limit=2000) if e.event_id not in before_ids
            ]
            if new_events:
                rail_repo.save_events(db, new_events)
            rail_repo.upsert_simulation_run(db, sim.state)
            rail_repo.save_snapshot(db, sim.state)
            return self.serialize_simulation(sim.state)

    def inject_disruption(self, db: Session, payload: dict[str, Any]) -> dict[str, Any]:
        from app.data.generator import PRESET_DISRUPTIONS
        from app.engine.propagation import propagate_disruption_impacts

        with self._lock:
            sim = self.get_simulator(db, payload.get("simulation_id"))
            preset_id = payload.get("preset_id")
            if preset_id:
                preset = next((p for p in PRESET_DISRUPTIONS if p["id"] == preset_id), None)
                if preset is None:
                    raise KeyError(f"Disruption preset '{preset_id}' not found.")
                disruption = Disruption(
                    id=f"disr-{uuid.uuid4().hex[:8]}",
                    category=DisruptionCategory(preset["category"]),
                    disruption_type=preset["disruption_type"],
                    title=preset["title"],
                    severity=preset["severity"],
                    start_time_sec=sim.state.sim_time_sec,
                    duration_sec=preset["duration_sec"],
                    affected_entities=list(preset["affected_entities"]),
                    speed_cap_kmh=preset.get("speed_cap_kmh"),
                    added_delay_min=preset.get("added_delay_min", 0.0),
                    uncertainty=preset.get("uncertainty", 0.2),
                    source_type="synthetic_preset",
                    assumptions=preset.get("assumptions", "Synthetic research disruption preset"),
                    recovery_status=RecoveryStatus.ACTIVE,
                )
            else:
                # Validate affected entities exist in authoritative state
                known = (
                    set(sim.state.stations.keys())
                    | set(sim.state.track_sections.keys())
                    | set(sim.state.block_sections.keys())
                    | set(sim.state.track_circuits.keys())
                    | set(sim.state.platforms.keys())
                    | set(sim.state.trains.keys())
                    | set(sim.state.junctions.keys())
                    | set(sim.state.points.keys())
                    | set(sim.state.signals.keys())
                )
                missing = [e for e in payload["affected_entities"] if e not in known]
                if missing:
                    raise ValueError(f"Unknown affected entity ID(s): {', '.join(missing)}")
                start_t = payload.get("start_time_sec")
                if start_t is None or start_t == 0.0:
                    start_t = sim.state.sim_time_sec
                disruption = Disruption(
                    id=f"disr-{uuid.uuid4().hex[:8]}",
                    category=DisruptionCategory(payload["category"]),
                    disruption_type=payload["disruption_type"],
                    title=payload["title"],
                    severity=payload["severity"],
                    start_time_sec=start_t,
                    duration_sec=payload["duration_sec"],
                    affected_entities=payload["affected_entities"],
                    speed_cap_kmh=payload.get("speed_cap_kmh"),
                    added_delay_min=payload.get("added_delay_min", 0.0),
                    uncertainty=payload.get("uncertainty", 0.2),
                    source_type="synthetic_custom_injection",
                    assumptions=payload.get("assumptions", "Synthetic disruption"),
                    recovery_status=RecoveryStatus.ACTIVE,
                )

            sim.inject_disruption(disruption)
            propagation = propagate_disruption_impacts(sim.state, disruption.id)
            rail_repo.save_disruption(db, sim.state.simulation_id, disruption)
            rail_repo.upsert_simulation_run(db, sim.state)
            rail_repo.save_snapshot(db, sim.state)
            recent_events = self.event_bus.history(sim.state.simulation_id, limit=15)
            rail_repo.save_events(db, recent_events)
            return {
                "disruption": disruption.model_dump(mode="json"),
                "propagation": propagation,
                "simulation": self.serialize_simulation(sim.state),
            }

    def execute_agents(
        self,
        db: Session,
        simulation_id: str,
        disruption_id: str | None = None,
        strategy: str = "optimized",
        weights: dict[str, float] | None = None,
        auto_execute: bool = True,
    ) -> dict[str, Any]:
        from app.agents.orchestrator import RailMindOrchestrator
        from app.core.contracts import (
            AgentStepRecord,
            CandidatePlan,
            ExecutionOutcome,
            ValidationResult,
        )
        from app.learning.policies import DeterministicFallbackPolicy

        t0 = time.perf_counter()
        with self._lock:
            sim = self.get_simulator(db, simulation_id)
            orch = RailMindOrchestrator()
            rl_pol = self._load_latest_rl_policy() if strategy == "rl" else None
            if strategy == "rl" and rl_pol is None:
                rl_pol = DeterministicFallbackPolicy()

            raw = orch.run(
                sim_state=sim.state,
                event_bus=self.event_bus,
                memory=self._get_memory(),
                auto_execute=auto_execute,
                strategy_preference=strategy,
                custom_weights=weights,
                use_rl_candidate=(strategy == "rl"),
                rl_policy=rl_pol,
                max_retries=get_settings().agent_max_retries,
            )
            duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            steps = [AgentStepRecord(**s) for s in raw.get("agent_trace", [])]
            cand = (
                CandidatePlan(**raw["selected_plan"])
                if raw.get("selected_plan")
                else None
            )
            val = (
                ValidationResult(**raw["validation_result"])
                if raw.get("validation_result")
                else None
            )
            exe = (
                ExecutionOutcome(**raw["execution_outcome"])
                if raw.get("execution_outcome")
                else None
            )
            retries = int(raw.get("retry_count", 0))
            status = "COMPLETED"
            if exe and not exe.executed:
                status = "REJECTED"
            elif raw.get("errors"):
                status = "WARN"

            agent_run_id = rail_repo.save_agent_audit(
                db=db,
                simulation_id=simulation_id,
                state_version=sim.state.state_version,
                steps=steps,
                duration_ms=duration_ms,
                retries=retries,
                candidate_plan=cand,
                validation=val,
                outcome=exe,
                trigger_event_id=disruption_id,
            )
            rail_repo.upsert_simulation_run(db, sim.state)
            rail_repo.save_snapshot(db, sim.state)
            rail_repo.save_events(db, self.event_bus.history(simulation_id, limit=40))

            return {
                "agent_run_id": agent_run_id,
                "workflow_id": raw.get("workflow_id"),
                "llm_mode": raw.get("llm_mode", "offline_deterministic"),
                "narrative_summary": raw.get("narrative_summary", ""),
                "status": status,
                "duration_ms": duration_ms,
                "retries": retries,
                "steps": [s.model_dump(mode="json") for s in steps],
                "candidate_plan": cand.model_dump(mode="json") if cand else None,
                "candidate_plans": raw.get("candidate_plans", []),
                "validation": val.model_dump(mode="json") if val else None,
                "execution": exe.model_dump(mode="json") if exe else None,
                "research_summary": raw.get("research_report", {}),
                "predictions": raw.get("reports", {}).get("prediction", {}),
                "simulation": self.serialize_simulation(sim.state),
            }

    def _load_latest_rl_policy(self):
        from pathlib import Path

        from app.learning.policies import LinearPolicyAgent

        model_dir = Path(get_settings().model_dir)
        if not model_dir.exists():
            return None
        files = sorted(model_dir.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
        if not files:
            return None
        try:
            return LinearPolicyAgent.load_json(files[0])
        except Exception:
            return None

    def compare_scenarios(
        self,
        db: Session,
        simulation_id: str,
        disruption_id: str | None = None,
        preset_disruption_id: str | None = None,
        horizon_steps: int = 30,
        strategies: list[str] | None = None,
        weights: dict[str, float] | None = None,
        seed: int | None = None,
        save_as_experiment: bool = True,
        experiment_name: str | None = None,
    ) -> dict[str, Any]:
        """Run counterfactual comparisons across identical cloned state snapshots."""
        from app.agents.execution_agent import SimulationExecutionAgent
        from app.data.generator import PRESET_DISRUPTIONS
        from app.engine.constraints import validate_plan
        from app.engine.optimizer import optimize_recovery
        from app.engine.passenger import compute_passenger_impact
        from app.engine.simulator import DigitalTwinSimulator
        from app.learning.environment import extract_rl_observation
        from app.learning.policies import (
            DeterministicFallbackPolicy,
            policy_action_to_plan,
        )

        strategies = strategies or ["baseline", "conservative", "optimized", "rl"]
        raw_w = weights or {}
        w = {
            "delay": float(raw_w.get("delay", raw_w.get("w_delay", 1.0))),
            "pax": float(raw_w.get("pax", raw_w.get("w_pax", 0.4))),
            "conflict": float(raw_w.get("conflict", raw_w.get("w_conflict", 5.0))),
            "reroute": float(raw_w.get("reroute", raw_w.get("w_reroute", 2.0))),
        }

        with self._lock:
            sim = self.get_simulator(db, simulation_id)
            base_state = sim.state.clone_snapshot()
            used_seed = seed if seed is not None else base_state.seed
            base_version = base_state.state_version

        # Apply preset disruption strictly to the isolated clone so live state is never mutated
        if preset_disruption_id:
            preset = next((p for p in PRESET_DISRUPTIONS if p["id"] == preset_disruption_id), None)
            if preset is None:
                raise KeyError(f"Disruption preset '{preset_disruption_id}' not found.")
            iso_bus = InProcessEventBus(max_history=200)
            iso_sim = DigitalTwinSimulator(state=base_state, event_bus=iso_bus)
            iso_disr = Disruption(
                id=f"exp-disr-{uuid.uuid4().hex[:8]}",
                category=DisruptionCategory(preset["category"]),
                disruption_type=preset["disruption_type"],
                title=preset["title"],
                severity=preset["severity"],
                start_time_sec=base_state.sim_time_sec,
                duration_sec=preset["duration_sec"],
                affected_entities=list(preset["affected_entities"]),
                speed_cap_kmh=preset.get("speed_cap_kmh"),
                added_delay_min=preset.get("added_delay_min", 0.0),
                uncertainty=preset.get("uncertainty", 0.2),
                source_type="experiment_isolated_preset",
                assumptions=preset.get("assumptions", "Synthetic research disruption preset"),
                recovery_status=RecoveryStatus.ACTIVE,
            )
            iso_sim.inject_disruption(iso_disr)
            disruption_id = iso_disr.id

        results: list[dict[str, Any]] = []
        baseline_cost: float | None = None
        exec_agent = SimulationExecutionAgent()

        for strat in strategies:
            t0 = time.perf_counter()
            cloned = base_state.clone_snapshot()
            cloned.seed = used_seed
            local_bus = InProcessEventBus(max_history=500)
            clone_sim = DigitalTwinSimulator(state=cloned, event_bus=local_bus)

            if strat == "rl":
                policy = self._load_latest_rl_policy() or DeterministicFallbackPolicy()
                obs = extract_rl_observation(cloned, 0, max(1, horizon_steps))
                act_idx = policy.select_action(obs, state=cloned, deterministic=True)
                plan = policy_action_to_plan(
                    cloned,
                    act_idx,
                    policy_version=getattr(policy, "policy_version", "deterministic-fallback-v1"),
                )
            else:
                plan = optimize_recovery(
                    state=cloned,
                    strategy=strat,
                    weights=w,
                    time_limit_sec=get_settings().solver_time_limit_sec,
                )

            validation = validate_plan(cloned, plan)
            actions_applied = 0
            if strat != "baseline" and validation.passed and plan.actions:
                outcome, _step = exec_agent.run(cloned, plan, validation, local_bus)
                actions_applied = len(outcome.applied_actions)

            # Advance isolated clone over identical horizon
            clone_sim.step(n=horizon_steps)

            metrics_after = cloned.summary_metrics()
            pax = compute_passenger_impact(cloned)
            pax_delay = float(
                pax.get("passenger_weighted_delay_min", pax.get("passenger_weighted_delay", 0.0))
            )
            missed_count = int(
                pax.get("missed_connection_count", len(pax.get("missed_connections", [])))
            )
            reroutes = sum(1 for tr in cloned.trains.values() if tr.rerouted)
            obj_cost = round(
                w.get("delay", 1.0) * metrics_after["total_delay_min"]
                + w.get("pax", 0.4) * (pax_delay / 1000.0)
                + w.get("conflict", 5.0) * (metrics_after["active_conflicts"] + missed_count)
                + w.get("reroute", 2.0) * reroutes,
                3,
            )
            if strat == "baseline" or baseline_cost is None:
                baseline_cost = obj_cost if strat == "baseline" else baseline_cost

            runtime_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            recovery_est = round(
                max(0.0, metrics_after["total_delay_min"] / max(1, metrics_after["train_count"])),
                2,
            )

            results.append(
                {
                    "strategy": strat,
                    "solver_status": plan.solver_status.value,
                    "base_state_version": base_version,
                    "validation_passed": validation.passed,
                    "actions_count": len(plan.actions),
                    "actions_applied": actions_applied,
                    "explanation": plan.explanation,
                    "uncertainty": plan.uncertainty,
                    "metrics": {
                        "total_delay_min": metrics_after["total_delay_min"],
                        "passenger_weighted_delay": pax_delay,
                        "missed_connections": missed_count,
                        "infra_conflicts": metrics_after["active_conflicts"],
                        "platform_utilization_pct": metrics_after["platform_utilization_pct"],
                        "recovery_time_min": recovery_est,
                        "objective_cost": obj_cost,
                        "improvement_pct": None,  # filled after baseline resolved
                        "runtime_ms": runtime_ms,
                    },
                }
            )

        # Resolve improvement percentages cleanly relative to baseline
        if baseline_cost is not None:
            for item in results:
                if item["strategy"] == "baseline":
                    item["metrics"]["improvement_pct"] = 0.0 if baseline_cost > 1e-9 else None
                else:
                    item["metrics"]["improvement_pct"] = safe_improvement_pct(
                        baseline_cost, item["metrics"]["objective_cost"]
                    )

        exp_id = None
        if save_as_experiment:
            exp_id = rail_repo.save_experiment_and_scenarios(
                db=db,
                simulation_id=simulation_id,
                name=experiment_name or f"Counterfactual Comparison (v{base_version}, seed {used_seed})",
                description="Identical snapshot counterfactual evaluation across recovery strategies.",
                seed=used_seed,
                dataset_version=base_state.dataset_version,
                disruption_spec={"disruption_id": disruption_id, "horizon_steps": horizon_steps},
                weights=w,
                policy_version=base_state.active_policy_version,
                scenario_results=results,
            )

        return {
            "experiment_id": exp_id,
            "base_state_version": base_version,
            "seed": used_seed,
            "baseline_cost": baseline_cost or 0.0,
            "horizon_steps": horizon_steps,
            "scenarios": results,
        }

    def list_experiments(self, db: Session, limit: int = 30) -> list[dict[str, Any]]:
        rows = (
            db.execute(
                select(ResearchExperimentModel)
                .order_by(desc(ResearchExperimentModel.created_at))
                .limit(limit)
            )
            .scalars()
            .all()
        )
        return [
            {
                "id": r.id,
                "name": r.name,
                "description": r.description,
                "seed": r.seed,
                "dataset_version": r.dataset_version,
                "disruption_spec": r.disruption_spec_json,
                "strategies": r.strategies_json,
                "weights": r.weights_json,
                "policy_version": r.policy_version,
                "status": r.status,
                "summary": r.summary_json,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]

    def list_scenarios(self, db: Session, simulation_id: str, limit: int = 40) -> list[dict[str, Any]]:
        rows = (
            db.execute(
                select(ScenarioModel)
                .where(ScenarioModel.simulation_run_id == simulation_id)
                .order_by(desc(ScenarioModel.created_at))
                .limit(limit)
            )
            .scalars()
            .all()
        )
        out = []
        for r in rows:
            metric = db.execute(
                select(ScenarioMetricModel).where(ScenarioMetricModel.scenario_id == r.id)
            ).scalar_one_or_none()
            out.append(
                {
                    "id": r.id,
                    "strategy": r.strategy,
                    "solver_status": r.solver_status,
                    "base_state_version": r.base_state_version,
                    "seed": r.seed,
                    "created_at": r.created_at.isoformat(),
                    "metrics": (
                        {
                            "total_delay_min": metric.total_delay_min,
                            "passenger_weighted_delay": metric.passenger_weighted_delay,
                            "missed_connections": metric.missed_connections,
                            "infra_conflicts": metric.infra_conflicts,
                            "platform_utilization_pct": metric.platform_utilization_pct,
                            "recovery_time_min": metric.recovery_time_min,
                            "objective_cost": metric.objective_cost,
                            "improvement_pct": metric.improvement_pct,
                            "runtime_ms": metric.runtime_ms,
                        }
                        if metric
                        else {}
                    ),
                }
            )
        return out

    def get_audit_log(self, db: Session, simulation_id: str) -> dict[str, Any]:
        runs = rail_repo.list_recent_agent_runs(db, simulation_id, limit=20)
        actions = (
            db.execute(
                select(RecoveryActionModel)
                .where(RecoveryActionModel.simulation_run_id == simulation_id)
                .order_by(desc(RecoveryActionModel.created_at))
                .limit(30)
            )
            .scalars()
            .all()
        )
        validations_out = []
        actions_out = []
        for act in actions:
            actions_out.append(
                {
                    "id": act.id,
                    "agent_run_id": act.agent_run_id,
                    "strategy": act.strategy,
                    "base_state_version": act.base_state_version,
                    "action_type": act.action_type,
                    "solver_status": act.solver_status,
                    "estimated_cost": act.estimated_cost,
                    "executed": act.executed,
                    "payload": act.payload_json,
                    "created_at": act.created_at.isoformat(),
                }
            )
            val_rows = (
                db.execute(
                    select(ValidationModel).where(ValidationModel.recovery_action_id == act.id)
                )
                .scalars()
                .all()
            )
            for v in val_rows:
                validations_out.append(
                    {
                        "id": v.id,
                        "recovery_action_id": v.recovery_action_id,
                        "passed": v.passed,
                        "checks": v.checks_json,
                        "rejection_reasons": v.rejection_reasons_json,
                        "validator_version": v.validator_version,
                        "checked_at": v.checked_at.isoformat(),
                    }
                )
        return {
            "agent_runs": runs,
            "recovery_actions": actions_out,
            "validations": validations_out,
        }

    def list_learning_models(self, db: Session) -> list[dict[str, Any]]:
        rows = (
            db.execute(select(LearningModelRecord).order_by(desc(LearningModelRecord.created_at)))
            .scalars()
            .all()
        )
        out = []
        for m in rows:
            evals = (
                db.execute(
                    select(ModelEvaluationRecord)
                    .where(ModelEvaluationRecord.model_id == m.id)
                    .order_by(desc(ModelEvaluationRecord.evaluated_at))
                )
                .scalars()
                .all()
            )
            out.append(
                {
                    "id": m.id,
                    "name": m.name,
                    "algorithm": m.algorithm,
                    "policy_version": m.policy_version,
                    "dataset_version": m.dataset_version,
                    "seed": m.seed,
                    "hyperparams": m.hyperparams_json,
                    "training_episodes": m.training_episodes,
                    "is_active": m.is_active,
                    "artifact_path": m.artifact_path,
                    "created_at": m.created_at.isoformat(),
                    "evaluations": [
                        {
                            "eval_seed": e.eval_seed,
                            "eval_episodes": e.eval_episodes,
                            "mean_reward": e.mean_reward,
                            "mean_delay_reduction_pct": e.mean_delay_reduction_pct,
                            "constraint_violations": e.constraint_violations,
                            "baseline_comparison": e.baseline_comparison_json,
                            "approved": e.approved,
                            "evaluated_at": e.evaluated_at.isoformat(),
                        }
                        for e in evals
                    ],
                }
            )
        return out


railmind_service = RailMindService()
