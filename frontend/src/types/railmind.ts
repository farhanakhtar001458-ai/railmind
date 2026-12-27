export type Direction = "UP" | "DN" | "BIDI" | "LOOP";
export type LineType = "MAIN" | "RELIEF" | "LOOP";
export type TrackCircuitStatus = "CLEAR" | "OCCUPIED" | "FAILED";
export type SignalAspect = "GREEN" | "DOUBLE_YELLOW" | "YELLOW" | "RED";
export type PointPosition = "NORMAL" | "REVERSE";
export type TrainCategory = "SHS" | "SF" | "EXP" | "PASS" | "FRT";
export type TrainStatus =
  | "SCHEDULED"
  | "RUNNING"
  | "DWELLING"
  | "HELD"
  | "COMPLETED"
  | "CANCELLED";
export type DisruptionCategory = "OPERATIONAL" | "INFRASTRUCTURE" | "EXTERNAL";
export type RecoveryStatus = "PENDING" | "ACTIVE" | "MITIGATED" | "RESOLVED";
export type SimulationStatus = "CREATED" | "RUNNING" | "PAUSED" | "COMPLETED";
export type SolverStatus = "OPTIMAL" | "FEASIBLE" | "INFEASIBLE" | "UNKNOWN";
export type AgentStrategy = "optimized" | "conservative" | "rl";
export type ScenarioStrategy = "baseline" | AgentStrategy;
export type RecoveryActionType =
  | "HOLD_TRAIN"
  | "RELEASE_TRAIN"
  | "REASSIGN_PLATFORM"
  | "REROUTE_SECTION"
  | "SET_SPEED_ADVISORY"
  | "DEPARTURE_ADJUSTMENT"
  | "NO_OP";

export interface HealthResponse {
  status: string;
  service: string;
  version: string;
  database_ok: boolean;
  database_dialect: string;
  dataset_version: string;
  llm_mode: string;
  disclaimer: string;
}

export interface SimulationMetrics {
  state_version: number;
  sim_time_sec: number;
  sim_time_min: number;
  status: SimulationStatus;
  station_count: number;
  section_count: number;
  block_count: number;
  train_count: number;
  running_trains: number;
  dwelling_trains: number;
  held_trains: number;
  completed_trains: number;
  delayed_trains: number;
  total_delay_min: number;
  avg_delay_min: number;
  passenger_weighted_delay_k_pax_min: number;
  occupied_blocks: number;
  failed_blocks: number;
  occupied_platforms: number;
  total_platforms: number;
  platform_utilization_pct: number;
  active_disruptions: number;
  active_conflicts: number;
  missed_connections: number;
  checksum: string;
}

export interface SimulationSummary {
  simulation_id: string;
  name: string;
  status: SimulationStatus;
  seed: number;
  dataset_version: string;
  state_version: number;
  sim_time_sec: number;
  metrics: SimulationMetrics;
}

export interface Station {
  id: string;
  code: string;
  name: string;
  lat: number;
  lon: number;
  chainage_km: number;
  elevation_m: number;
  coord_source: string;
  division: string;
  is_junction: boolean;
  is_terminal: boolean;
  data_origin: string;
}

export interface TrackSection {
  id: string;
  start_station_id: string;
  end_station_id: string;
  length_km: number;
  direction: Direction;
  line_type: LineType;
  permitted_speed_kmh: number;
  active_speed_cap_kmh: number | null;
  capacity: number;
  is_ghat: boolean;
  electrified: boolean;
  available: boolean;
  gradient_pct: number;
  data_origin: string;
}

export interface BlockSection {
  id: string;
  track_section_id: string;
  sequence_no: number;
  start_offset_km: number;
  end_offset_km: number;
  length_km: number;
  occupied_by_train_id: string | null;
  reserved_by_train_id: string | null;
  available: boolean;
  is_abs: boolean;
}

export interface TrackCircuit {
  id: string;
  block_section_id: string;
  status: TrackCircuitStatus;
  last_updated_sec: number;
  fault_note: string | null;
}

export interface Signal {
  id: string;
  block_section_id: string;
  aspect: SignalAspect;
  route_permitted: boolean;
  fault: boolean;
  note: string;
}

export interface PointSwitch {
  id: string;
  junction_id: string;
  code: string;
  connected_section_ids: string[];
  position: PointPosition;
  locked: boolean;
  available: boolean;
  failed: boolean;
}

