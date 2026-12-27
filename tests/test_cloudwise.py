"""Unit and API tests for CloudWise (Problem 2)."""

import os
import tempfile
import pytest
from fastapi.testclient import TestClient

# Point SQLite to a temp file before importing app/database
_tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp_db.close()
os.environ["LOCAL_SQLITE_PATH"] = _tmp_db.name
os.environ["DATABASE_URL"] = ""

import config  # noqa: E402
from estimator import instances_required, simulate_elasticity  # noqa: E402
from main import app  # noqa: E402


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def test_health_endpoint(client):
    res = client.get("/health")
    assert res.status_code == 200
    body = res.json()
    assert body["problem"] == 2
    assert "roll_no" in body
    assert "commit" in body


def test_instance_sizing_formula():
    # Medium tier: 200 req/s * 0.70 = 140 effective req/s per instance
    assert instances_required(0, 200) == config.MIN_INSTANCES
    assert instances_required(140, 200) == 1
    assert instances_required(141, 200) == 2
    assert instances_required(280, 200) == 2


def test_elasticity_scale_up_delay_and_sla_breach():
    # Jump from 50 req/s (1 instance) to 500 req/s (needs 4 medium instances) at hour 1
    curve = [50] * 24
    curve[1] = 500
    curve[2] = 500
    sim = simulate_elasticity(curve, capacity_rps=200, hourly_rate=8.0)
    # At hour 1, provisioned stays at 1 due to 1-hr delay -> capacity 200 < 500 -> SLA breach!
    assert 1 in sim["sla_breach_hours"]
    # At hour 2, provisioned catches up to 4 -> capacity 800 >= 500 -> no breach at hour 2
    assert 2 not in sim["sla_breach_hours"]
    assert sim["money_saved_monthly"] > 0


def test_estimate_and_scenario_crud(client):
    payload = {
        "name": "Test Exam Workload",
        "hourly_rps": [50] * 10 + [300] * 4 + [50] * 10,
        "users": 100,
        "storage_gb": 50,
        "transfer_gb": 100,
        "iaas_tier": "medium",
        "ops_team": "small",
        "custom_code_needed": True,
        "compliance_onprem": False,
    }
    est = client.post("/api/estimate", json=payload)
    assert est.status_code == 200
    data = est.json()
    assert len(data["models"]) == 6
    assert data["summary"]["storage_cost"] == 100.0
    assert data["summary"]["transfer_cost"] == 500.0

    # Save scenario
    saved = client.post("/api/scenarios", json=payload)
    assert saved.status_code == 200
    sid = saved.json()["id"]

    # Fetch scenario
    fetched = client.get(f"/api/scenarios/{sid}")
    assert fetched.status_code == 200
    assert fetched.json()["name"] == "Test Exam Workload"

    # Delete scenario
    deleted = client.delete(f"/api/scenarios/{sid}")
    assert deleted.status_code == 200
    assert client.get(f"/api/scenarios/{sid}").status_code == 404
