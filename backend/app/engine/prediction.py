"""Deterministic physics-based delay predictor and scikit-learn held-out ML risk model."""

from __future__ import annotations

import math
from functools import lru_cache
from typing import Any

import numpy as np
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, r2_score, root_mean_squared_error
from sklearn.model_selection import train_test_split

from app.core.state import RecoveryStatus, SimulationState, TrainState, TrainStatus
from app.engine.constraints import blocks_for_section, is_section_usable

FEATURE_NAMES: list[str] = [
    "current_delay_min",
    "section_utilization",
    "disruption_severity",
    "speed_cap_ratio",
    "junction_degree",
    "pax_load_ratio",
    "is_ghat",
    "upstream_train_delay_min",
]


def _extract_train_features(state: SimulationState, train: TrainState) -> list[float]:
    """Extract deterministic normalized/physical feature vector for a single train."""
    sec_id = train.current_section_id
    if sec_id is None and train.route_index < len(train.route_section_ids):
        sec_id = train.route_section_ids[train.route_index]
    sec = state.track_sections.get(sec_id) if sec_id else None

    # Section utilization from occupied/reserved blocks on current + next section
    rel_secs = [s for s in (sec_id,) if s]
    if train.route_index + 1 < len(train.route_section_ids):
        rel_secs.append(train.route_section_ids[train.route_index + 1])
    total_blocks = 0
    busy_blocks = 0
    for sid in rel_secs:
        blks = blocks_for_section(state, sid)
        total_blocks += len(blks)
        busy_blocks += sum(
            1
            for b in blks
            if b.occupied_by_train_id not in (None, train.id)
            or b.reserved_by_train_id not in (None, train.id)
            or not b.available
        )
    sec_util = busy_blocks / max(total_blocks, 1)

    # Max active disruption severity affecting train or its immediate sections
    dis_sev = 0.0
    for dis in state.disruptions.values():
        if dis.recovery_status in (RecoveryStatus.RESOLVED, RecoveryStatus.MITIGATED):
            continue
        if dis.start_time_sec <= state.sim_time_sec <= dis.start_time_sec + dis.duration_sec:
            if train.id in dis.affected_entities or any(s in dis.affected_entities for s in rel_secs):
                dis_sev = max(dis_sev, float(dis.severity))
            else:
                dis_sev = max(dis_sev, float(dis.severity) * 0.2)

    speed_cap_ratio = 1.0
    is_ghat = 0.0
    junction_degree = 2.0
    if sec is not None:
        if sec.active_speed_cap_kmh is not None and sec.permitted_speed_kmh > 0:
            speed_cap_ratio = max(0.1, min(1.0, sec.active_speed_cap_kmh / sec.permitted_speed_kmh))
        if not is_section_usable(state, sec.id)[0]:
            speed_cap_ratio = 0.1
        is_ghat = 1.0 if sec.is_ghat or sec.gradient_pct >= 0.8 else 0.0
        for jn in state.junctions.values():
            if sec.id in jn.connected_track_ids:
                junction_degree = max(junction_degree, float(len(jn.connected_track_ids)))

    pax_ratio = train.passenger_load / max(train.passenger_capacity, 1)

    # Upstream train delay proxy: highest delay of other trains on same or next section
    upstream_delay = 0.0
    for other in state.trains.values():
        if other.id == train.id or other.status in (TrainStatus.COMPLETED, TrainStatus.CANCELLED):
            continue
        if other.current_section_id in rel_secs:
            upstream_delay = max(upstream_delay, other.delay_min)

    return [
        float(train.delay_min),
        float(sec_util),
        float(dis_sev),
        float(speed_cap_ratio),
        float(junction_degree),
        float(pax_ratio),
        float(is_ghat),
        float(upstream_delay),
    ]


