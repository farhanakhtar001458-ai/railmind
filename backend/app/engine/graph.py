"""NetworkX railway corridor graph, routing, bypass search, centrality, and GeoJSON export."""

from __future__ import annotations

from typing import Any

import networkx as nx

from app.core.state import Direction, SimulationState, TrackSection


class RailwayGraph:
    """Directed multi-graph representation of the RailMind corridor."""

    def __init__(self, state: SimulationState) -> None:
        self.state = state
        self.graph = nx.MultiDiGraph()
        self.rebuild(state)

    def rebuild(self, state: SimulationState | None = None) -> None:
        """Rebuild graph nodes and edges from authoritative SimulationState."""
        if state is not None:
            self.state = state
        g = nx.MultiDiGraph()

        for st_id in sorted(self.state.stations):
            st = self.state.stations[st_id]
            g.add_node(
                st_id,
                code=st.code,
                name=st.name,
                lat=st.lat,
                lon=st.lon,
                chainage_km=st.chainage_km,
                is_junction=st.is_junction,
                is_terminal=st.is_terminal,
            )

        for sec_id in sorted(self.state.track_sections):
            sec = self.state.track_sections[sec_id]
            weight_min = self._edge_weight_min(sec)
            g.add_edge(
                sec.start_station_id,
                sec.end_station_id,
                key=sec_id,
                section_id=sec_id,
                weight=weight_min,
                length_km=sec.length_km,
                direction=sec.direction.value,
                line_type=sec.line_type.value,
                available=sec.available,
                is_ghat=sec.is_ghat,
            )
            if sec.direction in (Direction.BIDI, Direction.LOOP):
                g.add_edge(
                    sec.end_station_id,
                    sec.start_station_id,
                    key=sec_id,
                    section_id=sec_id,
                    weight=weight_min,
                    length_km=sec.length_km,
                    direction=sec.direction.value,
                    line_type=sec.line_type.value,
                    available=sec.available,
                    is_ghat=sec.is_ghat,
                )

        self.graph = g

    def _edge_weight_min(self, sec: TrackSection) -> float:
        eff_speed = sec.permitted_speed_kmh
        if sec.active_speed_cap_kmh is not None:
            eff_speed = min(eff_speed, sec.active_speed_cap_kmh)
        # Prefer MAIN lines slightly over RELIEF lines when both are open and equal
        penalty = 0.05 if sec.line_type.value != "MAIN" else 0.0
        return round((sec.length_km / max(eff_speed, 5.0)) * 60.0 + penalty, 4)

    def _filtered_digraph(
        self,
        direction: Direction | None = None,
        available_only: bool = True,
        exclude_sections: set[str] | None = None,
    ) -> nx.DiGraph:
        """Project MultiDiGraph into a simple weighted DiGraph picking the best allowed edge per (u, v)."""
        excluded = exclude_sections or set()
        dg = nx.DiGraph()
        for n, data in self.graph.nodes(data=True):
            dg.add_node(n, **data)

        for u, v, sec_id, data in sorted(self.graph.edges(keys=True, data=True)):
            if sec_id in excluded:
                continue
            sec = self.state.track_sections[sec_id]
            if available_only and not self._is_section_traversable(sec):
                continue
            if direction is not None and sec.direction not in (direction, Direction.BIDI, Direction.LOOP):
                continue
            weight = data["weight"]
            if not dg.has_edge(u, v) or weight < dg[u][v]["weight"]:
                dg.add_edge(u, v, weight=weight, section_id=sec_id)
        return dg

    def _is_section_traversable(self, sec: TrackSection) -> bool:
        if not sec.available:
            return False
        # Require all blocks of the section to be available (ignoring occupancy for routing)
        blocks = [b for b in self.state.block_sections.values() if b.track_section_id == sec.id]
        return all(b.available for b in blocks)

    def shortest_route(
        self,
        origin_id: str,
        dest_id: str,
        direction: Direction | None = None,
        available_only: bool = True,
        exclude_sections: set[str] | None = None,
    ) -> list[str]:
        """Return ordered track section IDs for the lowest-travel-time path."""
        if origin_id == dest_id:
            return []
        if origin_id not in self.graph or dest_id not in self.graph:
            return []

        dg = self._filtered_digraph(
            direction=direction,
            available_only=available_only,
            exclude_sections=exclude_sections,
        )
        try:
            stations = nx.shortest_path(dg, origin_id, dest_id, weight="weight")
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            return []
        return [dg[stations[i]][stations[i + 1]]["section_id"] for i in range(len(stations) - 1)]

    def alternative_routes(
        self,
        origin_id: str,
        dest_id: str,
        k: int = 3,
        direction: Direction | None = None,
        available_only: bool = True,
        exclude_sections: set[str] | None = None,
    ) -> list[list[str]]:
        """Return up to k distinct section routes ranked by travel time."""
        base_excluded = set(exclude_sections or set())
        routes: list[list[str]] = []
        seen: set[tuple[str, ...]] = set()

        first = self.shortest_route(
            origin_id, dest_id, direction=direction, available_only=available_only, exclude_sections=base_excluded
        )
        if not first:
            return []
        routes.append(first)
        seen.add(tuple(first))

        # Iteratively exclude individual sections from discovered paths to collect true section detours
        candidates: list[tuple[float, list[str]]] = []
        queue: list[list[str]] = [first]
        expanded: set[tuple[str, ...]] = set()

        while queue and len(routes) < k:
            current = queue.pop(0)
            key = tuple(current)
            if key in expanded:
                continue
            expanded.add(key)
            for sec_id in current:
                alt = self.shortest_route(
                    origin_id,
                    dest_id,
                    direction=direction,
                    available_only=available_only,
                    exclude_sections=base_excluded | {sec_id},
                )
                if alt and tuple(alt) not in seen:
                    cost = sum(self._edge_weight_min(self.state.track_sections[s]) for s in alt)
                    candidates.append((cost, alt))
                    seen.add(tuple(alt))
            candidates.sort(key=lambda item: (item[0], item[1]))
            while candidates and len(routes) < k:
                _, nxt = candidates.pop(0)
                routes.append(nxt)
                queue.append(nxt)

        return routes[:k]

    def find_bypass_section(
        self,
        blocked_section_id: str,
        origin_id: str | None = None,
        dest_id: str | None = None,
    ) -> list[str]:
        """Find available bypass section sequence around a blocked track section.

        Checks direct parallel bypasses between the blocked section's endpoints first,
        then falls back to bypassing via neighboring relief corridors (e.g., BKA->BNI
        skipping MDG).
        """
        sec = self.state.track_sections.get(blocked_section_id)
        if sec is None:
            return []
        src = origin_id or sec.start_station_id
        dst = dest_id or sec.end_station_id

        direct = self.shortest_route(
            src, dst, direction=sec.direction if sec.direction != Direction.BIDI else None,
            available_only=True, exclude_sections={blocked_section_id},
        )
        if direct:
            return direct

        # Try ignoring direction restriction for single-line working over parallel track
        return self.shortest_route(
            src, dst, direction=None, available_only=True, exclude_sections={blocked_section_id}
        )

    def affected_routes(self, entity_ids: list[str]) -> list[str]:
        """Return sorted train IDs whose remaining routes touch any of the given entities."""
        target_sections: set[str] = set()
        target_stations: set[str] = set()

        for eid in entity_ids:
            if eid in self.state.track_sections:
                target_sections.add(eid)
            elif eid in self.state.block_sections:
                target_sections.add(self.state.block_sections[eid].track_section_id)
            elif eid in self.state.track_circuits:
                blk_id = self.state.track_circuits[eid].block_section_id
                if blk_id in self.state.block_sections:
                    target_sections.add(self.state.block_sections[blk_id].track_section_id)
            elif eid in self.state.signals:
                blk_id = self.state.signals[eid].block_section_id
                if blk_id in self.state.block_sections:
                    target_sections.add(self.state.block_sections[blk_id].track_section_id)
            elif eid in self.state.platforms:
                target_stations.add(self.state.platforms[eid].station_id)
            elif eid in self.state.stations:
                target_stations.add(eid)
            elif eid in self.state.junctions:
                target_stations.add(self.state.junctions[eid].station_id)
            elif eid in self.state.points:
                j_id = self.state.points[eid].junction_id
                if j_id in self.state.junctions:
                    target_stations.add(self.state.junctions[j_id].station_id)

        affected: list[str] = []
        for tr_id in sorted(self.state.trains):
            tr = self.state.trains[tr_id]
            if tr_id in entity_ids:
                affected.append(tr_id)
                continue
            rem_sections = tr.route_section_ids[tr.route_index :]
            if any(s in target_sections for s in rem_sections):
                affected.append(tr_id)
                continue
            if any(s in target_stations for s in (st.station_id for st in tr.stops[tr.next_stop_index :])):
                affected.append(tr_id)
                continue
            if tr.current_platform_id in entity_ids:
                affected.append(tr_id)

        return affected

    def bottleneck_stations(self, top_n: int = 5) -> list[dict[str, Any]]:
        """Rank corridor stations by weighted directed betweenness centrality."""
        dg = self._filtered_digraph(direction=None, available_only=False)
        if len(dg) == 0:
            return []
        centrality = nx.betweenness_centrality(dg, weight="weight", normalized=True)
        ranked = sorted(
            centrality.items(),
            key=lambda item: (-round(item[1], 6), -dg.degree(item[0]), item[0]),
        )[:top_n]
        results: list[dict[str, Any]] = []
        for st_id, score in ranked:
            st = self.state.stations[st_id]
            results.append(
                {
                    "station_id": st_id,
                    "name": st.name,
                    "betweenness_centrality": round(score, 4),
                    "degree": int(dg.degree(st_id)),
                    "is_junction": st.is_junction,
                    "platform_count": sum(1 for p in self.state.platforms.values() if p.station_id == st_id),
                }
            )
        return results

    def reachability(self, origin_id: str, available_only: bool = True) -> set[str]:
        """Return station IDs reachable from origin_id under current availability."""
        if origin_id not in self.graph:
            return set()
        dg = self._filtered_digraph(direction=None, available_only=available_only)
        if origin_id not in dg:
            return set()
        return set(nx.descendants(dg, origin_id)) | {origin_id}

    def to_geojson_features(self) -> dict[str, Any]:
        """Export stations (Point) and track sections (LineString) as a GeoJSON FeatureCollection."""
        features: list[dict[str, Any]] = []

        for st_id in sorted(self.state.stations):
            st = self.state.stations[st_id]
            pf_count = sum(1 for p in self.state.platforms.values() if p.station_id == st_id)
            occ_pf = sum(
                1 for p in self.state.platforms.values() if p.station_id == st_id and p.occupied_by_train_id
            )
            features.append(
                {
                    "type": "Feature",
                    "id": st_id,
                    "geometry": {"type": "Point", "coordinates": [st.lon, st.lat]},
                    "properties": {
                        "feature_type": "station",
                        "id": st.id,
                        "code": st.code,
                        "name": st.name,
                        "chainage_km": st.chainage_km,
                        "elevation_m": st.elevation_m,
                        "division": st.division,
                        "is_junction": st.is_junction,
                        "is_terminal": st.is_terminal,
                        "coord_source": st.coord_source,
                        "platform_count": pf_count,
                        "occupied_platforms": occ_pf,
                    },
                }
            )

        for sec_id in sorted(self.state.track_sections):
            sec = self.state.track_sections[sec_id]
            a = self.state.stations[sec.start_station_id]
            b = self.state.stations[sec.end_station_id]
            blocks = [bl for bl in self.state.block_sections.values() if bl.track_section_id == sec_id]
            occ_count = sum(1 for bl in blocks if bl.occupied_by_train_id is not None)
            avail_blocks = sum(1 for bl in blocks if bl.available)
            features.append(
                {
                    "type": "Feature",
                    "id": sec_id,
                    "geometry": {
                        "type": "LineString",
                        "coordinates": [[a.lon, a.lat], [b.lon, b.lat]],
                    },
                    "properties": {
                        "feature_type": "track_section",
                        "id": sec.id,
                        "start_station_id": sec.start_station_id,
                        "end_station_id": sec.end_station_id,
                        "length_km": sec.length_km,
                        "direction": sec.direction.value,
                        "line_type": sec.line_type.value,
                        "permitted_speed_kmh": sec.permitted_speed_kmh,
                        "active_speed_cap_kmh": sec.active_speed_cap_kmh,
                        "is_ghat": sec.is_ghat,
                        "available": sec.available,
                        "block_count": len(blocks),
                        "available_blocks": avail_blocks,
                        "occupied_blocks": occ_count,
                    },
                }
            )

        return {"type": "FeatureCollection", "features": features}
