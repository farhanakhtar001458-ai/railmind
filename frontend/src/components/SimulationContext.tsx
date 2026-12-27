"use client";

import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { railmindApi } from "@/lib/api";
import type {
  AgentStrategy,
  CompareScenariosRequest,
  CompareScenariosResponse,
  ExecuteAgentsResponse,
  HealthResponse,
  InjectDisruptionRequest,
  InjectDisruptionResponse,
  SimulationDetail,
  SimulationSummary,
} from "@/types/railmind";

interface SimulationContextValue {
  health: HealthResponse | null;
  simulations: SimulationSummary[];
  simulation: SimulationDetail | null;
  activeSimId: string | null;
  loading: boolean;
  error: string | null;
  apiOnline: boolean;
  actionBusy: boolean;
  speedMultiplier: number;
  lastNotice: string | null;
  lastAgentResult: ExecuteAgentsResponse | null;
  lastCompareResult: CompareScenariosResponse | null;
  announcement: string;
  refresh: (silent?: boolean) => Promise<void>;
  selectSimulation: (simulationId: string) => Promise<void>;
  createSimulation: (name?: string, seed?: number) => Promise<SimulationDetail | null>;
  start: () => Promise<void>;
  pause: () => Promise<void>;
  resume: () => Promise<void>;
  step: (steps: number) => Promise<void>;
  reset: () => Promise<void>;
  setSpeedMultiplier: (mult: number) => void;
  injectDisruption: (
    payload: Omit<InjectDisruptionRequest, "simulation_id">
  ) => Promise<InjectDisruptionResponse | null>;
  executeAgents: (payload?: {
    disruption_id?: string | null;
    strategy?: AgentStrategy;
    weights?: Record<string, number>;
    auto_execute?: boolean;
  }) => Promise<ExecuteAgentsResponse | null>;
  compareScenarios: (
    payload: CompareScenariosRequest
  ) => Promise<CompareScenariosResponse | null>;
  clearError: () => void;
  clearNotice: () => void;
}

const SimulationContext = createContext<SimulationContextValue | null>(null);

