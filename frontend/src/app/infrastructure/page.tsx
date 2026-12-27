"use client";

import React, { useEffect, useState } from "react";
import {
  CheckCircle2,
  GitFork,
  Layers,
  Radio,
  ShieldAlert,
  SquareStack,
  XCircle,
} from "lucide-react";
import { useSimulation } from "@/components/SimulationContext";
import {
  Badge,
  SignalAspectLabel,
  TrackCircuitBadge,
} from "@/components/StatusBadge";
import {
  KpiCard,
  PageHeader,
  Panel,
  ScrollTableWrap,
  StateNotice,
} from "@/components/UiPrimitives";
import { railmindApi } from "@/lib/api";
import { formatNum } from "@/lib/format";
import type { InfrastructureResponse } from "@/types/railmind";

type InfraTab =
  | "blocks"
  | "circuits"
  | "signals"
  | "platforms"
  | "junctions"
  | "conflicts";

export default function InfrastructurePage() {
  const { simulation, loading, error, refresh } = useSimulation();
  const [infra, setInfra] = useState<InfrastructureResponse | null>(null);
  const [infraError, setInfraError] = useState<string | null>(null);
  const [tab, setTab] = useState<InfraTab>("blocks");

  const simId = simulation?.simulation_id;
  const stateVersion = simulation?.state_version;

  useEffect(() => {
    if (!simId) return;
    let active = true;
    railmindApi
      .getInfrastructure(simId)
      .then((res) => {
        if (active) {
          setInfra(res);
          setInfraError(null);
        }
      })
      .catch((err) => {
        if (active) {
          setInfraError(
            err instanceof Error ? err.message : "Failed to fetch infrastructure state."
          );
        }
      });
    return () => {
      active = false;
    };
  }, [simId, stateVersion]);

  if (loading && !simulation) {
    return (
      <div className="space-y-4">
        <PageHeader
          title="Infrastructure Control"
          subtitle="Abstract ABS blocks, track circuits, 4-aspect colour-light signals, platforms, junctions, and conflicts."
        />
        <StateNotice kind="loading" title="Loading infrastructure state…" />
      </div>
    );
  }

  if (!simulation) {
    return (
      <div className="space-y-4">
        <PageHeader
          title="Infrastructure Control"
          subtitle="Abstract ABS blocks, track circuits, 4-aspect colour-light signals, platforms, junctions, and conflicts."
        />
        <StateNotice
          kind="error"
          title="Infrastructure unavailable"
          message={error ?? "No active simulation."}
          onRetry={() => void refresh(false)}
        />
      </div>
    );
  }

  const blocks = infra?.block_sections ?? simulation.block_sections;
  const circuits = infra?.track_circuits ?? simulation.track_circuits;
  const signals = infra?.signals ?? simulation.signals;
  const platforms = infra?.platforms ?? simulation.platforms;
  const junctions = infra?.junctions ?? simulation.junctions;
  const points = infra?.points ?? simulation.points;
  const conflicts = infra?.conflicts ?? simulation.active_conflicts;

  const failedCircuits = circuits.filter((c) => c.status === "FAILED").length;
  const occCircuits = circuits.filter((c) => c.status === "OCCUPIED").length;
  const redSignals = signals.filter((s) => s.aspect === "RED").length;
  const stationById = new Map(simulation.stations.map((s) => [s.id, s]));

  const tabs: Array<{ id: InfraTab; label: string; count: number }> = [
    { id: "blocks", label: "Block Sections", count: blocks.length },
    { id: "circuits", label: "Track Circuits", count: circuits.length },
    { id: "signals", label: "4-Aspect Signals", count: signals.length },
    { id: "platforms", label: "Platforms", count: platforms.length },
    { id: "junctions", label: "Junctions & Points", count: junctions.length + points.length },
    { id: "conflicts", label: "Conflicts", count: conflicts.length },
  ];

  return (
    <div className="space-y-4">
      <PageHeader
        title="Infrastructure Control"
        subtitle="Abstract simulation signalling layer — not certified interlocking or field relay logic."
      />

      {infraError ? (
        <StateNotice kind="error" title="Live infrastructure fetch warning" message={infraError} />
      ) : null}

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <KpiCard
          label="ABS Blocks"
          value={blocks.length}
          sublabel={`${blocks.filter((b) => b.occupied_by_train_id).length} occupied`}
          icon={Layers}
          tone="cyan"
        />
        <KpiCard
          label="Track Circuits"
          value={`${occCircuits} occ / ${failedCircuits} fail`}
          sublabel={`of ${circuits.length} total circuits`}
          icon={Radio}
          tone={failedCircuits > 0 ? "red" : occCircuits > 0 ? "amber" : "green"}
        />
        <KpiCard
          label="Signals at RED"
          value={redSignals}
          sublabel={`of ${signals.length} 4-aspect heads`}
          icon={SquareStack}
          tone={redSignals > 0 ? "amber" : "green"}
        />
        <KpiCard
          label="Active Conflicts"
          value={conflicts.length}
          sublabel={`${points.filter((p) => p.failed).length} failed point switches`}
          icon={ShieldAlert}
          tone={conflicts.length > 0 ? "red" : "green"}
        />
      </div>

      {/* Tab selector */}
      <div
        role="tablist"
        aria-label="Infrastructure subsystems"
        className="flex flex-wrap gap-1.5 border-b border-[#252c38] pb-2"
      >
        {tabs.map((t) => {
          const active = tab === t.id;
          return (
            <button
              key={t.id}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => setTab(t.id)}
              className={`inline-flex items-center gap-1.5 rounded border px-3 py-1.5 text-xs font-semibold ${
                active
                  ? "border-[#245478] bg-[#102536] text-[#7dd3fc]"
                  : "border-[#2b3444] bg-[#141922] text-[#9aa7b8] hover:text-[#e6edf3]"
              }`}
            >
              <span>{t.label}</span>
              <span className="font-mono text-[10px] tabular-nums opacity-80">
                {t.count}
              </span>
            </button>
          );
        })}
      </div>

      {tab === "blocks" ? (
        <Panel title="Block Sections" subtitle="Sequential ABS blocks protecting train separation.">
          <ScrollTableWrap label="Block sections table">
            <table className="rm-table">
              <caption className="sr-only">Block sections</caption>
              <thead>
                <tr>
                  <th scope="col">Block ID</th>
                  <th scope="col">Track Section</th>
                  <th scope="col">Offset (km)</th>
                  <th scope="col">Occupied By</th>
                  <th scope="col">Reserved By</th>
                  <th scope="col">Status</th>
                </tr>
              </thead>
              <tbody className="font-mono text-xs tabular-nums">
                {blocks.slice(0, 120).map((b) => (
                  <tr key={b.id}>
                    <th scope="row" className="font-semibold text-[#e6edf3]">
                      {b.id}
                    </th>
                    <td className="text-[#cbd5e1]">{b.track_section_id}</td>
                    <td>
                      {formatNum(b.start_offset_km, 1)}–{formatNum(b.end_offset_km, 1)}
                    </td>
                    <td className={b.occupied_by_train_id ? "text-[#fbbf24]" : "text-[#7d899b]"}>
                      {b.occupied_by_train_id ?? "—"}
                    </td>
                    <td className="text-[#9aa7b8]">{b.reserved_by_train_id ?? "—"}</td>
                    <td>
                      {!b.available ? (
                        <Badge icon={XCircle} label="UNAVAILABLE" tone="red" />
                      ) : b.occupied_by_train_id ? (
                        <Badge icon={ShieldAlert} label="OCCUPIED" tone="amber" />
                      ) : (
                        <Badge icon={CheckCircle2} label="CLEAR" tone="green" />
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </ScrollTableWrap>
        </Panel>
      ) : null}

      {tab === "circuits" ? (
        <Panel
          title="Abstract Track Circuits"
          subtitle="Track-circuit occupancy and injected fault states."
        >
          <ScrollTableWrap label="Track circuits table">
            <table className="rm-table">
              <caption className="sr-only">Track circuits</caption>
              <thead>
                <tr>
                  <th scope="col">Circuit ID</th>
                  <th scope="col">Block ID</th>
                  <th scope="col">Status</th>
                  <th scope="col">Updated (s)</th>
                  <th scope="col">Fault Note</th>
                </tr>
              </thead>
              <tbody className="font-mono text-xs tabular-nums">
                {circuits.slice(0, 120).map((tc) => (
                  <tr key={tc.id}>
                    <th scope="row" className="font-semibold text-[#e6edf3]">
                      {tc.id}
                    </th>
                    <td className="text-[#cbd5e1]">{tc.block_section_id}</td>
                    <td>
                      <TrackCircuitBadge status={tc.status} />
                    </td>
                    <td>{formatNum(tc.last_updated_sec, 0)}</td>
                    <td className="font-sans text-[#9aa7b8]">{tc.fault_note ?? "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </ScrollTableWrap>
        </Panel>
      ) : null}

      {tab === "signals" ? (
        <Panel
          title="4-Aspect Colour-Light Signals"
          subtitle="Abstract SVG signal heads showing GREEN, DOUBLE YELLOW, YELLOW, and RED aspects."
        >
          <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
            {signals.slice(0, 60).map((sg) => (
              <div
                key={sg.id}
                className={`flex items-center justify-between gap-3 rounded border p-2.5 ${
                  sg.fault
                    ? "border-[#612329] bg-[#241416]"
                    : "border-[#252c38] bg-[#11161f]"
                }`}
              >
                <div className="min-w-0">
                  <div className="truncate font-mono text-xs font-semibold text-[#e6edf3]">
                    {sg.id}
                  </div>
                  <div className="truncate font-mono text-[10px] text-[#9aa7b8]">
                    {sg.block_section_id}
                  </div>
                  <div className="mt-1.5 flex flex-wrap gap-1">
                    {sg.fault ? (
                      <Badge icon={XCircle} label="FAULT" tone="red" />
                    ) : sg.route_permitted ? (
                      <Badge icon={CheckCircle2} label="ROUTE OK" tone="green" />
                    ) : (
                      <Badge icon={ShieldAlert} label="HELD" tone="amber" />
                    )}
                  </div>
                </div>
                <SignalAspectLabel aspect={sg.aspect} />
              </div>
            ))}
          </div>
        </Panel>
      ) : null}

      {tab === "platforms" ? (
        <Panel
          title="Station Platforms"
          subtitle="Train-category compatibility, platform lengths, and live occupancy."
        >
          <ScrollTableWrap label="Station platforms table">
            <table className="rm-table">
              <caption className="sr-only">Station platforms</caption>
              <thead>
                <tr>
                  <th scope="col">Platform</th>
                  <th scope="col">Station</th>
                  <th scope="col">Length (m)</th>
                  <th scope="col">Compatible Categories</th>
                  <th scope="col">Occupied By</th>
                  <th scope="col">Status</th>
                </tr>
              </thead>
              <tbody className="font-mono text-xs tabular-nums">
                {platforms.map((pf) => (
                  <tr key={pf.id}>
                    <th scope="row" className="font-semibold text-[#e6edf3]">
                      {pf.id} (PF {pf.number})
                    </th>
                    <td className="font-sans text-[#cbd5e1]">
                      {stationById.get(pf.station_id)?.name ?? pf.station_id}
                    </td>
                    <td>{formatNum(pf.length_m, 0)}</td>
                    <td className="font-sans text-[11px] text-[#9aa7b8]">
                      {pf.compatible_categories.join(", ")}
                    </td>
                    <td className={pf.occupied_by_train_id ? "text-[#fbbf24]" : "text-[#7d899b]"}>
                      {pf.occupied_by_train_id ?? "—"}
                    </td>
                    <td>
                      {!pf.available ? (
                        <Badge icon={XCircle} label="CLOSED" tone="red" />
                      ) : pf.occupied_by_train_id ? (
                        <Badge icon={ShieldAlert} label="OCCUPIED" tone="amber" />
                      ) : (
                        <Badge icon={CheckCircle2} label="AVAILABLE" tone="green" />
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </ScrollTableWrap>
        </Panel>
      ) : null}

      {tab === "junctions" ? (
        <div className="grid gap-4 lg:grid-cols-2">
          <Panel title="Junction Nodes" subtitle="Connected tracks and conflict pairs.">
            <ScrollTableWrap label="Junction nodes table">
              <table className="rm-table">
                <caption className="sr-only">Corridor junctions</caption>
                <thead>
                  <tr>
                    <th scope="col">Junction</th>
                    <th scope="col">Station</th>
                    <th scope="col">Tracks</th>
                    <th scope="col">Active Routes</th>
                    <th scope="col">Status</th>
                  </tr>
                </thead>
                <tbody className="font-mono text-xs tabular-nums">
                  {junctions.map((j) => (
                    <tr key={j.id}>
                      <th scope="row" className="font-semibold text-[#e6edf3]">
                        {j.name}
                      </th>
                      <td className="text-[#cbd5e1]">
                        {stationById.get(j.station_id)?.code ?? j.station_id}
                      </td>
                      <td>{j.connected_track_ids.length}</td>
                      <td>{j.active_routes.length}</td>
                      <td>
                        <Badge
                          icon={j.available ? GitFork : XCircle}
                          label={j.available ? "AVAILABLE" : "OUTAGE"}
                          tone={j.available ? "green" : "red"}
                        />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </ScrollTableWrap>
          </Panel>

          <Panel title="Point Switches" subtitle="Normal/Reverse interlocking switch positions.">
            <ScrollTableWrap label="Point switches table">
              <table className="rm-table">
                <caption className="sr-only">Junction point switches</caption>
                <thead>
                  <tr>
                    <th scope="col">Code</th>
                    <th scope="col">Junction</th>
                    <th scope="col">Position</th>
                    <th scope="col">Lock</th>
                    <th scope="col">State</th>
                  </tr>
                </thead>
                <tbody className="font-mono text-xs">
                  {points.map((pt) => (
                    <tr key={pt.id}>
                      <th scope="row" className="font-semibold text-[#e6edf3]">
                        {pt.code}
                      </th>
                      <td className="text-[#9aa7b8]">{pt.junction_id}</td>
                      <td className="text-[#7dd3fc]">{pt.position}</td>
                      <td>{pt.locked ? "LOCKED" : "FREE"}</td>
                      <td>
                        <Badge
                          icon={pt.failed ? XCircle : CheckCircle2}
                          label={pt.failed ? "FAILED" : pt.available ? "NORMAL" : "OFFLINE"}
                          tone={pt.failed ? "red" : pt.available ? "green" : "amber"}
                        />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </ScrollTableWrap>
          </Panel>
        </div>
      ) : null}

      {tab === "conflicts" ? (
        <Panel title="Active Infrastructure & Route Conflicts" subtitle="Real-time invariant conflicts detected by the simulator.">
          {conflicts.length === 0 ? (
            <StateNotice
              kind="empty"
              title="Zero active conflicts"
              message="All block exclusions, platform compatibilities, and junction routes are currently clear."
            />
          ) : (
            <ScrollTableWrap label="Active conflicts table">
              <table className="rm-table">
                <caption className="sr-only">Active conflicts</caption>
                <thead>
                  <tr>
                    <th scope="col">Type</th>
                    <th scope="col">Entity</th>
                    <th scope="col">Trains</th>
                    <th scope="col">Details</th>
                  </tr>
                </thead>
                <tbody className="font-mono text-xs">
                  {conflicts.map((c, idx) => (
                    <tr key={String(c.id ?? idx)}>
                      <th scope="row" className="font-semibold text-[#fbbf24]">
                        {String(c.type ?? "CONFLICT")}
                      </th>
                      <td>{String(c.entity_id ?? c.block_id ?? c.platform_id ?? "—")}</td>
                      <td>{Array.isArray(c.train_ids) ? c.train_ids.join(", ") : "—"}</td>
                      <td className="font-sans text-[#cbd5e1]">
                        {String(c.message ?? JSON.stringify(c))}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </ScrollTableWrap>
          )}
        </Panel>
      ) : null}
    </div>
  );
}
