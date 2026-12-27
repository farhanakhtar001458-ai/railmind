"use client";

import React, { useEffect, useMemo, useState } from "react";
import {
  Activity,
  Bot,
  ChevronDown,
  ChevronRight,
  Play,
  Radio,
  RefreshCw,
} from "lucide-react";
import { AgentWorkflowGraph } from "@/components/AgentWorkflowGraph";
import { useSimulation } from "@/components/SimulationContext";
import {
  AgentStepBadge,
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
import { formatIsoTime, formatNum } from "@/lib/format";
import type {
  AgentRunRecord,
  AgentStrategy,
  DomainEvent,
} from "@/types/railmind";

export default function AgentsPage() {
  const {
    simulation,
    loading,
    error,
    actionBusy,
    refresh,
    lastAgentResult,
    executeAgents,
  } = useSimulation();

  const [strategy, setStrategy] = useState<AgentStrategy>("optimized");
  const [autoExecute, setAutoExecute] = useState(true);
  const [runs, setRuns] = useState<AgentRunRecord[]>([]);
  const [events, setEvents] = useState<DomainEvent[]>([]);
  const [selectedAgentIndex, setSelectedAgentIndex] = useState<number | null>(7);
  const [expandedIndex, setExpandedIndex] = useState<number | null>(7);
  const [feedError, setFeedError] = useState<string | null>(null);

  const simId = simulation?.simulation_id;
  const stateVersion = simulation?.state_version;

  const loadFeed = React.useCallback(async () => {
    if (!simId) return;
    try {
      const [agentsRes, eventsRes] = await Promise.all([
        railmindApi.getAgents(simId),
        railmindApi.getEvents(simId),
      ]);
      setRuns(agentsRes.runs ?? []);
      setEvents(eventsRes.events ?? []);
      setFeedError(null);
    } catch (err) {
      setFeedError(
        err instanceof Error ? err.message : "Failed to load agent runs or event bus."
      );
    }
  }, [simId]);

  useEffect(() => {
    if (!simId) return;
    let active = true;
    Promise.all([railmindApi.getAgents(simId), railmindApi.getEvents(simId)])
      .then(([agentsRes, eventsRes]) => {
        if (active) {
          setRuns(agentsRes.runs ?? []);
          setEvents(eventsRes.events ?? []);
          setFeedError(null);
        }
      })
      .catch((err) => {
        if (active) {
          setFeedError(
            err instanceof Error ? err.message : "Failed to load agent runs or event bus."
          );
        }
      });
    return () => {
      active = false;
    };
  }, [simId, stateVersion, lastAgentResult]);

  const activeSteps = useMemo(() => {
    if (lastAgentResult?.steps?.length) return lastAgentResult.steps;
    if (runs[0]?.steps?.length) return runs[0].steps;
    return [];
  }, [lastAgentResult, runs]);

  const activeRetries = lastAgentResult?.retries ?? runs[0]?.retries ?? 0;
  const activeRunStatus = lastAgentResult?.status ?? runs[0]?.status ?? null;
  const activeDuration = lastAgentResult?.duration_ms ?? runs[0]?.duration_ms ?? null;

  const handleSelectAgent = (agentIdx: number) => {
    setSelectedAgentIndex(agentIdx);
    setExpandedIndex(agentIdx);
  };

  if (loading && !simulation) {
    return (
      <div className="space-y-4">
        <PageHeader
          title="Multi-Agent Activity Center"
          subtitle="Interactive 10-agent orchestration DAG, safety verification loop, and event bus."
        />
        <StateNotice kind="loading" title="Loading agent orchestration center…" />
      </div>
    );
  }

  if (!simulation) {
    return (
      <div className="space-y-4">
        <PageHeader
          title="Multi-Agent Activity Center"
          subtitle="Interactive 10-agent orchestration DAG, safety verification loop, and event bus."
        />
        <StateNotice
          kind="error"
          title="Agent center unavailable"
          message={error ?? "No active simulation."}
          onRetry={() => void refresh(false)}
        />
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <PageHeader
        title="Multi-Agent Activity Center"
        subtitle="Master Orchestrator → Analysts (A1–A6) → Optimizer (A7) ↔ Safety Verifier (A8) → Sole Mutator (A9) → Research (A10)."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <label htmlFor="agent-strat" className="text-[11px] font-medium text-[#9aa7b8]">
              Strategy
            </label>
            <select
              id="agent-strat"
              value={strategy}
              onChange={(e) => setStrategy(e.target.value as AgentStrategy)}
              className="rounded border border-[#3d4859] bg-[#141922] px-2.5 py-1.5 font-mono text-xs text-[#e6edf3]"
            >
              <option value="optimized">optimized (CP-SAT)</option>
              <option value="conservative">conservative</option>
              <option value="rl">rl (policy)</option>
            </select>
            <label className="inline-flex items-center gap-1.5 text-xs text-[#cbd5e1]">
              <input
                type="checkbox"
                checked={autoExecute}
                onChange={(e) => setAutoExecute(e.target.checked)}
              />
              Auto-execute
            </label>
            <button
              type="button"
              disabled={actionBusy}
              onClick={() => {
                void executeAgents({ strategy, auto_execute: autoExecute }).then(() =>
                  void loadFeed()
                );
              }}
              className="inline-flex items-center gap-1.5 rounded border border-[#1f4868] bg-[#102536] px-3 py-1.5 text-xs font-semibold text-[#7dd3fc] hover:bg-[#17354d] disabled:opacity-50"
            >
              <Play className="h-3.5 w-3.5" aria-hidden={true} />
              Run 10-Agent Workflow
            </button>
          </div>
        }
      />

      {feedError ? (
        <StateNotice kind="error" title="Agent feed warning" message={feedError} />
      ) : null}

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <KpiCard
          label="Latest Status"
          value={activeRunStatus ?? "IDLE"}
          sublabel={`${runs.length} recorded runs`}
          icon={Bot}
          tone={
            activeRunStatus === "COMPLETED" || activeRunStatus === "OK"
              ? "green"
              : activeRunStatus === "REJECTED" || activeRunStatus === "ERROR"
                ? "red"
                : "cyan"
          }
        />
        <KpiCard
          label="Pipeline Latency"
          value={activeDuration !== null ? `${formatNum(activeDuration, 0)} ms` : "—"}
          sublabel="Wall-clock orchestration"
          icon={Activity}
        />
        <KpiCard
          label="A8→A7 Retries"
          value={activeRetries}
          sublabel="Safety reject feedback loops"
          icon={RefreshCw}
          tone={activeRetries > 0 ? "amber" : "green"}
        />
        <KpiCard
          label="Event Bus Buffer"
          value={events.length}
          sublabel="Latest domain events"
          icon={Radio}
        />
      </div>

      {/* React Flow DAG */}
      <Panel
        title="Orchestration Topology (React Flow DAG)"
        subtitle="Click any agent node (A1–A10) to inspect its structured input and output payload below."
      >
        <AgentWorkflowGraph
          steps={activeSteps}
          retries={activeRetries}
          runStatus={activeRunStatus}
          selectedAgentIndex={selectedAgentIndex}
          onSelectAgent={handleSelectAgent}
        />
      </Panel>

      {/* Candidate Plan Summary if available */}
      {lastAgentResult?.candidate_plan ? (
        <Panel
          title={`Latest Candidate Plan · ${lastAgentResult.candidate_plan.plan_id}`}
          subtitle={lastAgentResult.candidate_plan.explanation || "Proposed by Agent 7 (Recovery Optimizer)."}
          actions={
            <div className="flex flex-wrap items-center gap-2">
              <SolverStatusBadge status={lastAgentResult.candidate_plan.solver_status} />
              {lastAgentResult.validation ? (
                <ValidationBadge passed={lastAgentResult.validation.passed} />
              ) : null}
            </div>
          }
        >
          <div className="grid gap-3 sm:grid-cols-4 font-mono text-xs tabular-nums">
            <div className="rounded border border-[#252c38] bg-[#11161f] p-2.5">
              <div className="text-[10px] text-[#7d899b]">STRATEGY</div>
              <div className="mt-0.5 font-semibold text-[#e6edf3]">
                {lastAgentResult.candidate_plan.strategy}
              </div>
            </div>
            <div className="rounded border border-[#252c38] bg-[#11161f] p-2.5">
              <div className="text-[10px] text-[#7d899b]">OBJ COST</div>
              <div className="mt-0.5 font-semibold text-[#7dd3fc]">
                {formatNum(lastAgentResult.candidate_plan.objective_cost, 2)}
              </div>
            </div>
            <div className="rounded border border-[#252c38] bg-[#11161f] p-2.5">
              <div className="text-[10px] text-[#7d899b]">ACTIONS</div>
              <div className="mt-0.5 font-semibold text-[#e6edf3]">
                {lastAgentResult.candidate_plan.actions.length}
              </div>
            </div>
            <div className="rounded border border-[#252c38] bg-[#11161f] p-2.5">
              <div className="text-[10px] text-[#7d899b]">SOLVER TIME</div>
              <div className="mt-0.5 font-semibold text-[#e6edf3]">
                {formatNum(lastAgentResult.candidate_plan.solver_runtime_ms, 1)} ms
              </div>
            </div>
          </div>
        </Panel>
      ) : null}

      <div className="grid gap-4 lg:grid-cols-2">
        {/* Step-by-Step I/O Accordion */}
        <Panel
          title="Step-by-Step Agent I/O Trace"
          subtitle="Expand each step to inspect structured inputs, outputs, and errors."
          deferred={true}
        >
          {activeSteps.length === 0 ? (
            <StateNotice
              kind="empty"
              title="No agent trace recorded"
              message="Click 'Run 10-Agent Workflow' to execute and inspect Agents 1–10."
            />
          ) : (
            <div className="space-y-2">
              {activeSteps.map((step) => {
                const isOpen = expandedIndex === step.agent_index;
                return (
                  <div
                    key={`${step.agent_index}-${step.agent_name}`}
                    className={`rounded border ${
                      selectedAgentIndex === step.agent_index
                        ? "border-[#245478] bg-[#121c27]"
                        : "border-[#252c38] bg-[#11161f]"
                    }`}
                  >
                    <button
                      type="button"
                      aria-expanded={isOpen}
                      onClick={() => {
                        setExpandedIndex(isOpen ? null : step.agent_index);
                        setSelectedAgentIndex(step.agent_index);
                      }}
                      className="flex w-full items-center justify-between gap-2 px-3 py-2 text-left text-xs"
                    >
                      <span className="flex min-w-0 items-center gap-2">
                        {isOpen ? (
                          <ChevronDown className="h-3.5 w-3.5 shrink-0 text-[#9aa7b8]" aria-hidden={true} />
                        ) : (
                          <ChevronRight className="h-3.5 w-3.5 shrink-0 text-[#9aa7b8]" aria-hidden={true} />
                        )}
                        <span className="font-mono font-bold text-[#7dd3fc]">
                          A{step.agent_index}
                        </span>
                        <span className="truncate font-semibold text-[#e6edf3]">
                          {step.agent_name}
                        </span>
                      </span>
                      <span className="flex shrink-0 items-center gap-2">
                        <span className="font-mono text-[10px] tabular-nums text-[#9aa7b8]">
                          {formatNum(step.duration_ms, 0)}ms
                        </span>
                        <AgentStepBadge status={step.status} />
                      </span>
                    </button>
                    {isOpen ? (
                      <div className="space-y-2 border-t border-[#252c38] px-3 py-2.5 text-[11px]">
                        <p className="text-[#cbd5e1]">{step.task}</p>
                        {step.error_message ? (
                          <div className="rounded border border-[#612329] bg-[#2f1417] px-2 py-1 text-[#fca5a5]">
                            {step.error_message}
                          </div>
                        ) : null}
                        <div>
                          <div className="mb-1 font-mono text-[10px] text-[#7d899b]">INPUT</div>
                          <pre className="max-h-36 overflow-auto rounded border border-[#1e2634] bg-[#0d1117] p-2 font-mono text-[10px] text-[#cbd5e1]">
                            {JSON.stringify(step.input_summary, null, 2)}
                          </pre>
                        </div>
                        <div>
                          <div className="mb-1 font-mono text-[10px] text-[#7d899b]">OUTPUT</div>
                          <pre className="max-h-40 overflow-auto rounded border border-[#1e2634] bg-[#0d1117] p-2 font-mono text-[10px] text-[#cbd5e1]">
                            {JSON.stringify(step.output_summary, null, 2)}
                          </pre>
                        </div>
                      </div>
                    ) : null}
                  </div>
                );
              })}
            </div>
          )}
        </Panel>

        {/* Live Event Bus Log */}
        <Panel
          title="Live Event Bus Log"
          subtitle="Immutable typed domain events emitted by simulator & agents."
          deferred={true}
          actions={
            <button
              type="button"
              onClick={() => void loadFeed()}
              className="rounded border border-[#303a4b] bg-[#1b222e] px-2 py-1 text-[11px] font-medium text-[#cbd5e1] hover:bg-[#242e3d]"
            >
              Reload
            </button>
          }
        >
          {events.length === 0 ? (
            <StateNotice
              kind="empty"
              title="No domain events published yet"
              message="Step the simulation, inject a disruption, or execute agents to stream typed events."
            />
          ) : (
            <ScrollTableWrap label="Event bus domain events table" className="max-h-[460px]">
              <table className="rm-table">
                <caption className="sr-only">Recent domain events</caption>
                <thead>
                  <tr>
                    <th scope="col">Time</th>
                    <th scope="col">Type</th>
                    <th scope="col">Entity</th>
                    <th scope="col">Source</th>
                    <th scope="col">Ver</th>
                  </tr>
                </thead>
                <tbody className="font-mono text-[11px] tabular-nums">
                  {events.slice(0, 60).map((ev) => (
                    <tr key={ev.event_id}>
                      <td className="whitespace-nowrap text-[#9aa7b8]">
                        {formatIsoTime(ev.timestamp)}
                      </td>
                      <th scope="row" className="font-semibold text-[#7dd3fc]">
                        {ev.event_type}
                      </th>
                      <td className="max-w-[140px] truncate text-[#cbd5e1]">
                        {ev.entity_id}
                      </td>
                      <td className="text-[#9aa7b8]">{ev.source_agent}</td>
                      <td>v{ev.state_version}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </ScrollTableWrap>
          )}
        </Panel>
      </div>
    </div>
  );
}