class DeterministicDelayPredictor:
    """Physics/rule-based baseline predictor for delay propagation and risk probabilities."""

    def predict_delta_from_features(self, features: np.ndarray) -> np.ndarray:
        """Vectorized deterministic formula estimating additional propagation delay (minutes)."""
        cur_delay = features[:, 0]
        util = features[:, 1]
        dis_sev = features[:, 2]
        cap_ratio = features[:, 3]
        junc_deg = features[:, 4]
        is_ghat = features[:, 6]
        up_delay = features[:, 7]
        delta = (
            0.18 * cur_delay
            + 3.5 * util
            + 1.8 * dis_sev
            + 4.5 * np.maximum(0.0, 1.0 - cap_ratio)
            + 0.35 * np.maximum(0.0, junc_deg - 2.0)
            + 1.2 * is_ghat
            + 0.25 * up_delay
        )
        return np.maximum(0.0, delta)

    def predict(self, state: SimulationState) -> dict[str, Any]:
        """Compute per-train delay forecasts, uncertainty bands, and corridor risk scores."""
        active_trains = [
            t
            for t in state.trains.values()
            if t.status not in (TrainStatus.COMPLETED, TrainStatus.CANCELLED)
        ]
        per_train: list[dict[str, Any]] = []
        if not active_trains:
            return {
                "predictor": "deterministic_physics_v1",
                "train_forecasts": [],
                "junction_congestion_risk": 0.0,
                "platform_conflict_risk": 0.0,
                "block_conflict_risk": 0.0,
                "passenger_connection_risk": 0.0,
                "uncertainty_band_min": [0.0, 0.0],
            }

        feat_mat = np.array([_extract_train_features(state, t) for t in active_trains], dtype=np.float64)
        deltas = self.predict_delta_from_features(feat_mat)

        max_util = float(np.max(feat_mat[:, 1]))
        max_dis = float(np.max(feat_mat[:, 2]))
        total_delta = 0.0
        for idx, train in enumerate(active_trains):
            delta = float(deltas[idx])
            pred_total = round(train.delay_min + delta, 2)
            spread = round(max(0.8, 0.18 * pred_total + 0.5 * feat_mat[idx, 2]), 2)
            total_delta += delta
            per_train.append(
                {
                    "train_id": train.id,
                    "service_code": train.service_code,
                    "current_delay_min": round(train.delay_min, 2),
                    "predicted_delta_min": round(delta, 2),
                    "predicted_total_delay_min": pred_total,
                    "uncertainty_low_min": round(max(train.delay_min, pred_total - spread), 2),
                    "uncertainty_high_min": round(pred_total + spread, 2),
                    "risk_level": "HIGH" if pred_total >= 15.0 else ("MEDIUM" if pred_total >= 5.0 else "LOW"),
                }
            )

        # Corridor risk indices strictly in [0.0, 1.0]
        junc_busy = 0
        for jn in state.junctions.values():
            if len(jn.active_routes) >= 2 or not jn.available:
                junc_busy += 1
        junction_risk = min(
            1.0,
            0.45 * (junc_busy / max(len(state.junctions), 1)) + 0.35 * max_util + 0.2 * (max_dis / 5.0),
        )

        # Platform contention risk
        station_plat_demand: dict[str, int] = {}
        for t in active_trains:
            if t.stops and t.next_stop_index < len(t.stops):
                st_id = t.stops[t.next_stop_index].station_id
                station_plat_demand[st_id] = station_plat_demand.get(st_id, 0) + 1
        plat_ratio_max = 0.0
        for st_id, count in station_plat_demand.items():
            free_plats = sum(
                1 for p in state.platforms.values() if p.station_id == st_id and p.available
            )
            plat_ratio_max = max(plat_ratio_max, count / max(free_plats, 1))
        platform_risk = min(1.0, max(0.0, (plat_ratio_max - 0.5) * 0.9))

        failed_blocks = sum(1 for b in state.block_sections.values() if not b.available)
        occupied_blocks = sum(
            1 for b in state.block_sections.values() if b.occupied_by_train_id is not None
        )
        block_risk = min(
            1.0,
            (occupied_blocks + 3.0 * failed_blocks) / max(len(state.block_sections), 1),
        )

        # Passenger connection risk
        conn_total = 0
        conn_at_risk = 0
        for t in active_trains:
            for s in t.stops:
                if not s.connection_train_id:
                    continue
                conn_total += 1
                window = s.connection_window_min if s.connection_window_min is not None else 10.0
                if t.delay_min >= max(2.0, window - 4.0):
                    conn_at_risk += 1
        pax_conn_risk = (
            min(1.0, conn_at_risk / max(conn_total, 1))
            if conn_total > 0
            else min(1.0, sum(1 for t in active_trains if t.delay_min >= 8.0) / max(len(active_trains), 1))
        )

        avg_spread = round(
            sum(f["uncertainty_high_min"] - f["predicted_total_delay_min"] for f in per_train)
            / max(len(per_train), 1),
            2,
        )
        return {
            "predictor": "deterministic_physics_v1",
            "train_forecasts": per_train,
            "mean_predicted_delta_min": round(total_delta / max(len(active_trains), 1), 2),
            "junction_congestion_risk": round(junction_risk, 3),
            "platform_conflict_risk": round(platform_risk, 3),
            "block_conflict_risk": round(block_risk, 3),
            "passenger_connection_risk": round(pax_conn_risk, 3),
            "uncertainty_band_min": [round(-avg_spread, 2), avg_spread],
        }


