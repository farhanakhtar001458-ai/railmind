"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  Brain,
  CheckCircle2,
  FlaskConical,
  Play,
  TrendingUp,
} from "lucide-react";
import { useSimulation } from "@/components/SimulationContext";
import { Badge } from "@/components/StatusBadge";
import {
  PageHeader,
  Panel,
  ScrollTableWrap,
  StateNotice,
} from "@/components/UiPrimitives";
import { railmindApi } from "@/lib/api";
import { formatIsoShort, formatNum, formatPct } from "@/lib/format";
import type {
  DisruptionPreset,
  LearningModelRecord,
  ResearchExperiment,
  ResearchMetricsResponse,
} from "@/types/railmind";

export default function ResearchPage() {
  const { simulation, loading, error, refresh } = useSimulation();
  const [experiments, setExperiments] = useState<ResearchExperiment[]>([]);
  const [metrics, setMetrics] = useState<ResearchMetricsResponse | null>(null);
  const [models, setModels] = useState<LearningModelRecord[]>([]);
  const [presets, setPresets] = useState<DisruptionPreset[]>([]);
  const [busy, setBusy] = useState(false);
  const [resError, setResError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Experiment builder state
  const [expName, setExpName] = useState("BIJ CP-SAT Sensitivity Run");
  const [expSeed, setExpSeed] = useState(42);
  const [expPreset, setExpPreset] = useState("");
  const [expHorizon, setExpHorizon] = useState(30);
  const [wDelay, setWDelay] = useState(1.0);
  const [wPax, setWPax] = useState(0.4);
  const [wConflict, setWConflict] = useState(5.0);
  const [wReroute, setWReroute] = useState(2.0);

  // RL trainer state
  const [rlName, setRlName] = useState("RailMind Linear Q-Policy");
  const [rlSeed, setRlSeed] = useState(42);
  const [rlEvalSeed, setRlEvalSeed] = useState(1001);
  const [rlEpisodes, setRlEpisodes] = useState(30);
  const [rlEvalEpisodes, setRlEvalEpisodes] = useState(10);
  const [rlLr, setRlLr] = useState(0.05);

  const loadAll = useCallback(async () => {
    try {
      const [expRes, metRes, modRes] = await Promise.all([
        railmindApi.getExperiments(),
        railmindApi.getResearchMetrics(),
        railmindApi.getModels(),
      ]);
      setExperiments(expRes.experiments ?? []);
      setMetrics(metRes);
      setModels(modRes.models ?? []);
      setResError(null);
    } catch (err) {
      setResError(
        err instanceof Error ? err.message : "Failed to load research lab data."
      );
    }
  }, []);

  useEffect(() => {
    let active = true;
    Promise.all([
      railmindApi.getExperiments(),
      railmindApi.getResearchMetrics(),
      railmindApi.getModels(),
    ])
      .then(([expRes, metRes, modRes]) => {
        if (active) {
          setExperiments(expRes.experiments ?? []);
          setMetrics(metRes);
          setModels(modRes.models ?? []);
          setResError(null);
        }
      })
      .catch((err) => {
        if (active) {
          setResError(
            err instanceof Error ? err.message : "Failed to load research lab data."
          );
        }
      });
    return () => {
      active = false;
    };
  }, []);

  const simId = simulation?.simulation_id;
  useEffect(() => {
    if (!simId) return;
    railmindApi
      .getDisruptions(simId)
      .then((res) => setPresets(res.presets ?? []))
      .catch(() => {
        // optional presets
      });
  }, [simId]);

  const handleRunExperiment = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setResError(null);
    setNotice(null);
    try {
      const res = await railmindApi.createExperiment({
        name: expName.trim() || "Research Experiment",
        simulation_id: simulation?.simulation_id,
        seed: expSeed,
        preset_disruption_id: expPreset || null,
        horizon_steps: expHorizon,
        strategies: ["baseline", "conservative", "optimized", "rl"],
        weights: {
          delay: wDelay,
          pax: wPax,
          conflict: wConflict,
          reroute: wReroute,
        },
      });
      setNotice(`Saved reproducible experiment ${res.experiment_id}.`);
      await loadAll();
    } catch (err) {
      setResError(err instanceof Error ? err.message : "Experiment run failed.");
    } finally {
      setBusy(false);
    }
  };

  const handleTrainRL = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setResError(null);
    setNotice(null);
    try {
      const res = await railmindApi.trainModel({
        name: rlName.trim() || "RailMind Linear Q-Policy",
        seed: rlSeed,
        eval_seed: rlEvalSeed,
        episodes: rlEpisodes,
        eval_episodes: rlEvalEpisodes,
        learning_rate: rlLr,
      });
      setNotice(
        `Trained ${res.model.name} (${res.model.policy_version}) · Mean reward ${formatNum(res.evaluation.mean_reward, 2)}.`
      );
      await loadAll();
    } catch (err) {
      setResError(err instanceof Error ? err.message : "RL training failed.");
    } finally {
      setBusy(false);
    }
  };

  // Extract benchmark rows flexibly from prediction_benchmark payload
  const benchmarkRows = React.useMemo(() => {
    const bm = metrics?.prediction_benchmark;
    if (!bm || typeof bm !== "object") return [];
    const candidates = (bm as Record<string, unknown>).models;
    if (Array.isArray(candidates)) {
      return candidates as Array<Record<string, unknown>>;
    }
    const rows: Array<Record<string, unknown>> = [];
    for (const [k, v] of Object.entries(bm)) {
      if (v && typeof v === "object" && !Array.isArray(v)) {
        const rec = v as Record<string, unknown>;
        if ("mae" in rec || "rmse" in rec || "r2" in rec || "mae_min" in rec) {
          rows.push({ model_name: k, ...rec });
        }
      }
    }
    return rows;
  }, [metrics]);

  if (loading && !simulation) {
    return (
      <div className="space-y-4">
        <PageHeader
          title="Research Lab"
          subtitle="Reproducible experiments, held-out ML delay prediction benchmarks, and RL policy training."
        />
        <StateNotice kind="loading" title="Loading research lab…" />
      </div>
    );
  }

  if (!simulation && error) {
    return (
      <div className="space-y-4">
        <PageHeader
          title="Research Lab"
          subtitle="Reproducible experiments, held-out ML delay prediction benchmarks, and RL policy training."
        />
        <StateNotice
          kind="error"
          title="Research lab unavailable"
          message={error}
          onRetry={() => void refresh(false)}
        />
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <PageHeader
        title="Research Lab"
        subtitle="Deterministic seeding, CP-SAT multi-objective weight sweeps, ML predictor benchmarks, and Gymnasium RL registry."
      />

      {resError ? (
        <StateNotice kind="error" title="Research request error" message={resError} />
      ) : null}

      {notice ? (
        <div
          role="status"
          className="flex items-center gap-2 rounded border border-[#1f4f35] bg-[#112a1d] px-3 py-2 text-xs text-[#4ade80]"
        >
          <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden={true} />
          <span>{notice}</span>
        </div>
      ) : null}

      {/* Top builders */}
      <div className="grid gap-4 lg:grid-cols-2">
        {/* Experiment Builder */}
        <Panel
          title="Reproducible Experiment Builder"
          subtitle="Configure seed, preset disruption, horizon, and CP-SAT objective weights."
        >
          <form onSubmit={(e) => void handleRunExperiment(e)} className="space-y-3 text-xs">
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label htmlFor="exp-name" className="mb-1 block font-medium text-[#cbd5e1]">
                  Experiment Name
                </label>
                <input
                  id="exp-name"
                  type="text"
                  required
                  value={expName}
                  onChange={(e) => setExpName(e.target.value)}
                  className="w-full rounded border border-[#3d4859] bg-[#0f141c] px-2.5 py-1.5 text-[#e6edf3]"
                />
              </div>
              <div>
                <label htmlFor="exp-preset" className="mb-1 block font-medium text-[#cbd5e1]">
                  Preset Disruption
                </label>
                <select
                  id="exp-preset"
                  value={expPreset}
                  onChange={(e) => setExpPreset(e.target.value)}
                  className="w-full rounded border border-[#3d4859] bg-[#0f141c] px-2.5 py-1.5 text-[#e6edf3]"
                >
                  <option value="">Current corridor state</option>
                  {presets.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.title}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label htmlFor="exp-seed" className="mb-1 block font-medium text-[#cbd5e1]">
                  Random Seed
                </label>
                <input
                  id="exp-seed"
                  type="number"
                  min={0}
                  value={expSeed}
                  onChange={(e) => setExpSeed(Number(e.target.value))}
                  className="w-full rounded border border-[#3d4859] bg-[#0f141c] px-2.5 py-1.5 font-mono tabular-nums text-[#e6edf3]"
                />
              </div>
              <div>
                <label htmlFor="exp-horizon" className="mb-1 block font-medium text-[#cbd5e1]">
                  Horizon Steps
                </label>
                <input
                  id="exp-horizon"
                  type="number"
                  min={5}
                  max={180}
                  value={expHorizon}
                  onChange={(e) => setExpHorizon(Number(e.target.value))}
                  className="w-full rounded border border-[#3d4859] bg-[#0f141c] px-2.5 py-1.5 font-mono tabular-nums text-[#e6edf3]"
                />
              </div>
            </div>

            <fieldset className="rounded border border-[#252c38] bg-[#11161f] p-3">
              <legend className="px-1 text-[11px] font-semibold text-[#9aa7b8]">
                CP-SAT Objective Weights
              </legend>
              <div className="grid gap-2.5 sm:grid-cols-2 font-mono tabular-nums">
                <label className="flex flex-col gap-1">
                  <span className="flex justify-between text-[11px] text-[#cbd5e1]">
                    <span>delay</span>
                    <span>{wDelay.toFixed(1)}</span>
                  </span>
                  <input
                    type="range"
                    min={0}
                    max={5}
                    step={0.1}
                    value={wDelay}
                    onChange={(e) => setWDelay(Number(e.target.value))}
                  />
                </label>
                <label className="flex flex-col gap-1">
                  <span className="flex justify-between text-[11px] text-[#cbd5e1]">
                    <span>pax</span>
                    <span>{wPax.toFixed(1)}</span>
                  </span>
                  <input
                    type="range"
                    min={0}
                    max={3}
                    step={0.1}
                    value={wPax}
                    onChange={(e) => setWPax(Number(e.target.value))}
                  />
                </label>
                <label className="flex flex-col gap-1">
                  <span className="flex justify-between text-[11px] text-[#cbd5e1]">
                    <span>conflict</span>
                    <span>{wConflict.toFixed(1)}</span>
                  </span>
                  <input
                    type="range"
                    min={0}
                    max={15}
                    step={0.5}
                    value={wConflict}
                    onChange={(e) => setWConflict(Number(e.target.value))}
                  />
                </label>
                <label className="flex flex-col gap-1">
                  <span className="flex justify-between text-[11px] text-[#cbd5e1]">
                    <span>reroute</span>
                    <span>{wReroute.toFixed(1)}</span>
                  </span>
                  <input
                    type="range"
                    min={0}
                    max={10}
                    step={0.5}
                    value={wReroute}
                    onChange={(e) => setWReroute(Number(e.target.value))}
                  />
                </label>
              </div>
            </fieldset>

            <button
              type="submit"
              disabled={busy}
              className="inline-flex items-center gap-1.5 rounded border border-[#1f4868] bg-[#102536] px-3.5 py-2 text-xs font-semibold text-[#7dd3fc] hover:bg-[#17354d] disabled:opacity-50"
            >
              <FlaskConical className="h-3.5 w-3.5" aria-hidden={true} />
              Run &amp; Save Experiment
            </button>
          </form>
        </Panel>

        {/* RL Gymnasium Trainer */}
        <Panel
          title="RL Gymnasium Policy Trainer"
          subtitle="POST /research/models/train — trains & evaluates on held-out eval_seed episodes."
        >
          <form onSubmit={(e) => void handleTrainRL(e)} className="space-y-3 text-xs">
            <div>
              <label htmlFor="rl-name" className="mb-1 block font-medium text-[#cbd5e1]">
                Policy Name
              </label>
              <input
                id="rl-name"
                type="text"
                required
                value={rlName}
                onChange={(e) => setRlName(e.target.value)}
                className="w-full rounded border border-[#3d4859] bg-[#0f141c] px-2.5 py-1.5 text-[#e6edf3]"
              />
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label htmlFor="rl-seed" className="mb-1 block font-medium text-[#cbd5e1]">
                  Train Seed
                </label>
                <input
                  id="rl-seed"
                  type="number"
                  min={0}
                  value={rlSeed}
                  onChange={(e) => setRlSeed(Number(e.target.value))}
                  className="w-full rounded border border-[#3d4859] bg-[#0f141c] px-2.5 py-1.5 font-mono tabular-nums text-[#e6edf3]"
                />
              </div>
              <div>
                <label htmlFor="rl-eval-seed" className="mb-1 block font-medium text-[#cbd5e1]">
                  Held-Out Eval Seed
                </label>
                <input
                  id="rl-eval-seed"
                  type="number"
                  min={0}
                  value={rlEvalSeed}
                  onChange={(e) => setRlEvalSeed(Number(e.target.value))}
                  className="w-full rounded border border-[#3d4859] bg-[#0f141c] px-2.5 py-1.5 font-mono tabular-nums text-[#e6edf3]"
                />
              </div>
              <div>
                <label htmlFor="rl-ep" className="mb-1 block font-medium text-[#cbd5e1]">
                  Train Episodes
                </label>
                <input
                  id="rl-ep"
                  type="number"
                  min={5}
                  max={300}
                  value={rlEpisodes}
                  onChange={(e) => setRlEpisodes(Number(e.target.value))}
                  className="w-full rounded border border-[#3d4859] bg-[#0f141c] px-2.5 py-1.5 font-mono tabular-nums text-[#e6edf3]"
                />
              </div>
              <div>
                <label htmlFor="rl-eval-ep" className="mb-1 block font-medium text-[#cbd5e1]">
                  Eval Episodes
                </label>
                <input
                  id="rl-eval-ep"
                  type="number"
                  min={2}
                  max={100}
                  value={rlEvalEpisodes}
                  onChange={(e) => setRlEvalEpisodes(Number(e.target.value))}
                  className="w-full rounded border border-[#3d4859] bg-[#0f141c] px-2.5 py-1.5 font-mono tabular-nums text-[#e6edf3]"
                />
              </div>
            </div>

            <div>
              <label htmlFor="rl-lr" className="mb-1 flex justify-between font-medium text-[#cbd5e1]">
                <span>Learning Rate</span>
                <span className="font-mono tabular-nums">{rlLr}</span>
              </label>
              <input
                id="rl-lr"
                type="range"
                min={0.005}
                max={0.5}
                step={0.005}
                value={rlLr}
                onChange={(e) => setRlLr(Number(e.target.value))}
                className="w-full"
              />
            </div>

            <button
              type="submit"
              disabled={busy}
              className="inline-flex items-center gap-1.5 rounded border border-[#1f4f35] bg-[#112a1d] px-3.5 py-2 text-xs font-semibold text-[#4ade80] hover:bg-[#173a27] disabled:opacity-50"
            >
              <Play className="h-3.5 w-3.5" aria-hidden={true} />
              Train &amp; Evaluate RL Policy
            </button>
          </form>
        </Panel>
      </div>

      {/* ML Delay Predictor Benchmark */}
      <Panel
        title="ML Delay Predictor Benchmark (Held-Out)"
        subtitle="Deterministic baseline vs Ridge Regression vs Gradient Boosted Trees from /research/metrics."
        deferred={true}
      >
        {benchmarkRows.length > 0 ? (
          <ScrollTableWrap label="ML delay predictor benchmark table">
            <table className="rm-table">
              <caption className="sr-only">Held-out delay predictor metrics</caption>
              <thead>
                <tr>
                  <th scope="col">Model</th>
                  <th scope="col">MAE (min)</th>
                  <th scope="col">RMSE (min)</th>
                  <th scope="col">R² Score</th>
                </tr>
              </thead>
              <tbody className="font-mono text-xs tabular-nums">
                {benchmarkRows.map((row, idx) => (
                  <tr key={String(row.model_name ?? row.name ?? idx)}>
                    <th scope="row" className="inline-flex items-center gap-1.5 font-sans font-semibold text-[#e6edf3]">
                      <TrendingUp className="h-3.5 w-3.5 text-[#38bdf8]" aria-hidden={true} />
                      {String(row.model_name ?? row.name ?? `Model ${idx + 1}`)}
                    </th>
                    <td>{formatNum((row.mae ?? row.mae_min) as number | undefined, 3)}</td>
                    <td>{formatNum((row.rmse ?? row.rmse_min) as number | undefined, 3)}</td>
                    <td>{formatNum((row.r2 ?? row.r2_score) as number | undefined, 3)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </ScrollTableWrap>
        ) : metrics?.prediction_benchmark &&
          Object.keys(metrics.prediction_benchmark).length > 0 ? (
          <pre className="max-h-56 overflow-auto rounded border border-[#252c38] bg-[#0f141c] p-3 font-mono text-[11px] text-[#cbd5e1]">
            {JSON.stringify(metrics.prediction_benchmark, null, 2)}
          </pre>
        ) : (
          <StateNotice
            kind="empty"
            title="No ML benchmark results returned yet"
            message="Trigger the backend research metrics benchmark to compare deterministic baseline, Ridge, and GBR."
          />
        )}
      </Panel>

      {/* RL Model Registry */}
      <Panel
        title={`RL Model Registry & Evaluations (${models.length})`}
        subtitle="Persisted checkpoints evaluated against held-out seeds and safety constraint checks."
        deferred={true}
      >
        {models.length === 0 ? (
          <StateNotice
            kind="empty"
            title="No trained RL policies registered"
            message="Use the RL Gymnasium Policy Trainer above to train and evaluate your first checkpoint."
          />
        ) : (
          <ScrollTableWrap label="RL model registry table">
            <table className="rm-table">
              <caption className="sr-only">Registered RL policies and evaluations</caption>
              <thead>
                <tr>
                  <th scope="col">Model / Version</th>
                  <th scope="col">Algorithm</th>
                  <th scope="col">Seed / Ep</th>
                  <th scope="col">Mean Reward</th>
                  <th scope="col">Delay Red %</th>
                  <th scope="col">Violations</th>
                  <th scope="col">Status</th>
                </tr>
              </thead>
              <tbody className="font-mono text-xs tabular-nums">
                {models.map((m) => {
                  const ev = m.evaluations[0];
                  return (
                    <tr key={m.id}>
                      <th scope="row" className="font-sans">
                        <div className="font-semibold text-[#e6edf3]">{m.name}</div>
                        <div className="font-mono text-[10px] text-[#9aa7b8]">
                          {m.policy_version}
                        </div>
                      </th>
                      <td className="text-[#cbd5e1]">{m.algorithm}</td>
                      <td>
                        s={m.seed} · {m.training_episodes} ep
                      </td>
                      <td>{ev ? formatNum(ev.mean_reward, 2) : "—"}</td>
                      <td>{ev ? formatPct(ev.mean_delay_reduction_pct, 2, true) : "—"}</td>
                      <td className={ev && ev.constraint_violations > 0 ? "text-[#f87171]" : "text-[#4ade80]"}>
                        {ev ? ev.constraint_violations : "—"}
                      </td>
                      <td>
                        <Badge
                          icon={Brain}
                          label={ev?.approved ? "APPROVED" : m.is_active ? "ACTIVE" : "EVAL"}
                          tone={ev?.approved ? "green" : m.is_active ? "cyan" : "slate"}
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

      {/* Experiment History */}
      <Panel
        title={`Experiment History (${experiments.length})`}
        subtitle="Audit-tracked reproducible multi-strategy experiments."
        deferred={true}
      >
        {experiments.length === 0 ? (
          <StateNotice
            kind="empty"
            title="No saved experiments yet"
            message="Run an experiment or counterfactual comparison to record reproducible results."
          />
        ) : (
          <ScrollTableWrap label="Research experiments history table">
            <table className="rm-table">
              <caption className="sr-only">Saved research experiments</caption>
              <thead>
                <tr>
                  <th scope="col">Name</th>
                  <th scope="col">Seed</th>
                  <th scope="col">Strategies</th>
                  <th scope="col">Weights</th>
                  <th scope="col">Status</th>
                  <th scope="col">Created</th>
                </tr>
              </thead>
              <tbody className="font-mono text-xs tabular-nums">
                {experiments.map((ex) => (
                  <tr key={ex.id}>
                    <th scope="row" className="font-sans font-semibold text-[#e6edf3]">
                      {ex.name}
                    </th>
                    <td>{ex.seed}</td>
                    <td className="font-sans text-[11px] text-[#cbd5e1]">
                      {ex.strategies.join(", ")}
                    </td>
                    <td className="text-[11px] text-[#9aa7b8]">
                      {Object.entries(ex.weights ?? {})
                        .map(([k, v]) => `${k}:${v}`)
                        .join(" ")}
                    </td>
                    <td>{ex.status}</td>
                    <td className="text-[#9aa7b8]">{formatIsoShort(ex.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </ScrollTableWrap>
        )}
      </Panel>
    </div>
  );
}
