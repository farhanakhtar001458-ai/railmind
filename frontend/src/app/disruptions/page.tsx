"use client";

import React, { useEffect, useMemo, useState } from "react";
import { AlertTriangle, Bot, Flame, Zap } from "lucide-react";
import { useSimulation } from "@/components/SimulationContext";
import { Badge, RecoveryStatusBadge } from "@/components/StatusBadge";
import {
  PageHeader,
  Panel,
  StateNotice,
} from "@/components/UiPrimitives";
import { railmindApi } from "@/lib/api";
import { formatDurationSec, formatNum } from "@/lib/format";
import type { DisruptionCategory, DisruptionPreset } from "@/types/railmind";

const DISRUPTION_TYPES: Record<DisruptionCategory, string[]> = {
  INFRASTRUCTURE: [
    "TRACK_CIRCUIT_FAILURE",
    "SIGNAL_FAILURE",
    "POINT_FAILURE",
    "SPEED_RESTRICTION",
    "PLATFORM_OUTAGE",
    "OVERHEAD_POWER_OUTAGE",
  ],
  OPERATIONAL: [
    "TRAIN_DELAY",
    "UNPLANNED_HOLD",
    "DWELL_OVERRUN",
    "LOCO_FAILURE",
  ],
  EXTERNAL: [
    "FOG_VISIBILITY",
    "HEAVY_RAIN",
    "TRESPASSING",
    "CATTLE_RUN_OVER",
  ],
};

