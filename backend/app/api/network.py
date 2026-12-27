"""Network topology and GeoJSON endpoint."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.services.railmind_service import railmind_service

router = APIRouter(tags=["network"])


@router.get("/network")
def get_network(
    simulation_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    import networkx as nx

    from app.engine.graph import RailwayGraph

    try:
        sim = railmind_service.get_simulator(db, simulation_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    graph = RailwayGraph(sim.state)
    return {
        "simulation_id": sim.state.simulation_id,
        "dataset_version": sim.state.dataset_version,
        "data_disclaimer": sim.state.data_disclaimer,
        "stations": [s.model_dump(mode="json") for s in sim.state.stations.values()],
        "track_sections": [t.model_dump(mode="json") for t in sim.state.track_sections.values()],
        "junctions": [j.model_dump(mode="json") for j in sim.state.junctions.values()],
        "geojson": graph.to_geojson_features(),
        "graph_metrics": {
            "node_count": graph.graph.number_of_nodes(),
            "edge_count": graph.graph.number_of_edges(),
            "bottlenecks": graph.bottleneck_stations(top_n=5),
            "components": nx.number_weakly_connected_components(graph.graph)
            if graph.graph.number_of_nodes() > 0
            else 0,
        },
    }
