#!/usr/bin/env python3
"""Independent Live Playwright E2E, Responsive & Telemetry Audit for RailMind."""

from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path
from typing import Any

from playwright.sync_api import Page, sync_playwright

BASE_URL = "http://127.0.0.1:3000"
API_BASE_URL = "http://127.0.0.1:8000/api/v1"
REPO_ROOT = Path(__file__).resolve().parent.parent
SCREENSHOT_DIR = REPO_ROOT / "reports" / "screenshots"
RESULTS_JSON = REPO_ROOT / "reports" / "e2e_results.json"

ALL_ROUTES = [
    "/",
    "/digital-twin",
    "/trains",
    "/infrastructure",
    "/disruptions",
    "/agents",
    "/recovery",
    "/passengers",
    "/research",
    "/audit",
]

MOBILE_ROUTES = ["/", "/digital-twin", "/agents", "/recovery"]

# Expected domain markers confirming live backend data rendered on each route
ROUTE_MARKERS: dict[str, list[str]] = {
    "/": ["16", "BPL", "ET", "JBP"],
    "/digital-twin": ["21", "BPL", "ET", "JBP"],
    "/trains": ["12181", "Bhopal"],
    "/infrastructure": ["BLK-"],
    "/disruptions": ["Midghat UP Track-Circuit Failure"],
    "/agents": ["Orchestration Topology"],
    "/recovery": ["Recovery Comparison"],
    "/passengers": ["Passenger"],
    "/research": ["Research"],
    "/audit": ["Explainability & Audit"],
}

EXPECTED_AGENT_NAMES = [
    "network_agent",
    "physics_agent",
    "infrastructure_agent",
    "timetable_agent",
    "passenger_agent",
    "prediction_agent",
    "recovery_agent",
    "verification_agent",
    "execution_agent",
    "research_agent",
]

SOLVER_STATUSES = {"OPTIMAL", "FEASIBLE", "INFEASIBLE", "UNKNOWN"}


def launch_browser(pw):
    """Launch Chromium using Playwright bundle or fallback to system Google Chrome."""
    chrome_path = Path("/usr/bin/google-chrome")
    if chrome_path.exists():
        return pw.chromium.launch(executable_path=str(chrome_path), headless=True)
    return pw.chromium.launch(headless=True)


def wait_for_app_ready(page: Page, timeout_ms: int = 20000) -> None:
    """Wait until initial backend fetch completes and loading notice clears."""
    page.wait_for_load_state("networkidle", timeout=timeout_ms)
    # Give React effects/charts a moment to settle
    page.wait_for_timeout(800)


def check_overflow(page: Page) -> dict[str, Any]:
    """Measure horizontal overflow and locate offending elements if present."""
    return page.evaluate(
        """() => {
            const docW = document.documentElement.scrollWidth;
            const winW = window.innerWidth;
            const offenders = [];
            if (docW > winW + 2) {
                for (const el of document.querySelectorAll('*')) {
                    const rect = el.getBoundingClientRect();
                    if (rect.right > winW + 2 && rect.width > 0 && rect.height > 0) {
                        const style = window.getComputedStyle(el);
                        if (style.position !== 'fixed') {
                            offenders.push({
                                tag: el.tagName.toLowerCase(),
                                cls: (typeof el.className === 'string' ? el.className : '').slice(0, 80),
                                text: (el.innerText || '').trim().slice(0, 40),
                                right: Math.round(rect.right),
                                width: Math.round(rect.width),
                            });
                            if (offenders.length >= 8) break;
                        }
                    }
                }
            }
            return { scrollWidth: docW, innerWidth: winW, overflow: docW > winW + 2, offenders };
        }"""
    )


def get_header_clock_and_version(page: Page) -> tuple[str | None, int | None]:
    """Extract simulation clock HH:MM:SS and state version vN from top telemetry header."""
    header_text = page.locator("header").inner_text()
    clock_match = re.search(r"\b(\d{2}:\d{2}:\d{2})\b", header_text)
    ver_match = re.search(r"\bv(\d+)\b", header_text)
    clock = clock_match.group(1) if clock_match else None
    ver = int(ver_match.group(1)) if ver_match else None
    return clock, ver


def collect_alerts(page: Page) -> list[str]:
    alerts = []
    loc = page.locator('[role="alert"]')
    for i in range(loc.count()):
        txt = loc.nth(i).inner_text().strip()
        if txt:
            alerts.append(txt[:240])
    return alerts


