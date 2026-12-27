"""Agent 9: Simulation Execution Agent — SOLE authorized mutator of SimulationState."""

from __future__ import annotations

import time
from datetime import UTC, datetime

from app.core.contracts import (
    AgentStepRecord,
    CandidatePlan,
    ExecutionOutcome,
    RecoveryActionType,
    SolverStatus,
    ValidationResult,
)
from app.core.events import DomainEvent, EventBusProtocol, EventType
from app.core.state import SimulationState, TrainStatus
from app.core.versioning import StaleStateError, assert_state_version
from app.engine.constraints import blocks_for_section, validate_plan


class SimulationExecutionAgent:
    """Agent 9: Applies ONLY validated, version-matched recovery actions to authoritative state."""

    agent_name = "execution_agent"
    agent_index = 9

    def run(
        self,
        state: SimulationState,
        plan: CandidatePlan,
        validation_result: ValidationResult,
        event_bus: EventBusProtocol | None = None,
    ) -> tuple[ExecutionOutcome, AgentStepRecord]:
        t0 = time.perf_counter()
        base_ver = state.state_version

        # Gate 1: Reject stale state versions explicitly
        try:
            assert_state_version(plan.base_state_version, state.state_version, state.simulation_id)
        except StaleStateError as exc:
            outcome = ExecutionOutcome(
                plan_id=plan.plan_id,
                executed=False,
                base_state_version=base_ver,
                new_state_version=state.state_version,
                rejected_reason=str(exc),
                summary="Execution aborted: stale state version.",
            )
            step = self._step(plan, outcome, "REJECTED", t0, str(exc))
            return outcome, step

        # Gate 2: Require passed independent verification AND re-verify defensively
        if not validation_result.passed or validation_result.plan_id != plan.plan_id:
            reason = (
                "Execution aborted: plan did not pass SafetyVerificationAgent: "
                + "; ".join(validation_result.rejection_reasons)
            )
            outcome = ExecutionOutcome(
                plan_id=plan.plan_id,
                executed=False,
                base_state_version=base_ver,
                new_state_version=state.state_version,
                rejected_reason=reason,
                summary="Execution blocked by failed safety verification.",
            )
            step = self._step(plan, outcome, "REJECTED", t0, reason)
            return outcome, step

        if plan.solver_status in (SolverStatus.INFEASIBLE, SolverStatus.UNKNOWN):
            reason = f"Execution aborted: solver status is {plan.solver_status.value}."
            outcome = ExecutionOutcome(
                plan_id=plan.plan_id,
                executed=False,
                base_state_version=base_ver,
                new_state_version=state.state_version,
                rejected_reason=reason,
                summary="Execution blocked: non-executable solver status.",
            )
            step = self._step(plan, outcome, "REJECTED", t0, reason)
            return outcome, step

        recheck = validate_plan(state, plan)
        if not recheck.passed:
            reason = "Execution aborted on final pre-commit recheck: " + "; ".join(recheck.rejection_reasons)
            outcome = ExecutionOutcome(
                plan_id=plan.plan_id,
                executed=False,
                base_state_version=base_ver,
                new_state_version=state.state_version,
                rejected_reason=reason,
                summary="Execution blocked by pre-commit invariant recheck.",
            )
            step = self._step(plan, outcome, "REJECTED", t0, reason)
            return outcome, step

        # Execute validated actions atomically
        applied: list[str] = []
        mutated = False
        events_emitted = 0

        for action in plan.actions:
            train = state.trains.get(action.train_id)
            if train is None:
                continue

            if action.action_type == RecoveryActionType.NO_OP:
                applied.append(f"NO_OP:{train.id}")
                continue

            if action.action_type == RecoveryActionType.HOLD_TRAIN:
                train.pending_hold_sec += action.hold_sec
                if action.hold_sec > 0 and train.status in (
                    TrainStatus.RUNNING,
                    TrainStatus.DWELLING,
                    TrainStatus.SCHEDULED,
                ):
                    train.status = TrainStatus.HELD
                applied.append(f"HOLD_TRAIN:{train.id}:{action.hold_sec:.0f}s")
                mutated = True

            elif action.action_type == RecoveryActionType.RELEASE_TRAIN:
                train.pending_hold_sec = 0.0
                if train.status == TrainStatus.HELD:
                    train.status = TrainStatus.RUNNING
                if action.target_section_id:
                    target_blocks = blocks_for_section(state, action.target_section_id)
                    if target_blocks and target_blocks[0].reserved_by_train_id in (None, train.id):
                        target_blocks[0].reserved_by_train_id = train.id
                applied.append(f"RELEASE_TRAIN:{train.id}")
                mutated = True

            elif action.action_type == RecoveryActionType.DEPARTURE_ADJUSTMENT:
                train.pending_hold_sec += action.departure_shift_min * 60.0
                if train.status == TrainStatus.SCHEDULED and state.sim_time_sec <= train.scheduled_start_sec:
                    train.scheduled_start_sec += action.departure_shift_min * 60.0
                applied.append(f"DEPARTURE_ADJUSTMENT:{train.id}:+{action.departure_shift_min:.1f}m")
                mutated = True

            elif action.action_type == RecoveryActionType.REASSIGN_PLATFORM and action.target_platform_id:
                new_plat = state.platforms.get(action.target_platform_id)
                if new_plat is not None:
                    # Release prior platform held/reserved by this train at the same station
                    for old_plat in state.platforms.values():
                        if old_plat.station_id == new_plat.station_id and old_plat.id != new_plat.id:
                            if old_plat.reserved_by_train_id == train.id:
                                old_plat.reserved_by_train_id = None
                            if old_plat.occupied_by_train_id == train.id and train.status in (
                                TrainStatus.DWELLING,
                                TrainStatus.HELD,
                            ):
                                old_plat.occupied_by_train_id = None
                                new_plat.occupied_by_train_id = train.id
                                train.current_platform_id = new_plat.id
                    if new_plat.occupied_by_train_id != train.id:
                        new_plat.reserved_by_train_id = train.id
                    for stop in train.stops:
                        if stop.station_id == new_plat.station_id:
                            stop.assigned_platform_id = new_plat.id
                    applied.append(f"REASSIGN_PLATFORM:{train.id}:{new_plat.id}")
                    mutated = True

            elif action.action_type == RecoveryActionType.REROUTE_SECTION and action.target_section_id:
                old_sec = action.old_section_id
                new_sec = action.target_section_id
                replaced = False
                if old_sec and old_sec in train.route_section_ids:
                    idx = train.route_section_ids.index(old_sec)
                    train.route_section_ids[idx] = new_sec
                    replaced = True
                    # Clear old block reservation if train hasn't entered
                    for blk in blocks_for_section(state, old_sec):
                        if blk.reserved_by_train_id == train.id:
                            blk.reserved_by_train_id = None
                        if (
                            blk.occupied_by_train_id == train.id
                            and train.status in (TrainStatus.SCHEDULED, TrainStatus.HELD, TrainStatus.DWELLING)
                            and train.position_km <= 0.01
                        ):
                            blk.occupied_by_train_id = None
                if (
                    train.current_section_id == old_sec
                    and train.status in (TrainStatus.SCHEDULED, TrainStatus.HELD, TrainStatus.DWELLING)
                    and train.position_km <= 0.01
                ):
                    train.current_section_id = new_sec
                    new_blocks = blocks_for_section(state, new_sec)
                    if new_blocks:
                        train.current_block_id = new_blocks[0].id
                        new_blocks[0].reserved_by_train_id = train.id
                elif replaced:
                    new_blocks = blocks_for_section(state, new_sec)
                    if new_blocks and new_blocks[0].reserved_by_train_id in (None, train.id):
                        new_blocks[0].reserved_by_train_id = train.id
                train.rerouted = True
                applied.append(f"REROUTE_SECTION:{train.id}:{old_sec}->{new_sec}")
                mutated = True

            elif action.action_type == RecoveryActionType.SET_SPEED_ADVISORY and action.speed_cap_kmh:
                train.target_speed_ms = min(train.max_speed_ms, action.speed_cap_kmh / 3.6)
                applied.append(f"SET_SPEED_ADVISORY:{train.id}:{action.speed_cap_kmh:.1f}kmh")
                mutated = True

        # Bump authoritative version BEFORE emitting SIMULATION_ACTION_EXECUTED events
        if mutated:
            state.bump_version()
            state.active_policy_version = plan.proposed_by

        if event_bus is not None:
            for action in plan.actions:
                event_bus.publish(
                    DomainEvent(
                        event_type=EventType.SIMULATION_ACTION_EXECUTED,
                        simulation_id=state.simulation_id,
                        entity_id=action.train_id,
                        sim_time_sec=state.sim_time_sec,
                        state_version=state.state_version,
                        payload={
                            "plan_id": plan.plan_id,
                            "action_id": action.action_id,
                            "action_type": action.action_type.value,
                            "rationale": action.rationale,
                        },
                        source_agent=self.agent_name,
                    )
                )
                events_emitted += 1
            if not plan.actions:
                event_bus.publish(
                    DomainEvent(
                        event_type=EventType.SIMULATION_ACTION_EXECUTED,
                        simulation_id=state.simulation_id,
                        entity_id=plan.plan_id,
                        sim_time_sec=state.sim_time_sec,
                        state_version=state.state_version,
                        payload={"plan_id": plan.plan_id, "action_type": "NO_OP"},
                        source_agent=self.agent_name,
                    )
                )
                events_emitted += 1

        outcome = ExecutionOutcome(
            plan_id=plan.plan_id,
            executed=True,
            base_state_version=base_ver,
            new_state_version=state.state_version,
            applied_actions=applied,
            events_emitted=events_emitted,
            summary=(
                f"Applied {len(applied)} validated action(s) from plan {plan.plan_id} "
                f"({plan.strategy}); state v{base_ver} -> v{state.state_version}."
            ),
        )
        step = self._step(plan, outcome, "OK", t0, None)
        return outcome, step

    def _step(
        self,
        plan: CandidatePlan,
        outcome: ExecutionOutcome,
        status: str,
        t0: float,
        err: str | None,
    ) -> AgentStepRecord:
        return AgentStepRecord(
            agent_name=self.agent_name,
            agent_index=self.agent_index,
            status=status,
            task="Enforce state_version & validation gate, mutate SimulationState, emit audit event.",
            input_summary={"plan_id": plan.plan_id, "base_state_version": outcome.base_state_version},
            output_summary={
                "executed": outcome.executed,
                "new_state_version": outcome.new_state_version,
                "applied_count": len(outcome.applied_actions),
                "events_emitted": outcome.events_emitted,
            },
            error_message=err,
            duration_ms=round((time.perf_counter() - t0) * 1000.0, 2),
            timestamp=datetime.now(UTC).isoformat(),
        )
