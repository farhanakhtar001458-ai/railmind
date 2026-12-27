"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Activity,
  AlertTriangle,
  BarChart3,
  Bot,
  ChevronLeft,
  ChevronRight,
  Clock,
  Cpu,
  FlaskConical,
  GitBranch,
  Layers,
  LayoutDashboard,
  Map as MapIcon,
  Menu,
  Pause,
  Play,
  RefreshCw,
  RotateCcw,
  ShieldCheck,
  StepForward,
  TrainFront,
  Users,
  Wifi,
  WifiOff,
  X,
} from "lucide-react";
import { useSimulation } from "@/components/SimulationContext";
import { ConfirmDialog } from "@/components/UiPrimitives";
import { formatSimClock } from "@/lib/format";

const NAV_ITEMS = [
  { href: "/", label: "Command Center", icon: LayoutDashboard, group: "Operations" },
  { href: "/digital-twin", label: "Digital Twin", icon: MapIcon, group: "Operations" },
  { href: "/trains", label: "Train Movement", icon: TrainFront, group: "Operations" },
  { href: "/infrastructure", label: "Infrastructure", icon: Layers, group: "Operations" },
  { href: "/disruptions", label: "Disruptions", icon: AlertTriangle, group: "Control" },
  { href: "/agents", label: "Multi-Agent DAG", icon: Bot, group: "Control" },
  { href: "/recovery", label: "Recovery Compare", icon: GitBranch, group: "Control" },
  { href: "/passengers", label: "Passengers", icon: Users, group: "Intelligence" },
  { href: "/research", label: "Research Lab", icon: FlaskConical, group: "Intelligence" },
  { href: "/audit", label: "Safety & Audit", icon: ShieldCheck, group: "Intelligence" },
] as const;

const SPEED_OPTIONS = [0.5, 1, 2, 5, 10] as const;