export function SimulationProvider({ children }: { children: React.ReactNode }) {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [simulations, setSimulations] = useState<SimulationSummary[]>([]);
  const [simulation, setSimulation] = useState<SimulationDetail | null>(null);
  const [activeSimId, setActiveSimId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [apiOnline, setApiOnline] = useState(false);
  const [actionBusy, setActionBusy] = useState(false);
  const [speedMultiplier, setSpeedMultiplier] = useState(1);
  const [lastNotice, setLastNotice] = useState<string | null>(null);
  const [lastAgentResult, setLastAgentResult] = useState<ExecuteAgentsResponse | null>(null);
  const [lastCompareResult, setLastCompareResult] = useState<CompareScenariosResponse | null>(null);
  const [announcement, setAnnouncement] = useState("");
  const bootingRef = useRef(false);
  const activeSimIdRef = useRef<string | null>(null);

  useEffect(() => {
    activeSimIdRef.current = activeSimId;
  }, [activeSimId]);

  const announce = useCallback((msg: string) => {
    setAnnouncement(msg);
  }, []);

  const syncSimulation = useCallback((detail: SimulationDetail) => {
    setSimulation(detail);
    setActiveSimId(detail.simulation_id);
    setSimulations((prev) => {
      const exists = prev.some((s) => s.simulation_id === detail.simulation_id);
      const summary: SimulationSummary = {
        simulation_id: detail.simulation_id,
        name: detail.name,
        status: detail.status,
        seed: detail.seed,
        dataset_version: detail.dataset_version,
        state_version: detail.state_version,
        sim_time_sec: detail.sim_time_sec,
        metrics: detail.metrics,
      };
      if (!exists) return [summary, ...prev];
      return prev.map((s) => (s.simulation_id === detail.simulation_id ? summary : s));
    });
  }, []);

  const boot = useCallback(async () => {
    if (bootingRef.current) return;
    bootingRef.current = true;
    setLoading(true);
    setError(null);
    try {
      const [healthRes, listRes] = await Promise.all([
        railmindApi.health(),
        railmindApi.listSimulations(),
      ]);
      setHealth(healthRes);
      setApiOnline(true);

      let sims = listRes.simulations ?? [];
      let detail: SimulationDetail;
      if (sims.length === 0) {
        detail = await railmindApi.createSimulation({
          name: "Bhopal-Itarsi-Jabalpur Research Run",
          seed: 42,
          step_size_sec: 10,
          speed_multiplier: 1,
        });
        sims = [
          {
            simulation_id: detail.simulation_id,
            name: detail.name,
            status: detail.status,
            seed: detail.seed,
            dataset_version: detail.dataset_version,
            state_version: detail.state_version,
            sim_time_sec: detail.sim_time_sec,
            metrics: detail.metrics,
          },
        ];
      } else {
        detail = await railmindApi.getSimulation(sims[0].simulation_id);
      }

      setSimulations(sims);
      syncSimulation(detail);
      setSpeedMultiplier(detail.speed_multiplier || 1);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to initialize simulation state.";
      setError(msg);
      setApiOnline(false);
    } finally {
      setLoading(false);
      bootingRef.current = false;
    }
  }, [syncSimulation]);

  useEffect(() => {
    let cancelled = false;
    if (bootingRef.current) return;
    bootingRef.current = true;
    Promise.all([railmindApi.health(), railmindApi.listSimulations()])
      .then(async ([healthRes, listRes]) => {
        if (cancelled) return;
        setHealth(healthRes);
        setApiOnline(true);

        let sims = listRes.simulations ?? [];
        let detail: SimulationDetail;
        if (sims.length === 0) {
          detail = await railmindApi.createSimulation({
            name: "Bhopal-Itarsi-Jabalpur Research Run",
            seed: 42,
            step_size_sec: 10,
            speed_multiplier: 1,
          });
          sims = [
            {
              simulation_id: detail.simulation_id,
              name: detail.name,
              status: detail.status,
              seed: detail.seed,
              dataset_version: detail.dataset_version,
              state_version: detail.state_version,
              sim_time_sec: detail.sim_time_sec,
              metrics: detail.metrics,
            },
          ];
        } else {
          detail = await railmindApi.getSimulation(sims[0].simulation_id);
        }
        if (cancelled) return;
        setSimulations(sims);
        syncSimulation(detail);
        setSpeedMultiplier(detail.speed_multiplier || 1);
        setError(null);
      })
      .catch((err) => {
        if (cancelled) return;
        const msg = err instanceof Error ? err.message : "Failed to initialize simulation state.";
        setError(msg);
        setApiOnline(false);
      })
      .finally(() => {
        bootingRef.current = false;
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [syncSimulation]);

  const refresh = useCallback(
    async (silent = false) => {
      const currentId = activeSimIdRef.current;
      if (!currentId) {
        await boot();
        return;
      }
      if (!silent) setError(null);
      try {
        const [healthRes, detail, listRes] = await Promise.all([
          railmindApi.health(),
          railmindApi.getSimulation(currentId),
          railmindApi.listSimulations(),
        ]);
        setHealth(healthRes);
        setApiOnline(true);
        setSimulations(listRes.simulations ?? []);
        syncSimulation(detail);
      } catch (err) {
        if (!silent) {
          setError(err instanceof Error ? err.message : "Failed to refresh simulation.");
          setApiOnline(false);
        }
      }
    },
    [boot, syncSimulation]
  );

  // Gentle live polling only while simulation status === "RUNNING" and tab is visible
  const simStatus = simulation?.status;
  useEffect(() => {
    if (simStatus !== "RUNNING" || !activeSimId) return;
    let cancelled = false;
    const pollMs = Math.max(1200, Math.round(2500 / Math.min(2, Math.max(1, speedMultiplier * 0.4))));

    const tick = async () => {
      if (cancelled || typeof document === "undefined" || document.hidden) return;
      try {
        const detail = await railmindApi.getSimulation(activeSimId);
        if (!cancelled) {
          syncSimulation(detail);
          setApiOnline(true);
        }
      } catch {
        // Keep last valid state during transient poll glitch without fabricating data
      }
    };

    const timer = window.setInterval(() => {
      void tick();
    }, pollMs);

    const onVis = () => {
      if (!document.hidden) void tick();
    };
    document.addEventListener("visibilitychange", onVis);

    return () => {
      cancelled = true;
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", onVis);
    };
  }, [simStatus, activeSimId, speedMultiplier, syncSimulation]);

  const selectSimulation = useCallback(
    async (simulationId: string) => {
      setActionBusy(true);
      setError(null);
      try {
        const detail = await railmindApi.getSimulation(simulationId);
        syncSimulation(detail);
        setSpeedMultiplier(detail.speed_multiplier || 1);
        setLastNotice(`Switched to ${detail.name} (v${detail.state_version})`);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to load simulation.");
      } finally {
        setActionBusy(false);
      }
    },
    [syncSimulation]
  );

  const createSimulation = useCallback(
    async (name = "Bhopal-Itarsi-Jabalpur Research Run", seed = 42) => {
      setActionBusy(true);
      setError(null);
      try {
        const detail = await railmindApi.createSimulation({
          name,
          seed,
          step_size_sec: 10,
          speed_multiplier: speedMultiplier,
        });
        syncSimulation(detail);
        setLastNotice(`Created simulation ${detail.simulation_id} (seed ${seed}).`);
        return detail;
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to create simulation.");
        return null;
      } finally {
        setActionBusy(false);
      }
    },
    [speedMultiplier, syncSimulation]
  );

  const runControl = useCallback(
    async (
      label: string,
      fn: (id: string) => Promise<SimulationDetail>
    ) => {
      const id = activeSimIdRef.current;
      if (!id) return;
      setActionBusy(true);
      setError(null);
      try {
        const detail = await fn(id);
        syncSimulation(detail);
        setLastNotice(`${label} · v${detail.state_version}`);
        announce(`${label}. State version ${detail.state_version}.`);
      } catch (err) {
        const msg = err instanceof Error ? err.message : `${label} failed.`;
        setError(msg);
        announce(`Error: ${msg}`);
      } finally {
        setActionBusy(false);
      }
    },
    [announce, syncSimulation]
  );

  const start = useCallback(
    () => runControl("Simulation started", (id) => railmindApi.startSimulation(id)),
    [runControl]
  );

  const pause = useCallback(
    () => runControl("Simulation paused", (id) => railmindApi.pauseSimulation(id)),
    [runControl]
  );

  const resume = useCallback(
    () => runControl("Simulation resumed", (id) => railmindApi.resumeSimulation(id)),
    [runControl]
  );

  const step = useCallback(
    (steps: number) =>
      runControl(`Stepped +${steps}`, (id) =>
        railmindApi.stepSimulation(id, steps, speedMultiplier)
      ),
    [runControl, speedMultiplier]
  );

  const reset = useCallback(
    () =>
      runControl("Simulation reset", async (id) => {
        const d = await railmindApi.resetSimulation(id);
        setLastAgentResult(null);
        setLastCompareResult(null);
        return d;
      }),
    [runControl]
  );

  const injectDisruption = useCallback(
    async (payload: Omit<InjectDisruptionRequest, "simulation_id">) => {
      const id = activeSimIdRef.current;
      if (!id) return null;
      setActionBusy(true);
      setError(null);
      try {
        const res = await railmindApi.injectDisruption({ ...payload, simulation_id: id });
        syncSimulation(res.simulation);
        setLastNotice(`Injected disruption: ${res.disruption.title} · v${res.simulation.state_version}`);
        announce(`Injected disruption ${res.disruption.title}.`);
        return res;
      } catch (err) {
        const msg = err instanceof Error ? err.message : "Failed to inject disruption.";
        setError(msg);
        return null;
      } finally {
        setActionBusy(false);
      }
    },
    [announce, syncSimulation]
  );

  const executeAgents = useCallback(
    async (payload?: {
      disruption_id?: string | null;
      strategy?: AgentStrategy;
      weights?: Record<string, number>;
      auto_execute?: boolean;
    }) => {
      const id = activeSimIdRef.current;
      if (!id) return null;
      setActionBusy(true);
      setError(null);
      try {
        const res = await railmindApi.executeAgents(id, payload ?? { strategy: "optimized", auto_execute: true });
        setLastAgentResult(res);
        syncSimulation(res.simulation);
        setLastNotice(
          `10-Agent workflow ${res.status} (${Math.round(res.duration_ms)}ms, retries: ${res.retries}) · v${res.simulation.state_version}`
        );
        announce(`Agent workflow ${res.status}.`);
        return res;
      } catch (err) {
        const msg = err instanceof Error ? err.message : "Failed to execute 10-agent workflow.";
        setError(msg);
        return null;
      } finally {
        setActionBusy(false);
      }
    },
    [announce, syncSimulation]
  );

  const compareScenarios = useCallback(
    async (payload: CompareScenariosRequest) => {
      const id = activeSimIdRef.current;
      if (!id) return null;
      setActionBusy(true);
      setError(null);
      try {
        const res = await railmindApi.compareScenarios(id, payload);
        setLastCompareResult(res);
        setLastNotice(
          `Counterfactual comparison complete across ${res.scenarios.length} strategies (base v${res.base_state_version}).`
        );
        announce("Counterfactual comparison completed.");
        return res;
      } catch (err) {
        const msg = err instanceof Error ? err.message : "Failed to compare scenarios.";
        setError(msg);
        return null;
      } finally {
        setActionBusy(false);
      }
    },
    [announce]
  );

  const clearError = useCallback(() => setError(null), []);
  const clearNotice = useCallback(() => setLastNotice(null), []);

  const value = useMemo<SimulationContextValue>(
    () => ({
      health,
      simulations,
      simulation,
      activeSimId,
      loading,
      error,
      apiOnline,
      actionBusy,
      speedMultiplier,
      lastNotice,
      lastAgentResult,
      lastCompareResult,
      announcement,
      refresh,
      selectSimulation,
      createSimulation,
      start,
      pause,
      resume,
      step,
      reset,
      setSpeedMultiplier,
      injectDisruption,
      executeAgents,
      compareScenarios,
      clearError,
      clearNotice,
    }),
    [
      health,
      simulations,
      simulation,
      activeSimId,
      loading,
      error,
      apiOnline,
      actionBusy,
      speedMultiplier,
      lastNotice,
      lastAgentResult,
      lastCompareResult,
      announcement,
      refresh,
      selectSimulation,
      createSimulation,
      start,
      pause,
      resume,
      step,
      reset,
      injectDisruption,
      executeAgents,
      compareScenarios,
      clearError,
      clearNotice,
    ]
  );

  return <SimulationContext.Provider value={value}>{children}</SimulationContext.Provider>;
}

export function useSimulation(): SimulationContextValue {
  const ctx = useContext(SimulationContext);
  if (!ctx) {
    throw new Error("useSimulation must be used inside SimulationProvider");
  }
  return ctx;
}
