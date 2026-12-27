"""Research Lab endpoints: reproducible experiments, ML prediction benchmarks, and RL training."""

from functools import lru_cache

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database.session import get_db
from app.repositories import rail_repo
from app.schemas.api import CreateExperimentRequest, TrainRLRequest
from app.services.railmind_service import railmind_service

router = APIRouter(prefix="/research", tags=["research"])


@lru_cache(maxsize=8)
def _cached_prediction_benchmark(seed: int) -> dict:
    from app.engine.prediction import MLDelayPredictor

    predictor = MLDelayPredictor(seed=seed)
    bench_raw = predictor.train()
    return {
        **bench_raw,
        "selected_model": bench_raw["model_type"],
        "baseline": {
            "mae_min": bench_raw["baseline_mae_min"],
            "rmse_min": bench_raw["baseline_rmse_min"],
        },
        "ridge": {
            "mae_min": bench_raw["ridge_mae_min"],
            "rmse_min": bench_raw["ridge_rmse_min"],
            "r2_score": bench_raw["ridge_r2_score"],
        },
        "gbr": {
            "mae_min": bench_raw["gbr_mae_min"],
            "rmse_min": bench_raw["gbr_rmse_min"],
            "r2_score": bench_raw["gbr_r2_score"],
        },
    }


@router.get("/experiments")
def list_experiments(db: Session = Depends(get_db)):
    return {"experiments": railmind_service.list_experiments(db)}


@router.post("/experiments", status_code=201)
def create_experiment(req: CreateExperimentRequest, db: Session = Depends(get_db)):
    """Run reproducible experiment on an isolated cloned snapshot (never mutates live run)."""
    sim_id = req.simulation_id or railmind_service.ensure_default_simulation(db)
    try:
        return railmind_service.compare_scenarios(
            db=db,
            simulation_id=sim_id,
            disruption_id=None,
            preset_disruption_id=req.preset_disruption_id,
            horizon_steps=req.horizon_steps,
            strategies=req.strategies,
            weights=req.weights,
            seed=req.seed,
            save_as_experiment=True,
            experiment_name=req.name,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/metrics")
def get_research_metrics(db: Session = Depends(get_db)):
    sim_id = railmind_service.ensure_default_simulation(db)
    sim = railmind_service.get_simulator(db, sim_id)
    bench = _cached_prediction_benchmark(sim.state.seed)
    exps = railmind_service.list_experiments(db, limit=10)
    models = railmind_service.list_learning_models(db)
    return {
        "prediction_benchmark": bench,
        "summary": {
            "experiment_count": len(exps),
            "model_count": len(models),
            "dataset_version": sim.state.dataset_version,
            "default_seed": sim.state.seed,
            "active_policy_version": sim.state.active_policy_version,
        },
    }


@router.get("/models")
def list_models(db: Session = Depends(get_db)):
    return {"models": railmind_service.list_learning_models(db)}


@router.post("/models/train", status_code=201)
def train_rl_model(req: TrainRLRequest, db: Session = Depends(get_db)):
    from pathlib import Path

    from app.learning.training import train_rl_policy

    settings = get_settings()
    artifact_file = Path(settings.model_dir) / f"linear-q-s{req.seed}-ep{req.episodes}.json"
    train_meta = train_rl_policy(
        seed=req.seed,
        episodes=req.episodes,
        eval_seed=req.eval_seed,
        lr=req.learning_rate,
        eval_episodes=req.eval_episodes,
        artifact_path=artifact_file,
    )
    eval_result = train_meta["evaluation"]
    rec = rail_repo.save_learning_model(
        db=db,
        name=req.name,
        algorithm="REINFORCE-LinearPolicy (NumPy)",
        policy_version=train_meta["policy_version"],
        dataset_version=settings.dataset_version,
        seed=req.seed,
        hyperparams=train_meta["hyperparameters"],
        training_episodes=req.episodes,
        artifact_path=train_meta.get("artifact_path"),
        eval_result=eval_result,
    )
    return {
        "model": {
            "id": rec.id,
            "name": rec.name,
            "algorithm": rec.algorithm,
            "policy_version": rec.policy_version,
            "is_active": rec.is_active,
            "training_episodes": rec.training_episodes,
            "seed": rec.seed,
            "artifact_path": rec.artifact_path,
        },
        "training": train_meta,
        "evaluation": eval_result,
    }