export interface Junction {
  id: string;
  station_id: string;
  name: string;
  connected_track_ids: string[];
  conflict_pairs: [string, string][];
  active_routes: string[];
  available: boolean;
}

export interface Platform {
  id: string;
  station_id: string;
  number: number;
  length_m: number;
  compatible_categories: TrainCategory[];
  occupied_by_train_id: string | null;
  reserved_by_train_id: string | null;
  available: boolean;
}

export interface TrainStop {
  stop_sequence: number;
  station_id: string;
  scheduled_arrival_min: number;
  scheduled_departure_min: number;
  planned_dwell_min: number;
  assigned_platform_id: string | null;
  actual_arrival_min: number | null;
  actual_departure_min: number | null;
  dwell_overrun_min: number;
  connection_train_id: string | null;
  connection_window_min: number | null;
}

export interface TrainState {
  id: string;
  service_code: string;
  name: string;
  profile_id: string;
  category: TrainCategory;
  direction: Direction;
  origin_station_id: string;
  dest_station_id: string;
  route_section_ids: string[];
  route_index: number;
  current_section_id: string | null;
  current_block_id: string | null;
  position_km: number;
  speed_ms: number;
  target_speed_ms: number;
  accel_ms2: number;
  max_speed_ms: number;
  braking_ms2: number;
  service_accel_ms2: number;
  length_m: number;
  passenger_capacity: number;
  passenger_load: number;
  status: TrainStatus;
  delay_min: number;
  dwell_remaining_sec: number;
  pending_hold_sec: number;
  current_platform_id: string | null;
  next_stop_index: number;
  scheduled_start_sec: number;
  distance_covered_km: number;
  rerouted: boolean;
  priority_weight: number;
  stops: TrainStop[];
  data_origin: string;
}

export interface Disruption {
  id: string;
  category: DisruptionCategory;
  disruption_type: string;
  title: string;
  severity: number;
  start_time_sec: number;
  duration_sec: number;
  affected_entities: string[];
  speed_cap_kmh: number | null;
  added_delay_min: number;
  uncertainty: number;
  source_type: string;
  assumptions: string;
  recovery_status: RecoveryStatus;
}

export interface DisruptionPreset {
  id: string;
  category: DisruptionCategory;
  disruption_type: string;
  title: string;
  severity: number;
  duration_sec: number;
  affected_entities: string[];
  speed_cap_kmh?: number | null;
  added_delay_min?: number;
  uncertainty?: number;
  assumptions?: string;
}

export interface ConflictRecord {
  id?: string;
  type?: string;
  entity_id?: string;
  train_ids?: string[];
  section_id?: string;
  block_id?: string;
  platform_id?: string;
  station_id?: string;
  severity?: string | number;
  message?: string;
  [key: string]: unknown;
}

export interface MissedConnectionRecord {
  train_id?: string;
  connection_train_id?: string;
  station_id?: string;
  transfer_count?: number;
  delay_min?: number;
  window_min?: number;
  shortfall_min?: number;
  [key: string]: unknown;
}

export interface DelayHistoryPoint {
  sim_time_sec?: number;
  sim_time_min?: number;
  total_delay_min?: number;
  avg_delay_min?: number;
  delayed_trains?: number;
  pax_weighted_delay?: number;
  active_conflicts?: number;
  [key: string]: number | undefined;
}

export interface PassengerByTrainRow {
  train_id: string;
  service_code?: string;
  name?: string;
  category?: string;
  passenger_load: number;
  passenger_capacity?: number;
  load_factor_pct?: number;
  delay_min: number;
  passenger_weighted_delay?: number;
  waiting_time_min?: number;
  [key: string]: unknown;
}

export interface ConnectionRiskRow {
  train_id?: string;
  from_train_id?: string;
  connection_train_id?: string;
  to_train_id?: string;
  station_id?: string;
  transfer_count?: number;
  window_min?: number;
  buffer_min?: number;
  risk_level?: string;
  risk?: string;
  missed?: boolean;
  [key: string]: unknown;
}

export interface PassengerAnalytics {
  total_passengers: number;
  passenger_weighted_delay: number;
  total_waiting_min: number;
  missed_connections: number;
  connection_risks: ConnectionRiskRow[];
  by_train: PassengerByTrainRow[];
}

