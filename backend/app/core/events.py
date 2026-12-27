"""Typed Event Bus (in-process implementation with Redis-Streams-ready protocol)."""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Callable
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, Protocol

from pydantic import BaseModel, Field


class EventType(StrEnum):
    TRAIN_DELAY_DETECTED = "TRAIN_DELAY_DETECTED"
    INFRASTRUCTURE_FAILURE = "INFRASTRUCTURE_FAILURE"
    BLOCK_OCCUPIED = "BLOCK_OCCUPIED"
    BLOCK_RELEASED = "BLOCK_RELEASED"
    PLATFORM_RESERVED = "PLATFORM_RESERVED"
    PLATFORM_RELEASED = "PLATFORM_RELEASED"
    ROUTE_CONFLICT_DETECTED = "ROUTE_CONFLICT_DETECTED"
    PASSENGER_IMPACT_UPDATED = "PASSENGER_IMPACT_UPDATED"
    DISRUPTION_INJECTED = "DISRUPTION_INJECTED"
    RISK_PREDICTED = "RISK_PREDICTED"
    RECOVERY_PLAN_CREATED = "RECOVERY_PLAN_CREATED"
    RECOVERY_PLAN_REJECTED = "RECOVERY_PLAN_REJECTED"
    SIMULATION_ACTION_EXECUTED = "SIMULATION_ACTION_EXECUTED"
    SIMULATION_STEP_COMPLETED = "SIMULATION_STEP_COMPLETED"
    AGENT_WORKFLOW_COMPLETED = "AGENT_WORKFLOW_COMPLETED"


class DomainEvent(BaseModel):
    """Typed, immutable domain event envelope."""

    event_id: str = Field(default_factory=lambda: f"evt-{uuid.uuid4().hex[:12]}")
    event_type: EventType
    simulation_id: str
    entity_id: str
    timestamp: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())
    sim_time_sec: float = 0.0
    state_version: int = 1
    payload: dict[str, Any] = Field(default_factory=dict)
    source_agent: str = "simulation_engine"


EventHandler = Callable[[DomainEvent], None]


class EventBusProtocol(Protocol):
    """Extensible interface supporting Redis Streams or Kafka adapters in production."""

    def publish(self, event: DomainEvent) -> None: ...
    def subscribe(self, event_type: EventType, handler: EventHandler) -> None: ...
    def history(self, simulation_id: str | None = None, limit: int = 200) -> list[DomainEvent]: ...


class InProcessEventBus:
    """Thread-safe-enough single-process event bus with bounded history buffer."""

    def __init__(self, max_history: int = 2000) -> None:
        self._subscribers: dict[EventType, list[EventHandler]] = defaultdict(list)
        self._history: list[DomainEvent] = []
        self._max_history = max_history

    def subscribe(self, event_type: EventType, handler: EventHandler) -> None:
        self._subscribers[event_type].append(handler)

    def publish(self, event: DomainEvent) -> None:
        self._history.append(event)
        if len(self._history) > self._max_history:
            self._history = self._history[-self._max_history :]
        for handler in self._subscribers.get(event.event_type, []):
            handler(event)

    def history(
        self,
        simulation_id: str | None = None,
        limit: int = 200,
        event_type: EventType | None = None,
    ) -> list[DomainEvent]:
        events = self._history
        if simulation_id is not None:
            events = [e for e in events if e.simulation_id == simulation_id]
        if event_type is not None:
            events = [e for e in events if e.event_type == event_type]
        return list(reversed(events[-limit:]))

    def clear(self, simulation_id: str | None = None) -> None:
        if simulation_id is None:
            self._history.clear()
        else:
            self._history = [e for e in self._history if e.simulation_id != simulation_id]
