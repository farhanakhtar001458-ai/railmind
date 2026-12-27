"use client";

import React, { useEffect, useMemo, useState } from "react";
import { AlertTriangle, CheckCircle2, Clock, Users } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { useSimulation } from "@/components/SimulationContext";
import { Badge } from "@/components/StatusBadge";
import {
  KpiCard,
  PageHeader,
  Panel,
  ScrollTableWrap,
  StateNotice,
} from "@/components/UiPrimitives";
import { railmindApi } from "@/lib/api";
import { formatInt, formatNum } from "@/lib/format";
import { useIsClient } from "@/lib/useIsClient";
import type { PassengerAnalytics } from "@/types/railmind";

export default function PassengersPage() {
  const { simulation, loading, error, refresh } = useSimulation();
  const [pax, setPax] = useState<PassengerAnalytics | null>(null);
  const [paxError, setPaxError] = useState<string | null>(null);
  const mounted = useIsClient();

  const simId = simulation?.simulation_id;
  const stateVersion = simulation?.state_version;

  useEffect(() => {
    if (!simId) return;
    let active = true;
    railmindApi
      .getPassengerAnalytics(simId)
      .then((res) => {
        if (active) {
          setPax(res);
          setPaxError(null);
        }
      })
      .catch((err) => {
        if (active) {
          setPaxError(
            err instanceof Error ? err.message : "Failed to fetch passenger analytics."
          );
        }
      });
    return () => {
      active = false;
    };
  }, [simId, stateVersion]);

  const effectivePax = pax ?? simulation?.passenger_summary ?? null;

  const chartData = useMemo(() => {
    if (!simulation) return [];
    const byId = new Map((effectivePax?.by_train ?? []).map((r) => [r.train_id, r]));
    return simulation.trains.map((t) => {
      const row = byId.get(t.id);
      return {
        service: t.service_code,
        load: Number(row?.passenger_load ?? t.passenger_load),
        capacity: Number(row?.passenger_capacity ?? t.passenger_capacity),
      };
    });
  }, [effectivePax?.by_train, simulation]);

  if (loading && !simulation) {
    return (
      <div className="space-y-4">
        <PageHeader
          title="Passenger Intelligence"
          subtitle="Synthetic passenger demand load, passenger-weighted delay, waiting time, and transfer risks."
        />
        <StateNotice kind="loading" title="Loading passenger analytics…" />
      </div>
    );
  }

  if (!simulation) {
    return (
      <div className="space-y-4">
        <PageHeader
          title="Passenger Intelligence"
          subtitle="Synthetic passenger demand load, passenger-weighted delay, waiting time, and transfer risks."
        />
        <StateNotice
          kind="error"
          title="Passenger intelligence unavailable"
          message={error ?? "No active simulation."}
          onRetry={() => void refresh(false)}
        />
      </div>
    );
  }

  const totalPax = effectivePax?.total_passengers ?? 0;
  const paxWtd = effectivePax?.passenger_weighted_delay ?? 0;
  const waitingMin = effectivePax?.total_waiting_min ?? 0;
  const rawMissed = (effectivePax as unknown as { missed_connection_count?: number; missed_connections?: unknown })?.missed_connection_count
    ?? effectivePax?.missed_connections;
  const missedCount = Array.isArray(rawMissed)
    ? rawMissed.length
    : Number(rawMissed ?? simulation.missed_connections.length);
  const risks = effectivePax?.connection_risks ?? [];

  return (
    <div className="space-y-4">
      <PageHeader
        title="Passenger Intelligence"
        subtitle="Synthetic research demand profile — evaluates equity and passenger-weighted recovery impact."
      />

      {paxError ? (
        <StateNotice kind="error" title="Passenger endpoint warning" message={paxError} />
      ) : null}

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <KpiCard
          label="Total Passengers"
          value={formatInt(totalPax)}
          sublabel={`Across ${simulation.trains.length} services`}
          icon={Users}
          tone="cyan"
        />
        <KpiCard
          label="Pax-Weighted Delay"
          value={`${formatNum(paxWtd / 1000, 2)}k`}
          sublabel="pax·min cumulative"
          icon={Clock}
          tone={paxWtd > 10000 ? "amber" : "green"}
        />
        <KpiCard
          label="Total Waiting Time"
          value={`${formatNum(waitingMin, 1)}m`}
          sublabel="Estimated station + transfer wait"
          icon={Clock}
        />
        <KpiCard
          label="Missed Connections"
          value={missedCount}
          sublabel={`${risks.length} monitored transfers`}
          icon={AlertTriangle}
          tone={missedCount > 0 ? "red" : "green"}
        />
      </div>

      {/* Passenger Load vs Capacity Chart */}
      <Panel
        title="Passenger Load vs Capacity per Train"
        subtitle="Synthetic occupancy across the 16 corridor services."
      >
        {mounted ? (
          <div className="h-[300px] w-full" aria-label="Passenger load versus capacity bar chart">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData} margin={{ top: 8, right: 12, left: -4, bottom: 20 }}>
                <CartesianGrid stroke="#1e2634" strokeDasharray="3 3" vertical={false} />
                <XAxis
                  dataKey="service"
                  stroke="#9aa7b8"
                  fontSize={10}
                  angle={-30}
                  textAnchor="end"
                  tickLine={false}
                  axisLine={{ stroke: "#252c38" }}
                />
                <YAxis
                  stroke="#7d899b"
                  fontSize={11}
                  tickLine={false}
                  axisLine={{ stroke: "#252c38" }}
                />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#141922",
                    border: "1px solid #3d4859",
                    borderRadius: "6px",
                    fontSize: "12px",
                    color: "#e6edf3",
                  }}
                />
                <Legend wrapperStyle={{ fontSize: "11px", color: "#9aa7b8", paddingTop: "8px" }} />
                <Bar dataKey="load" name="Passenger Load" fill="#38bdf8" isAnimationActive={false} />
                <Bar dataKey="capacity" name="Capacity" fill="#334155" isAnimationActive={false} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        ) : null}
      </Panel>

      <div className="grid gap-4 lg:grid-cols-2">
        {/* Transfer Connection Risks */}
        <Panel
          title="Transfer Connection Risk Matrix"
          subtitle="Monitored inter-train transfers at junctions such as BPL, ET, and JBP."
          deferred={true}
        >
          {risks.length === 0 ? (
            <StateNotice
              kind="empty"
              title="No active transfer risks reported"
              message="Transfer risk rows appear when connecting trains experience delay compression."
            />
          ) : (
            <ScrollTableWrap label="Transfer connection risks table">
              <table className="rm-table">
                <caption className="sr-only">Transfer connection risk entries</caption>
                <thead>
                  <tr>
                    <th scope="col">From Train</th>
                    <th scope="col">To Train</th>
                    <th scope="col">Station</th>
                    <th scope="col">Buffer</th>
                    <th scope="col">Risk</th>
                  </tr>
                </thead>
                <tbody className="font-mono text-xs tabular-nums">
                  {risks.map((r, idx) => {
                    const riskStr = String(r.risk_level ?? r.risk ?? (r.missed ? "HIGH" : "LOW")).toUpperCase();
                    return (
                      <tr key={idx}>
                        <th scope="row" className="text-[#e6edf3]">
                          {String(r.feeder_train_id ?? r.from_train_id ?? r.train_id ?? "—")}
                        </th>
                        <td>{String(r.connecting_train_id ?? r.to_train_id ?? r.connection_train_id ?? "—")}</td>
                        <td>{String(r.station_id ?? "—")}</td>
                        <td>
                          {r.slack_min !== undefined
                            ? `${formatNum(Number(r.slack_min), 1)}m`
                            : r.buffer_min !== undefined
                              ? `${formatNum(Number(r.buffer_min), 1)}m`
                              : r.connection_window_min !== undefined
                                ? `${formatNum(Number(r.connection_window_min), 1)}m`
                                : r.window_min !== undefined
                                  ? `${formatNum(Number(r.window_min), 1)}m`
                                  : "—"}
                        </td>
                        <td>
                          <Badge
                            icon={
                              riskStr === "HIGH" || riskStr === "MISSED"
                                ? AlertTriangle
                                : CheckCircle2
                            }
                            label={riskStr}
                            tone={
                              riskStr === "HIGH" || riskStr === "MISSED"
                                ? "red"
                                : riskStr === "MEDIUM" || riskStr === "MODERATE"
                                  ? "amber"
                                  : "green"
                            }
                          />
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </ScrollTableWrap>
          )}
        </Panel>

        {/* Missed Connections Log */}
        <Panel
          title="Missed Connections Log"
          subtitle="Recorded connection failures in authoritative simulation state."
          deferred={true}
        >
          {simulation.missed_connections.length === 0 ? (
            <StateNotice
              kind="empty"
              title="Zero missed connections"
              message="All synthetic transfer windows are currently intact."
            />
          ) : (
            <ScrollTableWrap label="Missed connections log table">
              <table className="rm-table">
                <caption className="sr-only">Missed transfer connections</caption>
                <thead>
                  <tr>
                    <th scope="col">Train</th>
                    <th scope="col">Connection</th>
                    <th scope="col">Station</th>
                    <th scope="col">Pax</th>
                    <th scope="col">Slack / Shortfall</th>
                  </tr>
                </thead>
                <tbody className="font-mono text-xs tabular-nums">
                  {simulation.missed_connections.map((mc, idx) => (
                    <tr key={idx}>
                      <th scope="row" className="text-[#f87171]">
                        {String(mc.feeder_train_id ?? mc.train_id ?? "—")}
                      </th>
                      <td>{String(mc.connecting_train_id ?? mc.connection_train_id ?? "—")}</td>
                      <td>{String(mc.station_id ?? "—")}</td>
                      <td>{formatInt(Number(mc.affected_transfers ?? mc.transfer_count ?? 0))}</td>
                      <td>
                        {mc.slack_min !== undefined
                          ? `${formatNum(Number(mc.slack_min), 1)}m`
                          : mc.shortfall_min !== undefined
                            ? `${formatNum(Number(mc.shortfall_min), 1)}m`
                            : "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </ScrollTableWrap>
          )}
        </Panel>
      </div>

      {/* Waiting-time & Load Factor Breakdown */}
      <Panel
        title="Per-Train Passenger Delay Breakdown"
        subtitle="Load factor, delay minutes, and passenger-weighted delay contribution."
        deferred={true}
      >
        <ScrollTableWrap label="Per-train passenger breakdown table">
          <table className="rm-table">
            <caption className="sr-only">Passenger metrics by train</caption>
            <thead>
              <tr>
                <th scope="col">Train</th>
                <th scope="col">Load</th>
                <th scope="col">Delay (m)</th>
                <th scope="col">Pax-Wtd (pax·m)</th>
                <th scope="col">Waiting (m)</th>
              </tr>
            </thead>
            <tbody className="font-mono text-xs tabular-nums">
              {(effectivePax?.by_train ?? []).map((row) => (
                <tr key={row.train_id}>
                  <th scope="row" className="text-[#e6edf3]">
                    {row.service_code ?? row.train_id}
                  </th>
                  <td>{formatInt(row.passenger_load)}</td>
                  <td className={row.delay_min >= 2 ? "text-[#fbbf24]" : "text-[#4ade80]"}>
                    {formatNum(row.delay_min, 1)}
                  </td>
                  <td>{formatInt(row.passenger_weighted_delay ?? row.passenger_load * row.delay_min)}</td>
                  <td>{formatNum(row.waiting_time_min ?? null, 1)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </ScrollTableWrap>
      </Panel>
    </div>
  );
}