function NavLinks({
  pathname,
  collapsed = false,
  onNavigate,
}: {
  pathname: string;
  collapsed?: boolean;
  onNavigate?: () => void;
}) {
  const groups = ["Operations", "Control", "Intelligence"] as const;
  return (
    <div className="flex flex-col gap-4 py-2">
      {groups.map((group) => {
        const items = NAV_ITEMS.filter((i) => i.group === group);
        return (
          <div key={group}>
            {!collapsed ? (
              <div className="mb-1.5 px-3 text-[10px] font-semibold tracking-widest text-[#7d899b] uppercase">
                {group}
              </div>
            ) : null}
            <ul className="flex flex-col gap-0.5 px-2">
              {items.map((item) => {
                const Icon = item.icon;
                const active =
                  item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
                return (
                  <li key={item.href}>
                    <Link
                      href={item.href}
                      onClick={onNavigate}
                      aria-current={active ? "page" : undefined}
                      title={collapsed ? item.label : undefined}
                      className={`relative flex items-center gap-2.5 rounded px-2.5 py-2 text-[13px] transition-colors ${
                        active
                          ? "bg-[#1b222e] font-semibold text-[#e6edf3] before:absolute before:inset-y-1 before:left-0 before:w-0.5 before:rounded-r before:bg-[#38bdf8]"
                          : "font-medium text-[#9aa7b8] hover:bg-[#19202b] hover:text-[#e6edf3]"
                      } ${collapsed ? "justify-center px-0" : ""}`}
                    >
                      <Icon
                        className={`h-4 w-4 shrink-0 ${active ? "text-[#38bdf8]" : "text-[#7d899b]"}`}
                        aria-hidden={true}
                      />
                      {!collapsed ? <span className="truncate">{item.label}</span> : null}
                    </Link>
                  </li>
                );
              })}
            </ul>
          </div>
        );
      })}
    </div>
  );
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const {
    health,
    simulation,
    simulations,
    apiOnline,
    actionBusy,
    error,
    lastNotice,
    speedMultiplier,
    announcement,
    refresh,
    selectSimulation,
    start,
    pause,
    resume,
    step,
    reset,
    setSpeedMultiplier,
    clearError,
    clearNotice,
  } = useSimulation();

  const [collapsed, setCollapsed] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [resetOpen, setResetOpen] = useState(false);
  const drawerRef = useRef<HTMLDialogElement | null>(null);

  useEffect(() => {
    const d = drawerRef.current;
    if (!d) return;
    if (mobileMenuOpen && !d.open) {
      d.showModal();
    } else if (!mobileMenuOpen && d.open) {
      d.close();
    }
  }, [mobileMenuOpen]);

  const metrics = simulation?.metrics;
  const simStatus = simulation?.status ?? "PAUSED";
  const activeDisruptions = metrics?.active_disruptions ?? 0;
  const llmMode = health?.llm_mode
    ? health.llm_mode.toUpperCase().replace(/_/g, " ")
    : "OFFLINE DETERMINISTIC";

  return (
    <div className="flex min-h-dvh w-full bg-[#0d1117] text-[#e6edf3]">
      <a href="#main-heading" className="skip-link">
        Skip to main content
      </a>

      {/* Desktop persistent left rail */}
      <aside
        className={`hidden shrink-0 flex-col border-r border-[#252c38] bg-[#10151e] lg:flex ${
          collapsed ? "w-16" : "w-60"
        }`}
      >
        <div className="flex h-14 items-center justify-between border-b border-[#252c38] px-3">
          <Link
            href="/"
            className={`flex items-center gap-2 overflow-hidden ${collapsed ? "mx-auto" : ""}`}
          >
            <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded border border-[#2f3d52] bg-[#16202e]">
              <TrainFront className="h-4 w-4 text-[#38bdf8]" aria-hidden={true} />
            </div>
            {!collapsed ? (
              <div className="min-w-0">
                <div className="truncate text-sm font-bold tracking-tight text-[#e6edf3]">
                  RailMind
                </div>
                <div className="truncate font-mono text-[10px] tracking-wider text-[#9aa7b8]">
                  WCR CTC · BIJ
                </div>
              </div>
            ) : null}
          </Link>
          {!collapsed ? (
            <button
              type="button"
              onClick={() => setCollapsed(true)}
              aria-label="Collapse navigation rail"
              className="rounded p-1 text-[#9aa7b8] hover:bg-[#1b222e] hover:text-[#e6edf3]"
            >
              <ChevronLeft className="h-4 w-4" aria-hidden={true} />
            </button>
          ) : null}
        </div>

        <nav aria-label="Primary navigation" className="flex-1 overflow-y-auto py-2">
          <NavLinks pathname={pathname} collapsed={collapsed} />
        </nav>

        <div className="border-t border-[#252c38] p-2">
          {collapsed ? (
            <button
              type="button"
              onClick={() => setCollapsed(false)}
              aria-label="Expand navigation rail"
              className="flex w-full items-center justify-center rounded p-2 text-[#9aa7b8] hover:bg-[#1b222e] hover:text-[#e6edf3]"
            >
              <ChevronRight className="h-4 w-4" aria-hidden={true} />
            </button>
          ) : (
            <div className="rounded border border-[#252c38] bg-[#141922] px-2.5 py-2 text-[11px] text-[#9aa7b8]">
              <div className="flex items-center gap-1.5 font-semibold text-[#cbd5e1]">
                {apiOnline ? (
                  <>
                    <Wifi className="h-3.5 w-3.5 text-[#4ade80]" aria-hidden={true} />
                    <span>API Connected</span>
                  </>
                ) : (
                  <>
                    <WifiOff className="h-3.5 w-3.5 text-[#f87171]" aria-hidden={true} />
                    <span>API Offline</span>
                  </>
                )}
              </div>
              <div className="mt-1 font-mono text-[10px] text-[#7d899b]">
                {health ? `${health.dataset_version} · ${health.database_dialect}` : "Awaiting /health"}
              </div>
            </div>
          )}
        </div>
      </aside>

      {/* Mobile navigation drawer using native modal <dialog> */}
      <dialog
        ref={drawerRef}
        className="rm-drawer"
        aria-label="Navigation menu"
        onClose={() => setMobileMenuOpen(false)}
        onCancel={(e) => {
          e.preventDefault();
          setMobileMenuOpen(false);
        }}
      >
        <div className="flex h-full flex-col">
          <div className="flex h-14 items-center justify-between border-b border-[#252c38] px-3">
            <div className="flex items-center gap-2">
              <div className="flex h-7 w-7 items-center justify-center rounded border border-[#2f3d52] bg-[#16202e]">
                <TrainFront className="h-4 w-4 text-[#38bdf8]" aria-hidden={true} />
              </div>
              <div>
                <div className="text-sm font-bold text-[#e6edf3]">RailMind</div>
                <div className="font-mono text-[10px] text-[#9aa7b8]">WCR CTC · BIJ</div>
              </div>
            </div>
            <button
              type="button"
              onClick={() => setMobileMenuOpen(false)}
              aria-label="Close navigation menu"
              className="rounded p-1.5 text-[#9aa7b8] hover:bg-[#1b222e] hover:text-[#e6edf3]"
            >
              <X className="h-4 w-4" aria-hidden={true} />
            </button>
          </div>
          <nav aria-label="Mobile navigation" className="flex-1 overflow-y-auto py-2">
            <NavLinks pathname={pathname} onNavigate={() => setMobileMenuOpen(false)} />
          </nav>
          <div className="border-t border-[#252c38] px-3 py-2.5 text-[11px] text-[#9aa7b8]">
            SYNTHETIC RESEARCH SIM · NOT LIVE IR FEED
          </div>
        </div>
      </dialog>

      {/* Main Content Area */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Persistent Top Telemetry Header */}
        <header className="sticky top-0 z-30 border-b border-[#252c38] bg-[#10151e]/95 backdrop-blur">
          <div className="flex min-h-14 flex-wrap items-center justify-between gap-2 px-3 py-2 sm:px-4">
            <div className="flex min-w-0 items-center gap-2">
              <button
                type="button"
                onClick={() => setMobileMenuOpen(true)}
                aria-label="Open navigation menu"
                className="inline-flex h-8 w-8 items-center justify-center rounded border border-[#2f3949] bg-[#141922] text-[#e6edf3] hover:bg-[#1b222e] lg:hidden"
              >
                <Menu className="h-4 w-4" aria-hidden={true} />
              </button>

              <div className="flex min-w-0 flex-wrap items-center gap-2">
                {simulations.length > 1 ? (
                  <label className="sr-only" htmlFor="rm-sim-select">
                    Active simulation
                  </label>
                ) : null}
                {simulations.length > 1 ? (
                  <select
                    id="rm-sim-select"
                    value={simulation?.simulation_id ?? ""}
                    onChange={(e) => void selectSimulation(e.target.value)}
                    disabled={actionBusy}
                    className="max-w-[200px] truncate rounded border border-[#323d4f] bg-[#141922] px-2 py-1 text-xs font-medium text-[#e6edf3]"
                  >
                    {simulations.map((s) => (
                      <option key={s.simulation_id} value={s.simulation_id}>
                        {s.name} (v{s.state_version})
                      </option>
                    ))}
                  </select>
                ) : (
                  <span className="truncate text-xs font-semibold text-[#e6edf3]">
                    {simulation?.name ?? "Bhopal–Itarsi–Jabalpur Corridor"}
                  </span>
                )}

                <span className="inline-flex items-center gap-1 rounded border border-[#594015] bg-[#2c210e] px-2 py-0.5 font-mono text-[10px] font-semibold tracking-wider text-[#fbbf24]">
                  <BarChart3 className="h-3 w-3 shrink-0" aria-hidden={true} />
                  <span>SYNTHETIC RESEARCH SIM · NOT LIVE IR FEED</span>
                </span>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2 text-[11px]">
              <span
                className="inline-flex items-center gap-1 rounded border border-[#252c38] bg-[#141922] px-2 py-1 font-mono tabular-nums text-[#e6edf3]"
                title="Simulation clock"
              >
                <Clock className="h-3.5 w-3.5 text-[#38bdf8]" aria-hidden={true} />
                {simulation ? formatSimClock(simulation.sim_time_sec) : "--:--:--"}
              </span>

              <span
                className="inline-flex items-center gap-1 rounded border border-[#252c38] bg-[#141922] px-2 py-1 font-mono tabular-nums text-[#7dd3fc]"
                title="Authoritative state version"
              >
                <Activity className="h-3.5 w-3.5" aria-hidden={true} />
                v{simulation?.state_version ?? "—"}
              </span>

              <Link
                href="/disruptions"
                className={`inline-flex items-center gap-1 rounded border px-2 py-1 font-mono tabular-nums ${
                  activeDisruptions > 0
                    ? "border-[#612329] bg-[#2f1417] text-[#f87171]"
                    : "border-[#252c38] bg-[#141922] text-[#9aa7b8]"
                }`}
              >
                <AlertTriangle className="h-3.5 w-3.5" aria-hidden={true} />
                <span>{activeDisruptions}</span>
                <span className="hidden sm:inline">disr</span>
              </Link>

              <span className="hidden items-center gap-1 rounded border border-[#303a4b] bg-[#1b222e] px-2 py-1 font-mono text-[10px] font-semibold text-[#cbd5e1] md:inline-flex">
                <Cpu className="h-3 w-3 text-[#9aa7b8]" aria-hidden={true} />
                {llmMode}
              </span>
            </div>
          </div>

          {/* Global Simulation Control Bar */}
          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[#1e2530] bg-[#121720] px-3 py-1.5 sm:px-4">
            <div className="flex flex-wrap items-center gap-1.5">
              {simStatus === "RUNNING" ? (
                <button
                  type="button"
                  disabled={actionBusy || !simulation}
                  onClick={() => void pause()}
                  className="inline-flex items-center gap-1 rounded border border-[#594015] bg-[#2c210e] px-2.5 py-1 text-xs font-semibold text-[#fbbf24] hover:bg-[#3a2b12] disabled:opacity-50"
                >
                  <Pause className="h-3.5 w-3.5" aria-hidden={true} />
                  Pause
                </button>
              ) : simStatus === "PAUSED" ? (
                <button
                  type="button"
                  disabled={actionBusy || !simulation}
                  onClick={() => void resume()}
                  className="inline-flex items-center gap-1 rounded border border-[#1f4f35] bg-[#112a1d] px-2.5 py-1 text-xs font-semibold text-[#4ade80] hover:bg-[#173a27] disabled:opacity-50"
                >
                  <Play className="h-3.5 w-3.5" aria-hidden={true} />
                  Resume
                </button>
              ) : (
                <button
                  type="button"
                  disabled={actionBusy || !simulation}
                  onClick={() => void start()}
                  className="inline-flex items-center gap-1 rounded border border-[#1f4f35] bg-[#112a1d] px-2.5 py-1 text-xs font-semibold text-[#4ade80] hover:bg-[#173a27] disabled:opacity-50"
                >
                  <Play className="h-3.5 w-3.5" aria-hidden={true} />
                  Start
                </button>
              )}

              <button
                type="button"
                disabled={actionBusy || !simulation}
                onClick={() => void step(1)}
                className="inline-flex items-center gap-1 rounded border border-[#303a4b] bg-[#1b222e] px-2.5 py-1 text-xs font-semibold text-[#e6edf3] hover:bg-[#242e3d] disabled:opacity-50"
              >
                <StepForward className="h-3.5 w-3.5 text-[#38bdf8]" aria-hidden={true} />
                Step +1
              </button>

              <button
                type="button"
                disabled={actionBusy || !simulation}
                onClick={() => void step(5)}
                className="inline-flex items-center gap-1 rounded border border-[#303a4b] bg-[#1b222e] px-2.5 py-1 text-xs font-semibold text-[#e6edf3] hover:bg-[#242e3d] disabled:opacity-50"
              >
                <StepForward className="h-3.5 w-3.5 text-[#38bdf8]" aria-hidden={true} />
                Step +5
              </button>

              <button
                type="button"
                disabled={actionBusy || !simulation}
                onClick={() => setResetOpen(true)}
                className="inline-flex items-center gap-1 rounded border border-[#303a4b] bg-[#1b222e] px-2.5 py-1 text-xs font-semibold text-[#cbd5e1] hover:bg-[#2f1417] hover:text-[#fca5a5] disabled:opacity-50"
              >
                <RotateCcw className="h-3.5 w-3.5" aria-hidden={true} />
                Reset
              </button>

              <label
                htmlFor="rm-speed-select"
                className="ms-1 inline-flex items-center gap-1.5 text-[11px] font-medium text-[#9aa7b8]"
              >
                <span>Speed</span>
                <select
                  id="rm-speed-select"
                  value={speedMultiplier}
                  onChange={(e) => setSpeedMultiplier(Number(e.target.value))}
                  className="rounded border border-[#303a4b] bg-[#141922] px-1.5 py-1 font-mono text-xs tabular-nums text-[#e6edf3]"
                >
                  {SPEED_OPTIONS.map((sp) => (
                    <option key={sp} value={sp}>
                      {sp}×
                    </option>
                  ))}
                </select>
              </label>

              <span className="ms-1 hidden items-center gap-1 font-mono text-[11px] text-[#9aa7b8] sm:inline-flex">
                <span
                  className={`inline-block h-2 w-2 rounded-full ${
                    simStatus === "RUNNING"
                      ? "bg-[#22c55e]"
                      : simStatus === "PAUSED"
                        ? "bg-[#f59e0b]"
                        : "bg-[#64748b]"
                  }`}
                  aria-hidden={true}
                />
                {simStatus}
              </span>
            </div>

            <div className="flex items-center gap-2">
              {lastNotice ? (
                <span className="hidden max-w-[280px] truncate rounded border border-[#1f4868] bg-[#102536] px-2 py-0.5 text-[11px] text-[#7dd3fc] xl:inline-flex xl:items-center xl:gap-1.5">
                  <span className="truncate">{lastNotice}</span>
                  <button
                    type="button"
                    onClick={clearNotice}
                    aria-label="Dismiss status notice"
                    className="text-[#9aa7b8] hover:text-white"
                  >
                    <X className="h-3 w-3" aria-hidden={true} />
                  </button>
                </span>
              ) : null}

              <button
                type="button"
                disabled={actionBusy}
                onClick={() => void refresh(false)}
                aria-label="Refresh simulation state"
                className="inline-flex items-center gap-1 rounded border border-[#303a4b] bg-[#141922] px-2 py-1 text-xs font-medium text-[#cbd5e1] hover:bg-[#1b222e] disabled:opacity-50"
              >
                <RefreshCw
                  className={`h-3.5 w-3.5 ${actionBusy ? "animate-spin" : ""}`}
                  aria-hidden={true}
                />
                <span className="hidden sm:inline">Sync</span>
              </button>
            </div>
          </div>

          {error ? (
            <div
              role="alert"
              className="flex flex-wrap items-center justify-between gap-2 border-t border-[#612329] bg-[#2f1417] px-4 py-2 text-xs text-[#fecaca]"
            >
              <span className="flex items-center gap-2">
                <AlertTriangle className="h-4 w-4 shrink-0 text-[#f87171]" aria-hidden={true} />
                <span>{error}</span>
              </span>
              <span className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => void refresh(false)}
                  className="rounded border border-[#7f2d34] bg-[#1b222e] px-2 py-0.5 font-semibold text-[#e6edf3] hover:bg-[#273142]"
                >
                  Retry
                </button>
                <button
                  type="button"
                  onClick={clearError}
                  aria-label="Dismiss error message"
                  className="rounded p-0.5 text-[#fca5a5] hover:text-white"
                >
                  <X className="h-3.5 w-3.5" aria-hidden={true} />
                </button>
              </span>
            </div>
          ) : null}
        </header>

        {/* Main View */}
        <main className="mx-auto w-full max-w-[1600px] flex-1 px-3 py-4 sm:px-4 lg:px-5">
          {children}
        </main>

        {/* Screen reader live region (single centralized polite region) */}
        <div role="status" aria-live="polite" aria-atomic="true" className="sr-only">
          {announcement}
        </div>
      </div>

      <ConfirmDialog
        open={resetOpen}
        title="Reset active simulation?"
        description="Resetting restores the corridor to its initial deterministic seed snapshot (state version increments or resets per backend rules) and clears transient disruption state."
        confirmLabel="Reset Simulation"
        confirmTone="danger"
        onConfirm={() => {
          setResetOpen(false);
          void reset();
        }}
        onCancel={() => setResetOpen(false)}
      />
    </div>
  );
}
