"use client";

import React from "react";
import { Layers, MapPin, ShieldAlert, TrainFront } from "lucide-react";
import { CorridorMap } from "@/components/CorridorMap";
import { useSimulation } from "@/components/SimulationContext";
import {
  KpiCard,
  PageHeader,
  Panel,
  ScrollTableWrap,
  StateNotice,
} from "@/components/UiPrimitives";
import { formatNum } from "@/lib/format";

export default function DigitalTwinPage() {
  const { simulation, loading, error, refresh } = useSimulation();

  if (loading && !simulation) {
    return (
      <div className="space-y-4">
        <PageHeader
          title="Railway Digital Twin"
          subtitle="Interactive geo-projected Bhopal–Itarsi–Jabalpur double-track network topology."
        />
        <StateNotice kind="loading" title="Loading corridor geometry…" />
      </div>
    );
  }

  if (!simulation) {
    return (
      <div className="space-y-4">
        <PageHeader
          title="Railway Digital Twin"
          subtitle="Interactive geo-projected Bhopal–Itarsi–Jabalpur double-track network topology."
        />
        <StateNotice
          kind="error"
          title="Unable to load digital twin"
          message={error ?? "No active simulation returned."}
          onRetry={() => void refresh(false)}
        />
      </div>
    );
  }

  const ghatSections = simulation.track_sections.filter((s) => s.is_ghat);
  const reliefSections = simulation.track_sections.filter((s) => s.line_type !== "MAIN");
  const stationMap = new Map(simulation.stations.map((s) => [s.id, s]));

  return (
    <div className="space-y-4">
      <PageHeader
        title="Railway Digital Twin"
        subtitle="Real BPL/RKMP/ET/JBP anchor coordinates with interpolated intermediate chainage (tagged synthetic_interpolated)."
      />

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <KpiCard
          label="Stations"
          value={simulation.stations.length}
          sublabel="2 divisions (Bhopal & Jabalpur)"
          icon={MapPin}
          tone="cyan"
        />
        <KpiCard
          label="Track Sections"
          value={simulation.track_sections.length}
          sublabel={`${reliefSections.length} relief/loop bypasses`}
          icon={Layers}
        />
        <KpiCard
          label="Ghat Segments"
          value={ghatSections.length}
          sublabel="Barkhera–Midghat–Budni grade"
          icon={ShieldAlert}
          tone="amber"
        />
        <KpiCard
          label="Active Trains"
          value={simulation.trains.filter((t) => t.status !== "COMPLETED").length}
          sublabel={`${simulation.metrics.occupied_blocks} occupied ABS blocks`}
          icon={TrainFront}
          tone="green"
        />
      </div>

      <CorridorMap simulation={simulation} compact={false} />

      <Panel
        title="Corridor Track Section Inventory"
        subtitle="Key engineering parameters for main, relief, loop, and ghat segments."
        deferred={true}
      >
        <ScrollTableWrap label="Corridor track sections table">
          <table className="rm-table">
            <caption className="sr-only">Track sections on the BIJ corridor</caption>
            <thead>
              <tr>
                <th scope="col">Section ID</th>
                <th scope="col">From → To</th>
                <th scope="col">Dir / Type</th>
                <th scope="col">Length (km)</th>
                <th scope="col">Speed (km/h)</th>
                <th scope="col">Grade (%)</th>
                <th scope="col">Flags</th>
                <th scope="col">Availability</th>
              </tr>
            </thead>
            <tbody className="font-mono text-xs tabular-nums">
              {simulation.track_sections.map((sec) => {
                const s1 = stationMap.get(sec.start_station_id)?.code ?? sec.start_station_id;
                const s2 = stationMap.get(sec.end_station_id)?.code ?? sec.end_station_id;
                return (
                  <tr key={sec.id}>
                    <th scope="row" className="font-semibold text-[#e6edf3]">
                      {sec.id}
                    </th>
                    <td className="text-[#cbd5e1]">
                      {s1} → {s2}
                    </td>
                    <td>
                      {sec.direction} · {sec.line_type}
                    </td>
                    <td>{formatNum(sec.length_km, 1)}</td>
                    <td>
                      {sec.active_speed_cap_kmh ? (
                        <span className="text-[#fbbf24]">
                          {sec.active_speed_cap_kmh} (cap {sec.permitted_speed_kmh})
                        </span>
                      ) : (
                        sec.permitted_speed_kmh
                      )}
                    </td>
                    <td>{formatNum(sec.gradient_pct, 2)}</td>
                    <td className="font-sans text-[11px] text-[#9aa7b8]">
                      {[
                        sec.is_ghat ? "GHAT" : null,
                        sec.electrified ? "25kV OHE" : "NON-OHE",
                      ]
                        .filter(Boolean)
                        .join(" · ")}
                    </td>
                    <td className={sec.available ? "text-[#4ade80]" : "font-semibold text-[#f87171]"}>
                      {sec.available ? "OPEN" : "BLOCKED"}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </ScrollTableWrap>
      </Panel>
    </div>
  );
}
