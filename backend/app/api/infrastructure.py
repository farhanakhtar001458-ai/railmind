"""Infrastructure state endpoint (blocks, track circuits, signals, platforms, junctions, points)."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.services.railmind_service import railmind_service

router = APIRouter(tags=["infrastructure"])


@router.get("/infrastructure")
def get_infrastructure(
    simulation_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    from app.engine.occupancy import detect_all_conflicts

    try:
        sim = railmind_service.get_simulator(db, simulation_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    st = sim.state
    conflicts = detect_all_conflicts(st)
    return {
        "simulation_id": st.simulation_id,
        "state_version": st.state_version,
        "track_sections": [t.model_dump(mode="json") for t in st.track_sections.values()],
        "block_sections": [b.model_dump(mode="json") for b in st.block_sections.values()],
        "track_circuits": [tc.model_dump(mode="json") for tc in st.track_circuits.values()],
        "signals": [sg.model_dump(mode="json") for sg in st.signals.values()],
        "platforms": [pf.model_dump(mode="json") for pf in st.platforms.values()],
        "junctions": [j.model_dump(mode="json") for j in st.junctions.values()],
        "points": [p.model_dump(mode="json") for p in st.points.values()],
        "maintenance_windows": [m.model_dump(mode="json") for m in st.maintenance_windows.values()],
        "conflicts": conflicts,
    }