export default function DisruptionsPage() {
  const {
    simulation,
    loading,
    error,
    actionBusy,
    refresh,
    injectDisruption,
    executeAgents,
  } = useSimulation();

  const [presets, setPresets] = useState<DisruptionPreset[]>([]);
  const [presetError, setPresetError] = useState<string | null>(null);
  const [category, setCategory] = useState<DisruptionCategory>("INFRASTRUCTURE");
  const [disruptionType, setDisruptionType] = useState("TRACK_CIRCUIT_FAILURE");
  const [title, setTitle] = useState("Synthetic Track Circuit Fault");
  const [severity, setSeverity] = useState(3);
  const [durationSec, setDurationSec] = useState(1800);
  const [targetEntity, setTargetEntity] = useState("");
  const [speedCap, setSpeedCap] = useState<string>("");
  const [addedDelay, setAddedDelay] = useState<string>("5");
  const [uncertainty, setUncertainty] = useState(0.2);
  const [assumptions, setAssumptions] = useState(
    "Synthetic research disruption for multi-agent recovery evaluation."
  );
  const [lastPropagation, setLastPropagation] = useState<Record<string, unknown> | null>(
    null
  );

  const simId = simulation?.simulation_id;

  useEffect(() => {
    if (!simId) return;
    let active = true;
    railmindApi
      .getDisruptions(simId)
      .then((res) => {
        if (active) {
          setPresets(res.presets ?? []);
          setPresetError(null);
        }
      })
      .catch((err) => {
        if (active) {
          setPresetError(
            err instanceof Error ? err.message : "Failed to load disruption presets."
          );
        }
      });
    return () => {
      active = false;
    };
  }, [simId]);

  const entityOptions = useMemo(() => {
    if (!simulation) return [];
    const groups = [
      { label: "Track Sections", items: simulation.track_sections.map((s) => ({ id: s.id, name: `${s.id} (${s.direction} ${s.line_type})` })) },
      { label: "Block Sections", items: simulation.block_sections.slice(0, 40).map((b) => ({ id: b.id, name: `${b.id} (${b.track_section_id})` })) },
      { label: "Track Circuits", items: simulation.track_circuits.slice(0, 40).map((tc) => ({ id: tc.id, name: `${tc.id} (${tc.status})` })) },
      { label: "Trains", items: simulation.trains.map((t) => ({ id: t.id, name: `${t.service_code} — ${t.name}` })) },
      { label: "Platforms", items: simulation.platforms.slice(0, 30).map((p) => ({ id: p.id, name: `${p.id} (PF ${p.number})` })) },
      { label: "Junctions", items: simulation.junctions.map((j) => ({ id: j.id, name: `${j.id} — ${j.name}` })) },
      { label: "Stations", items: simulation.stations.map((s) => ({ id: s.id, name: `${s.code} — ${s.name}` })) },
    ];
    return groups;
  }, [simulation]);

  const effectiveTargetEntity = targetEntity || simulation?.track_sections[0]?.id || "";

  const handleCategoryChange = (next: DisruptionCategory) => {
    setCategory(next);
    setDisruptionType(DISRUPTION_TYPES[next][0]);
  };

  const launchPreset = async (presetId: string, withAgents: boolean) => {
    const res = await injectDisruption({ preset_id: presetId });
    if (res) {
      setLastPropagation(res.propagation);
      if (withAgents) {
        await executeAgents({
          disruption_id: res.disruption.id,
          strategy: "optimized",
          auto_execute: true,
        });
      }
    }
  };

  const handleCustomInject = async (withAgents: boolean) => {
    if (!effectiveTargetEntity) return;
    const res = await injectDisruption({
      category,
      disruption_type: disruptionType,
      title: title.trim() || "Custom Synthetic Disruption",
      severity,
      start_time_sec: simulation?.sim_time_sec ?? 0,
      duration_sec: durationSec,
      affected_entities: [effectiveTargetEntity],
      speed_cap_kmh: speedCap ? Number(speedCap) : null,
      added_delay_min: addedDelay ? Number(addedDelay) : 0,
      uncertainty,
      assumptions,
    });
    if (res) {
      setLastPropagation(res.propagation);
      if (withAgents) {
        await executeAgents({
          disruption_id: res.disruption.id,
          strategy: "optimized",
          auto_execute: true,
        });
      }
    }
  };

  if (loading && !simulation) {
    return (
      <div className="space-y-4">
        <PageHeader
          title="Disruption Simulator"
          subtitle="Inject preset or custom synthetic railway disruptions and evaluate propagation."
        />
        <StateNotice kind="loading" title="Loading disruption presets…" />
      </div>
    );
  }

  if (!simulation) {
    return (
      <div className="space-y-4">
        <PageHeader
          title="Disruption Simulator"
          subtitle="Inject preset or custom synthetic railway disruptions and evaluate propagation."
        />
        <StateNotice
          kind="error"
          title="Disruption simulator unavailable"
          message={error ?? "No active simulation."}
          onRetry={() => void refresh(false)}
        />
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <PageHeader
        title="Disruption Simulator"
        subtitle="Synthetic disruption scenarios tagged with assumptions and uncertainty bands."
      />

      {presetError ? (
        <StateNotice kind="error" title="Preset load warning" message={presetError} />
      ) : null}

      {/* One-Click Presets */}
      <Panel
        title="One-Click Research Presets"
        subtitle="Operational, Infrastructure, and External disruption templates from /api/v1/disruptions."
      >
        {presets.length === 0 ? (
          <StateNotice
            kind="empty"
            title="No presets returned by backend"
            message="Use the custom synthetic disruption builder below to inject disruptions directly."
          />
        ) : (
          <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
            {presets.map((p) => (
              <div
                key={p.id}
                className="flex flex-col justify-between rounded border border-[#2a3342] bg-[#11161f] p-3 text-xs"
              >
                <div>
                  <div className="flex items-center justify-between gap-2">
                    <Badge
                      icon={AlertTriangle}
                      label={p.category}
                      tone={
                        p.category === "INFRASTRUCTURE"
                          ? "red"
                          : p.category === "EXTERNAL"
                            ? "amber"
                            : "cyan"
                      }
                    />
                    <span className="font-mono text-[11px] font-semibold text-[#fbbf24]">
                      SEV {p.severity}/5
                    </span>
                  </div>
                  <div className="mt-2 text-sm font-semibold text-[#e6edf3]">
                    {p.title}
                  </div>
                  <div className="mt-1 font-mono text-[11px] text-[#9aa7b8]">
                    {p.disruption_type} · {formatDurationSec(p.duration_sec)}
                    {p.speed_cap_kmh ? ` · TSR ${p.speed_cap_kmh} km/h` : ""}
                  </div>
                  <div className="mt-1 text-[11px] text-[#7d899b]">
                    Targets: <span className="font-mono text-[#cbd5e1]">{p.affected_entities.join(", ")}</span>
                  </div>
                </div>
                <div className="mt-3 flex flex-wrap gap-1.5">
                  <button
                    type="button"
                    disabled={actionBusy}
                    onClick={() => void launchPreset(p.id, false)}
                    className="inline-flex items-center gap-1 rounded border border-[#594015] bg-[#2c210e] px-2.5 py-1.5 text-[11px] font-semibold text-[#fbbf24] hover:bg-[#3a2b12] disabled:opacity-50"
                  >
                    <Flame className="h-3.5 w-3.5" aria-hidden={true} />
                    Inject Only
                  </button>
                  <button
                    type="button"
                    disabled={actionBusy}
                    onClick={() => void launchPreset(p.id, true)}
                    className="inline-flex items-center gap-1 rounded border border-[#1f4868] bg-[#102536] px-2.5 py-1.5 text-[11px] font-semibold text-[#7dd3fc] hover:bg-[#17354d] disabled:opacity-50"
                  >
                    <Bot className="h-3.5 w-3.5" aria-hidden={true} />
                    Inject &amp; Run 10-Agent Recovery
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </Panel>

      <div className="grid gap-4 lg:grid-cols-2">
        {/* Custom Builder */}
        <Panel
          title="Custom Synthetic Disruption Builder"
          subtitle="Target any live backend entity ID directly from the authoritative state."
        >
          <form
            className="space-y-3 text-xs"
            onSubmit={(e) => {
              e.preventDefault();
              void handleCustomInject(false);
            }}
          >
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label htmlFor="disr-cat" className="mb-1 block font-medium text-[#cbd5e1]">
                  Category
                </label>
                <select
                  id="disr-cat"
                  value={category}
                  onChange={(e) => handleCategoryChange(e.target.value as DisruptionCategory)}
                  className="w-full rounded border border-[#3d4859] bg-[#0f141c] px-2.5 py-1.5 text-[#e6edf3]"
                >
                  <option value="INFRASTRUCTURE">INFRASTRUCTURE</option>
                  <option value="OPERATIONAL">OPERATIONAL</option>
                  <option value="EXTERNAL">EXTERNAL</option>
                </select>
              </div>
              <div>
                <label htmlFor="disr-type" className="mb-1 block font-medium text-[#cbd5e1]">
                  Disruption Type
                </label>
                <select
                  id="disr-type"
                  value={disruptionType}
                  onChange={(e) => setDisruptionType(e.target.value)}
                  className="w-full rounded border border-[#3d4859] bg-[#0f141c] px-2.5 py-1.5 font-mono text-[#e6edf3]"
                >
                  {DISRUPTION_TYPES[category].map((t) => (
                    <option key={t} value={t}>
                      {t}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div>
              <label htmlFor="disr-title" className="mb-1 block font-medium text-[#cbd5e1]">
                Title
              </label>
              <input
                id="disr-title"
                type="text"
                required
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                className="w-full rounded border border-[#3d4859] bg-[#0f141c] px-2.5 py-1.5 text-[#e6edf3]"
              />
            </div>

            <div>
              <label htmlFor="disr-target" className="mb-1 block font-medium text-[#cbd5e1]">
                Affected Entity (from backend state)
              </label>
              <select
                id="disr-target"
                required
                value={effectiveTargetEntity}
                onChange={(e) => setTargetEntity(e.target.value)}
                className="w-full rounded border border-[#3d4859] bg-[#0f141c] px-2.5 py-1.5 font-mono text-[#e6edf3]"
              >
                {entityOptions.map((g) => (
                  <optgroup key={g.label} label={g.label}>
                    {g.items.map((item) => (
                      <option key={item.id} value={item.id}>
                        {item.name}
                      </option>
                    ))}
                  </optgroup>
                ))}
              </select>
            </div>

            <div className="grid gap-3 sm:grid-cols-3">
              <div>
                <label htmlFor="disr-sev" className="mb-1 block font-medium text-[#cbd5e1]">
                  Severity ({severity}/5)
                </label>
                <input
                  id="disr-sev"
                  type="range"
                  min={1}
                  max={5}
                  step={1}
                  value={severity}
                  onChange={(e) => setSeverity(Number(e.target.value))}
                  className="w-full"
                />
              </div>
              <div>
                <label htmlFor="disr-dur" className="mb-1 block font-medium text-[#cbd5e1]">
                  Duration (sec)
                </label>
                <input
                  id="disr-dur"
                  type="number"
                  min={60}
                  max={86400}
                  value={durationSec}
                  onChange={(e) => setDurationSec(Number(e.target.value))}
                  className="w-full rounded border border-[#3d4859] bg-[#0f141c] px-2.5 py-1.5 font-mono tabular-nums text-[#e6edf3]"
                />
              </div>
              <div>
                <label htmlFor="disr-unc" className="mb-1 block font-medium text-[#cbd5e1]">
                  Uncertainty ({Math.round(uncertainty * 100)}%)
                </label>
                <input
                  id="disr-unc"
                  type="range"
                  min={0}
                  max={1}
                  step={0.05}
                  value={uncertainty}
                  onChange={(e) => setUncertainty(Number(e.target.value))}
                  className="w-full"
                />
              </div>
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label htmlFor="disr-cap" className="mb-1 block font-medium text-[#cbd5e1]">
                  Speed Cap km/h (optional)
                </label>
                <input
                  id="disr-cap"
                  type="number"
                  min={10}
                  max={160}
                  placeholder="None"
                  value={speedCap}
                  onChange={(e) => setSpeedCap(e.target.value)}
                  className="w-full rounded border border-[#3d4859] bg-[#0f141c] px-2.5 py-1.5 font-mono tabular-nums text-[#e6edf3]"
                />
              </div>
              <div>
                <label htmlFor="disr-delay" className="mb-1 block font-medium text-[#cbd5e1]">
                  Added Delay min
                </label>
                <input
                  id="disr-delay"
                  type="number"
                  min={0}
                  max={360}
                  value={addedDelay}
                  onChange={(e) => setAddedDelay(e.target.value)}
                  className="w-full rounded border border-[#3d4859] bg-[#0f141c] px-2.5 py-1.5 font-mono tabular-nums text-[#e6edf3]"
                />
              </div>
            </div>

            <div>
              <label htmlFor="disr-assump" className="mb-1 block font-medium text-[#cbd5e1]">
                Assumptions
              </label>
              <textarea
                id="disr-assump"
                rows={2}
                value={assumptions}
                onChange={(e) => setAssumptions(e.target.value)}
                className="w-full rounded border border-[#3d4859] bg-[#0f141c] px-2.5 py-1.5 text-[#e6edf3]"
              />
            </div>

            <div className="flex flex-wrap gap-2 pt-1">
              <button
                type="submit"
                disabled={actionBusy}
                className="inline-flex items-center gap-1.5 rounded border border-[#594015] bg-[#2c210e] px-3.5 py-2 text-xs font-semibold text-[#fbbf24] hover:bg-[#3a2b12] disabled:opacity-50"
              >
                <Zap className="h-3.5 w-3.5" aria-hidden={true} />
                Inject Disruption
              </button>
              <button
                type="button"
                disabled={actionBusy}
                onClick={() => void handleCustomInject(true)}
                className="inline-flex items-center gap-1.5 rounded border border-[#1f4868] bg-[#102536] px-3.5 py-2 text-xs font-semibold text-[#7dd3fc] hover:bg-[#17354d] disabled:opacity-50"
              >
                <Bot className="h-3.5 w-3.5" aria-hidden={true} />
                Inject &amp; Run 10-Agent Recovery
              </button>
            </div>
          </form>
        </Panel>

        {/* Active Disruptions & Propagation */}
        <div className="space-y-4">
          {lastPropagation ? (
            <Panel
              title="Latest Propagation Summary"
              subtitle="Downstream ripple estimate returned on injection."
            >
              <pre className="max-h-48 overflow-auto rounded border border-[#252c38] bg-[#0f141c] p-3 font-mono text-[11px] text-[#cbd5e1]">
                {JSON.stringify(lastPropagation, null, 2)}
              </pre>
            </Panel>
          ) : null}

          <Panel
            title={`Logged Disruptions (${simulation.disruptions.length})`}
            subtitle="All injected events tied to this simulation run."
          >
            {simulation.disruptions.length === 0 ? (
              <StateNotice
                kind="empty"
                title="No disruptions logged"
                message="Inject a preset or custom synthetic disruption to populate the impact queue."
              />
            ) : (
              <ul className="space-y-2">
                {simulation.disruptions.map((d) => (
                  <li
                    key={d.id}
                    className="rounded border border-[#252c38] bg-[#11161f] p-3 text-xs"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold text-[#e6edf3]">{d.title}</span>
                      <RecoveryStatusBadge status={d.recovery_status} />
                    </div>
                    <div className="mt-1 flex flex-wrap gap-x-3 gap-y-0.5 font-mono text-[11px] text-[#9aa7b8]">
                      <span>{d.category}</span>
                      <span>{d.disruption_type}</span>
                      <span>SEV {d.severity}/5</span>
                      <span>Dur {formatDurationSec(d.duration_sec)}</span>
                      <span>Unc {formatNum(d.uncertainty * 100, 0)}%</span>
                    </div>
                    <div className="mt-1 font-mono text-[11px] text-[#cbd5e1]">
                      Entities: {d.affected_entities.join(", ")}
                    </div>
                    <p className="mt-1 text-[11px] text-[#9aa7b8]">{d.assumptions}</p>
                  </li>
                ))}
              </ul>
            )}
          </Panel>
        </div>
      </div>
    </div>
  );
}