def run_audit() -> dict[str, Any]:
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
    RESULTS_JSON.parent.mkdir(parents=True, exist_ok=True)

    report: dict[str, Any] = {
        "base_url": BASE_URL,
        "api_base_url": API_BASE_URL,
        "desktop_routes": [],
        "interactive_scenario": {},
        "mobile_routes": [],
        "failures": [],
    }

    with sync_playwright() as pw:
        browser = launch_browser(pw)
        try:
            # =================================================================
            # PHASE 1: DESKTOP (1440x900) ALL 10 ROUTES LOAD AUDIT
            # =================================================================
            d_ctx = browser.new_context(viewport={"width": 1440, "height": 900})
            page = d_ctx.new_page()
            page.set_default_timeout(20000)

            cur_console_errors: list[str] = []
            cur_console_warnings: list[str] = []
            cur_page_errors: list[str] = []
            cur_http_errors: list[dict[str, Any]] = []
            cur_req_failed: list[dict[str, str]] = []

            def reset_collectors():
                cur_console_errors.clear()
                cur_console_warnings.clear()
                cur_page_errors.clear()
                cur_http_errors.clear()
                cur_req_failed.clear()

            page.on(
                "console",
                lambda msg: (
                    cur_console_errors.append(msg.text)
                    if msg.type == "error"
                    else cur_console_warnings.append(msg.text)
                    if msg.type == "warning"
                    else None
                ),
            )
            page.on("pageerror", lambda exc: cur_page_errors.append(str(exc)))
            page.on(
                "response",
                lambda resp: (
                    cur_http_errors.append(
                        {"status": resp.status, "url": resp.url, "method": resp.request.method}
                    )
                    if resp.status >= 400
                    else None
                ),
            )
            page.on(
                "requestfailed",
                lambda req: cur_req_failed.append(
                    {"url": req.url, "method": req.method, "failure": req.failure or "unknown"}
                ),
            )

            for route in ALL_ROUTES:
                reset_collectors()
                t0 = time.perf_counter()
                resp = page.goto(f"{BASE_URL}{route}", wait_until="domcontentloaded")
                wait_for_app_ready(page, timeout_ms=25000)
                if route == "/research":
                    # Wait for ML benchmark metrics (~2s uncached GET)
                    page.wait_for_timeout(1200)
                    try:
                        page.wait_for_load_state("networkidle", timeout=15000)
                    except Exception:
                        pass
                load_ms = round((time.perf_counter() - t0) * 1000.0, 1)

                body_text = page.locator("body").inner_text()
                alerts = collect_alerts(page)
                overflow = check_overflow(page)
                markers_checked = {}
                for m in ROUTE_MARKERS.get(route, []):
                    markers_checked[m] = m in body_text

                api_offline = "API Offline" in body_text
                # Record route result
                entry = {
                    "route": route,
                    "http_status": resp.status if resp else None,
                    "load_ms": load_ms,
                    "api_offline": api_offline,
                    "alerts": alerts,
                    "markers": markers_checked,
                    "console_errors": list(cur_console_errors),
                    "console_warnings": list(cur_console_warnings),
                    "page_errors": list(cur_page_errors),
                    "http_errors": list(cur_http_errors),
                    "request_failed": list(cur_req_failed),
                    "overflow": overflow,
                    "body_len": len(body_text),
                }
                report["desktop_routes"].append(entry)

                if resp is None or resp.status >= 400:
                    report["failures"].append(f"Desktop {route}: document HTTP {resp.status if resp else None}")
                if api_offline:
                    report["failures"].append(f"Desktop {route}: displays API Offline")
                if alerts:
                    report["failures"].append(f"Desktop {route}: role=alert present: {alerts}")
                if not all(markers_checked.values()):
                    missing = [k for k, v in markers_checked.items() if not v]
                    report["failures"].append(f"Desktop {route}: missing data markers {missing}")
                if cur_console_errors:
                    report["failures"].append(f"Desktop {route}: {len(cur_console_errors)} console error(s)")
                if cur_page_errors:
                    report["failures"].append(f"Desktop {route}: {len(cur_page_errors)} page error(s)")
                if cur_http_errors:
                    report["failures"].append(f"Desktop {route}: HTTP >=400 responses: {cur_http_errors}")
                if cur_req_failed:
                    report["failures"].append(f"Desktop {route}: failed requests: {cur_req_failed}")
                if overflow["overflow"]:
                    report["failures"].append(
                        f"Desktop {route}: horizontal overflow {overflow['scrollWidth']}px > {overflow['innerWidth']}px"
                    )

                if route == "/":
                    page.screenshot(path=str(SCREENSHOT_DIR / "desktop_home.png"), full_page=True)
                elif route == "/digital-twin":
                    page.screenshot(path=str(SCREENSHOT_DIR / "desktop_digital_twin.png"), full_page=True)
                elif route == "/research":
                    page.screenshot(path=str(SCREENSHOT_DIR / "desktop_research.png"), full_page=True)

            # =================================================================
            # PHASE 2: FULL INTERACTIVE SCENARIO
            # =================================================================
            scenario = report["interactive_scenario"]

            # --- Step 1: Start / Step (+5) on header controls ---
            reset_collectors()
            page.goto(f"{BASE_URL}/", wait_until="domcontentloaded")
            wait_for_app_ready(page)
            clock_before, ver_before = get_header_clock_and_version(page)

            start_btn = page.get_by_role("button", name="Start", exact=True)
            resume_btn = page.get_by_role("button", name="Resume", exact=True)
            clicked_play = None
            if start_btn.count() > 0 and start_btn.first.is_visible():
                start_btn.first.click()
                clicked_play = "Start"
                page.wait_for_timeout(1200)
                wait_for_app_ready(page)
            elif resume_btn.count() > 0 and resume_btn.first.is_visible():
                resume_btn.first.click()
                clicked_play = "Resume"
                page.wait_for_timeout(1200)
                wait_for_app_ready(page)

            step5_btn = page.get_by_role("button", name="Step +5", exact=True)
            step5_btn.click()
            page.wait_for_timeout(1200)
            wait_for_app_ready(page)

            # Pause if running so background polling doesn't race subsequent checks
            pause_btn = page.get_by_role("button", name="Pause", exact=True)
            if pause_btn.count() > 0 and pause_btn.first.is_visible():
                pause_btn.first.click()
                page.wait_for_timeout(800)
                wait_for_app_ready(page)

            clock_after, ver_after = get_header_clock_and_version(page)
            step1_ok = (
                clock_before is not None
                and clock_after is not None
                and clock_after != clock_before
                and ver_before is not None
                and ver_after is not None
                and ver_after > ver_before
            )
            scenario["step1_clock_and_version"] = {
                "clicked_play": clicked_play,
                "clock_before": clock_before,
                "clock_after": clock_after,
                "version_before": ver_before,
                "version_after": ver_after,
                "passed": step1_ok,
                "console_errors": list(cur_console_errors),
                "page_errors": list(cur_page_errors),
                "http_errors": list(cur_http_errors),
            }
            if not step1_ok:
                report["failures"].append(
                    f"Scenario step 1 failed: clock {clock_before}->{clock_after}, v{ver_before}->v{ver_after}"
                )

            # --- Step 2: /disruptions -> Inject PRESET-INFRA-MDG-TC-FAIL ---
            reset_collectors()
            page.goto(f"{BASE_URL}/disruptions", wait_until="domcontentloaded")
            wait_for_app_ready(page)
            preset_card = page.locator("div").filter(has_text="Midghat UP Track-Circuit Failure").filter(
                has=page.get_by_role("button", name="Inject Only")
            ).last
            preset_card.get_by_role("button", name="Inject Only").click()
            page.wait_for_timeout(1500)
            wait_for_app_ready(page)

            disr_body = page.locator("body").inner_text()
            logged_match = re.search(r"Logged Disruptions \((\d+)\)", disr_body)
            logged_count = int(logged_match.group(1)) if logged_match else 0
            # Verify header disruption link count >= 1
            header_disr_text = page.locator('header a[href="/disruptions"]').inner_text()
            disr_in_log = (
                "Midghat UP Track-Circuit Failure" in disr_body
                and "BLK-SEC-BKA-MDG-UP-1" in disr_body
                and logged_count >= 1
            )
            scenario["step2_disruption_inject"] = {
                "preset_id": "PRESET-INFRA-MDG-TC-FAIL",
                "logged_count": logged_count,
                "header_badge": header_disr_text.strip(),
                "has_propagation_panel": "Latest Propagation Summary" in disr_body,
                "passed": disr_in_log,
                "console_errors": list(cur_console_errors),
                "page_errors": list(cur_page_errors),
                "http_errors": list(cur_http_errors),
            }
            if not disr_in_log:
                report["failures"].append("Scenario step 2 failed: Midghat disruption not logged after UI inject")

            # --- Step 3: /agents -> Run 10-Agent Workflow ---
            reset_collectors()
            page.goto(f"{BASE_URL}/agents", wait_until="domcontentloaded")
            wait_for_app_ready(page)
            run_btn = page.get_by_role("button", name="Run 10-Agent Workflow")
            with page.expect_response(
                lambda r: "/execute-agents" in r.url and r.request.method == "POST",
                timeout=30000,
            ) as agent_resp_info:
                run_btn.click()
            agent_resp = agent_resp_info.value
            agent_status = agent_resp.status
            agent_json = agent_resp.json() if agent_status == 200 else {}
            page.wait_for_timeout(1500)
            wait_for_app_ready(page)

            agents_body = page.locator("body").inner_text()
            found_agents = [name for name in EXPECTED_AGENT_NAMES if name in agents_body]
            has_candidate_panel = "Latest Candidate Plan" in agents_body
            val_passed_api = (agent_json.get("validation") or {}).get("passed")
            exe_executed_api = (agent_json.get("execution") or {}).get("executed")
            step3_ok = (
                agent_status == 200
                and len(found_agents) == 10
                and has_candidate_panel
                and val_passed_api is not None
            )
            scenario["step3_agents_workflow"] = {
                "api_status": agent_status,
                "agent_run_id": agent_json.get("agent_run_id"),
                "llm_mode": agent_json.get("llm_mode"),
                "workflow_status": agent_json.get("status"),
                "retries": agent_json.get("retries"),
                "steps_returned": len(agent_json.get("steps", [])),
                "found_agents_in_ui": found_agents,
                "has_candidate_panel": has_candidate_panel,
                "validation_passed": val_passed_api,
                "execution_executed": exe_executed_api,
                "passed": step3_ok,
                "console_errors": list(cur_console_errors),
                "page_errors": list(cur_page_errors),
                "http_errors": list(cur_http_errors),
            }
            page.screenshot(path=str(SCREENSHOT_DIR / "desktop_agents.png"), full_page=True)
            if not step3_ok:
                report["failures"].append(
                    f"Scenario step 3 failed: HTTP {agent_status}, found_agents={len(found_agents)}/10, panel={has_candidate_panel}"
                )

            # --- Step 4: /recovery -> Run Counterfactual Suite ---
            reset_collectors()
            page.goto(f"{BASE_URL}/recovery", wait_until="domcontentloaded")
            wait_for_app_ready(page)
            cmp_btn = page.get_by_role("button", name="Run Counterfactual Suite")
            with page.expect_response(
                lambda r: "/compare" in r.url and r.request.method == "POST",
                timeout=60000,
            ) as cmp_resp_info:
                cmp_btn.click()
            cmp_resp = cmp_resp_info.value
            cmp_status = cmp_resp.status
            cmp_json = cmp_resp.json() if cmp_status == 200 else {}
            page.wait_for_timeout(1500)
            wait_for_app_ready(page)

            recovery_body = page.locator("body").inner_text()
            api_scenarios = cmp_json.get("scenarios", [])
            strategies_summary = [
                {
                    "strategy": s.get("strategy"),
                    "solver_status": s.get("solver_status"),
                    "validation_passed": s.get("validation_passed"),
                    "total_delay_min": (s.get("metrics") or {}).get("total_delay_min"),
                    "objective_cost": (s.get("metrics") or {}).get("objective_cost"),
                    "improvement_pct": (s.get("metrics") or {}).get("improvement_pct"),
                }
                for s in api_scenarios
            ]
            expected_strats = {"baseline", "conservative", "optimized", "rl"}
            returned_strats = {s.get("strategy") for s in api_scenarios}
            all_strats_in_ui = all(st.upper() in recovery_body for st in expected_strats)
            all_honest_statuses = all(
                (s.get("solver_status") or "").upper() in SOLVER_STATUSES for s in api_scenarios
            )
            step4_ok = (
                cmp_status == 200
                and expected_strats.issubset(returned_strats)
                and all_strats_in_ui
                and all_honest_statuses
            )
            scenario["step4_recovery_compare"] = {
                "api_status": cmp_status,
                "experiment_id": cmp_json.get("experiment_id"),
                "base_state_version": cmp_json.get("base_state_version"),
                "strategies": strategies_summary,
                "all_strats_in_ui": all_strats_in_ui,
                "all_honest_statuses": all_honest_statuses,
                "passed": step4_ok,
                "console_errors": list(cur_console_errors),
                "page_errors": list(cur_page_errors),
                "http_errors": list(cur_http_errors),
            }
            page.screenshot(path=str(SCREENSHOT_DIR / "desktop_recovery.png"), full_page=True)
            if not step4_ok:
                report["failures"].append(
                    f"Scenario step 4 failed: HTTP {cmp_status}, strats={returned_strats}, in_ui={all_strats_in_ui}"
                )

            # --- Step 5: Reload /audit -> Verify persisted records survive reload ---
            reset_collectors()
            page.goto(f"{BASE_URL}/audit", wait_until="domcontentloaded")
            wait_for_app_ready(page)
            page.reload(wait_until="domcontentloaded")
            wait_for_app_ready(page)

            audit_body = page.locator("body").inner_text()
            run_match = re.search(r"Agent Execution Runs \((\d+)\)", audit_body)
            act_match = re.search(r"Recovery Plan Ledger \((\d+)\)", audit_body)
            runs_persisted = int(run_match.group(1)) if run_match else 0
            actions_persisted = int(act_match.group(1)) if act_match else 0
            has_matrix = "STATE VERSION MATCH" in audit_body and "BLOCK EXCLUSION" in audit_body
            has_validation_rows = (
                "No safety validations recorded yet" not in audit_body
                and "railmind-safety-v1.0" in audit_body
            )
            step5_ok = runs_persisted >= 1 and actions_persisted >= 1 and has_matrix and has_validation_rows
            scenario["step5_audit_persistence"] = {
                "runs_persisted": runs_persisted,
                "actions_persisted": actions_persisted,
                "has_invariant_matrix": has_matrix,
                "has_validation_rows": has_validation_rows,
                "passed": step5_ok,
                "console_errors": list(cur_console_errors),
                "page_errors": list(cur_page_errors),
                "http_errors": list(cur_http_errors),
            }
            page.screenshot(path=str(SCREENSHOT_DIR / "desktop_audit.png"), full_page=True)
            if not step5_ok:
                report["failures"].append(
                    f"Scenario step 5 failed: runs={runs_persisted}, actions={actions_persisted}, matrix={has_matrix}, vals={has_validation_rows}"
                )

            d_ctx.close()

            # =================================================================
            # PHASE 3: MOBILE (390x844) RESPONSIVE OVERFLOW CHECK
            # =================================================================
            m_ctx = browser.new_context(viewport={"width": 390, "height": 844})
            m_page = m_ctx.new_page()
            m_page.set_default_timeout(20000)

            m_console_errors: list[str] = []
            m_page_errors: list[str] = []
            m_http_errors: list[dict[str, Any]] = []

            m_page.on(
                "console",
                lambda msg: m_console_errors.append(msg.text) if msg.type == "error" else None,
            )
            m_page.on("pageerror", lambda exc: m_page_errors.append(str(exc)))
            m_page.on(
                "response",
                lambda resp: (
                    m_http_errors.append({"status": resp.status, "url": resp.url})
                    if resp.status >= 400
                    else None
                ),
            )

            for route in MOBILE_ROUTES:
                m_console_errors.clear()
                m_page_errors.clear()
                m_http_errors.clear()
                resp = m_page.goto(f"{BASE_URL}{route}", wait_until="domcontentloaded")
                wait_for_app_ready(m_page)
                overflow = check_overflow(m_page)
                entry = {
                    "route": route,
                    "http_status": resp.status if resp else None,
                    "overflow": overflow,
                    "console_errors": list(m_console_errors),
                    "page_errors": list(m_page_errors),
                    "http_errors": list(m_http_errors),
                }
                report["mobile_routes"].append(entry)

                if overflow["overflow"]:
                    report["failures"].append(
                        f"Mobile {route}: horizontal overflow {overflow['scrollWidth']}px > {overflow['innerWidth']}px ({overflow['offenders'][:3]})"
                    )
                if m_console_errors:
                    report["failures"].append(f"Mobile {route}: {len(m_console_errors)} console error(s)")
                if m_page_errors:
                    report["failures"].append(f"Mobile {route}: {len(m_page_errors)} page error(s)")
                if m_http_errors:
                    report["failures"].append(f"Mobile {route}: HTTP >=400: {m_http_errors}")

                if route == "/":
                    m_page.screenshot(path=str(SCREENSHOT_DIR / "mobile_home.png"), full_page=True)
                elif route == "/digital-twin":
                    m_page.screenshot(path=str(SCREENSHOT_DIR / "mobile_digital_twin.png"), full_page=True)

            m_ctx.close()
        finally:
            browser.close()

    RESULTS_JSON.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main() -> int:
    report = run_audit()
    print("=== E2E SUMMARY ===")
    print(f"Desktop routes tested: {len(report['desktop_routes'])}")
    print(f"Mobile routes tested:  {len(report['mobile_routes'])}")
    for k, v in report["interactive_scenario"].items():
        print(f"  {k}: passed={v.get('passed')}")
    print(f"Failures ({len(report['failures'])}):")
    for f in report["failures"]:
        print(f"  - {f}")
    print(f"Saved JSON report to {RESULTS_JSON}")
    print(f"Saved screenshots to {SCREENSHOT_DIR}")
    return 1 if report["failures"] else 0


if __name__ == "__main__":
    sys.exit(main())
