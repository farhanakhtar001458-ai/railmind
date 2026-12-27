"use client";

import React, { useEffect, useMemo, useState } from "react";
import {
  CheckCircle2,
  ShieldAlert,
  ShieldCheck,
  XCircle,
} from "lucide-react";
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
import { formatIsoShort, formatIsoTime, formatNum } from "@/lib/format";
import type { AuditResponse, DomainEvent } from "@/types/railmind";

const INVARIANT_CODES = [
  "STATE_VERSION_MATCH",
  "INFRA_AVAILABLE",
  "BLOCK_EXCLUSION",
  "PLATFORM_COMPATIBILITY",
  "PLATFORM_EXCLUSION",
  "ROUTE_CONFLICT",
  "TIMETABLE_INTEGRITY",
  "ACTION_BOUNDS",
] as const;

export default function AuditPage() {
  const { simulation, loading, error, refresh, lastAgentResult } = useSimulation();
  const [audit, setAudit] = useState<AuditResponse | null>(null);
  const [events, setEvents] = useState<DomainEvent[]>([]);
  const [eventFilter, setEventFilter] = useState("ALL");
  const [auditError, setAuditError] = useState<string | null>(null);

  const simId = simulation?.simulation_id;
  const stateVersion = simulation?.state_version;

  useEffect(() => {
    if (!simId) return;
    let active = true;
    Promise.all([railmindApi.getAudit(simId), railmindApi.getEvents(simId)])
      .then(([auditRes, eventsRes]) => {
        if (active) {
          setAudit(auditRes);
          setEvents(eventsRes.events ?? []);
          setAuditError(null);
        }
      })
      .catch((err) => {
        if (active) {
          setAuditError(
            err instanceof Error ? err.message : "Failed to fetch audit records."
          );
        }
      });
    return () => {
      active = false;
    };
  }, [simId, stateVersion, lastAgentResult]);

  const eventTypes = useMemo(() => {
    const s = new Set<string>();
    for (const ev of events) s.add(ev.event_type);
    return ["ALL", ...Array.from(s).sort()];
  }, [events]);

  const filteredEvents = useMemo(
    () =>
      eventFilter === "ALL"
        ? events
        : events.filter((e) => e.event_type === eventFilter),
    [eventFilter, events]
  );

  if (loading && !simulation) {
    return (
      <div className="space-y-4">
        <PageHeader
          title="Explainability & Audit"
          subtitle="Traceable chain of agent runs, recovery plans, deterministic safety checks, and event bus history."
        />
        <StateNotice kind="loading" title="Loading audit ledger…" />
      </div>
    );
  }

  if (!simulation) {
    return (
      <div className="space-y-4">
        <PageHeader
          title="Explainability & Audit"
          subtitle="Traceable chain of agent runs, recovery plans, deterministic safety checks, and event bus history."
        />
        <StateNotice
          kind="error"
          title="Audit ledger unavailable"
          message={error ?? "No active simulation."}
          onRetry={() => void refresh(false)}
        />
      </div>
    );
  }

  const runs = audit?.agent_runs ?? [];
  const actions = audit?.recovery_actions ?? [];
  const validations = audit?.validations ?? [];
  const rejectedVals = validations.filter((v) => !v.passed);

  return (
    <div className="space-y-4">
      <PageHeader
        title="Explainability & Audit"
        subtitle="Immutable chain from Agent Run → Candidate Recovery Plan → Agent 8 Deterministic Safety Verifier → Execution."
      />

      {auditError ? (
        <StateNotice kind="error" title="Audit fetch warning" message={auditError} />
      ) : null}

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <KpiCard label="Agent Runs" value={runs.length} icon={ShieldCheck} tone="cyan" />
        <KpiCard label="Candidate Plans" value={actions.length} icon={ShieldCheck} />
        <KpiCard
          label="Validations Passed"
          value={validations.length - rejectedVals.length}
          sublabel={`of ${validations.length} checks`}
          icon={CheckCircle2}
          tone="green"
        />
        <KpiCard
          label="Rejected Plans"
          value={rejectedVals.length}
          sublabel="Blocked before state mutation"
          icon={ShieldAlert}
          tone={rejectedVals.length > 0 ? "red" : "green"}
        />
      </div>

      {/* Deterministic Safety Validation Matrix */}
      <Panel
        title="Deterministic Safety Validation Matrix (Agent 8)"
        subtitle="Exact invariant check-by-check matrix guarding Agent 9 state mutations."
      >
        {validations.length === 0 ? (
          <StateNotice
            kind="empty"
            title="No safety validations recorded yet"
            message="Run the 10-Agent workflow to populate check-by-check verification records."
          />
        ) : (
          <ScrollTableWrap label="Safety validation invariant matrix table">
            <table className="rm-table">
              <caption className="sr-only">Safety validator invariant matrix</caption>
              <thead>
                <tr>
                  <th scope="col">Validation</th>
                  <th scope="col">Verdict</th>
                  {INVARIANT_CODES.map((code) => (
                    <th key={code} scope="col" className="text-[9px]">
                      {code.replace(/_/g, " ")}
                    </th>
                  ))}
                  <th scope="col">Validator</th>
                </tr>
              </thead>
              <tbody className="font-mono text-[11px]">
                {validations.map((val) => {
                  const byCode = new Map(val.checks.map((c) => [c.code, c]));
                  return (
                    <tr key={val.id}>
                      <th scope="row" className="text-[#e6edf3]">
                        {val.recovery_action_id.slice(0, 12)}
                      </th>
                      <td>
                        <ValidationBadge passed={val.passed} />
                      </td>
                      {INVARIANT_CODES.map((code) => {
                        const chk = byCode.get(code);
                        if (!chk) {
                          return (
                            <td key={code} className="text-[#7d899b]">
                              —
                            </td>
                          );
                        }
                        return (
                          <td key={code}>
                            {chk.passed ? (
                              <span
                                title={chk.message}
                                className="inline-flex items-center gap-0.5 text-[#4ade80]"
                              >
                                <CheckCircle2 className="h-3.5 w-3.5" aria-hidden={true} />
                                <span>OK</span>
                              </span>
                            ) : (
                              <span
                                title={chk.message}
                                className="inline-flex items-center gap-0.5 font-semibold text-[#f87171]"
                              >
                                <XCircle className="h-3.5 w-3.5" aria-hidden={true} />
                                <span>FAIL</span>
                              </span>
                            )}
                          </td>
                        );
                      })}
                      <td className="text-[#9aa7b8]">{val.validator_version}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </ScrollTableWrap>
        )}
      </Panel>

      {/* Rejected Plans with Reasons */}
      {rejectedVals.length > 0 ? (
        <Panel
          title={`Rejected Plans & Exact Safety Reasons (${rejectedVals.length})`}
          subtitle="These candidate plans were blocked by Agent 8 before Agent 9 could mutate state."
        >
          <ul className="space-y-2 text-xs">
            {rejectedVals.map((v) => (
              <li
                key={`rej-${v.id}`}
                className="rounded border border-[#612329] bg-[#241416] p-3"
              >
                <div className="flex items-center justify-between gap-2 font-mono">
                  <span className="font-semibold text-[#fecaca]">
                    Action {v.recovery_action_id}
                  </span>
                  <span className="text-[11px] text-[#fca5a5]">
                    {formatIsoShort(v.checked_at)}
                  </span>
                </div>
                <ul className="mt-1.5 list-disc space-y-0.5 pl-4 text-[#fca5a5]">
                  {v.rejection_reasons.map((reason, i) => (
                    <li key={i}>{reason}</li>
                  ))}
                </ul>
              </li>
            ))}
          </ul>
        </Panel>
      ) : null}

      <div className="grid gap-4 lg:grid-cols-2">
        {/* Candidate Recovery Plans */}
        <Panel title={`Recovery Plan Ledger (${actions.length})`} deferred={true}>
          {actions.length === 0 ? (
            <StateNotice kind="empty" title="No recovery plans logged" />
          ) : (
            <ScrollTableWrap label="Recovery plan audit table">
              <table className="rm-table">
                <caption className="sr-only">Candidate recovery plans</caption>
                <thead>
                  <tr>
                    <th scope="col">Strategy</th>
                    <th scope="col">Solver</th>
                    <th scope="col">Base Ver</th>
                    <th scope="col">Cost</th>
                    <th scope="col">Executed</th>
                  </tr>
                </thead>
                <tbody className="font-mono text-xs tabular-nums">
                  {actions.map((act) => (
                    <tr key={act.id}>
                      <th scope="row" className="uppercase text-[#e6edf3]">
                        {act.strategy}
                      </th>
                      <td>
                        <SolverStatusBadge status={act.solver_status} />
                      </td>
                      <td>v{act.base_state_version}</td>
                      <td>{formatNum(act.estimated_cost, 2)}</td>
                      <td>
                        <span className={act.executed ? "text-[#4ade80]" : "text-[#9aa7b8]"}>
                          {act.executed ? "YES" : "NO"}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </ScrollTableWrap>
          )}
        </Panel>

        {/* Agent Runs */}
        <Panel title={`Agent Execution Runs (${runs.length})`} deferred={true}>
          {runs.length === 0 ? (
            <StateNotice kind="empty" title="No agent runs logged" />
          ) : (
            <ScrollTableWrap label="Agent execution runs table">
              <table className="rm-table">
                <caption className="sr-only">Agent execution runs</caption>
                <thead>
                  <tr>
                    <th scope="col">Run ID</th>
                    <th scope="col">Status</th>
                    <th scope="col">Retries</th>
                    <th scope="col">Latency</th>
                    <th scope="col">Time</th>
                  </tr>
                </thead>
                <tbody className="font-mono text-xs tabular-nums">
                  {runs.map((r, idx) => {
                    const runId = r.id ?? (r as unknown as { agent_run_id?: string }).agent_run_id ?? `run-${idx}`;
                    return (
                    <tr key={runId}>
                      <th scope="row" className="text-[#e6edf3]">
                        {String(runId).slice(0, 14)}
                      </th>
                      <td>
                        <AgentStepBadge status={r.status} />
                      </td>
                      <td>{r.retries}</td>
                      <td>{formatNum(r.duration_ms, 0)} ms</td>
                      <td className="text-[#9aa7b8]">{formatIsoTime(r.created_at)}</td>
                    </tr>
                    );
                  })}
                </tbody>
              </table>
            </ScrollTableWrap>
          )}
        </Panel>
      </div>

      {/* Filterable Event Bus History */}
      <Panel
        title={`Event Bus History (${filteredEvents.length})`}
        subtitle="Filter immutable domain events emitted during this simulation."
        deferred={true}
        actions={
          <label className="inline-flex items-center gap-1.5 text-xs text-[#9aa7b8]">
            <span>Filter</span>
            <select
              value={eventFilter}
              onChange={(e) => setEventFilter(e.target.value)}
              className="rounded border border-[#3d4859] bg-[#141922] px-2 py-1 font-mono text-[11px] text-[#e6edf3]"
            >
              {eventTypes.map((et) => (
                <option key={et} value={et}>
                  {et}
                </option>
              ))}
            </select>
          </label>
        }
      >
        {filteredEvents.length === 0 ? (
          <StateNotice kind="empty" title="No matching events" />
        ) : (
          <ScrollTableWrap label="Filtered event bus history table" className="max-h-[420px]">
            <table className="rm-table">
              <caption className="sr-only">Filterable event bus log</caption>
              <thead>
                <tr>
                  <th scope="col">Time</th>
                  <th scope="col">Event Type</th>
                  <th scope="col">Entity</th>
                  <th scope="col">Source Agent</th>
                  <th scope="col">State Ver</th>
                </tr>
              </thead>
              <tbody className="font-mono text-[11px] tabular-nums">
                {filteredEvents.slice(0, 100).map((ev) => (
                  <tr key={ev.event_id}>
                    <td className="whitespace-nowrap text-[#9aa7b8]">
                      {formatIsoTime(ev.timestamp)}
                    </td>
                    <th scope="row" className="font-semibold text-[#7dd3fc]">
                      {ev.event_type}
                    </th>
                    <td className="max-w-[160px] truncate text-[#cbd5e1]">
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
  );
}
