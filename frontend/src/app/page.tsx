"use client";

import React, { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  Activity,
  AlertTriangle,
  ArrowUpRight,
  Bot,
  Clock,
  Layers,
  ShieldAlert,
  TrainFront,
  Users,
} from "lucide-react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { CorridorMap } from "@/components/CorridorMap";
import { useSimulation } from "@/components/SimulationContext";
import { AgentStepBadge, RecoveryStatusBadge } from "@/components/StatusBadge";
import {
  KpiCard,
  PageHeader,
  Panel,
  StateNotice,
} from "@/components/UiPrimitives";
import { railmindApi } from "@/lib/api";
import { formatDurationSec, formatIsoTime, formatNum } from "@/lib/format";
import { useIsClient } from "@/lib/useIsClient";
import type { AgentRunRecord } from "@/types/railmind";

export default function CommandCenterPage() {
  const { simulation, loading, error, refresh, lastAgentResult, executeAgents, actionBusy } =
    useSimulation();
  const [recentRuns, setRecentRuns] = useState<AgentRunRecord[]>([]);
  const mounted = useIsClient();

  const simId = simulation?.simulation_id;
  const stateVersion = simulation?.state_version;

  useEffect(() => {
    if (!simId) return;
    let active = true;
    railmindApi
      .getAgents(simId)
      .then((res) => {
        if (active) setRecentRuns(res.runs ?? []);
      })
      .catch(() => {
        // Non-blocking secondary feed
      });
    return () => {
      active = false;
    };
  }, [simId, stateVersion, lastAgentResult]);

  const delaySeries = useMemo(() => {
    const raw = simulation?.total_delay_history ?? [];
    return raw.map((pt, idx) => ({
      time:
        pt.sim_time_min !== undefined
          ? `${pt.sim_time_min.toFixed(1)}m`
          : pt.sim_time_sec !== undefined
            ? `${(pt.sim_time_sec / 60).toFixed(1)}m`
            : `T${idx + 1}`,
      totalDelay: Number(pt.total_delay_min ?? 0),
      avgDelay: Number(pt.avg_delay_min ?? 0),
      delayedTrains: Number(pt.delayed_trains ?? 0),
    }));
  }, [simulation?.total_delay_history]);

  const latestSteps = useMemo(() => {
    if (lastAgentResult?.steps?.length) return lastAgentResult.steps;
    if (recentRuns[0]?.steps?.length) return recentRuns[0].steps;
    return [];
  }, [lastAgentResult, recentRuns]);

  if (loading && !simulation) {
    return (
      <div className="space-y-4">
        <PageHeader
          title="Command Center"
          subtitle="WCR Bhopal–Itarsi–Jabalpur synthetic corridor operations overview."
        />
        <StateNotice
          kind="loading"
          title="Connecting to RailMind backend…"
          message="Fetching authoritative corridor state from /api/v1/simulations."
        />
      </div>
    );
  }

  if (!simulation) {
    return (
      <div className="space-y-4">
        <PageHeader
          title="Command Center"
          subtitle="WCR Bhopal–Itarsi–Jabalpur synthetic corridor operations overview."
        />
        <StateNotice
          kind="error"
          title="Simulation state unavailable"
          message={error ?? "Backend did not return an active simulation."}
          onRetry={() => void refresh(false)}
        />
      </div>
    );
  }

  const m = simulation.metrics;
  const activeTrains = m.running_trains + m.dwelling_trains + m.held_trains;
  const activeDisruptions = simulation.disruptions.filter(
    (d) => d.recovery_status === "ACTIVE" || d.recovery_status === "PENDING"
  );

  return (
    <div className="space-y-4">
      <PageHeader
        title="Command Center"
        subtitle={`Seed ${simulation.seed} · Policy ${simulation.active_policy_version} · Checksum ${m.checksum}`}
        actions={
          <>
            <Link
              href="/disruptions"
              className="inline-flex items-center gap-1.5 rounded border border-[#594015] bg-[#2c210e] px-3 py-1.5 text-xs font-semibold text-[#fbbf24] hover:bg-[#3a2b12]"
            >
              <AlertTriangle className="h-3.5 w-3.5" aria-hidden={true} />
              Inject Disruption
            </Link>
            <button
              type="button"
              disabled={actionBusy}
              onClick={() => void executeAgents({ strategy: "optimized", auto_execute: true })}
              className="inline-flex items-center gap-1.5 rounded border border-[#1f4868] bg-[#102536] px-3 py-1.5 text-xs font-semibold text-[#7dd3fc] hover:bg-[#17354d] disabled:opacity-50"
            >
              <Bot className="h-3.5 w-3.5" aria-hidden={true} />
              Run 10-Agent Recovery
            </button>
          </>
        }
      />

      {/* KPI Strip */}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-6">
        <KpiCard
          label="Active Trains"
          value={`${activeTrains}/${m.train_count}`}
          sublabel={`${m.running_trains} run · ${m.dwelling_trains} dwell · ${m.held_trains} held`}
          icon={TrainFront}
          tone="cyan"
        />
        <KpiCard
          label="Total Delay"
          value={`${formatNum(m.total_delay_min, 1)}m`}
          sublabel={`Avg ${formatNum(m.avg_delay_min, 1)}m · ${m.delayed_trains} delayed`}
          icon={Clock}
          tone={m.total_delay_min > 10 ? "amber" : "green"}
        />
        <KpiCard
          label="Pax-Wtd Delay"
          value={`${formatNum(m.passenger_weighted_delay_k_pax_min, 2)}k`}
          sublabel={`pax·min · ${m.missed_connections} missed xfer`}
          icon={Users}
          tone={m.missed_connections > 0 ? "amber" : "default"}
        />
        <KpiCard
          label="Blocks Occ / Fail"
          value={`${m.occupied_blocks} / ${m.failed_blocks}`}
          sublabel={`of ${m.block_count} ABS blocks`}
          icon={Layers}
          tone={m.failed_blocks > 0 ? "red" : "default"}
        />
        <KpiCard
          label="Active Disruptions"
          value={m.active_disruptions}
          sublabel={`${simulation.disruptions.length} total logged`}
          icon={AlertTriangle}
          tone={m.active_disruptions > 0 ? "red" : "green"}
        />
        <KpiCard
          label="Conflicts"
          value={m.active_conflicts}
          sublabel={`PF util ${formatNum(m.platform_utilization_pct, 1)}%`}
          icon={ShieldAlert}
          tone={m.active_conflicts > 0 ? "red" : "green"}
        />
      </div>

      {/* Corridor Preview */}
      <Panel
        title="Corridor Digital Twin Preview"
        subtitle="Geo-projected BPL–ET–JBP double-track topology with live block occupancy and train positions."
        bodyClassName="p-3"
      >
        <CorridorMap simulation={simulation} compact={true} />
      </Panel>

      {/* Bottom Operational Triad */}
      <div className="grid gap-4 lg:grid-cols-3">
        {/* Delay Trend */}
        <Panel
          title="Delay Trend"
          subtitle="Aggregate train delay (min) over simulation steps."
          deferred={true}
          className="lg:col-span-2"
          actions={
            <Link
              href="/recovery"
              className="inline-flex items-center gap-1 text-[11px] font-medium text-[#7dd3fc] hover:underline"
            >
              Compare Recovery
              <ArrowUpRight className="h-3 w-3" aria-hidden={true} />
            </Link>
          }
        >
          {delaySeries.length < 2 ? (
            <StateNotice
              kind="empty"
              title="Insufficient telemetry history"
              message="Advance the simulation using Step +1, Step +5, or Start to record a live delay trend."
            />
          ) : mounted ? (
            <div className="h-[250px] w-full" aria-label="Delay trend chart">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={delaySeries} margin={{ top: 8, right: 12, left: -12, bottom: 0 }}>
                  <CartesianGrid stroke="#1e2634" strokeDasharray="3 3" vertical={false} />
                  <XAxis
                    dataKey="time"
                    stroke="#7d899b"
                    fontSize={11}
                    tickLine={false}
                    axisLine={{ stroke: "#252c38" }}
                  />
                  <YAxis
                    stroke="#7d899b"
                    fontSize={11}
                    tickLine={false}
                    axisLine={{ stroke: "#252c38" }}
                    unit="m"
                  />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#141922",
                      border: "1px solid #3d4859",
                      borderRadius: "6px",
                      fontSize: "12px",
                      color: "#e6edf3",
                    }}
                    labelStyle={{ color: "#9aa7b8" }}
                  />
                  <Area
                    type="monotone"
                    dataKey="totalDelay"
                    name="Total Delay (min)"
                    stroke="#f59e0b"
                    fill="#f59e0b"
                    fillOpacity={0.14}
                    strokeWidth={2}
                    isAnimationActive={false}
                  />
                  <Area
                    type="monotone"
                    dataKey="avgDelay"
                    name="Avg Delay (min)"
                    stroke="#38bdf8"
                    fill="#38bdf8"
                    fillOpacity={0.08}
                    strokeWidth={1.6}
                    isAnimationActive={false}
                  />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          ) : null}
        </Panel>

        {/* Active Alerts & Disruptions */}
        <Panel
          title="Active Alerts & Disruptions"
          subtitle="Live operational, infrastructure, and external disruptions."
          deferred={true}
          actions={
            <Link
              href="/disruptions"
              className="inline-flex items-center gap-1 text-[11px] font-medium text-[#7dd3fc] hover:underline"
            >
              Manage
              <ArrowUpRight className="h-3 w-3" aria-hidden={true} />
            </Link>
          }
        >
          {activeDisruptions.length === 0 && simulation.active_conflicts.length === 0 ? (
            <StateNotice
              kind="empty"
              title="No active disruptions or conflicts"
              message="Corridor operating normally. Inject a preset or custom disruption to evaluate multi-agent recovery."
            />
          ) : (
            <ul className="space-y-2">
              {activeDisruptions.map((d) => (
                <li
                  key={d.id}
                  className="rounded border border-[#4a262a] bg-[#1c1518] p-2.5 text-xs"
                >
                  <div className="flex items-start justify-between gap-2">
                    <span className="font-semibold text-[#e6edf3]">{d.title}</span>
                    <RecoveryStatusBadge status={d.recovery_status} />
                  </div>
                  <div className="mt-1 flex flex-wrap gap-x-3 gap-y-0.5 font-mono text-[11px] text-[#9aa7b8]">
                    <span>{d.category}</span>
                    <span>SEV {d.severity}/5</span>
                    <span>{formatDurationSec(d.duration_sec)}</span>
                    <span>{d.affected_entities.join(", ")}</span>
                  </div>
                </li>
              ))}
              {simulation.active_conflicts.slice(0, 4).map((c, idx) => (
                <li
                  key={String(c.id ?? idx)}
                  className="rounded border border-[#594015] bg-[#211a10] p-2.5 text-xs"
                >
                  <div className="flex items-center gap-1.5 font-semibold text-[#fbbf24]">
                    <ShieldAlert className="h-3.5 w-3.5 shrink-0" aria-hidden={true} />
                    <span>{String(c.type ?? "ROUTE_CONFLICT")}</span>
                  </div>
                  <p className="mt-1 text-[11px] text-[#cbd5e1]">
                    {String(c.message ?? c.entity_id ?? "Active infrastructure conflict detected.")}
                  </p>
                </li>
              ))}
            </ul>
          )}
        </Panel>
      </div>

      {/* Latest 10-Agent Activity Feed */}
      <Panel
        title="Latest 10-Agent Activity Feed"
        subtitle="Traceable output emitted by the RailMind specialist orchestration pipeline."
        deferred={true}
        actions={
          <Link
            href="/agents"
            className="inline-flex items-center gap-1 text-[11px] font-medium text-[#7dd3fc] hover:underline"
          >
            Open Multi-Agent DAG
            <ArrowUpRight className="h-3 w-3" aria-hidden={true} />
          </Link>
        }
      >
        {latestSteps.length === 0 ? (
          <StateNotice
            kind="empty"
            title="No agent workflow executed yet"
            message="Trigger 'Run 10-Agent Recovery' to inspect steps from Agents 1–10 and deterministic safety verification."
          />
        ) : (
          <ul className="grid gap-2 sm:grid-cols-2 xl:grid-cols-5">
            {latestSteps.map((st) => (
              <li
                key={`${st.agent_index}-${st.agent_name}`}
                className="flex flex-col justify-between rounded border border-[#252c38] bg-[#11161f] p-2.5 text-xs"
              >
                <div>
                  <div className="flex items-center justify-between gap-2">
                    <span className="inline-flex items-center gap-1 font-mono text-[10px] font-bold text-[#7dd3fc]">
                      <Activity className="h-3 w-3" aria-hidden={true} />
                      A{st.agent_index}
                    </span>
                    <AgentStepBadge status={st.status} />
                  </div>
                  <div className="mt-1 truncate font-semibold text-[#e6edf3]">
                    {st.agent_name}
                  </div>
                  <p className="mt-0.5 line-clamp-2 text-[11px] text-[#9aa7b8]">
                    {st.task}
                  </p>
                </div>
                <div className="mt-2 flex items-center justify-between border-t border-[#1e2634] pt-1.5 font-mono text-[10px] tabular-nums text-[#7d899b]">
                  <span>{formatNum(st.duration_ms, 0)} ms</span>
                  <span>{formatIsoTime(st.timestamp)}</span>
                </div>
              </li>
            ))}
          </ul>
        )}
      </Panel>
    </div>
  );
}
