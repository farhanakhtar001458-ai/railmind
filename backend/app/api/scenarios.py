"""Counterfactual scenario comparison endpoints."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.schemas.api import CompareScenariosRequest
from app.services.railmind_service import railmind_service

router = APIRouter(tags=["scenarios"])


@router.get("/simulations/{simulation_id}/scenarios")
def list_scenarios(simulation_id: str, db: Session = Depends(get_db)):
    try:
        railmind_service.get_simulator(db, simulation_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {
        "simulation_id": simulation_id,
        "scenarios": railmind_service.list_scenarios(db, simulation_id),
    }


@router.post("/simulations/{simulation_id}/compare")
def compare_scenarios(
    simulation_id: str,
    req: CompareScenariosRequest = CompareScenariosRequest(),
    db: Session = Depends(get_db),
):
    allowed = {"baseline", "conservative", "optimized", "rl"}
    invalid = [s for s in req.strategies if s not in allowed]
    if invalid:
        raise HTTPException(status_code=422, detail=f"Invalid strategy names: {', '.join(invalid)}")
    try:
        return railmind_service.compare_scenarios(
            db=db,
            simulation_id=simulation_id,
            disruption_id=req.disruption_id,
            horizon_steps=req.horizon_steps,
            strategies=req.strategies,
            weights=req.weights,
            seed=req.seed,
            save_as_experiment=req.save_as_experiment,
            experiment_name=req.experiment_name,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
