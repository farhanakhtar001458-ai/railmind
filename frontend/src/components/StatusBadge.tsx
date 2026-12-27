"use client";

import React from "react";
import {
  Activity,
  AlertTriangle,
  Ban,
  CheckCircle2,
  Clock,
  HelpCircle,
  PauseCircle,
  PlayCircle,
  Radio,
  ShieldAlert,
  ShieldCheck,
  SkipForward,
  XCircle,
  Zap,
} from "lucide-react";
import type {
  RecoveryStatus,
  SignalAspect,
  SolverStatus,
  TrackCircuitStatus,
  TrainCategory,
  TrainStatus,
} from "@/types/railmind";

type Tone = "green" | "amber" | "red" | "cyan" | "slate" | "neutral";

const TONE_CLASSES: Record<Tone, string> = {
  green: "bg-[#112a1d] text-[#4ade80] border-[#1f4f35]",
  amber: "bg-[#2c210e] text-[#fbbf24] border-[#594015]",
  red: "bg-[#2f1417] text-[#f87171] border-[#612329]",
  cyan: "bg-[#102536] text-[#7dd3fc] border-[#1f4868]",
  slate: "bg-[#1b2431] text-[#b4c2d4] border-[#334155]",
  neutral: "bg-[#1b222e] text-[#cbd5e1] border-[#303949]",
};

export function Badge({
  icon: Icon,
  label,
  tone = "neutral",
  className = "",
}: {
  icon: React.ComponentType<{ className?: string; "aria-hidden"?: boolean }>;
  label: string;
  tone?: Tone;
  className?: string;
}) {
  return (
    <span
      className={`inline-flex items-center gap-1 rounded border px-2 py-0.5 text-[11px] font-semibold tracking-wide whitespace-nowrap ${TONE_CLASSES[tone]} ${className}`}
    >
      <Icon className="h-3 w-3 shrink-0" aria-hidden={true} />
      <span>{label}</span>
    </span>
  );
}

export function TrainStatusBadge({ status }: { status: TrainStatus }) {
  switch (status) {
    case "RUNNING":
      return <Badge icon={PlayCircle} label="RUNNING" tone="green" />;
    case "DWELLING":
      return <Badge icon={Clock} label="DWELLING" tone="cyan" />;
    case "HELD":
      return <Badge icon={PauseCircle} label="HELD" tone="amber" />;
    case "SCHEDULED":
      return <Badge icon={Clock} label="SCHEDULED" tone="slate" />;
    case "COMPLETED":
      return <Badge icon={CheckCircle2} label="COMPLETED" tone="neutral" />;
    case "CANCELLED":
      return <Badge icon={Ban} label="CANCELLED" tone="red" />;
    default:
      return <Badge icon={HelpCircle} label={String(status)} tone="neutral" />;
  }
}

export function TrackCircuitBadge({ status }: { status: TrackCircuitStatus }) {
  switch (status) {
    case "CLEAR":
      return <Badge icon={CheckCircle2} label="CLEAR" tone="green" />;
    case "OCCUPIED":
      return <Badge icon={Activity} label="OCCUPIED" tone="amber" />;
    case "FAILED":
      return <Badge icon={XCircle} label="FAILED" tone="red" />;
    default:
      return <Badge icon={HelpCircle} label={String(status)} tone="neutral" />;
  }
}

export function SolverStatusBadge({ status }: { status: SolverStatus | string }) {
  const norm = status.toUpperCase();
  switch (norm) {
    case "OPTIMAL":
      return <Badge icon={CheckCircle2} label="OPTIMAL" tone="green" />;
    case "FEASIBLE":
      return <Badge icon={AlertTriangle} label="FEASIBLE" tone="cyan" />;
    case "INFEASIBLE":
      return <Badge icon={XCircle} label="INFEASIBLE" tone="red" />;
    default:
      return <Badge icon={HelpCircle} label={norm || "UNKNOWN"} tone="amber" />;
  }
}

export function AgentStepBadge({ status }: { status: string }) {
  const norm = status.toUpperCase();
  switch (norm) {
    case "OK":
    case "PASSED":
    case "COMPLETED":
      return <Badge icon={CheckCircle2} label={norm} tone="green" />;
    case "WARN":
    case "WARNING":
    case "RETRY":
      return <Badge icon={AlertTriangle} label={norm} tone="amber" />;
    case "REJECTED":
    case "FAILED":
    case "ERROR":
      return <Badge icon={XCircle} label={norm} tone="red" />;
    case "SKIPPED":
      return <Badge icon={SkipForward} label={norm} tone="slate" />;
    default:
      return <Badge icon={Radio} label={norm || "IDLE"} tone="neutral" />;
  }
}

export function RecoveryStatusBadge({ status }: { status: RecoveryStatus | string }) {
  switch (status) {
    case "ACTIVE":
      return <Badge icon={AlertTriangle} label="ACTIVE" tone="red" />;
    case "PENDING":
      return <Badge icon={Clock} label="PENDING" tone="amber" />;
    case "MITIGATED":
      return <Badge icon={ShieldAlert} label="MITIGATED" tone="cyan" />;
    case "RESOLVED":
      return <Badge icon={ShieldCheck} label="RESOLVED" tone="green" />;
    default:
      return <Badge icon={HelpCircle} label={String(status)} tone="neutral" />;
  }
}