export interface SimulationDetail {
  simulation_id: string;
  name: string;
  status: SimulationStatus;
  seed: number;
  dataset_version: string;
  state_version: number;
  sim_time_sec: number;
  step_size_sec: number;
  speed_multiplier: number;
  active_policy_version: string;
  data_disclaimer: string;
  metrics: SimulationMetrics;
  passenger_summary?: PassengerAnalytics;
  stations: Station[];
  track_sections: TrackSection[];
  block_sections: BlockSection[];
  track_circuits: TrackCircuit[];
  signals: Signal[];
  junctions: Junction[];
  points: PointSwitch[];
  platforms: Platform[];
  trains: TrainState[];
  disruptions: Disruption[];
  active_conflicts: ConflictRecord[];
  missed_connections: MissedConnectionRecord[];
  total_delay_history: DelayHistoryPoint[];
}

export interface NetworkResponse {
  stations: Station[];
  track_sections: TrackSection[];
  junctions: Junction[];
  geojson: Record<string, unknown>;
  graph_metrics: {
    node_count: number;
    edge_count: number;
    bottlenecks: Array<Record<string, unknown>>;
    components: number;
  };
}

export interface InfrastructureResponse {
  block_sections: BlockSection[];
  track_circuits: TrackCircuit[];
  signals: Signal[];
  platforms: Platform[];
  junctions: Junction[];
  points: PointSwitch[];
  conflicts: ConflictRecord[];
}

export interface DisruptionsResponse {
  disruptions: Disruption[];
  presets: DisruptionPreset[];
}

export interface InjectDisruptionRequest {
  simulation_id: string;
  preset_id?: string;
  category?: DisruptionCategory;
  disruption_type?: string;
  title?: string;
  severity?: number;
  start_time_sec?: number;
  duration_sec?: number;
  affected_entities?: string[];
  speed_cap_kmh?: number | null;
  added_delay_min?: number;
  uncertainty?: number;
  assumptions?: string;
}

export interface InjectDisruptionResponse {
  disruption: Disruption;
  propagation: Record<string, unknown>;
  simulation: SimulationDetail;
}

export interface AtomicRecoveryAction {
  action_id: string;
  action_type: RecoveryActionType;
  train_id: string;
  target_station_id: string | null;
  target_platform_id: string | null;
  target_section_id: string | null;
  old_section_id: string | null;
  hold_sec: number;
  departure_shift_min: number;
  speed_cap_kmh: number | null;
  rationale: string;
}

export interface CandidatePlan {
  plan_id: string;
  strategy: string;
  base_state_version: number;
  solver_status: SolverStatus;
  actions: AtomicRecoveryAction[];
  objective_cost: number;
  estimated_delay_min: number;
  estimated_pax_weighted_delay: number;
  estimated_missed_connections: number;
  estimated_recovery_time_min: number;
  uncertainty: number;
  weights_used: Record<string, number>;
  solver_runtime_ms: number;
  explanation: string;
  proposed_by: string;
}

export interface InvariantCheck {
  code: string;
  name: string;
  passed: boolean;
  message: string;
  entity_id: string | null;
}

export interface ValidationResult {
  plan_id: string;
  passed: boolean;
  validator_version: string;
  checks: InvariantCheck[];
  rejection_reasons: string[];
  checked_state_version: number;
}

export interface ExecutionOutcome {
  plan_id: string;
  executed: boolean;
  base_state_version: number;
  new_state_version: number;
  applied_actions: string[];
  rejected_reason: string | null;
  events_emitted: number;
  summary: string;
}

export interface AgentStepRecord {
  agent_name: string;
  agent_index: number;
  status: string;
  task: string;
  input_summary: Record<string, unknown>;
  output_summary: Record<string, unknown>;
  error_message: string | null;
  duration_ms: number;
  timestamp: string;
}

export interface ExecuteAgentsResponse {
  agent_run_id: string;
  status: string;
  duration_ms: number;
  retries: number;
  steps: AgentStepRecord[];
  candidate_plan: CandidatePlan | null;
  validation: ValidationResult | null;
  execution: ExecutionOutcome | null;
  research_summary: Record<string, unknown>;
  predictions: Record<string, unknown>;
  simulation: SimulationDetail;
}

export interface AgentRunRecord {
  id: string;
  simulation_run_id?: string;
  state_version?: number;
  trigger_event_id?: string | null;
  status: string;
  duration_ms: number;
  retries: number;
  steps: AgentStepRecord[];
  created_at: string;
}

