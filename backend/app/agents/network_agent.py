"""Agent 1: Network Analysis Agent using NetworkX graph topology, routes, and bottlenecks."""

from __future__ import annotations

import time
from datetime import UTC, datetime
from typing import Any

import networkx as nx

from app.core.contracts import AgentStepRecord
from app.core.state import Direction, SimulationState, TrainStatus


def build_corridor_graph(state: SimulationState, available_only: bool = False) -> nx.MultiDiGraph:
    """Construct a directed multigraph directly from authoritative SimulationState."""
    graph = nx.MultiDiGraph()
    for st in state.stations.values():
        graph.add_node(st.id, code=st.code, name=st.name, is_junction=st.is_junction)
    for sec in state.track_sections.values():
        if available_only and not sec.available:
            continue
        speed = sec.active_speed_cap_kmh or sec.permitted_speed_kmh
        travel_min = (sec.length_km / max(speed, 10.0)) * 60.0
        graph.add_edge(
            sec.start_station_id,
            sec.end_station_id,
            key=sec.id,
            section_id=sec.id,
            weight=travel_min,
            line_type=sec.line_type.value,
            available=sec.available,
        )
        if sec.direction == Direction.BIDI:
            graph.add_edge(
                sec.end_station_id,
                sec.start_station_id,
                key=f"{sec.id}_rev",
                section_id=sec.id,
                weight=travel_min,
                line_type=sec.line_type.value,
                available=sec.available,
            )
    return graph


class NetworkAnalysisAgent:
    """Agent 1: Computes corridor connectivity, alternative bypass corridors, and bottlenecks."""

    agent_name = "network_agent"
    agent_index = 1

    def run(self, state: SimulationState) -> tuple[dict[str, Any], AgentStepRecord]:
        t0 = time.perf_counter()
        full_graph = build_corridor_graph(state, available_only=False)
        avail_graph = build_corridor_graph(state, available_only=True)

        # Bottleneck stations ranked by degree and betweenness centrality on simple projection
        simple_avail = nx.DiGraph()
        simple_avail.add_nodes_from(avail_graph.nodes(data=True))
        for u, v, data in avail_graph.edges(data=True):
            w = data.get("weight", 1.0)
            if not simple_avail.has_edge(u, v) or w < simple_avail[u][v]["weight"]:
                simple_avail.add_edge(u, v, weight=w)

        centrality = nx.betweenness_centrality(simple_avail) if len(simple_avail) >= 3 else {}
        bottlenecks = sorted(
            [
                {
                    "station_id": st_id,
                    "degree": int(full_graph.degree(st_id)),
                    "betweenness": round(float(centrality.get(st_id, 0.0)), 4),
                    "is_junction": bool(state.stations[st_id].is_junction),
                }
                for st_id in state.stations
            ],
            key=lambda x: (-x["betweenness"], -x["degree"], x["station_id"]),
        )[:5]

        # Detect alternative bypass edges for unavailable or degraded sections
        alternatives: dict[str, list[str]] = {}
        for sec in state.track_sections.values():
            alts = [
                other.id
                for other in state.track_sections.values()
                if other.id != sec.id
                and other.available
                and (
                    (other.start_station_id == sec.start_station_id and other.end_station_id == sec.end_station_id)
                    or (
                        other.direction == Direction.BIDI
                        and other.start_station_id == sec.end_station_id
                        and other.end_station_id == sec.start_station_id
                    )
                )
            ]
            if alts:
                alternatives[sec.id] = sorted(alts)

        # Check active train route reachability
        disconnected_trains: list[str] = []
        for train in state.trains.values():
            if train.status in (TrainStatus.COMPLETED, TrainStatus.CANCELLED):
                continue
            if (
                train.origin_station_id in avail_graph
                and train.dest_station_id in avail_graph
                and not nx.has_path(avail_graph, train.origin_station_id, train.dest_station_id)
            ):
                disconnected_trains.append(train.id)

        unavailable_sections = [s.id for s in state.track_sections.values() if not s.available]
        report = {
            "node_count": full_graph.number_of_nodes(),
            "edge_count": full_graph.number_of_edges(),
            "available_edge_count": avail_graph.number_of_edges(),
            "unavailable_sections": sorted(unavailable_sections),
            "bypass_alternatives": alternatives,
            "bottleneck_stations": bottlenecks,
            "disconnected_train_ids": sorted(disconnected_trains),
            "weakly_connected": nx.is_weakly_connected(avail_graph) if len(avail_graph) > 0 else True,
        }
        duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        status = "WARN" if (unavailable_sections or disconnected_trains) else "OK"
        step = AgentStepRecord(
            agent_name=self.agent_name,
            agent_index=self.agent_index,
            status=status,
            task="Analyze NetworkX rail topology, bottlenecks, and available bypass corridors.",
            input_summary={"stations": len(state.stations), "sections": len(state.track_sections)},
            output_summary={
                "unavailable_sections": len(unavailable_sections),
                "sections_with_bypasses": len(alternatives),
                "disconnected_trains": len(disconnected_trains),
                "top_bottleneck": bottlenecks[0]["station_id"] if bottlenecks else None,
            },
            duration_ms=duration_ms,
            timestamp=datetime.now(UTC).isoformat(),
        )
        return report, step
