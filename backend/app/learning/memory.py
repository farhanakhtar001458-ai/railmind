"""ResearchMemory: scenario similarity retrieval, adaptive weights, and RL/production isolation."""

from __future__ import annotations

import json
import math
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.core.state import RecoveryStatus, SimulationState, TrainStatus

DEFAULT_RECOMMENDED_WEIGHTS: dict[str, float] = {
    "w_delay": 1.0,
    "w_pax": 0.6,
    "w_conflict": 10.0,
    "w_reroute": 4.0,
}


def extract_scenario_features(state: SimulationState) -> list[float]:
    """Extract normalized 8-D scenario fingerprint vector for cosine similarity lookup."""
    trains = list(state.trains.values())
    n_trains = max(len(trains), 1)
    delayed = sum(1 for t in trains if t.delay_min >= 2.0)
    avg_delay = sum(t.delay_min for t in trains) / n_trains
    pax_delay = sum(t.delay_min * max(t.passenger_load, 1) for t in trains) / 1000.0
    failed_blocks = sum(1 for b in state.block_sections.values() if not b.available)
    occupied_blocks = sum(
        1 for b in state.block_sections.values() if b.occupied_by_train_id is not None
    )
    n_blocks = max(len(state.block_sections), 1)
    active_dis = sum(
        1
        for d in state.disruptions.values()
        if d.recovery_status in (RecoveryStatus.ACTIVE, RecoveryStatus.PENDING)
        and d.start_time_sec <= state.sim_time_sec <= d.start_time_sec + d.duration_sec
    )
    ghat_active = sum(
        1
        for t in trains
        if t.status not in (TrainStatus.COMPLETED, TrainStatus.CANCELLED)
        and t.current_section_id in state.track_sections
        and state.track_sections[t.current_section_id].is_ghat
    )
    return [
        round(min(1.0, delayed / n_trains), 4),
        round(min(1.0, avg_delay / 60.0), 4),
        round(min(1.0, pax_delay / 120.0), 4),
        round(min(1.0, failed_blocks / n_blocks), 4),
        round(min(1.0, occupied_blocks / n_blocks), 4),
        round(min(1.0, active_dis / 5.0), 4),
        round(min(1.0, len(state.missed_connections) / 10.0), 4),
        round(min(1.0, ghat_active / n_trains), 4),
    ]


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    if len(a) != len(b) or not a:
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a <= 1e-12 or norm_b <= 1e-12:
        return 0.0
    return dot / (norm_a * norm_b)


class ResearchMemory:
    """In-memory and JSON-persistable episodic memory separating production and RL records."""

    def __init__(self, max_records: int = 500) -> None:
        self._max_records = max_records
        self.session_records: list[dict[str, Any]] = []
        self.persistent_records: list[dict[str, Any]] = []

    def record_outcome(
        self,
        *,
        simulation_id: str,
        scenario_features: list[float],
        strategy: str,
        weights_used: dict[str, float],
        baseline_delay_min: float,
        selected_delay_min: float,
        improvement_pct: float,
        missed_connections: int,
        solver_status: str,
        source: str = "simulation_run",
        notes: str = "",
        persist: bool = True,
    ) -> dict[str, Any]:
        """Append a structured recovery outcome record with explicit source isolation tag."""
        entry = {
            "record_id": f"mem-{uuid.uuid4().hex[:10]}",
            "timestamp": datetime.now(UTC).isoformat(),
            "simulation_id": simulation_id,
            "source": source,  # "simulation_run" | "rl_training"
            "scenario_features": [float(v) for v in scenario_features],
            "strategy": strategy,
            "weights_used": dict(weights_used),
            "baseline_delay_min": round(float(baseline_delay_min), 2),
            "selected_delay_min": round(float(selected_delay_min), 2),
            "improvement_pct": round(float(improvement_pct), 2),
            "missed_connections": int(missed_connections),
            "solver_status": solver_status,
            "notes": notes,
        }
        self.session_records.append(entry)
        if len(self.session_records) > self._max_records:
            self.session_records = self.session_records[-self._max_records :]
        if persist and source != "rl_training":
            # Production persistent store never mixes RL rollouts into live records.
            self.persistent_records.append(entry)
            if len(self.persistent_records) > self._max_records:
                self.persistent_records = self.persistent_records[-self._max_records :]
        return entry

    def all_records(self, include_rl: bool = False) -> list[dict[str, Any]]:
        """Return deduplicated memory records respecting RL/production isolation."""
        seen: set[str] = set()
        merged: list[dict[str, Any]] = []
        for rec in self.persistent_records + self.session_records:
            rid = rec.get("record_id", "")
            if rid in seen:
                continue
            if not include_rl and rec.get("source") == "rl_training":
                continue
            seen.add(rid)
            merged.append(rec)
        return merged

    def retrieve_similar(
        self,
        features: list[float],
        top_k: int = 3,
        include_rl: bool = False,
    ) -> list[dict[str, Any]]:
        """Retrieve top-k historical scenarios ranked by cosine similarity."""
        pool = self.all_records(include_rl=include_rl)
        scored: list[tuple[float, dict[str, Any]]] = []
        for rec in pool:
            sim = _cosine_similarity(features, rec.get("scenario_features", []))
            enriched = dict(rec)
            enriched["similarity"] = round(sim, 4)
            scored.append((sim, enriched))
        scored.sort(key=lambda item: (-item[0], -item[1].get("improvement_pct", 0.0)))
        return [item[1] for item in scored[: max(1, top_k)]]

    def recommend_weights(
        self,
        state: SimulationState,
        top_k: int = 3,
    ) -> dict[str, float]:
        """Recommend adaptive CP-SAT planning weights from similar successful production outcomes."""
        features = extract_scenario_features(state)
        similar = [
            rec
            for rec in self.retrieve_similar(features, top_k=top_k, include_rl=False)
            if rec.get("similarity", 0.0) >= 0.45 and rec.get("improvement_pct", 0.0) > 0.0
        ]
        if not similar:
            return dict(DEFAULT_RECOMMENDED_WEIGHTS)

        total_w = 0.0
        accum = dict.fromkeys(DEFAULT_RECOMMENDED_WEIGHTS, 0.0)
        for rec in similar:
            trust = max(0.05, rec["similarity"]) * (1.0 + min(rec["improvement_pct"], 100.0) / 100.0)
            weights = rec.get("weights_used", {})
            total_w += trust
            for key, default_val in DEFAULT_RECOMMENDED_WEIGHTS.items():
                accum[key] += trust * float(weights.get(key, default_val))

        if total_w <= 1e-9:
            return dict(DEFAULT_RECOMMENDED_WEIGHTS)
        return {k: round(max(0.1, v / total_w), 3) for k, v in accum.items()}

    def save_json(self, path: str | Path) -> Path:
        """Persist production records safely as JSON (zero pickle usage)."""
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "schema_version": "railmind-memory-v1.0",
            "saved_at": datetime.now(UTC).isoformat(),
            "persistent_records": self.persistent_records,
        }
        target.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return target

    def load_json(self, path: str | Path) -> int:
        """Load persisted production JSON records safely."""
        target = Path(path)
        if not target.exists():
            return 0
        payload = json.loads(target.read_text(encoding="utf-8"))
        records = payload.get("persistent_records", [])
        clean = [r for r in records if isinstance(r, dict) and r.get("source") != "rl_training"]
        self.persistent_records = clean[-self._max_records :]
        return len(self.persistent_records)
