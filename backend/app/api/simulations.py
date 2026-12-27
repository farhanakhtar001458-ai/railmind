"""Simulation lifecycle control endpoints."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.repositories import rail_repo
from app.schemas.api import CreateSimulationRequest, StepSimulationRequest
from app.services.railmind_service import railmind_service

router = APIRouter(tags=["simulations"])


@router.get("/simulations")
def list_simulations(db: Session = Depends(get_db)):
    return {"simulations": railmind_service.list_simulations(db)}


@router.post("/simulations", status_code=201)
def create_simulation(req: CreateSimulationRequest, db: Session = Depends(get_db)):
    sim = railmind_service.create_simulation(
        db=db,
        name=req.name,
        seed=req.seed,
        step_size_sec=req.step_size_sec,
        speed_multiplier=req.speed_multiplier,
    )
    return railmind_service.serialize_simulation(sim.state)


@router.get("/simulations/{simulation_id}")
def get_simulation(simulation_id: str, db: Session = Depends(get_db)):
    try:
        sim = railmind_service.get_simulator(db, simulation_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return railmind_service.serialize_simulation(sim.state)


@router.post("/simulations/{simulation_id}/start")
def start_simulation(simulation_id: str, db: Session = Depends(get_db)):
    try:
        sim = railmind_service.get_simulator(db, simulation_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    sim.start()
    rail_repo.upsert_simulation_run(db, sim.state)
    return railmind_service.serialize_simulation(sim.state)


@router.post("/simulations/{simulation_id}/pause")
def pause_simulation(simulation_id: str, db: Session = Depends(get_db)):
    try:
        sim = railmind_service.get_simulator(db, simulation_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    sim.pause()
    rail_repo.upsert_simulation_run(db, sim.state)
    return railmind_service.serialize_simulation(sim.state)


@router.post("/simulations/{simulation_id}/resume")
def resume_simulation(simulation_id: str, db: Session = Depends(get_db)):
    try:
        sim = railmind_service.get_simulator(db, simulation_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    sim.resume()
    rail_repo.upsert_simulation_run(db, sim.state)
    return railmind_service.serialize_simulation(sim.state)


@router.post("/simulations/{simulation_id}/step")
def step_simulation(
    simulation_id: str,
    req: StepSimulationRequest = StepSimulationRequest(),
    db: Session = Depends(get_db),
):
    try:
        return railmind_service.step_simulation(
            db=db,
            simulation_id=simulation_id,
            steps=req.steps,
            speed_multiplier=req.speed_multiplier,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/simulations/{simulation_id}/reset")
def reset_simulation(simulation_id: str, db: Session = Depends(get_db)):
    try:
        sim = railmind_service.get_simulator(db, simulation_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    sim.reset()
    rail_repo.upsert_simulation_run(db, sim.state)
    rail_repo.save_snapshot(db, sim.state)
    return railmind_service.serialize_simulation(sim.state)
