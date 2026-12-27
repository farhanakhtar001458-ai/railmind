"""Deterministic conflict detection for blocks, platforms, junctions, and headways."""

from __future__ import annotations

from typing import Any

from app.core.state import SimulationState, TrainStatus
from app.engine.infrastructure import detect_junction_conflicts, get_ordered_blocks


def detect_all_conflicts(state: SimulationState) -> list[dict[str, Any]]:
    """Detect all active safety/operational conflicts across the corridor.

    Checks:
    - BLOCK_OVERLAP: multiple trains claiming the same block or mismatched ownership.
    - PLATFORM_OVERLAP: multiple trains claiming the same platform or mismatched ownership.
    - JUNCTION_CONFLICT: incompatible throat track pairs occupied simultaneously.
    - HEADWAY_VIOLATION: active trains in the same section with < 1 block gap or < 0.8 km spacing.
    """
    conflicts: list[dict[str, Any]] = []

    # 1. Block overlap checks
    block_claimants: dict[str, set[str]] = {}
    for tr_id in sorted(state.trains):
        tr = state.trains[tr_id]
        if tr.current_block_id:
            block_claimants.setdefault(tr.current_block_id, set()).add(tr_id)
    for blk_id, blk in sorted(state.block_sections.items()):
        if blk.occupied_by_train_id:
            block_claimants.setdefault(blk_id, set()).add(blk.occupied_by_train_id)

    for blk_id, claimants in sorted(block_claimants.items()):
        if len(claimants) > 1:
            tids = sorted(claimants)
            conflicts.append(
                {
                    "conflict_id": f"BLK-OVL-{blk_id}",
                    "type": "BLOCK_OVERLAP",
                    "severity": 5,
                    "entity_id": blk_id,
                    "train_ids": tids,
                    "description": f"Simultaneous occupancy claim on block {blk_id} by {tids}.",
                }
            )

    # 2. Platform overlap checks
    pf_claimants: dict[str, set[str]] = {}
    for tr_id in sorted(state.trains):
        tr = state.trains[tr_id]
        if tr.current_platform_id:
            pf_claimants.setdefault(tr.current_platform_id, set()).add(tr_id)
    for pf_id, pf in sorted(state.platforms.items()):
        if pf.occupied_by_train_id:
            pf_claimants.setdefault(pf_id, set()).add(pf.occupied_by_train_id)

    for pf_id, claimants in sorted(pf_claimants.items()):
        if len(claimants) > 1:
            tids = sorted(claimants)
            conflicts.append(
                {
                    "conflict_id": f"PF-OVL-{pf_id}",
                    "type": "PLATFORM_OVERLAP",
                    "severity": 5,
                    "entity_id": pf_id,
                    "train_ids": tids,
                    "description": f"Simultaneous occupancy claim on platform {pf_id} by {tids}.",
                }
            )

    # 3. Junction route conflicts
    conflicts.extend(detect_junction_conflicts(state))

    # 4. Headway violations on shared track sections
    by_section: dict[str, list[str]] = {}
    for tr_id in sorted(state.trains):
        tr = state.trains[tr_id]
        if tr.status in (TrainStatus.RUNNING, TrainStatus.HELD) and tr.current_section_id and tr.current_block_id:
            by_section.setdefault(tr.current_section_id, []).append(tr_id)

    for sec_id, tids in sorted(by_section.items()):
        if len(tids) < 2:
            continue
        blocks = get_ordered_blocks(state, sec_id)
        seq_map = {b.id: b.sequence_no for b in blocks}
        ordered = sorted(tids, key=lambda tid: (state.trains[tid].position_km, tid))
        for i in range(len(ordered) - 1):
            t_rear = state.trains[ordered[i]]
            t_lead = state.trains[ordered[i + 1]]
            rear_seq = seq_map.get(t_rear.current_block_id or "", -1)
            lead_seq = seq_map.get(t_lead.current_block_id or "", -1)
            gap_km = round(t_lead.position_km - t_rear.position_km, 3)
            if abs(lead_seq - rear_seq) < 1 or gap_km < 0.8:
                conflicts.append(
                    {
                        "conflict_id": f"HDW-{sec_id}-{t_rear.id}-{t_lead.id}",
                        "type": "HEADWAY_VIOLATION",
                        "severity": 3,
                        "entity_id": sec_id,
                        "train_ids": [t_rear.id, t_lead.id],
                        "gap_km": gap_km,
                        "description": (
                            f"Close headway ({gap_km:.2f} km, blocks {rear_seq}/{lead_seq}) "
                            f"between {t_rear.id} and {t_lead.id} on {sec_id}."
                        ),
                    }
                )

    return conflicts
