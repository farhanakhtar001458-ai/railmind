"use client";

import React, { useMemo, useState } from "react";
import {
  AlertTriangle,
  ArrowDown,
  ArrowUp,
  Gauge,
  Route,
  TrainFront,
  Users,
} from "lucide-react";
import { useSimulation } from "@/components/SimulationContext";
import {
  Badge,
  TrainCategoryTag,
  TrainStatusBadge,
} from "@/components/StatusBadge";
import {
  PageHeader,
  Panel,
  ScrollTableWrap,
  StateNotice,
} from "@/components/UiPrimitives";
import {
  formatInt,
  formatMinutesAsClock,
  formatNum,
  msToKmh,
} from "@/lib/format";
import type { TrainState } from "@/types/railmind";

type SortKey =
  | "service_code"
  | "category"
  | "status"
  | "speed"
  | "delay_min"
  | "distance_covered_km"
  | "passenger_load";

export default function TrainsPage() {
  const { simulation, loading, error, refresh } = useSimulation();
  const [sortKey, setSortKey] = useState<SortKey>("delay_min");
  const [sortAsc, setSortAsc] = useState(false);
  const [categoryFilter, setCategoryFilter] = useState<string>("ALL");
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const stationById = useMemo(
    () => new Map((simulation?.stations ?? []).map((s) => [s.id, s])),
    [simulation?.stations]
  );

  const sectionById = useMemo(
    () => new Map((simulation?.track_sections ?? []).map((s) => [s.id, s])),
    [simulation?.track_sections]
  );

  const sortedTrains = useMemo(() => {
    const raw = simulation?.trains ?? [];
    const filtered =
      categoryFilter === "ALL"
        ? raw
        : raw.filter((t) => t.category === categoryFilter);

    const copy = [...filtered];
    copy.sort((a, b) => {
      let cmp = 0;
      switch (sortKey) {
        case "service_code":
          cmp = a.service_code.localeCompare(b.service_code);
          break;
        case "category":
          cmp = a.category.localeCompare(b.category);
          break;
        case "status":
          cmp = a.status.localeCompare(b.status);
          break;
        case "speed":
          cmp = a.speed_ms - b.speed_ms;
          break;
        case "delay_min":
          cmp = a.delay_min - b.delay_min;
          break;
        case "distance_covered_km":
          cmp = a.distance_covered_km - b.distance_covered_km;
          break;
        case "passenger_load":
          cmp = a.passenger_load - b.passenger_load;
          break;
      }
      return sortAsc ? cmp : -cmp;
    });
    return copy;
  }, [simulation?.trains, categoryFilter, sortKey, sortAsc]);

  const selectedTrain: TrainState | null = useMemo(() => {
    if (!sortedTrains.length) return null;
    if (selectedId) {
      const found = simulation?.trains.find((t) => t.id === selectedId);
      if (found) return found;
    }
    return sortedTrains[0];
  }, [selectedId, simulation?.trains, sortedTrains]);

  const toggleSort = (key: SortKey) => {
    if (sortKey === key) setSortAsc((v) => !v);
    else {
      setSortKey(key);
      setSortAsc(key === "service_code" || key === "category" || key === "status");
    }
  };

  if (loading && !simulation) {
    return (
      <div className="space-y-4">
        <PageHeader
          title="Train Movement Lab"
          subtitle="Kinematic telemetry, stopping profiles, and scheduled vs actual station timetables."
        />
        <StateNotice kind="loading" title="Loading train telemetry…" />
      </div>
    );
  }

  if (!simulation) {
    return (
      <div className="space-y-4">
        <PageHeader
          title="Train Movement Lab"
          subtitle="Kinematic telemetry, stopping profiles, and scheduled vs actual station timetables."
        />
        <StateNotice
          kind="error"
          title="Train data unavailable"
          message={error ?? "No active simulation returned."}
          onRetry={() => void refresh(false)}
        />
      </div>
    );
  }

  const speedKmh = selectedTrain ? msToKmh(selectedTrain.speed_ms) : 0;
  const maxKmh = selectedTrain ? msToKmh(selectedTrain.max_speed_ms) : 1;
  const targetKmh = selectedTrain ? msToKmh(selectedTrain.target_speed_ms) : 0;
  const stoppingDistM =
    selectedTrain && selectedTrain.braking_ms2 > 0
      ? (selectedTrain.speed_ms * selectedTrain.speed_ms) / (2 * selectedTrain.braking_ms2)
      : 0;
  const currentSec = selectedTrain?.current_section_id
    ? sectionById.get(selectedTrain.current_section_id)
    : undefined;

  const sortIcon = (key: SortKey) => {
    if (sortKey !== key) return null;
    return sortAsc ? (
      <ArrowUp className="inline h-3 w-3 text-[#38bdf8]" aria-hidden={true} />
    ) : (
      <ArrowDown className="inline h-3 w-3 text-[#38bdf8]" aria-hidden={true} />
    );
  };

  return (
    <div className="space-y-4">
      <PageHeader
        title="Train Movement Lab"
        subtitle={`${simulation.trains.length} corridor trains · Longitudinal kinematics with service acceleration and braking profiles.`}
        actions={
          <div className="flex flex-wrap items-center gap-1.5">
            {["ALL", "SHS", "SF", "EXP", "PASS", "FRT"].map((cat) => (
              <button
                key={cat}
                type="button"
                aria-pressed={categoryFilter === cat}
                onClick={() => setCategoryFilter(cat)}
                className={`rounded border px-2.5 py-1 text-[11px] font-semibold ${
                  categoryFilter === cat
                    ? "border-[#245478] bg-[#102536] text-[#7dd3fc]"
                    : "border-[#303a4b] bg-[#141922] text-[#9aa7b8] hover:text-[#e6edf3]"
                }`}
              >
                {cat}
              </button>
            ))}
          </div>
        }
      />

      {/* Selected train telemetry panel */}
      {selectedTrain ? (
        <Panel
          title={`${selectedTrain.service_code} — ${selectedTrain.name}`}
          subtitle={`${stationById.get(selectedTrain.origin_station_id)?.code ?? selectedTrain.origin_station_id} → ${stationById.get(selectedTrain.dest_station_id)?.code ?? selectedTrain.dest_station_id} · ${selectedTrain.direction} · Profile ${selectedTrain.profile_id}`}
          actions={
            <div className="flex flex-wrap items-center gap-2">
              <TrainCategoryTag category={selectedTrain.category} />
              <TrainStatusBadge status={selectedTrain.status} />
              {selectedTrain.rerouted ? (
                <Badge icon={AlertTriangle} label="REROUTED" tone="amber" />
              ) : null}
            </div>
          }
        >
          <div className="grid gap-4 lg:grid-cols-3">
            {/* Kinematic Gauges */}
            <div className="space-y-3 rounded border border-[#252c38] bg-[#11161f] p-3">
              <div className="flex items-center justify-between text-xs">
                <span className="flex items-center gap-1.5 font-semibold text-[#cbd5e1]">
                  <Gauge className="h-3.5 w-3.5 text-[#38bdf8]" aria-hidden={true} />
                  Speed & Braking Envelope
                </span>
                <span className="font-mono tabular-nums text-[#7dd3fc]">
                  {formatNum(speedKmh, 1)} / {formatNum(maxKmh, 0)} km/h
                </span>
              </div>

              <div>
                <div className="h-3 w-full overflow-hidden rounded-sm border border-[#252c38] bg-[#0d1117]">
                  <div
                    className="h-full bg-[#38bdf8]"
                    style={{ width: `${Math.min(100, (speedKmh / Math.max(1, maxKmh)) * 100)}%` }}
                  />
                </div>
                <div className="mt-1 flex justify-between font-mono text-[10px] tabular-nums text-[#9aa7b8]">
                  <span>0 km/h</span>
                  <span>Target: {formatNum(targetKmh, 0)} km/h</span>
                  <span>Max: {formatNum(maxKmh, 0)}</span>
                </div>
              </div>

              <dl className="grid grid-cols-2 gap-2 pt-1 font-mono text-xs tabular-nums">
                <div>
                  <dt className="text-[10px] text-[#7d899b]">ACCEL / BRAKE</dt>
                  <dd className="text-[#e6edf3]">
                    {formatNum(selectedTrain.accel_ms2, 2)} / {formatNum(selectedTrain.braking_ms2, 2)} m/s²
                  </dd>
                </div>
                <div>
                  <dt className="text-[10px] text-[#7d899b]">STOP DIST (v²/2a)</dt>
                  <dd className="text-[#e6edf3]">{formatInt(stoppingDistM)} m</dd>
                </div>
                <div>
                  <dt className="text-[10px] text-[#7d899b]">DELAY</dt>
                  <dd
                    className={
                      selectedTrain.delay_min >= 2
                        ? "font-semibold text-[#fbbf24]"
                        : "text-[#4ade80]"
                    }
                  >
                    +{formatNum(selectedTrain.delay_min, 1)} min
                  </dd>
                </div>
                <div>
                  <dt className="text-[10px] text-[#7d899b]">PENDING HOLD</dt>
                  <dd className="text-[#e6edf3]">
                    {formatNum(selectedTrain.pending_hold_sec, 0)} s
                  </dd>
                </div>
              </dl>
            </div>

            {/* Section & Block Occupancy */}
            <div className="space-y-2.5 rounded border border-[#252c38] bg-[#11161f] p-3 text-xs">
              <div className="flex items-center gap-1.5 font-semibold text-[#cbd5e1]">
                <Route className="h-3.5 w-3.5 text-[#38bdf8]" aria-hidden={true} />
                Current Position & Authority
              </div>
              <dl className="grid grid-cols-2 gap-2 font-mono text-[11px] tabular-nums">
                <div className="col-span-2">
                  <dt className="text-[10px] text-[#7d899b]">CURRENT SECTION</dt>
                  <dd className="truncate text-[#e6edf3]">
                    {selectedTrain.current_section_id ?? "At station / awaiting dispatch"}
                  </dd>
                </div>
                <div className="col-span-2">
                  <dt className="text-[10px] text-[#7d899b]">CURRENT BLOCK</dt>
                  <dd className="truncate text-[#e6edf3]">
                    {selectedTrain.current_block_id ?? "—"}
                  </dd>
                </div>
                <div>
                  <dt className="text-[10px] text-[#7d899b]">POS IN SECTION</dt>
                  <dd className="text-[#e6edf3]">
                    {formatNum(selectedTrain.position_km, 2)} /{" "}
                    {currentSec ? formatNum(currentSec.length_km, 1) : "—"} km
                  </dd>
                </div>
                <div>
                  <dt className="text-[10px] text-[#7d899b]">DISTANCE COVERED</dt>
                  <dd className="text-[#e6edf3]">
                    {formatNum(selectedTrain.distance_covered_km, 1)} km
                  </dd>
                </div>
                <div>
                  <dt className="flex items-center gap-1 text-[10px] text-[#7d899b]">
                    <Users className="h-3 w-3" aria-hidden={true} /> PASSENGERS
                  </dt>
                  <dd className="text-[#e6edf3]">
                    {formatInt(selectedTrain.passenger_load)} /{" "}
                    {formatInt(selectedTrain.passenger_capacity)}
                  </dd>
                </div>
                <div>
                  <dt className="text-[10px] text-[#7d899b]">PRIORITY / LEN</dt>
                  <dd className="text-[#e6edf3]">
                    w={formatNum(selectedTrain.priority_weight, 1)} · {formatInt(selectedTrain.length_m)}m
                  </dd>
                </div>
              </dl>
            </div>

            {/* Stop Timetable Bar */}
            <div className="rounded border border-[#252c38] bg-[#11161f] p-3 text-xs">
              <div className="mb-2 flex items-center justify-between font-semibold text-[#cbd5e1]">
                <span className="flex items-center gap-1.5">
                  <TrainFront className="h-3.5 w-3.5 text-[#38bdf8]" aria-hidden={true} />
                  Scheduled vs Actual Stops
                </span>
                <span className="font-mono text-[10px] text-[#9aa7b8]">
                  {selectedTrain.stops.length} stops
                </span>
              </div>
              <div className="max-h-[158px] space-y-1.5 overflow-y-auto pr-1">
                {selectedTrain.stops.map((st, idx) => {
                  const stn = stationById.get(st.station_id);
                  const isNext = idx === selectedTrain.next_stop_index;
                  const diffMin =
                    st.actual_arrival_min !== null
                      ? st.actual_arrival_min - st.scheduled_arrival_min
                      : null;
                  return (
                    <div
                      key={`${st.station_id}-${st.stop_sequence}`}
                      className={`rounded border px-2 py-1.5 font-mono text-[11px] ${
                        isNext
                          ? "border-[#245478] bg-[#102536]"
                          : "border-[#252c38] bg-[#141922]"
                      }`}
                    >
                      <div className="flex items-center justify-between">
                        <span className="font-semibold text-[#e6edf3]">
                          {stn?.code ?? st.station_id}
                          {isNext ? " · NEXT" : ""}
                        </span>
                        <span
                          className={
                            diffMin === null
                              ? "text-[#9aa7b8]"
                              : diffMin >= 2
                                ? "text-[#fbbf24]"
                                : "text-[#4ade80]"
                          }
                        >
                          {diffMin === null
                            ? "PENDING"
                            : `${diffMin >= 0 ? "+" : ""}${formatNum(diffMin, 1)}m`}
                        </span>
                      </div>
                      <div className="mt-0.5 flex justify-between text-[10px] tabular-nums text-[#9aa7b8]">
                        <span>
                          Sched {formatMinutesAsClock(st.scheduled_arrival_min)}→
                          {formatMinutesAsClock(st.scheduled_departure_min)}
                        </span>
                        <span>
                          Act{" "}
                          {st.actual_arrival_min !== null
                            ? formatMinutesAsClock(st.actual_arrival_min)
                            : "—"}
                        </span>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          </div>
        </Panel>
      ) : null}

      {/* Sortable Responsive Table of All Trains */}
      <Panel
        title="Fleet Roster & Live Telemetry"
        subtitle="Click any row to inspect kinematic profile, braking distance, and stop timetable."
      >
        <ScrollTableWrap label="Train fleet telemetry table">
          <table className="rm-table">
            <caption className="sr-only">
              All trains in the current RailMind simulation with speeds, delays, blocks, and passenger loads
            </caption>
            <thead>
              <tr>
                <th scope="col">
                  <button
                    type="button"
                    onClick={() => toggleSort("service_code")}
                    className="inline-flex items-center gap-1 uppercase hover:text-white"
                  >
                    Service {sortIcon("service_code")}
                  </button>
                </th>
                <th scope="col">
                  <button
                    type="button"
                    onClick={() => toggleSort("category")}
                    className="inline-flex items-center gap-1 uppercase hover:text-white"
                  >
                    Cat {sortIcon("category")}
                  </button>
                </th>
                <th scope="col">
                  <button
                    type="button"
                    onClick={() => toggleSort("status")}
                    className="inline-flex items-center gap-1 uppercase hover:text-white"
                  >
                    Status {sortIcon("status")}
                  </button>
                </th>
                <th scope="col">Dir</th>
                <th scope="col">
                  <button
                    type="button"
                    onClick={() => toggleSort("speed")}
                    className="inline-flex items-center gap-1 uppercase hover:text-white"
                  >
                    Speed {sortIcon("speed")}
                  </button>
                </th>
                <th scope="col">
                  <button
                    type="button"
                    onClick={() => toggleSort("delay_min")}
                    className="inline-flex items-center gap-1 uppercase hover:text-white"
                  >
                    Delay {sortIcon("delay_min")}
                  </button>
                </th>
                <th scope="col">Section / Block</th>
                <th scope="col">
                  <button
                    type="button"
                    onClick={() => toggleSort("distance_covered_km")}
                    className="inline-flex items-center gap-1 uppercase hover:text-white"
                  >
                    Dist {sortIcon("distance_covered_km")}
                  </button>
                </th>
                <th scope="col">
                  <button
                    type="button"
                    onClick={() => toggleSort("passenger_load")}
                    className="inline-flex items-center gap-1 uppercase hover:text-white"
                  >
                    Pax {sortIcon("passenger_load")}
                  </button>
                </th>
              </tr>
            </thead>
            <tbody className="font-mono text-xs tabular-nums">
              {sortedTrains.map((t) => {
                const isSel = selectedTrain?.id === t.id;
                return (
                  <tr
                    key={t.id}
                    onClick={() => setSelectedId(t.id)}
                    className={`cursor-pointer ${isSel ? "bg-[#172434]" : ""}`}
                  >
                    <th scope="row" className="font-sans">
                      <button
                        type="button"
                        onClick={() => setSelectedId(t.id)}
                        className="text-left focus-visible:outline-2 focus-visible:outline-[#38bdf8]"
                      >
                        <div className="font-mono font-semibold text-[#e6edf3]">
                          {t.service_code}
                        </div>
                        <div className="max-w-[200px] truncate text-[11px] text-[#9aa7b8]">
                          {t.name}
                        </div>
                      </button>
                    </th>
                    <td>
                      <TrainCategoryTag category={t.category} />
                    </td>
                    <td>
                      <TrainStatusBadge status={t.status} />
                    </td>
                    <td className="text-[#cbd5e1]">{t.direction}</td>
                    <td>{formatNum(msToKmh(t.speed_ms), 1)} km/h</td>
                    <td
                      className={
                        t.delay_min >= 5
                          ? "font-semibold text-[#f87171]"
                          : t.delay_min >= 2
                            ? "font-semibold text-[#fbbf24]"
                            : "text-[#4ade80]"
                      }
                    >
                      +{formatNum(t.delay_min, 1)}m
                    </td>
                    <td className="max-w-[200px] truncate text-[11px] text-[#9aa7b8]">
                      {t.current_block_id ?? t.current_section_id ?? "—"}
                    </td>
                    <td>{formatNum(t.distance_covered_km, 1)} km</td>
                    <td>
                      {formatInt(t.passenger_load)}/{formatInt(t.passenger_capacity)}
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
