"""Tests for additive Stitch UI endpoints (search, case detail, sync actions, dashboard feed, standalone Policy Lab)."""

from fastapi.testclient import TestClient
from apps.api.app.main import app


client = TestClient(app)


def test_standalone_policy_lab_all_guardrails():
    # 1. Clean allowed case
    res = client.post("/recovery/policy-lab/simulate", json={
        "payment_amount": 2500.0,
        "amount_ceiling": 10000.0,
        "simulate_bank_outage": False,
        "contact_hour_ist": 14,
        "retry_count": 1,
        "max_retries": 3,
        "last_contact_hours_ago": 5.0,
        "customer_opted_out": False,
        "already_captured": False,
        "case_age_hours": 3.0,
        "proposed_action": "retry",
    })
    assert res.status_code == 200
    data = res.json()
    assert data["evaluation"]["allowed"] is True
    assert data["evaluation"]["final_action"] == "RETRY"
    assert len(data["evaluation"]["passed_rules"]) == 8

    # 2. Ceiling violation -> ESCALATE
    res_hi = client.post("/recovery/policy-lab/simulate", json={
        "payment_amount": 18000.0,
        "amount_ceiling": 10000.0,
        "proposed_action": "retry",
    })
    assert res_hi.status_code == 200
    assert res_hi.json()["evaluation"]["allowed"] is False
    assert "merchant_amount_ceiling" in res_hi.json()["evaluation"]["rule_violations"]
    assert res_hi.json()["evaluation"]["final_action"] == "ESCALATE"

    # 3. Quiet hours -> WAIT on contact action
    res_quiet = client.post("/recovery/policy-lab/simulate", json={
        "contact_hour_ist": 23,
        "proposed_action": "generate_payment_link",
    })
    assert res_quiet.status_code == 200
    assert res_quiet.json()["evaluation"]["allowed"] is False
    assert "night_contact_window" in res_quiet.json()["evaluation"]["rule_violations"]
    assert res_quiet.json()["evaluation"]["final_action"] == "WAIT"

    # 4. Already captured -> STOP
    res_cap = client.post("/recovery/policy-lab/simulate", json={
        "already_captured": True,
        "proposed_action": "retry",
    })
    assert res_cap.status_code == 200
    assert "already_captured" in res_cap.json()["evaluation"]["rule_violations"]
    assert res_cap.json()["evaluation"]["final_action"] == "STOP"


def test_search_detail_dashboard_feed_and_sync_ops():
    # Generate synthetic batch so DB has cases
    sim = client.post("/simulate/batch", json={"total_cases": 5})
    assert sim.status_code == 200

    # Search endpoint
    search_res = client.get("/recovery/cases/search?page=1&limit=5")
    assert search_res.status_code == 200
    payload = search_res.json()
    assert payload["total"] >= 1
    assert len(payload["items"]) >= 1
    first_case_id = payload["items"][0]["id"]
    assert "customer_name" in payload["items"][0]

    # Detail endpoint
    detail_res = client.get(f"/recovery/case/{first_case_id}/detail")
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert detail["case"]["id"] == first_case_id
    assert "customer" in detail and "payment" in detail and "verification" in detail

    # Evaluate synchronously
    eval_res = client.post(f"/recovery/case/{first_case_id}/evaluate")
    assert eval_res.status_code == 200
    assert eval_res.json()["diagnosis"] is not None

    # Dashboard feed
    feed_res = client.get("/analytics/dashboard-feed")
    assert feed_res.status_code == 200
    feed = feed_res.json()
    assert isinstance(feed["performance_series"], list)
    assert isinstance(feed["recent_decisions"], list)
    assert isinstance(feed["recent_cases"], list)

    # 404 on missing case detail
    missing = client.get("/recovery/case/999999/detail")
    assert missing.status_code == 404