export interface DomainEvent {
  event_id: string;
  event_type: string;
  simulation_id: string;
  entity_id: string;
  timestamp: string;
  sim_time_sec: number;
  state_version: number;
  payload: Record<string, unknown>;
  source_agent: string;
}

export interface AuditRecoveryAction {
  id: string;
  agent_run_id: string | null;
  strategy: string;
  base_state_version: number;
  action_type: string;
  solver_status: string;
  estimated_cost: number;
  executed: boolean;
  payload: Record<string, unknown>;
  created_at: string;
}

export interface AuditValidationRecord {
  id: string;
  recovery_action_id: string;
  passed: boolean;
  checks: InvariantCheck[];
  rejection_reasons: string[];
  validator_version: string;
  checked_at: string;
}

export interface AuditResponse {
  agent_runs: AgentRunRecord[];
  recovery_actions: AuditRecoveryAction[];
  validations: AuditValidationRecord[];
}

export interface ScenarioMetrics {
  total_delay_min: number;
  passenger_weighted_delay: number;
  missed_connections: number;
  infra_conflicts: number;
  platform_utilization_pct: number;
  recovery_time_min: number;
  objective_cost: number;
  improvement_pct: number | null;
  runtime_ms: number;
}

export interface ScenarioResult {
  strategy: string;
  solver_status: SolverStatus;
  base_state_version: number;
  validation_passed: boolean;
  actions_count: number;
  actions_applied: number;
  explanation: string;
  uncertainty: number;
  metrics: ScenarioMetrics;
}

export interface CompareScenariosRequest {
  disruption_id?: string | null;
  horizon_steps?: number;
  strategies?: ScenarioStrategy[];
  weights?: Record<string, number>;
  seed?: number | null;
  save_as_experiment?: boolean;
  experiment_name?: string;
}

export interface CompareScenariosResponse {
  experiment_id: string | null;
  base_state_version: number;
  seed: number;
  baseline_cost: number;
  horizon_steps: number;
  scenarios: ScenarioResult[];
}

export interface ResearchExperiment {
  id: string;
  name: string;
  description: string;
  seed: number;
  dataset_version: string;
  disruption_spec: Record<string, unknown>;
  strategies: string[];
  weights: Record<string, number>;
  policy_version: string;
  status: string;
  summary: Record<string, unknown>;
  created_at: string;
}

export interface PredictionBenchmarkModel {
  model_name?: string;
  name?: string;
  mae?: number;
  rmse?: number;
  r2?: number;
  mae_min?: number;
  rmse_min?: number;
  r2_score?: number;
  [key: string]: unknown;
}

export interface ResearchMetricsResponse {
  prediction_benchmark: Record<string, unknown>;
  summary: Record<string, unknown>;
}

export interface ModelEvaluationItem {
  eval_seed: number;
  eval_episodes: number;
  mean_reward: number;
  mean_delay_reduction_pct: number | null;
  constraint_violations: number;
  baseline_comparison: Record<string, unknown>;
  approved: boolean;
  evaluated_at: string;
}

export interface LearningModelRecord {
  id: string;
  name: string;
  algorithm: string;
  policy_version: string;
  dataset_version: string;
  seed: number;
  hyperparams: Record<string, unknown>;
  training_episodes: number;
  is_active: boolean;
  artifact_path: string;
  created_at: string;
  evaluations: ModelEvaluationItem[];
}

export interface TrainRLRequest {
  name: string;
  seed: number;
  eval_seed: number;
  episodes: number;
  eval_episodes: number;
  learning_rate: number;
}

export interface TrainRLResponse {
  model: LearningModelRecord;
  evaluation: ModelEvaluationItem;
}

export interface NetworkAnalyticsResponse {
  bottlenecks: Array<Record<string, unknown>>;
  utilization: Record<string, unknown>;
  section_stats: Array<Record<string, unknown>>;
}

export interface DelayAnalyticsResponse {
  delay_history: DelayHistoryPoint[];
  by_train: Array<Record<string, unknown>>;
  by_category: Array<Record<string, unknown>>;
  predictions: Record<string, unknown>;
}

export interface CreateExperimentRequest {
  name: string;
  description?: string;
  simulation_id?: string;
  seed: number;
  preset_disruption_id?: string | null;
  horizon_steps: number;
  strategies: ScenarioStrategy[];
  weights: Record<string, number>;
}
