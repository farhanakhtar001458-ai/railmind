"""Analytics endpoints (network, passengers, delays)."""

from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.services.railmind_service import railmind_service

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/network")
def analytics_network(
    simulation_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    from app.engine.graph import RailwayGraph

    try:
        sim = railmind_service.get_simulator(db, simulation_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    st = sim.state
    graph = RailwayGraph(st)
    section_stats = []
    for sec in st.track_sections.values():
        blocks = [b for b in st.block_sections.values() if b.track_section_id == sec.id]
        occ = sum(1 for b in blocks if b.occupied_by_train_id is not None)
        avail = sum(1 for b in blocks if b.available)
        section_stats.append(
            {
                "section_id": sec.id,
                "start": sec.start_station_id,
                "end": sec.end_station_id,
                "direction": sec.direction.value,
                "length_km": sec.length_km,
                "is_ghat": sec.is_ghat,
                "available": sec.available,
                "occupied_blocks": occ,
                "total_blocks": len(blocks),
                "available_blocks": avail,
                "utilization_pct": round((occ / len(blocks)) * 100.0, 1) if blocks else 0.0,
            }
        )
    return {
        "simulation_id": st.simulation_id,
        "bottlenecks": graph.bottleneck_stations(top_n=6),
        "utilization": st.summary_metrics()["platform_utilization_pct"],
        "section_stats": section_stats,
    }


@router.get("/passengers")
def analytics_passengers(
    simulation_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    from app.engine.passenger import compute_passenger_impact

    try:
        sim = railmind_service.get_simulator(db, simulation_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    st = sim.state
    pax = compute_passenger_impact(st)
    by_train = [
        {
            "train_id": tr.id,
            "service_code": tr.service_code,
            "name": tr.name,
            "category": tr.category.value,
            "passenger_load": tr.passenger_load,
            "passenger_capacity": tr.passenger_capacity,
            "load_pct": round((tr.passenger_load / tr.passenger_capacity) * 100.0, 1)
            if tr.passenger_capacity > 0
            else 0.0,
            "delay_min": round(tr.delay_min, 2),
            "passenger_delay_pax_min": round(tr.passenger_load * tr.delay_min, 2),
        }
        for tr in st.trains.values()
    ]
    return {
        **pax,
        "total_passengers": pax["total_passenger_load"],
        "passenger_weighted_delay": pax["passenger_weighted_delay_min"],
        "total_waiting_min": pax["total_waiting_time_pax_min"],
        "by_train": by_train,
    }


@router.get("/delays")
def analytics_delays(
    simulation_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    from app.engine.prediction import predict_risks

    try:
        sim = railmind_service.get_simulator(db, simulation_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    st = sim.state
    by_category: dict[str, list[float]] = defaultdict(list)
    by_train = []
    for tr in st.trains.values():
        by_category[tr.category.value].append(tr.delay_min)
        by_train.append(
            {
                "train_id": tr.id,
                "service_code": tr.service_code,
                "name": tr.name,
                "category": tr.category.value,
                "delay_min": round(tr.delay_min, 2),
                "status": tr.status.value,
                "passenger_load": tr.passenger_load,
            }
        )
    cat_summary = [
        {
            "category": cat,
            "train_count": len(vals),
            "avg_delay_min": round(sum(vals) / len(vals), 2) if vals else 0.0,
            "total_delay_min": round(sum(vals), 2),
        }
        for cat, vals in sorted(by_category.items())
    ]
    return {
        "simulation_id": st.simulation_id,
        "delay_history": st.total_delay_history[-120:],
        "by_train": sorted(by_train, key=lambda x: x["delay_min"], reverse=True),
        "by_category": cat_summary,
        "predictions": predict_risks(st, seed=st.seed),
    }
