"use client";

import React, { useMemo } from "react";
import {
  Background,
  BackgroundVariant,
  Controls,
  Handle,
  MarkerType,
  Position,
  ReactFlow,
  type Edge,
  type Node,
  type NodeProps,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import {
  Activity,
  AlertTriangle,
  Brain,
  CheckCircle2,
  Cpu,
  Database,
  FlaskConical,
  Layers,
  ShieldCheck,
  TrendingUp,
  Users,
  XCircle,
  Zap,
} from "lucide-react";
import { formatNum } from "@/lib/format";
import { useIsClient } from "@/lib/useIsClient";
import type { AgentStepRecord } from "@/types/railmind";

interface AgentNodeData extends Record<string, unknown> {
  badge: string;
  label: string;
  role: string;
  status: string;
  durationMs: number | null;
  iconKey: string;
  selected: boolean;
  onSelect?: () => void;
}

type AgentFlowNode = Node<AgentNodeData, "agentNode">;

function statusMeta(status: string): {
  border: string;
  bg: string;
  pillText: string;
  pillColor: string;
} {
  const s = status.toUpperCase();
  if (s === "OK" || s === "PASSED" || s === "COMPLETED") {
    return {
      border: "#1f6f45",
      bg: "#131c18",
      pillText: s,
      pillColor: "#4ade80",
    };
  }
  if (s === "WARN" || s === "RETRY") {
    return {
      border: "#9a6b16",
      bg: "#1e1a12",
      pillText: s,
      pillColor: "#fbbf24",
    };
  }
  if (s === "REJECTED" || s === "ERROR" || s === "FAILED") {
    return {
      border: "#992f34",
      bg: "#211516",
      pillText: s,
      pillColor: "#f87171",
    };
  }
  return {
    border: "#303949",
    bg: "#141922",
    pillText: s || "READY",
    pillColor: "#9aa7b8",
  };
}

function AgentBadgeIcon({ iconKey }: { iconKey: string }) {
  switch (iconKey) {
    case "orch":
      return <Cpu className="h-3 w-3 shrink-0" aria-hidden={true} />;
    case "a1":
      return <Activity className="h-3 w-3 shrink-0" aria-hidden={true} />;
    case "a2":
      return <AlertTriangle className="h-3 w-3 shrink-0" aria-hidden={true} />;
    case "a3":
      return <Layers className="h-3 w-3 shrink-0" aria-hidden={true} />;
    case "a4":
      return <Zap className="h-3 w-3 shrink-0" aria-hidden={true} />;
    case "a5":
      return <Users className="h-3 w-3 shrink-0" aria-hidden={true} />;
    case "a6":
      return <TrendingUp className="h-3 w-3 shrink-0" aria-hidden={true} />;
    case "a7":
      return <Brain className="h-3 w-3 shrink-0" aria-hidden={true} />;
    case "a8":
      return <ShieldCheck className="h-3 w-3 shrink-0" aria-hidden={true} />;
    case "a9":
      return <Database className="h-3 w-3 shrink-0" aria-hidden={true} />;
    default:
      return <FlaskConical className="h-3 w-3 shrink-0" aria-hidden={true} />;
  }
}

function StatusSymbol({ status }: { status: string }) {
  const s = status.toUpperCase();
  if (s === "OK" || s === "PASSED" || s === "COMPLETED") {
    return <CheckCircle2 className="h-3 w-3 shrink-0" aria-hidden={true} />;
  }
  if (s === "WARN" || s === "RETRY") {
    return <AlertTriangle className="h-3 w-3 shrink-0" aria-hidden={true} />;
  }
  if (s === "REJECTED" || s === "ERROR" || s === "FAILED") {
    return <XCircle className="h-3 w-3 shrink-0" aria-hidden={true} />;
  }
  return <Activity className="h-3 w-3 shrink-0" aria-hidden={true} />;
}

function AgentNodeComponent({ data }: NodeProps<AgentFlowNode>) {
  const meta = statusMeta(data.status);

  return (
    <div
      className="min-w-[168px] cursor-pointer rounded border px-2.5 py-2 text-left transition-colors"
      style={{
        backgroundColor: meta.bg,
        borderColor: data.selected ? "#38bdf8" : meta.border,
        borderWidth: data.selected ? 2 : 1,
      }}
    >
      <Handle
        type="target"
        position={Position.Left}
        style={{ background: "#475569", border: "1px solid #0d1117", width: 7, height: 7 }}
      />
      <div className="flex items-center justify-between gap-2">
        <span className="inline-flex items-center gap-1 font-mono text-[10px] font-bold tracking-wider text-[#7dd3fc]">
          <AgentBadgeIcon iconKey={data.iconKey} />
          {data.badge}
        </span>
        <span
          className="inline-flex items-center gap-1 font-mono text-[10px] font-semibold"
          style={{ color: meta.pillColor }}
        >
          <StatusSymbol status={data.status} />
          {meta.pillText}
        </span>
      </div>
      <div className="mt-1 truncate text-xs font-semibold text-[#e6edf3]">
        {data.label}
      </div>
      <div className="mt-0.5 flex items-center justify-between gap-1 text-[10px] text-[#9aa7b8]">
        <span className="truncate">{data.role}</span>
        {data.durationMs !== null ? (
          <span className="shrink-0 font-mono tabular-nums text-[#cbd5e1]">
            {formatNum(data.durationMs, 0)}ms
          </span>
        ) : null}
      </div>
      <Handle
        type="source"
        position={Position.Right}
        style={{ background: "#475569", border: "1px solid #0d1117", width: 7, height: 7 }}
      />
    </div>
  );
}

const NODE_TYPES = { agentNode: AgentNodeComponent };

const STATIC_AGENTS = [
  { id: "a1", index: 1, badge: "A1", label: "Simulation Monitor", role: "Telemetry & state", y: 0 },
  { id: "a2", index: 2, badge: "A2", label: "Disruption Analyzer", role: "Root cause & scope", y: 84 },
  { id: "a3", index: 3, badge: "A3", label: "Infra & Signalling", role: "Blocks & interlocking", y: 168 },
  { id: "a4", index: 4, badge: "A4", label: "Timetable & Pathing", role: "Headways & slots", y: 252 },
  { id: "a5", index: 5, badge: "A5", label: "Passenger Impact", role: "Pax delay & transfers", y: 336 },
  { id: "a6", index: 6, badge: "A6", label: "Delay Predictor", role: "ML / heuristic ETA", y: 420 },
] as const;

export function AgentWorkflowGraph({
  steps,
  retries = 0,
  runStatus,
  selectedAgentIndex,
  onSelectAgent,
}: {
  steps: AgentStepRecord[];
  retries?: number;
  runStatus?: string | null;
  selectedAgentIndex: number | null;
  onSelectAgent: (agentIndex: number) => void;
}) {
  const mounted = useIsClient();

  const stepByIndex = useMemo(() => {
    const m = new Map<number, AgentStepRecord>();
    for (const s of steps) m.set(s.agent_index, s);
    return m;
  }, [steps]);

  const nodes = useMemo<AgentFlowNode[]>(() => {
    const list: AgentFlowNode[] = [
      {
        id: "orch",
        type: "agentNode",
        position: { x: 10, y: 210 },
        data: {
          badge: "ORCH",
          label: "Master Orchestrator",
          role: "DAG coordinator",
          status: runStatus || (steps.length > 0 ? "OK" : "READY"),
          durationMs: steps.length > 0 ? steps.reduce((a, b) => a + b.duration_ms, 0) : null,
          iconKey: "orch",
          selected: false,
        },
      },
    ];

    for (const item of STATIC_AGENTS) {
      const rec = stepByIndex.get(item.index);
      list.push({
        id: item.id,
        type: "agentNode",
        position: { x: 250, y: item.y },
        data: {
          badge: item.badge,
          label: rec?.agent_name || item.label,
          role: item.role,
          status: rec?.status || "READY",
          durationMs: rec ? rec.duration_ms : null,
          iconKey: item.id,
          selected: selectedAgentIndex === item.index,
        },
      });
    }

    const s7 = stepByIndex.get(7);
    const s8 = stepByIndex.get(8);
    const s9 = stepByIndex.get(9);
    const s10 = stepByIndex.get(10);

    list.push(
      {
        id: "a7",
        type: "agentNode",
        position: { x: 505, y: 210 },
        data: {
          badge: "A7",
          label: s7?.agent_name || "Recovery Optimizer",
          role: "CP-SAT / Heuristic / RL",
          status: s7?.status || "READY",
          durationMs: s7 ? s7.duration_ms : null,
          iconKey: "a7",
          selected: selectedAgentIndex === 7,
        },
      },
      {
        id: "a8",
        type: "agentNode",
        position: { x: 825, y: 210 },
        data: {
          badge: "A8",
          label: s8?.agent_name || "Safety Verifier",
          role: "8 deterministic checks",
          status: s8?.status || "READY",
          durationMs: s8 ? s8.duration_ms : null,
          iconKey: "a8",
          selected: selectedAgentIndex === 8,
        },
      },
      {
        id: "a9",
        type: "agentNode",
        position: { x: 1110, y: 210 },
        data: {
          badge: "A9",
          label: s9?.agent_name || "Execution Mutator",
          role: "Sole state writer",
          status: s9?.status || "READY",
          durationMs: s9 ? s9.duration_ms : null,
          iconKey: "a9",
          selected: selectedAgentIndex === 9,
        },
      },
      {
        id: "a10",
        type: "agentNode",
        position: { x: 1350, y: 210 },
        data: {
          badge: "A10",
          label: s10?.agent_name || "Research & Eval",
          role: "Memory & metrics",
          status: s10?.status || "READY",
          durationMs: s10 ? s10.duration_ms : null,
          iconKey: "a10",
          selected: selectedAgentIndex === 10,
        },
      }
    );
    return list;
  }, [runStatus, selectedAgentIndex, stepByIndex, steps]);

  const edges = useMemo<Edge[]>(() => {
    const rejectActive = retries > 0 || stepByIndex.get(8)?.status?.toUpperCase() === "REJECTED";
    const baseColor = "#475569";
    const activeColor = "#38bdf8";

    const list: Edge[] = [];
    for (const item of STATIC_AGENTS) {
      const done = Boolean(stepByIndex.get(item.index));
      list.push({
        id: `orch-${item.id}`,
        source: "orch",
        target: item.id,
        style: { stroke: done ? activeColor : baseColor, strokeWidth: done ? 1.6 : 1.2 },
        markerEnd: { type: MarkerType.ArrowClosed, color: done ? activeColor : baseColor },
      });
      list.push({
        id: `${item.id}-a7`,
        source: item.id,
        target: "a7",
        style: { stroke: done ? activeColor : baseColor, strokeWidth: done ? 1.6 : 1.2 },
        markerEnd: { type: MarkerType.ArrowClosed, color: done ? activeColor : baseColor },
      });
    }

    list.push(
      {
        id: "a7-a8",
        source: "a7",
        target: "a8",
        style: {
          stroke: stepByIndex.get(7) ? activeColor : baseColor,
          strokeWidth: 2,
        },
        markerEnd: {
          type: MarkerType.ArrowClosed,
          color: stepByIndex.get(7) ? activeColor : baseColor,
        },
      },
      {
        id: "a8-a7-reject",
        source: "a8",
        target: "a7",
        label: rejectActive ? `REJECT → RETRY (${retries})` : "RETRY",
        labelStyle: {
          fill: rejectActive ? "#fbbf24" : "#9aa7b8",
          fontSize: 9.5,
          fontWeight: 700,
          fontFamily: "var(--font-geist-mono), monospace",
        },
        labelBgStyle: { fill: "#141922", fillOpacity: 0.96, stroke: "#252c38", strokeWidth: 1 },
        labelBgPadding: [6, 3],
        labelBgBorderRadius: 4,
        type: "smoothstep",
        style: {
          stroke: rejectActive ? "#f59e0b" : "#64748b",
          strokeDasharray: "6 4",
          strokeWidth: rejectActive ? 2.2 : 1.4,
        },
        markerEnd: {
          type: MarkerType.ArrowClosed,
          color: rejectActive ? "#f59e0b" : "#64748b",
        },
      },
      {
        id: "a8-a9",
        source: "a8",
        target: "a9",
        label: "PASS",
        labelStyle: {
          fill: stepByIndex.get(9) ? "#4ade80" : "#7d899b",
          fontSize: 9.5,
          fontWeight: 700,
          fontFamily: "var(--font-geist-mono), monospace",
        },
        labelBgStyle: { fill: "#141922" },
        style: {
          stroke: stepByIndex.get(9) ? "#22c55e" : baseColor,
          strokeWidth: 2,
        },
        markerEnd: {
          type: MarkerType.ArrowClosed,
          color: stepByIndex.get(9) ? "#22c55e" : baseColor,
        },
      },
      {
        id: "a9-a10",
        source: "a9",
        target: "a10",
        style: {
          stroke: stepByIndex.get(10) ? "#22c55e" : baseColor,
          strokeWidth: 2,
        },
        markerEnd: {
          type: MarkerType.ArrowClosed,
          color: stepByIndex.get(10) ? "#22c55e" : baseColor,
        },
      }
    );
    return list;
  }, [retries, stepByIndex]);

  if (!mounted) {
    return (
      <div className="flex h-[420px] items-center justify-center rounded border border-[#252c38] bg-[#0f141c] text-xs text-[#9aa7b8]">
        Initializing 10-Agent orchestration DAG…
      </div>
    );
  }

  return (
    <div className="rm-flow h-[440px] w-full overflow-hidden rounded border border-[#252c38] bg-[#0f141c]">
      <ReactFlow
        nodes={nodes}
        edges={edges}
        nodeTypes={NODE_TYPES}
        fitView
        fitViewOptions={{ padding: 0.14 }}
        nodesDraggable={false}
        nodesConnectable={false}
        proOptions={{ hideAttribution: false }}
        onNodeClick={(_ev, node) => {
          const match = /^a(\d+)$/.exec(node.id);
          if (match) onSelectAgent(Number(match[1]));
        }}
      >
        <Background
          variant={BackgroundVariant.Dots}
          gap={20}
          size={1}
          color="#232c3b"
        />
        <Controls showInteractive={false} />
      </ReactFlow>
    </div>
  );
}
