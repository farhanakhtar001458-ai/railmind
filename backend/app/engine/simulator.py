"""Authoritative DigitalTwinSimulator orchestrating ticks, events, disruptions, and resets."""

from __future__ import annotations

from typing import Any

from app.core.events import DomainEvent, EventType, InProcessEventBus
from app.core.state import (
    Disruption,
    DisruptionCategory,
    MaintenanceWindow,
    RecoveryStatus,
    SimulationState,
    SimulationStatus,
    TrainStatus,
)
from app.data.generator import build_initial_simulation_state
from app.engine.graph import RailwayGraph
from app.engine.infrastructure import (
    apply_disruption,
    apply_maintenance_window,
    clear_disruption,
    clear_maintenance_window,
)
from app.engine.occupancy import detect_all_conflicts
from app.engine.passenger import compute_passenger_impact
from app.engine.physics import advance_train
from app.engine.propagation import propagate_disruption_impacts
from app.engine.timetable import detect_missed_connections


class DigitalTwinSimulator:
    """Deterministic discrete-time digital twin simulator for the BIJ rail corridor."""

    def __init__(
        self,
        state: SimulationState | None = None,
        event_bus: InProcessEventBus | None = None,
        seed: int = 42,
        simulation_id: str = "sim-default",
        name: str = "Bhopal-Itarsi-Jabalpur Corridor",
        step_size_sec: int = 10,
    ) -> None:
        self.simulation_id = state.simulation_id if state is not None else simulation_id
        self.name = state.name if state is not None else name
        self.seed = state.seed if state is not None else seed
        self.step_size_sec = state.step_size_sec if state is not None else step_size_sec

        self.state: SimulationState = (
            state
            if state is not None
            else build_initial_simulation_state(
                simulation_id=self.simulation_id,
                name=self.name,
                seed=self.seed,
                step_size_sec=self.step_size_sec,
            )
        )
        self.event_bus: InProcessEventBus = event_bus if event_bus is not None else InProcessEventBus()
        self.graph: RailwayGraph = RailwayGraph(self.state)

        self._reported_delayed: set[str] = {
            tid for tid, t in self.state.trains.items() if t.delay_min >= 2.0
        }
        self._reported_conflicts: set[str] = {
            c.get("conflict_id", "") for c in self.state.active_conflicts
        }
        self._last_pax_weighted_delay: float = 0.0

    def _publish(self, event: DomainEvent) -> None:
        self.event_bus.publish(event)

    def _make_event(
        self,
        event_type: EventType,
        entity_id: str,
        payload: dict[str, Any] | None = None,
    ) -> DomainEvent:
        return DomainEvent(
            event_type=event_type,
            simulation_id=self.state.simulation_id,
            entity_id=entity_id,
            sim_time_sec=self.state.sim_time_sec,
            state_version=self.state.state_version,
            payload=payload or {},
        )

    def state_snapshot(self) -> SimulationState:
        """Return an isolated deep copy of authoritative SimulationState."""
        return self.state.clone_snapshot()

    def start(self) -> SimulationState:
        """Mark simulation RUNNING."""
        if self.state.status in (SimulationStatus.CREATED, SimulationStatus.PAUSED):
            self.state.status = SimulationStatus.RUNNING
            self.state.bump_version()
            self._publish(
                self._make_event(
                    EventType.SIMULATION_ACTION_EXECUTED,
                    self.state.simulation_id,
                    {"action": "START"},
                )
            )
        return self.state

    def pause(self) -> SimulationState:
        """Pause simulation progression."""
        if self.state.status == SimulationStatus.RUNNING:
            self.state.status = SimulationStatus.PAUSED
            self.state.bump_version()
            self._publish(
                self._make_event(
                    EventType.SIMULATION_ACTION_EXECUTED,
                    self.state.simulation_id,
                    {"action": "PAUSE"},
                )
            )
        return self.state

    def resume(self) -> SimulationState:
        """Resume a paused simulation."""
        if self.state.status == SimulationStatus.PAUSED:
            self.state.status = SimulationStatus.RUNNING
            self.state.bump_version()
            self._publish(
                self._make_event(
                    EventType.SIMULATION_ACTION_EXECUTED,
                    self.state.simulation_id,
                    {"action": "RESUME"},
                )
            )
        return self.state

    def reset(self, seed: int | None = None) -> SimulationState:
        """Rebuild a clean deterministic initial state."""
        if seed is not None:
            self.seed = seed
        self.state = build_initial_simulation_state(
            simulation_id=self.simulation_id,
            name=self.name,
            seed=self.seed,
            step_size_sec=self.step_size_sec,
        )
        self.graph = RailwayGraph(self.state)
        self._reported_delayed.clear()
        self._reported_conflicts.clear()
        self._last_pax_weighted_delay = 0.0
        self.event_bus.clear(simulation_id=self.state.simulation_id)
        self._publish(
            self._make_event(
                EventType.SIMULATION_ACTION_EXECUTED,
                self.state.simulation_id,
                {"action": "RESET", "seed": self.seed},
            )
        )
        return self.state

    def _sync_scheduled_windows(self, emitted: list[DomainEvent]) -> bool:
        """Activate due disruptions/maintenance windows and resolve expired ones."""
        changed = False
        now = self.state.sim_time_sec

        for w_id in sorted(self.state.maintenance_windows):
            w = self.state.maintenance_windows[w_id]
            in_window = w.start_time_sec <= now < w.start_time_sec + w.duration_sec
            if in_window and not w.active:
                modified = apply_maintenance_window(self.state, w)
                changed = True
                evt = self._make_event(
                    EventType.INFRASTRUCTURE_FAILURE,
                    w.section_id,
                    {"maintenance_id": w.id, "modified_entities": modified, "description": w.description},
                )
                self._publish(evt)
                emitted.append(evt)
            elif not in_window and w.active and now >= w.start_time_sec + w.duration_sec:
                clear_maintenance_window(self.state, w.id)
                changed = True

        for d_id in sorted(self.state.disruptions):
            d = self.state.disruptions[d_id]
            in_window = d.start_time_sec <= now < d.start_time_sec + d.duration_sec
            if in_window and d.recovery_status == RecoveryStatus.PENDING:
                modified = apply_disruption(self.state, d)
                changed = True
                evt_type = (
                    EventType.INFRASTRUCTURE_FAILURE
                    if d.category == DisruptionCategory.INFRASTRUCTURE
                    else EventType.DISRUPTION_INJECTED
                )
                evt = self._make_event(
                    evt_type, d.id, {"title": d.title, "modified_entities": modified}
                )
                self._publish(evt)
                emitted.append(evt)
            elif (
                d.recovery_status == RecoveryStatus.ACTIVE
                and now >= d.start_time_sec + d.duration_sec
            ):
                clear_disruption(self.state, d.id)
                changed = True

        return changed

    def step(self, n: int = 1) -> list[DomainEvent]:
        """Advance simulation by n discrete time steps and emit typed domain events."""
        if n < 1:
            return []
        if self.state.status == SimulationStatus.CREATED:
            self.state.status = SimulationStatus.RUNNING
        if self.state.status in (SimulationStatus.PAUSED, SimulationStatus.COMPLETED):
            return []

        all_events: list[DomainEvent] = []
        dt = float(self.state.step_size_sec)

        for _ in range(n):
            if self.state.status == SimulationStatus.COMPLETED:
                break

            self.state.sim_time_sec = round(self.state.sim_time_sec + dt, 2)
            infra_changed = self._sync_scheduled_windows(all_events)
            if infra_changed:
                self.graph.rebuild(self.state)

            # Advance trains in deterministic sorted ID order
            for tr_id in sorted(self.state.trains):
                tr = self.state.trains[tr_id]
                tr_events = advance_train(self.state, tr, dt)
                for evt in tr_events:
                    self._publish(evt)
                    all_events.append(evt)

            # Conflict and missed connection updates
            conflicts = detect_all_conflicts(self.state)
            self.state.active_conflicts = conflicts
            current_conflict_ids = {c.get("conflict_id", "") for c in conflicts}
            for conflict in conflicts:
                cid = conflict.get("conflict_id", "")
                if cid not in self._reported_conflicts:
                    evt = self._make_event(
                        EventType.ROUTE_CONFLICT_DETECTED,
                        conflict.get("entity_id", self.state.simulation_id),
                        conflict,
                    )
                    self._publish(evt)
                    all_events.append(evt)
            self._reported_conflicts = current_conflict_ids

            missed = detect_missed_connections(self.state)
            self.state.missed_connections = missed

            # Delay detection events
            for tr_id in sorted(self.state.trains):
                tr = self.state.trains[tr_id]
                if tr.delay_min >= 2.0 and tr_id not in self._reported_delayed:
                    self._reported_delayed.add(tr_id)
                    evt = self._make_event(
                        EventType.TRAIN_DELAY_DETECTED,
                        tr_id,
                        {
                            "train_id": tr_id,
                            "delay_min": tr.delay_min,
                            "status": tr.status.value,
                        },
                    )
                    self._publish(evt)
                    all_events.append(evt)

            # Passenger impact event on material change
            pax = compute_passenger_impact(self.state)
            pwd = pax["passenger_weighted_delay_k_pax_min"]
            if abs(pwd - self._last_pax_weighted_delay) >= 0.5:
                self._last_pax_weighted_delay = pwd
                evt = self._make_event(
                    EventType.PASSENGER_IMPACT_UPDATED,
                    self.state.simulation_id,
                    {
                        "passenger_weighted_delay_k_pax_min": pwd,
                        "total_waiting_time_pax_min": pax["total_waiting_time_pax_min"],
                        "missed_connections": pax["missed_connection_count"],
                    },
                )
                self._publish(evt)
                all_events.append(evt)

            # Record delay history point
            trains = list(self.state.trains.values())
            total_delay = round(sum(t.delay_min for t in trains), 2)
            avg_delay = round(total_delay / len(trains), 2) if trains else 0.0
            delayed_count = float(sum(1 for t in trains if t.delay_min >= 2.0))
            self.state.total_delay_history.append(
                {
                    "sim_time_sec": self.state.sim_time_sec,
                    "sim_time_min": round(self.state.sim_time_sec / 60.0, 2),
                    "total_delay_min": total_delay,
                    "avg_delay_min": avg_delay,
                    "delayed_trains": delayed_count,
                    "active_conflicts": float(len(conflicts)),
                }
            )
            if len(self.state.total_delay_history) > 1000:
                self.state.total_delay_history = self.state.total_delay_history[-1000:]

            # Complete when all trains finish
            if trains and all(
                t.status in (TrainStatus.COMPLETED, TrainStatus.CANCELLED) for t in trains
            ):
                self.state.status = SimulationStatus.COMPLETED

            self.state.bump_version()
            step_evt = self._make_event(
                EventType.SIMULATION_STEP_COMPLETED,
                self.state.simulation_id,
                self.state.summary_metrics(),
            )
            self._publish(step_evt)
            all_events.append(step_evt)

        return all_events

    def inject_disruption(self, disruption: Disruption) -> dict[str, Any]:
        """Inject a disruption into the simulation, apply immediately if due, and propagate risk."""
        self.state.disruptions[disruption.id] = disruption
        modified: list[str] = []
        if disruption.start_time_sec <= self.state.sim_time_sec < disruption.start_time_sec + disruption.duration_sec:
            modified = apply_disruption(self.state, disruption)
        self.graph.rebuild(self.state)

        self.state.active_conflicts = detect_all_conflicts(self.state)
        self.state.missed_connections = detect_missed_connections(self.state)
        propagation = propagate_disruption_impacts(self.state, disruption.id)
        self.state.bump_version()

        inj_evt = self._make_event(
            EventType.DISRUPTION_INJECTED,
            disruption.id,
            {
                "disruption_id": disruption.id,
                "category": disruption.category.value,
                "disruption_type": disruption.disruption_type,
                "title": disruption.title,
                "severity": disruption.severity,
                "modified_entities": modified,
                "affected_trains": [item["train_id"] for item in propagation["primary_trains"]],
            },
        )
        self._publish(inj_evt)

        if disruption.category == DisruptionCategory.INFRASTRUCTURE:
            infra_evt = self._make_event(
                EventType.INFRASTRUCTURE_FAILURE,
                modified[0] if modified else disruption.id,
                {
                    "disruption_id": disruption.id,
                    "title": disruption.title,
                    "modified_entities": modified,
                },
            )
            self._publish(infra_evt)

        return {
            "disruption_id": disruption.id,
            "state_version": self.state.state_version,
            "recovery_status": disruption.recovery_status.value,
            "modified_entities": modified,
            "propagation": propagation,
        }

    def apply_maintenance(self, window: MaintenanceWindow) -> dict[str, Any]:
        """Register and immediately activate (if due) a track section maintenance possession."""
        self.state.maintenance_windows[window.id] = window
        modified: list[str] = []
        if window.start_time_sec <= self.state.sim_time_sec < window.start_time_sec + window.duration_sec:
            modified = apply_maintenance_window(self.state, window)
        self.graph.rebuild(self.state)
        self.state.active_conflicts = detect_all_conflicts(self.state)
        self.state.bump_version()

        evt = self._make_event(
            EventType.INFRASTRUCTURE_FAILURE,
            window.section_id,
            {
                "maintenance_id": window.id,
                "section_id": window.section_id,
                "active": window.active,
                "modified_entities": modified,
                "description": window.description,
            },
        )
        self._publish(evt)
        return {
            "maintenance_id": window.id,
            "section_id": window.section_id,
            "active": window.active,
            "modified_entities": modified,
            "state_version": self.state.state_version,
        }
