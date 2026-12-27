"use client";

import React, { useEffect, useState } from "react";
import { GitBranch, Play, ShieldCheck } from "lucide-react";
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
import {
  SolverStatusBadge,
  ValidationBadge,
} from "@/components/StatusBadge";
import {
  KpiCard,
  PageHeader,
  Panel,
  ScrollTableWrap,
  StateNotice,
} from "@/components/UiPrimitives";
import { railmindApi } from "@/lib/api";
import { formatNum, formatPct } from "@/lib/format";
import { useIsClient } from "@/lib/useIsClient";
import type { ScenarioResult } from "@/types/railmind";

export default function RecoveryPage() {
  const {
    simulation,
    loading,
    error,
    actionBusy,
    refresh,
    lastCompareResult,
    compareScenarios,
  } = useSimulation();
  const [horizonSteps, setHorizonSteps] = useState(30);
  const [seedInput, setSeedInput] = useState<string>("");
  const [history, setHistory] = useState<ScenarioResult[]>([]);
  const mounted = useIsClient();

  const simId = simulation?.simulation_id;
  useEffect(() => {
    if (!simId) return;
    let active = true;
    railmindApi
      .getScenarios(simId)
      .then((res) => {
        if (active) setHistory(res.scenarios ?? []);
      })
      .catch(() => {
        // Ignore secondary history fetch errors
      });
    return () => {
      active = false;
    };
  }, [simId, lastCompareResult]);

  const handleRun = async () => {
    await compareScenarios({
      horizon_steps: horizonSteps,
      strategies: ["baseline", "conservative", "optimized", "rl"],
      seed: seedInput ? Number(seedInput) : null,
      save_as_experiment: true,
    });
  };

  if (loading && !simulation) {
    return (
      <div className="space-y-4">
        <PageHeader
          title="Recovery Comparison"
          subtitle="Counterfactual evaluation of Baseline vs Conservative vs Optimized CP-SAT vs RL Policy."
        />
        <StateNotice kind="loading" title="Loading counterfactual evaluator…" />
      </div>
    );
  }

  if (!simulation) {
    return (
      <div className="space-y-4">
        <PageHeader
          title="Recovery Comparison"
          subtitle="Counterfactual evaluation of Baseline vs Conservative vs Optimized CP-SAT vs RL Policy."
        />
        <StateNotice
          kind="error"
          title="Recovery evaluator unavailable"
          message={error ?? "No active simulation."}
          onRetry={() => void refresh(false)}
        />
      </div>
    );
  }

  const scenarios = lastCompareResult?.scenarios ?? [];
  const chartData = scenarios.map((sc) => ({
    strategy: sc.strategy.toUpperCase(),
    totalDelay: Number(sc.metrics.total_delay_min ?? 0),
    paxWeighted: Number(((sc.metrics.passenger_weighted_delay ?? 0) / 1000).toFixed(2)),
    objectiveCost: Number(sc.metrics.objective_cost ?? 0),
    recoveryTime: Number(sc.metrics.recovery_time_min ?? 0),
  }));

  const bestScenario =
    scenarios.length > 0
      ? [...scenarios].sort(
          (a, b) => (a.metrics.objective_cost ?? Infinity) - (b.metrics.objective_cost ?? Infinity)
        )[0]
      : null;

  return (
    <div className="space-y-4">
      <PageHeader
        title="Recovery Comparison"
        subtitle="Clones the exact current state snapshot (base_state_version) so every strategy runs on identical conditions."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <label htmlFor="rec-horizon" className="text-[11px] font-medium text-[#9aa7b8]">
              Horizon
            </label>
            <input
              id="rec-horizon"
              type="number"
              min={5}
              max={180}
              value={horizonSteps}
              onChange={(e) => setHorizonSteps(Number(e.target.value))}
              className="w-20 rounded border border-[#3d4859] bg-[#141922] px-2 py-1 font-mono text-xs tabular-nums text-[#e6edf3]"
            />
            <label htmlFor="rec-seed" className="text-[11px] font-medium text-[#9aa7b8]">
              Seed
            </label>
            <input
              id="rec-seed"
              type="number"
              placeholder={String(simulation.seed)}
              value={seedInput}
              onChange={(e) => setSeedInput(e.target.value)}
              className="w-20 rounded border border-[#3d4859] bg-[#141922] px-2 py-1 font-mono text-xs tabular-nums text-[#e6edf3]"
            />
            <button
              type="button"
              disabled={actionBusy}
              onClick={() => void handleRun()}
              className="inline-flex items-center gap-1.5 rounded border border-[#1f4868] bg-[#102536] px-3 py-1.5 text-xs font-semibold text-[#7dd3fc] hover:bg-[#17354d] disabled:opacity-50"
            >
              <Play className="h-3.5 w-3.5" aria-hidden={true} />
              Run Counterfactual Suite
            </button>
          </div>
        }
      />

      {lastCompareResult ? (
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          <KpiCard
            label="Snapshot Version"
            value={`v${lastCompareResult.base_state_version}`}
            sublabel={`Seed ${lastCompareResult.seed} · ${lastCompareResult.horizon_steps} steps`}
            icon={GitBranch}
            tone="cyan"
          />
          <KpiCard
            label="Baseline Cost"
            value={formatNum(lastCompareResult.baseline_cost, 2)}
            sublabel="No-intervention reference"
            icon={GitBranch}
          />
          <KpiCard
            label="Lowest Cost Strategy"
            value={bestScenario ? bestScenario.strategy.toUpperCase() : "—"}
            sublabel={
              bestScenario
                ? `Cost ${formatNum(bestScenario.metrics.objective_cost, 2)}`
                : undefined
            }
            icon={ShieldCheck}
            tone="green"
          />
          <KpiCard
            label="Best Improvement"
            value={formatPct(bestScenario?.metrics.improvement_pct ?? null, 1, true)}
            sublabel="vs baseline (— if baseline = 0)"
            icon={ShieldCheck}
            tone={
              bestScenario?.metrics.improvement_pct && bestScenario.metrics.improvement_pct > 0
                ? "green"
                : "default"
            }
          />
        </div>
      ) : null}

      {scenarios.length === 0 ? (
        <StateNotice
          kind="empty"
          title="No counterfactual comparison executed yet"
          message="Click 'Run Counterfactual Suite' to evaluate Baseline, Conservative, Optimized CP-SAT, and RL Policy against identical cloned snapshots."
        />
      ) : (
        <>
          <Panel
            title="Strategy Metrics Comparison"
            subtitle="Total delay (min), passenger-weighted delay (k pax·min), objective cost, and avg recovery time."
          >
            {mounted ? (
              <div className="h-[300px] w-full" aria-label="Recovery strategies grouped bar chart">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartData} margin={{ top: 8, right: 16, left: -8, bottom: 0 }}>
                    <CartesianGrid stroke="#1e2634" strokeDasharray="3 3" vertical={false} />
                    <XAxis
                      dataKey="strategy"
                      stroke="#9aa7b8"
                      fontSize={11}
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
                    <Legend wrapperStyle={{ fontSize: "11px", color: "#9aa7b8" }} />
                    <Bar dataKey="totalDelay" name="Total Delay (min)" fill="#f59e0b" isAnimationActive={false} />
                    <Bar dataKey="paxWeighted" name="Pax-Wtd (k pax·min)" fill="#38bdf8" isAnimationActive={false} />
                    <Bar dataKey="objectiveCost" name="Objective Cost" fill="#22c55e" isAnimationActive={false} />
                    <Bar dataKey="recoveryTime" name="Recovery Est (min)" fill="#64748b" isAnimationActive={false} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            ) : null}
          </Panel>

          <Panel
            title="Solver Outcomes & Trade-Off Matrix"
            subtitle="Improvement (%) is computed safely as (Baseline − Candidate) / Baseline × 100 and displays '—' when baseline cost is zero."
          >
            <ScrollTableWrap label="Recovery strategy comparison table">
              <table className="rm-table">
                <caption className="sr-only">Counterfactual recovery comparison metrics</caption>
                <thead>
                  <tr>
                    <th scope="col">Strategy</th>
                    <th scope="col">Solver Status</th>
                    <th scope="col">Safety</th>
                    <th scope="col">Actions</th>
                    <th scope="col">Total Delay</th>
                    <th scope="col">Pax-Wtd Delay</th>
                    <th scope="col">Missed Xfer</th>
                    <th scope="col">Conflicts</th>
                    <th scope="col">Obj Cost</th>
                    <th scope="col">Improve %</th>
                    <th scope="col">Runtime</th>
                  </tr>
                </thead>
                <tbody className="font-mono text-xs tabular-nums">
                  {scenarios.map((sc) => (
                    <tr key={sc.strategy}>
                      <th scope="row" className="font-sans font-semibold text-[#e6edf3] uppercase">
                        {sc.strategy}
                      </th>
                      <td>
                        <SolverStatusBadge status={sc.solver_status} />
                      </td>
                      <td>
                        <ValidationBadge passed={sc.validation_passed} />
                      </td>
                      <td>
                        {sc.actions_applied}/{sc.actions_count}
                      </td>
                      <td>{formatNum(sc.metrics.total_delay_min, 2)}m</td>
                      <td>{formatNum(sc.metrics.passenger_weighted_delay, 0)}</td>
                      <td>{sc.metrics.missed_connections}</td>
                      <td>{sc.metrics.infra_conflicts}</td>
                      <td className="font-semibold text-[#e6edf3]">
                        {formatNum(sc.metrics.objective_cost, 2)}
                      </td>
                      <td
                        className={
                          sc.metrics.improvement_pct === null
                            ? "text-[#9aa7b8]"
                            : sc.metrics.improvement_pct > 0
                              ? "font-semibold text-[#4ade80]"
                              : sc.metrics.improvement_pct < 0
                                ? "font-semibold text-[#f87171]"
                                : "text-[#cbd5e1]"
                        }
                      >
                        {formatPct(sc.metrics.improvement_pct, 2, true)}
                      </td>
                      <td className="text-[#9aa7b8]">
                        {formatNum(sc.metrics.runtime_ms, 1)} ms
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </ScrollTableWrap>

            <div className="mt-4 grid gap-2.5 md:grid-cols-2">
              {scenarios.map((sc) => (
                <div
                  key={`exp-${sc.strategy}`}
                  className="rounded border border-[#252c38] bg-[#11161f] p-3 text-xs"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-[#e6edf3] uppercase">
                      {sc.strategy} Trade-Off
                    </span>
                    <span className="font-mono text-[10px] text-[#9aa7b8]">
                      Unc {Math.round(sc.uncertainty * 100)}%
                    </span>
                  </div>
                  <p className="mt-1 text-[#9aa7b8]">
                    {sc.explanation || "Deterministic simulation rollout under identical snapshot constraints."}
                  </p>
                </div>
              ))}
            </div>
          </Panel>
        </>
      )}

      {history.length > 0 ? (
        <Panel
          title={`Saved Scenario Runs (${history.length})`}
          subtitle="Persisted counterfactual scenario records for this simulation."
          deferred={true}
        >
          <ScrollTableWrap label="Saved scenarios history table">
            <table className="rm-table">
              <caption className="sr-only">Historical counterfactual scenario records</caption>
              <thead>
                <tr>
                  <th scope="col">Strategy</th>
                  <th scope="col">Solver</th>
                  <th scope="col">Base Ver</th>
                  <th scope="col">Delay (m)</th>
                  <th scope="col">Obj Cost</th>
                  <th scope="col">Improve %</th>
                </tr>
              </thead>
              <tbody className="font-mono text-xs tabular-nums">
                {history.slice(0, 20).map((sc, idx) => (
                  <tr key={`${sc.strategy}-${sc.base_state_version}-${idx}`}>
                    <th scope="row" className="uppercase text-[#e6edf3]">
                      {sc.strategy}
                    </th>
                    <td>
                      <SolverStatusBadge status={sc.solver_status} />
                    </td>
                    <td>v{sc.base_state_version}</td>
                    <td>{formatNum(sc.metrics?.total_delay_min, 2)}</td>
                    <td>{formatNum(sc.metrics?.objective_cost, 2)}</td>
                    <td>{formatPct(sc.metrics?.improvement_pct ?? null, 2, true)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </ScrollTableWrap>
        </Panel>
      ) : null}
    </div>
  );
}
