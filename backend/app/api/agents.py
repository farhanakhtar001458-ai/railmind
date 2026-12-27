"""Multi-Agent workflow, event bus, and audit trail endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.events import EventType
from app.core.versioning import StaleStateError
from app.database.session import get_db
from app.repositories import rail_repo
from app.schemas.api import ExecuteAgentsRequest
from app.services.railmind_service import railmind_service

router = APIRouter(tags=["agents"])


@router.get("/simulations/{simulation_id}/agents")
def get_agents(simulation_id: str, db: Session = Depends(get_db)):
    try:
        railmind_service.get_simulator(db, simulation_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {
        "simulation_id": simulation_id,
        "runs": rail_repo.list_recent_agent_runs(db, simulation_id, limit=20),
    }


@router.post("/simulations/{simulation_id}/execute-agents")
def execute_agents(
    simulation_id: str,
    req: ExecuteAgentsRequest = ExecuteAgentsRequest(),
    db: Session = Depends(get_db),
):
    try:
        return railmind_service.execute_agents(
            db=db,
            simulation_id=simulation_id,
            disruption_id=req.disruption_id,
            strategy=req.strategy,
            weights=req.weights,
            auto_execute=req.auto_execute,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except StaleStateError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/simulations/{simulation_id}/events")
def get_events(
    simulation_id: str,
    limit: int = Query(default=100, ge=1, le=500),
    event_type: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    try:
        railmind_service.get_simulator(db, simulation_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    parsed_type = None
    if event_type:
        try:
            parsed_type = EventType(event_type)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=f"Unknown event_type: {event_type}") from exc
    events = railmind_service.event_bus.history(
        simulation_id=simulation_id, limit=limit, event_type=parsed_type
    )
    return {
        "simulation_id": simulation_id,
        "count": len(events),
        "events": [e.model_dump(mode="json") for e in events],
    }


@router.get("/simulations/{simulation_id}/audit")
def get_audit(simulation_id: str, db: Session = Depends(get_db)):
    try:
        railmind_service.get_simulator(db, simulation_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return railmind_service.get_audit_log(db, simulation_id)
