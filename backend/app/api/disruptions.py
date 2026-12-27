"""Disruption catalog, injection, and inspection endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.schemas.api import InjectDisruptionRequest
from app.services.railmind_service import railmind_service

router = APIRouter(tags=["disruptions"])


@router.get("/disruptions")
def list_disruptions(
    simulation_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    from app.data.generator import PRESET_DISRUPTIONS

    try:
        sim = railmind_service.get_simulator(db, simulation_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {
        "simulation_id": sim.state.simulation_id,
        "disruptions": [d.model_dump(mode="json") for d in sim.state.disruptions.values()],
        "presets": PRESET_DISRUPTIONS,
    }


@router.post("/disruptions", status_code=201)
def inject_disruption(req: InjectDisruptionRequest, db: Session = Depends(get_db)):
    try:
        return railmind_service.inject_disruption(db, req.model_dump())
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/disruptions/{disruption_id}")
def get_disruption(
    disruption_id: str,
    simulation_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    try:
        sim = railmind_service.get_simulator(db, simulation_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    d = sim.state.disruptions.get(disruption_id)
    if d is None:
        raise HTTPException(status_code=404, detail=f"Disruption '{disruption_id}' not found.")
    return d.model_dump(mode="json")
