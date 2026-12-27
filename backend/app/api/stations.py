"""Stations endpoint."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.services.railmind_service import railmind_service

router = APIRouter(tags=["stations"])


@router.get("/stations")
def list_stations(
    simulation_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    try:
        sim = railmind_service.get_simulator(db, simulation_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {
        "simulation_id": sim.state.simulation_id,
        "count": len(sim.state.stations),
        "stations": [s.model_dump(mode="json") for s in sim.state.stations.values()],
    }
