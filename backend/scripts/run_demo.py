"""Reproducible Bhopal-Itarsi-Jabalpur end-to-end demonstration (works 100% offline without LLM)."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.database.session import SessionLocal, init_db
from app.services.railmind_service import railmind_service


def main() -> None:
    init_db()
    db = SessionLocal()
    try:
        sim_id = railmind_service.ensure_default_simulation(db)
        print(f"=== RailMind E2E Demo | simulation={sim_id} | seed=42 ===")

        print("\n[1] Stepping simulation 6 ticks (60 s) under nominal ops...")
        s1 = railmind_service.step_simulation(db, sim_id, steps=6)
        print("    metrics:", json.dumps(s1["metrics"], indent=2))

        print("\n[2] Injecting synthetic Midghat track-circuit fault preset...")
        inj = railmind_service.inject_disruption(
            db, {"simulation_id": sim_id, "preset_id": "PRESET-INFRA-MDG-TC-FAIL"}
        )
        print("    disruption:", inj["disruption"]["title"])
        print("    affected_trains:", inj["propagation"].get("affected_trains", []))

        print("\n[3] Running 10-Agent Hierarchical LangGraph Orchestrator (offline deterministic)...")
        ag = railmind_service.execute_agents(db, sim_id, disruption_id=inj["disruption"]["id"])
        print(f"    status={ag['status']} | duration={ag['duration_ms']}ms | retries={ag['retries']}")
        for step in ag["steps"]:
            print(f"    Agent {step['agent_index']:2d} [{step['status']:8s}] {step['agent_name']} ({step['duration_ms']}ms)")
        print("    validation_passed:", ag["validation"]["passed"] if ag["validation"] else None)
        print("    executed:", ag["execution"]["executed"] if ag["execution"] else None)

        print("\n[4] Running Counterfactual Comparison (Baseline vs Conservative vs Optimized vs RL)...")
        cmp_res = railmind_service.compare_scenarios(
            db, sim_id, disruption_id=inj["disruption"]["id"], horizon_steps=20, experiment_name="Bhopal-Itarsi Demo Run"
        )
        for sc in cmp_res["scenarios"]:
            m = sc["metrics"]
            print(
                f"    {sc['strategy']:12s} | solver={sc['solver_status']:10s} | "
                f"delay={m['total_delay_min']:6.2f}m | cost={m['objective_cost']:7.2f} | "
                f"imp={m['improvement_pct']}%"
            )
        print(f"\nDemo experiment saved: {cmp_res['experiment_id']}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
