"""Idempotent database seed script for RailMind Bhopal-Itarsi-Jabalpur corridor."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import get_settings
from app.data.generator import build_initial_simulation_state
from app.data.validator import validate_dataset
from app.database.session import SessionLocal, init_db
from app.repositories import rail_repo


def main() -> None:
    settings = get_settings()
    init_db()
    state = build_initial_simulation_state(
        simulation_id="sim-bij-default",
        name="Bhopal-Itarsi-Jabalpur Corridor (Seed 42)",
        seed=settings.default_seed,
        step_size_sec=settings.default_step_size_sec,
    )
    errors = validate_dataset(state)
    if errors:
        print("Dataset validation FAILED:")
        for e in errors:
            print(" -", e)
        sys.exit(1)

    db = SessionLocal()
    try:
        rail_repo.seed_infrastructure_idempotent(db, state)
        rail_repo.upsert_simulation_run(db, state)
        rail_repo.save_snapshot(db, state)
        print(
            f"Seeded RailMind DB successfully: {len(state.stations)} stations, "
            f"{len(state.track_sections)} tracks, {len(state.block_sections)} blocks, "
            f"{len(state.trains)} trains, "
            f"{sum(len(t.stops) for t in state.trains.values())} stops."
        )
    finally:
        db.close()


if __name__ == "__main__":
    main()