def _generate_synthetic_rollout_dataset(
    n_samples: int = 400, seed: int = 42
) -> tuple[np.ndarray, np.ndarray]:
    """Generate deterministic synthetic corridor rollout samples for ML training/eval."""
    rng = np.random.default_rng(seed)
    current_delay = rng.uniform(0.0, 45.0, size=n_samples)
    sec_util = rng.uniform(0.0, 1.0, size=n_samples)
    dis_sev = rng.integers(0, 6, size=n_samples).astype(np.float64)
    cap_ratio = rng.uniform(0.15, 1.0, size=n_samples)
    junc_deg = rng.integers(2, 7, size=n_samples).astype(np.float64)
    pax_ratio = rng.uniform(0.2, 1.25, size=n_samples)
    is_ghat = rng.binomial(1, 0.25, size=n_samples).astype(np.float64)
    up_delay = rng.uniform(0.0, 35.0, size=n_samples)

    X = np.column_stack(
        [current_delay, sec_util, dis_sev, cap_ratio, junc_deg, pax_ratio, is_ghat, up_delay]
    )

    # Queueing-inspired nonlinear ground-truth propagation delay with seeded noise.
    nonlinear_queue = 6.0 * (sec_util**2) + 0.12 * current_delay * sec_util
    disruption_spike = (dis_sev**1.3) * 1.45 * (1.0 + 0.35 * is_ghat)
    cap_penalty = 8.5 * np.maximum(0.0, 1.0 - cap_ratio) ** 1.4
    knock_on = 0.38 * up_delay * (0.4 + sec_util)
    dwell_pressure = 2.0 * np.maximum(0.0, pax_ratio - 0.7)
    junc_wait = 0.55 * (junc_deg - 2.0) * sec_util
    noise = rng.normal(0.0, 1.35, size=n_samples)
    y = np.maximum(0.0, nonlinear_queue + disruption_spike + cap_penalty + knock_on + dwell_pressure + junc_wait + noise)
    return X, y