export function ValidationBadge({ passed }: { passed: boolean }) {
  return passed ? (
    <Badge icon={ShieldCheck} label="PASS" tone="green" />
  ) : (
    <Badge icon={ShieldAlert} label="REJECT" tone="red" />
  );
}

const CATEGORY_META: Record<TrainCategory, { label: string; color: string; bg: string; border: string }> = {
  SHS: { label: "SHS", color: "#7dd3fc", bg: "#102536", border: "#245478" },
  SF: { label: "SF", color: "#4ade80", bg: "#112a1d", border: "#1f4f35" },
  EXP: { label: "EXP", color: "#fbbf24", bg: "#2c210e", border: "#5c4217" },
  PASS: { label: "PASS", color: "#cbd5e1", bg: "#1c2432", border: "#39465a" },
  FRT: { label: "FRT", color: "#f87171", bg: "#2f1417", border: "#5e252c" },
};

export function TrainCategoryTag({ category }: { category: TrainCategory }) {
  const m = CATEGORY_META[category] ?? CATEGORY_META.EXP;
  return (
    <span
      className="inline-flex items-center gap-1 rounded border px-1.5 py-0.5 font-mono text-[10px] font-bold tracking-wider"
      style={{ color: m.color, backgroundColor: m.bg, borderColor: m.border }}
    >
      <Zap className="h-2.5 w-2.5" aria-hidden={true} />
      {m.label}
    </span>
  );
}

export function trainCategoryHex(category: TrainCategory): string {
  switch (category) {
    case "SHS":
      return "#38bdf8";
    case "SF":
      return "#22c55e";
    case "EXP":
      return "#f59e0b";
    case "PASS":
      return "#94a3b8";
    case "FRT":
      return "#ef4444";
    default:
      return "#38bdf8";
  }
}

export function SignalAspectLabel({ aspect }: { aspect: SignalAspect }) {
  const label = aspect.replace("_", " ");
  const tone: Tone =
    aspect === "GREEN"
      ? "green"
      : aspect === "RED"
        ? "red"
        : "amber";
  return (
    <span className="inline-flex items-center gap-2">
      <SignalHeadSvg aspect={aspect} size="sm" />
      <Badge
        icon={aspect === "GREEN" ? CheckCircle2 : aspect === "RED" ? Ban : AlertTriangle}
        label={label}
        tone={tone}
      />
    </span>
  );
}

/** Crisp Indian Railways 4-aspect Colour Light Signal Head SVG (top→bottom: G, Y2, Y1, R). */
export function SignalHeadSvg({
  aspect,
  size = "md",
}: {
  aspect: SignalAspect;
  size?: "sm" | "md";
}) {
  const w = size === "sm" ? 18 : 26;
  const h = size === "sm" ? 42 : 60;
  const greenOn = aspect === "GREEN";
  const topYellowOn = aspect === "DOUBLE_YELLOW";
  const botYellowOn = aspect === "DOUBLE_YELLOW" || aspect === "YELLOW";
  const redOn = aspect === "RED";

  return (
    <svg
      role="img"
      aria-label={`4-aspect signal showing ${aspect.replace("_", " ")}`}
      width={w}
      height={h}
      viewBox="0 0 26 60"
      className="shrink-0"
    >
      {/* Housing */}
      <rect
        x="3"
        y="2"
        width="20"
        height="52"
        rx="10"
        fill="#0b0f14"
        stroke="#475569"
        strokeWidth="1.5"
      />
      {/* Mast */}
      <rect x="11.5" y="54" width="3" height="6" fill="#475569" />
      {/* Aspect 1: Green */}
      <circle
        cx="13"
        cy="12"
        r="4.2"
        fill={greenOn ? "#22c55e" : "#18221d"}
        stroke={greenOn ? "#86efac" : "#2d3748"}
        strokeWidth="1"
      />
      {/* Aspect 2: Upper Yellow */}
      <circle
        cx="13"
        cy="23"
        r="4.2"
        fill={topYellowOn ? "#f59e0b" : "#262015"}
        stroke={topYellowOn ? "#fde68a" : "#2d3748"}
        strokeWidth="1"
      />
      {/* Aspect 3: Lower Yellow */}
      <circle
        cx="13"
        cy="34"
        r="4.2"
        fill={botYellowOn ? "#f59e0b" : "#262015"}
        stroke={botYellowOn ? "#fde68a" : "#2d3748"}
        strokeWidth="1"
      />
      {/* Aspect 4: Red */}
      <circle
        cx="13"
        cy="45"
        r="4.2"
        fill={redOn ? "#ef4444" : "#2a1618"}
        stroke={redOn ? "#fca5a5" : "#2d3748"}
        strokeWidth="1"
      />
    </svg>
  );
}
