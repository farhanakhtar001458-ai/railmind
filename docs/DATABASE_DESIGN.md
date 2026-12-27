# RailMind — Database Design & ER Overview

Engine: **SQLAlchemy 2.1 ORM** supporting **PostgreSQL 16+** (production via `DATABASE_URL=postgresql+psycopg://...`) and **SQLite 3** (zero-setup local fallback `sqlite:///./railmind.db`). Historical simulation records are **append-only** (never overwritten).

```mermaid
erDiagram
    stations ||--o{ platforms : has
    stations ||--o{ junctions : hosts
    stations ||--o{ track_sections : connects
    track_sections ||--o{ block_sections : divided_into
    block_sections ||--o{ track_circuits : monitored_by
    block_sections ||--o{ signals : guarded_by
    junctions ||--o{ points : contains
    train_profiles ||--o{ trains : classifies
    trains ||--o{ train_stops : scheduled_at
    stations ||--o{ train_stops : stop_station
    simulation_runs ||--o{ train_positions : records
    trains ||--o{ train_positions : tracked_in
    simulation_runs ||--o{ simulation_events : emits
    simulation_runs ||--o{ simulation_snapshots : checkpoints
    simulation_runs ||--o{ disruptions : experiences
    simulation_runs ||--o{ agent_runs : executes
    agent_runs ||--o{ agent_logs : logs
    simulation_runs ||--o{ recovery_actions : proposes
    recovery_actions ||--o{ validations : checked_by
    simulation_runs ||--o{ scenarios : evaluates
    scenarios ||--o{ scenario_metrics : measures
    research_experiments ||--o{ scenarios : compares
    learning_models ||--o{ model_evaluations : scored_by
    passenger_profiles ||--o{ passenger_demand : models
```

## All 27 Normalized Relational Tables

1. `stations` — PK `id`, `code` (unique), `name`, `lat`, `lon`, `chainage_km`, `coord_source`, `division`, `is_junction`, `data_origin`
2. `track_sections` — PK `id`, `start_station_id` (FK), `end_station_id` (FK), `length_km`, `direction` (`UP`/`DN`/`BIDI`/`LOOP`), `permitted_speed_kmh`, `capacity`, `is_ghat`, `available`
3. `block_sections` — PK `id`, `track_section_id` (FK), `sequence_no`, `length_km`, `occupied_by_train_id`, `reserved_by_train_id`, `available`
4. `junctions` — PK `id`, `station_id` (FK), `name`, `connected_track_ids_json`, `conflict_pairs_json`, `available`
5. `platforms` — PK `id`, `station_id` (FK), `number`, `length_m`, `compatible_categories_json`, `occupied_by_train_id`, `reserved_by_train_id`, `available`
6. `points` — PK `id`, `junction_id` (FK), `code`, `position` (`NORMAL`/`REVERSE`), `locked`, `available`, `failed`
7. `track_circuits` — PK `id`, `block_section_id` (FK), `status` (`CLEAR`/`OCCUPIED`/`FAILED`), `last_updated_step`
8. `signals` — PK `id`, `block_section_id` (FK), `aspect` (`GREEN`/`DOUBLE_YELLOW`/`YELLOW`/`RED`), `route_permitted`, `fault`
9. `train_profiles` — PK `id`, `category`, `max_speed_kmh`, `accel_ms2`, `decel_ms2`, `length_m`, `passenger_capacity`, `priority_weight`
10. `trains` — PK `id`, `service_code`, `name`, `profile_id` (FK), `direction`, `route_section_ids_json`, `origin_station_id`, `dest_station_id`, `passenger_load`, `data_origin`
11. `train_stops` — PK `id`, `train_id` (FK), `station_id` (FK), `stop_sequence`, `scheduled_arrival_min`, `scheduled_departure_min`, `planned_dwell_min`, `assigned_platform_id`, `connection_group`
12. `train_positions` — PK `id`, `simulation_run_id` (FK), `state_version`, `sim_time_sec`, `train_id` (FK), `section_id`, `block_id`, `position_km`, `speed_kmh`, `accel_ms2`, `delay_min`, `status`
13. `passenger_profiles` — PK `id`, `name`, `value_of_time_weight`, `connection_sensitivity`, `peak_factor`
14. `passenger_demand` — PK `id`, `train_id` (FK), `station_id` (FK), `profile_id` (FK), `boarding_count`, `alighting_count`, `transfer_count`, `connection_train_id`, `connection_window_min`
15. `disruptions` — PK `id`, `simulation_run_id` (FK nullable), `category` (`OPERATIONAL`/`INFRASTRUCTURE`/`EXTERNAL`), `disruption_type`, `severity`, `start_time_sec`, `duration_sec`, `affected_entities_json`, `uncertainty`, `source_type`, `assumptions`, `recovery_status`
16. `simulation_runs` — PK `id`, `name`, `status`, `seed`, `dataset_version`, `state_version`, `sim_time_sec`, `step_size_sec`, `speed_multiplier`, `active_policy_version`, `created_at`
17. `simulation_events` — PK `id`, `simulation_run_id` (FK), `event_type`, `entity_id`, `sim_time_sec`, `state_version`, `source_agent`, `payload_json`, `created_at`
18. `simulation_snapshots` — PK `id`, `simulation_run_id` (FK), `state_version`, `sim_time_sec`, `snapshot_json`, `checksum`, `created_at`
19. `scenarios` — PK `id`, `simulation_run_id` (FK), `experiment_id` (FK nullable), `strategy` (`baseline`/`conservative`/`optimized`/`rl`), `solver_status`, `base_state_version`, `seed`, `result_summary_json`
20. `scenario_metrics` — PK `id`, `scenario_id` (FK), `total_delay_min`, `passenger_weighted_delay`, `missed_connections`, `infra_conflicts`, `platform_utilization_pct`, `recovery_time_min`, `objective_cost`, `improvement_pct`, `runtime_ms`
21. `agent_runs` — PK `id`, `simulation_run_id` (FK), `trigger_event_id`, `state_version`, `status`, `duration_ms`, `retries`, `created_at`
22. `agent_logs` — PK `id`, `agent_run_id` (FK), `agent_name`, `status`, `input_json`, `output_json`, `error_message`, `duration_ms`, `created_at`
23. `recovery_actions` — PK `id`, `simulation_run_id` (FK), `agent_run_id` (FK nullable), `strategy`, `base_state_version`, `action_type`, `payload_json`, `solver_status`, `estimated_cost`, `executed`, `created_at`
24. `validations` — PK `id`, `recovery_action_id` (FK), `passed`, `checks_json`, `rejection_reasons_json`, `validator_version`, `checked_at`
25. `research_experiments` — PK `id`, `name`, `description`, `seed`, `dataset_version`, `disruption_spec_json`, `strategies_json`, `weights_json`, `policy_version`, `status`, `summary_json`, `created_at`
26. `learning_models` — PK `id`, `name`, `algorithm`, `policy_version`, `dataset_version`, `seed`, `hyperparams_json`, `training_episodes`, `is_active`, `artifact_path`, `created_at`
27. `model_evaluations` — PK `id`, `model_id` (FK), `eval_seed`, `eval_episodes`, `mean_reward`, `mean_delay_reduction_pct`, `constraint_violations`, `baseline_comparison_json`, `approved`, `evaluated_at`

All foreign keys, indexes on hot query paths (`simulation_run_id`, `state_version`, `train_id`, `station_id`, `event_type`), UTC timestamps, and `CHECK` constraints (non-negative delays/durations, valid ranges) are enforced.