class MLDelayPredictor:
    """Scikit-learn Ridge & GradientBoosting delay propagation model with honest held-out evaluation."""

    def __init__(self, seed: int = 42, n_samples: int = 400) -> None:
        self.seed = seed
        self.n_samples = n_samples
        self.baseline = DeterministicDelayPredictor()
        self.ridge_model = Ridge(alpha=1.0)
        self.gbr_model = GradientBoostingRegressor(
            n_estimators=80, max_depth=3, learning_rate=0.08, random_state=seed
        )
        self.selected_model_name = "GradientBoostingRegressor"
        self.selected_model: Ridge | GradientBoostingRegressor = self.gbr_model
        self.metrics: dict[str, Any] = {}
        self.trained = False

    def train(self) -> dict[str, Any]:
        """Train on 80% synthetic rollout split and report honest metrics on held-out 20%."""
        X, y = _generate_synthetic_rollout_dataset(n_samples=self.n_samples, seed=self.seed)
        X_train, X_test, y_train, y_test = train_test_split(
            X, y, test_size=0.2, random_state=self.seed
        )

        self.ridge_model.fit(X_train, y_train)
        self.gbr_model.fit(X_train, y_train)

        ridge_pred = np.maximum(0.0, self.ridge_model.predict(X_test))
        gbr_pred = np.maximum(0.0, self.gbr_model.predict(X_test))
        base_pred = self.baseline.predict_delta_from_features(X_test)

        ridge_mae = float(mean_absolute_error(y_test, ridge_pred))
        ridge_rmse = float(root_mean_squared_error(y_test, ridge_pred))
        ridge_r2 = float(r2_score(y_test, ridge_pred))

        gbr_mae = float(mean_absolute_error(y_test, gbr_pred))
        gbr_rmse = float(root_mean_squared_error(y_test, gbr_pred))
        gbr_r2 = float(r2_score(y_test, gbr_pred))

        base_mae = float(mean_absolute_error(y_test, base_pred))
        base_rmse = float(root_mean_squared_error(y_test, base_pred))

        if gbr_mae <= ridge_mae:
            self.selected_model = self.gbr_model
            self.selected_model_name = "GradientBoostingRegressor"
            sel_mae, sel_rmse, sel_r2 = gbr_mae, gbr_rmse, gbr_r2
        else:
            self.selected_model = self.ridge_model
            self.selected_model_name = "Ridge"
            sel_mae, sel_rmse, sel_r2 = ridge_mae, ridge_rmse, ridge_r2

        self.trained = True
        self.metrics = {
            "model_type": self.selected_model_name,
            "dataset_origin": "synthetic_corridor_rollout_v1",
            "seed": self.seed,
            "split_ratio": "80/20",
            "train_samples": len(X_train),
            "test_samples": len(X_test),
            "feature_names": FEATURE_NAMES,
            "mae_min": round(sel_mae, 3),
            "rmse_min": round(sel_rmse, 3),
            "r2_score": round(sel_r2, 4),
            "ridge_mae_min": round(ridge_mae, 3),
            "ridge_rmse_min": round(ridge_rmse, 3),
            "ridge_r2_score": round(ridge_r2, 4),
            "gbr_mae_min": round(gbr_mae, 3),
            "gbr_rmse_min": round(gbr_rmse, 3),
            "gbr_r2_score": round(gbr_r2, 4),
            "baseline_mae_min": round(base_mae, 3),
            "baseline_rmse_min": round(base_rmse, 3),
            "note": "Evaluated on held-out synthetic split; not validated against live Indian Railways telemetry.",
        }
        return self.metrics

    def predict_deltas(self, state: SimulationState) -> tuple[list[dict[str, Any]], float]:
        """Predict per-train delay propagation delta (minutes) using trained sklearn model."""
        if not self.trained:
            self.train()
        active_trains = [
            t
            for t in state.trains.values()
            if t.status not in (TrainStatus.COMPLETED, TrainStatus.CANCELLED)
        ]
        if not active_trains:
            return [], 0.0
        X = np.array([_extract_train_features(state, t) for t in active_trains], dtype=np.float64)
        preds = np.maximum(0.0, self.selected_model.predict(X))
        results: list[dict[str, Any]] = []
        for idx, train in enumerate(active_trains):
            d = float(preds[idx])
            if not math.isfinite(d):
                d = 0.0
            results.append(
                {
                    "train_id": train.id,
                    "ml_predicted_delta_min": round(d, 2),
                    "ml_predicted_total_delay_min": round(train.delay_min + d, 2),
                }
            )
        mean_delta = float(np.mean(preds)) if len(preds) else 0.0
        return results, round(mean_delta, 2)


