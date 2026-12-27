"""FastAPI /api/v1 integration & error-handling tests."""

from __future__ import annotations


def test_health_and_root(api_client):
    r = api_client.get("/api/v1/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["database_ok"] is True
    assert body["llm_mode"] == "offline_deterministic"
    # Verify security headers
    assert r.headers.get("X-Content-Type-Options") == "nosniff"
    assert r.headers.get("X-Frame-Options") == "DENY"
    assert r.headers.get("X-Request-ID")


def test_network_stations_trains_infrastructure(api_client):
    net = api_client.get("/api/v1/network")
    assert net.status_code == 200
    assert len(net.json()["stations"]) >= 15
    assert net.json()["geojson"]["type"] == "FeatureCollection"

    st = api_client.get("/api/v1/stations")
    assert st.status_code == 200
    assert st.json()["count"] >= 15

    tr = api_client.get("/api/v1/trains")
    assert tr.status_code == 200
    assert tr.json()["count"] >= 10

    infra = api_client.get("/api/v1/infrastructure")
    assert infra.status_code == 200
    assert len(infra.json()["block_sections"]) >= 40


def test_invalid_simulation_and_disruption_rejected(api_client):
    assert api_client.get("/api/v1/simulations/nonexistent").status_code == 404
    bad_disr = api_client.post(
        "/api/v1/disruptions",
        json={
            "category": "INFRASTRUCTURE",
            "disruption_type": "TRACK_CIRCUIT_FAILURE",
            "title": "Bad entity",
            "severity": 3,
            "duration_sec": 600,
            "affected_entities": ["INVALID-STATION-999"],
        },
    )
    assert bad_disr.status_code == 422


def test_full_end_to_end_api_lifecycle(api_client):
    sims = api_client.get("/api/v1/simulations").json()["simulations"]
    assert len(sims) >= 1
    sim_id = sims[0]["simulation_id"]

    # Step & Pause/Resume
    assert api_client.post(f"/api/v1/simulations/{sim_id}/start").status_code == 200
    stepped = api_client.post(f"/api/v1/simulations/{sim_id}/step", json={"steps": 4})
    assert stepped.status_code == 200
    assert stepped.json()["sim_time_sec"] == 40.0
    assert api_client.post(f"/api/v1/simulations/{sim_id}/pause").status_code == 200
    assert api_client.post(f"/api/v1/simulations/{sim_id}/resume").status_code == 200

    # Inject preset disruption
    inj = api_client.post(
        "/api/v1/disruptions",
        json={"simulation_id": sim_id, "preset_id": "PRESET-INFRA-MDG-TC-FAIL"},
    )
    assert inj.status_code == 201
    disr_id = inj.json()["disruption"]["id"]

    # Execute 10-agent orchestrator
    ag = api_client.post(
        f"/api/v1/simulations/{sim_id}/execute-agents",
        json={"disruption_id": disr_id, "strategy": "optimized", "auto_execute": True},
    )
    assert ag.status_code == 200
    assert len(ag.json()["steps"]) == 10

    # Verify audit trail persisted
    audit = api_client.get(f"/api/v1/simulations/{sim_id}/audit")
    assert audit.status_code == 200
    assert len(audit.json()["agent_runs"]) >= 1
    assert len(audit.json()["recovery_actions"]) >= 1
    assert len(audit.json()["validations"]) >= 1

    # Compare counterfactual scenarios
    cmp_resp = api_client.post(
        f"/api/v1/simulations/{sim_id}/compare",
        json={"disruption_id": disr_id, "horizon_steps": 10},
    )
    assert cmp_resp.status_code == 200
    strats = {s["strategy"] for s in cmp_resp.json()["scenarios"]}
    assert strats == {"baseline", "conservative", "optimized", "rl"}

    # Check analytics + research metrics
    assert api_client.get(f"/api/v1/analytics/network?simulation_id={sim_id}").status_code == 200
    assert api_client.get(f"/api/v1/analytics/passengers?simulation_id={sim_id}").status_code == 200
    assert api_client.get(f"/api/v1/analytics/delays?simulation_id={sim_id}").status_code == 200
    assert api_client.get("/api/v1/research/experiments").status_code == 200
    assert api_client.get("/api/v1/research/metrics").status_code == 200
