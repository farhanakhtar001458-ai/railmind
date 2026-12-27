import type {
  AgentRunRecord,
  AgentStrategy,
  AuditResponse,
  CompareScenariosRequest,
  CompareScenariosResponse,
  CreateExperimentRequest,
  DelayAnalyticsResponse,
  DisruptionsResponse,
  DomainEvent,
  ExecuteAgentsResponse,
  HealthResponse,
  InfrastructureResponse,
  InjectDisruptionRequest,
  InjectDisruptionResponse,
  LearningModelRecord,
  NetworkAnalyticsResponse,
  NetworkResponse,
  PassengerAnalytics,
  ResearchExperiment,
  ResearchMetricsResponse,
  ScenarioResult,
  SimulationDetail,
  SimulationSummary,
  Station,
  TrainRLRequest,
  TrainRLResponse,
  TrainState,
} from "@/types/railmind";

const _rawApiBase = (
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1"
).replace(/\/+$/, "");

export const API_BASE_URL = _rawApiBase.endsWith("/api/v1")
  ? _rawApiBase
  : `${_rawApiBase}/api/v1`;

export class ApiError extends Error {
  status: number;
  code: string;
  details: unknown;

  constructor(message: string, status = 0, code = "NETWORK_ERROR", details?: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

async function apiRequest<T>(path: string, init?: RequestInit): Promise<T> {
  const url = `${API_BASE_URL}${path.startsWith("/") ? path : `/${path}`}`;
  const headers = new Headers(init?.headers);
  if (init?.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  let res: Response;
  try {
    res = await fetch(url, {
      ...init,
      headers,
      cache: "no-store",
    });
  } catch (err) {
    const msg = err instanceof Error ? err.message : "Network connection failed";
    throw new ApiError(
      `Unable to reach RailMind backend at ${API_BASE_URL}: ${msg}`,
      0,
      "BACKEND_UNREACHABLE"
    );
  }

  const text = await res.text();
  let json: unknown = null;
  if (text) {
    try {
      json = JSON.parse(text);
    } catch {
      json = null;
    }
  }

  if (!res.ok) {
    let message = `Request failed (${res.status} ${res.statusText})`;
    let code = `HTTP_${res.status}`;
    let details: unknown = json;

    if (json && typeof json === "object") {
      const record = json as Record<string, unknown>;
      if (record.error && typeof record.error === "object") {
        const errObj = record.error as Record<string, unknown>;
        if (typeof errObj.message === "string") message = errObj.message;
        if (typeof errObj.code === "string") code = errObj.code;
        details = errObj.details ?? errObj;
      } else if (typeof record.detail === "string") {
        message = record.detail;
      } else if (Array.isArray(record.detail)) {
        message = record.detail
          .map((item) => {
            if (item && typeof item === "object" && "msg" in item) {
              return String((item as Record<string, unknown>).msg);
            }
            return String(item);
          })
          .join("; ");
      }
    }
    throw new ApiError(message, res.status, code, details);
  }

  return json as T;
}

export const railmindApi = {
  health(): Promise<HealthResponse> {
    return apiRequest<HealthResponse>("/health");
  },

  listSimulations(): Promise<{ simulations: SimulationSummary[] }> {
    return apiRequest<{ simulations: SimulationSummary[] }>("/simulations");
  },

  createSimulation(payload: {
    name: string;
    seed: number;
    step_size_sec: number;
    speed_multiplier: number;
  }): Promise<SimulationDetail> {
    return apiRequest<SimulationDetail>("/simulations", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  getSimulation(simulationId: string): Promise<SimulationDetail> {
    return apiRequest<SimulationDetail>(`/simulations/${encodeURIComponent(simulationId)}`);
  },

  startSimulation(simulationId: string): Promise<SimulationDetail> {
    return apiRequest<SimulationDetail>(
      `/simulations/${encodeURIComponent(simulationId)}/start`,
      { method: "POST" }
    );
  },

  pauseSimulation(simulationId: string): Promise<SimulationDetail> {
    return apiRequest<SimulationDetail>(
      `/simulations/${encodeURIComponent(simulationId)}/pause`,
      { method: "POST" }
    );
  },

  resumeSimulation(simulationId: string): Promise<SimulationDetail> {
    return apiRequest<SimulationDetail>(
      `/simulations/${encodeURIComponent(simulationId)}/resume`,
      { method: "POST" }
    );
  },

  resetSimulation(simulationId: string): Promise<SimulationDetail> {
    return apiRequest<SimulationDetail>(
      `/simulations/${encodeURIComponent(simulationId)}/reset`,
      { method: "POST" }
    );
  },

  stepSimulation(
    simulationId: string,
    steps: number,
    speedMultiplier?: number
  ): Promise<SimulationDetail> {
    return apiRequest<SimulationDetail>(
      `/simulations/${encodeURIComponent(simulationId)}/step`,
      {
        method: "POST",
        body: JSON.stringify(
          speedMultiplier !== undefined
            ? { steps, speed_multiplier: speedMultiplier }
            : { steps }
        ),
      }
    );
  },

  getNetwork(simulationId: string): Promise<NetworkResponse> {
    return apiRequest<NetworkResponse>(
      `/network?simulation_id=${encodeURIComponent(simulationId)}`
    );
  },

  getStations(simulationId: string): Promise<{ stations: Station[] }> {
    return apiRequest<{ stations: Station[] }>(
      `/stations?simulation_id=${encodeURIComponent(simulationId)}`
    );
  },

  getTrains(simulationId: string): Promise<{ trains: TrainState[] }> {
    return apiRequest<{ trains: TrainState[] }>(
      `/trains?simulation_id=${encodeURIComponent(simulationId)}`
    );
  },

  getInfrastructure(simulationId: string): Promise<InfrastructureResponse> {
    return apiRequest<InfrastructureResponse>(
      `/infrastructure?simulation_id=${encodeURIComponent(simulationId)}`
    );
  },

  getDisruptions(simulationId: string): Promise<DisruptionsResponse> {
    return apiRequest<DisruptionsResponse>(
      `/disruptions?simulation_id=${encodeURIComponent(simulationId)}`
    );
  },

  injectDisruption(payload: InjectDisruptionRequest): Promise<InjectDisruptionResponse> {
    return apiRequest<InjectDisruptionResponse>("/disruptions", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  executeAgents(
    simulationId: string,
    payload: {
      disruption_id?: string | null;
      strategy?: AgentStrategy;
      weights?: Record<string, number>;
      auto_execute?: boolean;
    }
  ): Promise<ExecuteAgentsResponse> {
    return apiRequest<ExecuteAgentsResponse>(
      `/simulations/${encodeURIComponent(simulationId)}/execute-agents`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    );
  },

  getAgents(simulationId: string): Promise<{ runs: AgentRunRecord[] }> {
    return apiRequest<{ runs: AgentRunRecord[] }>(
      `/simulations/${encodeURIComponent(simulationId)}/agents`
    );
  },

  getEvents(simulationId: string): Promise<{ events: DomainEvent[] }> {
    return apiRequest<{ events: DomainEvent[] }>(
      `/simulations/${encodeURIComponent(simulationId)}/events`
    );
  },

  getAudit(simulationId: string): Promise<AuditResponse> {
    return apiRequest<AuditResponse>(
      `/simulations/${encodeURIComponent(simulationId)}/audit`
    );
  },

  getScenarios(simulationId: string): Promise<{ scenarios: ScenarioResult[] }> {
    return apiRequest<{ scenarios: ScenarioResult[] }>(
      `/simulations/${encodeURIComponent(simulationId)}/scenarios`
    );
  },

  compareScenarios(
    simulationId: string,
    payload: CompareScenariosRequest
  ): Promise<CompareScenariosResponse> {
    return apiRequest<CompareScenariosResponse>(
      `/simulations/${encodeURIComponent(simulationId)}/compare`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    );
  },

  getExperiments(): Promise<{ experiments: ResearchExperiment[] }> {
    return apiRequest<{ experiments: ResearchExperiment[] }>("/research/experiments");
  },

  createExperiment(
    payload: CreateExperimentRequest
  ): Promise<{ experiment_id: string; scenarios: ScenarioResult[] }> {
    return apiRequest<{ experiment_id: string; scenarios: ScenarioResult[] }>(
      "/research/experiments",
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    );
  },

  getResearchMetrics(): Promise<ResearchMetricsResponse> {
    return apiRequest<ResearchMetricsResponse>("/research/metrics");
  },

  getModels(): Promise<{ models: LearningModelRecord[] }> {
    return apiRequest<{ models: LearningModelRecord[] }>("/research/models");
  },

  trainModel(payload: TrainRLRequest): Promise<TrainRLResponse> {
    return apiRequest<TrainRLResponse>("/research/models/train", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  getNetworkAnalytics(simulationId: string): Promise<NetworkAnalyticsResponse> {
    return apiRequest<NetworkAnalyticsResponse>(
      `/analytics/network?simulation_id=${encodeURIComponent(simulationId)}`
    );
  },

  getPassengerAnalytics(simulationId: string): Promise<PassengerAnalytics> {
    return apiRequest<PassengerAnalytics>(
      `/analytics/passengers?simulation_id=${encodeURIComponent(simulationId)}`
    );
  },

  getDelayAnalytics(simulationId: string): Promise<DelayAnalyticsResponse> {
    return apiRequest<DelayAnalyticsResponse>(
      `/analytics/delays?simulation_id=${encodeURIComponent(simulationId)}`
    );
  },
};