@lru_cache(maxsize=8)
def _get_cached_ml_predictor(seed: int) -> MLDelayPredictor:
    predictor = MLDelayPredictor(seed=seed)
    predictor.train()
    return predictor


def predict_risks(state: SimulationState, seed: int = 42) -> dict[str, Any]:
    """Combine deterministic physics baseline, held-out ML forecast, and structured risk events."""
    det_predictor = DeterministicDelayPredictor()
    det_out = det_predictor.predict(state)

    ml_predictor = _get_cached_ml_predictor(seed)
    ml_forecasts, ml_mean_delta = ml_predictor.predict_deltas(state)
    ml_map = {item["train_id"]: item for item in ml_forecasts}

    merged_forecasts: list[dict[str, Any]] = []
    risk_events: list[dict[str, Any]] = []
    for fc in det_out["train_forecasts"]:
        tid = fc["train_id"]
        ml_item = ml_map.get(tid, {})
        merged = dict(fc)
        merged["ml_predicted_delta_min"] = ml_item.get("ml_predicted_delta_min", fc["predicted_delta_min"])
        merged["ml_predicted_total_delay_min"] = ml_item.get(
            "ml_predicted_total_delay_min", fc["predicted_total_delay_min"]
        )
        merged_forecasts.append(merged)

        if merged["risk_level"] in ("HIGH", "MEDIUM"):
            risk_events.append(
                {
                    "entity_id": tid,
                    "risk_type": "DELAY_PROPAGATION",
                    "severity": merged["risk_level"],
                    "predicted_delay_min": merged["predicted_total_delay_min"],
                    "ml_predicted_delay_min": merged["ml_predicted_total_delay_min"],
                    "uncertainty_low_min": merged["uncertainty_low_min"],
                    "uncertainty_high_min": merged["uncertainty_high_min"],
                }
            )

    if det_out["junction_congestion_risk"] >= 0.55:
        risk_events.append(
            {
                "entity_id": state.simulation_id,
                "risk_type": "JUNCTION_CONGESTION",
                "severity": "HIGH" if det_out["junction_congestion_risk"] >= 0.75 else "MEDIUM",
                "score": det_out["junction_congestion_risk"],
            }
        )
    if det_out["platform_conflict_risk"] >= 0.5:
        risk_events.append(
            {
                "entity_id": state.simulation_id,
                "risk_type": "PLATFORM_CONFLICT",
                "severity": "HIGH" if det_out["platform_conflict_risk"] >= 0.75 else "MEDIUM",
                "score": det_out["platform_conflict_risk"],
            }
        )
    if det_out["block_conflict_risk"] >= 0.5:
        risk_events.append(
            {
                "entity_id": state.simulation_id,
                "risk_type": "BLOCK_CONFLICT",
                "severity": "HIGH" if det_out["block_conflict_risk"] >= 0.75 else "MEDIUM",
                "score": det_out["block_conflict_risk"],
            }
        )
    if det_out["passenger_connection_risk"] >= 0.45:
        risk_events.append(
            {
                "entity_id": state.simulation_id,
                "risk_type": "PASSENGER_CONNECTION",
                "severity": "HIGH" if det_out["passenger_connection_risk"] >= 0.7 else "MEDIUM",
                "score": det_out["passenger_connection_risk"],
            }
        )

    return {
        "state_version": state.state_version,
        "sim_time_sec": state.sim_time_sec,
        "deterministic": {
            "mean_predicted_delta_min": det_out["mean_predicted_delta_min"],
            "junction_congestion_risk": det_out["junction_congestion_risk"],
            "platform_conflict_risk": det_out["platform_conflict_risk"],
            "block_conflict_risk": det_out["block_conflict_risk"],
            "passenger_connection_risk": det_out["passenger_connection_risk"],
            "uncertainty_band_min": det_out["uncertainty_band_min"],
        },
        "ml_summary": {
            "mean_predicted_delta_min": ml_mean_delta,
            "metrics": ml_predictor.metrics,
        },
        "train_forecasts": merged_forecasts,
        "risk_events": risk_events,
    }
