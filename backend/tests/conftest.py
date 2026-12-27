"""Pytest fixtures ensuring isolated temp SQLite database per test session."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

os.environ["APP_ENV"] = "test"
os.environ["RATE_LIMIT_PER_MIN"] = "1000"


@pytest.fixture()
def fresh_state():
    from app.data.generator import build_initial_simulation_state

    return build_initial_simulation_state(
        simulation_id="sim-test",
        name="Test Corridor",
        seed=42,
        step_size_sec=10,
    )


@pytest.fixture()
def api_client(tmp_path):
    from fastapi.testclient import TestClient

    from app.database.session import init_db, reconfigure_database
    from app.main import create_app
    from app.services.railmind_service import railmind_service

    db_path = tmp_path / "test_railmind.db"
    reconfigure_database(f"sqlite:///{db_path}")
    init_db()
    # Clear cached simulators cleanly for isolation
    railmind_service._simulators.clear()
    railmind_service.event_bus.clear()

    app = create_app()
    with TestClient(app) as client:
        yield client
