"""
CloudWise FastAPI Application (Problem 2: Service-Model & Cost Advisor).

Stateless REST API + static frontend server.
All state is persisted in PostgreSQL (Supabase/Neon) or local SQLite fallback.
"""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

import config
import database
from estimator import WorkloadInput, estimate_workload

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
STATIC_DIR.mkdir(exist_ok=True)


@asynccontextmanager
async def lifespan(app: FastAPI):
    database.init_db()
    yield


app = FastAPI(
    title="CloudWise — Service-Model & Cost Advisor",
    description="Cloud Hackathon 2026 (Problem 2): Compare IaaS, PaaS, SaaS & On-Prem costs and elasticity.",
    version="1.0.0",
    lifespan=lifespan,
)

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/health")
def health():
    """Required hackathon health check endpoint."""
    return {
        "roll_no": config.ROLL_NO,
        "problem": config.PROBLEM_NUMBER,
        "commit": config.get_short_commit(),
    }


@app.get("/api/config")
def get_system_config():
    """Expose system parameters and rate card from config.py for the UI."""
    return {
        "target_utilisation": config.TARGET_UTILISATION,
        "min_instances": config.MIN_INSTANCES,
        "scale_up_delay_hours": config.SCALE_UP_DELAY_HOURS,
        "days_per_month": config.DAYS_PER_MONTH,
        "hours_per_month": config.HOURS_PER_MONTH,
        "iaas_tiers": config.IAAS_TIERS,
        "reserved_discount": config.RESERVED_DISCOUNT,
        "paas": config.PAAS_CONFIG,
        "saas": config.SAAS_CONFIG,
        "on_prem": config.ON_PREM_CONFIG,
        "storage_rate_per_gb_month": config.STORAGE_RATE_PER_GB_MONTH,
        "transfer_rate_per_gb": config.TRANSFER_RATE_PER_GB,
        "db_backend": database.get_db_backend_name(),
    }


@app.post("/api/estimate")
def api_estimate(workload: WorkloadInput):
    """Calculate monthly costs, 24-hr elasticity simulation, break-even, and recommendation."""
    return estimate_workload(workload)


@app.post("/api/scenarios")
def api_create_scenario(workload: WorkloadInput):
    """Estimate and persist a workload scenario in the database."""
    result = estimate_workload(workload)
    saved = database.save_scenario(
        name=workload.name,
        workload=workload.model_dump(),
        result=result,
    )
    return saved


@app.get("/api/scenarios")
def api_list_scenarios():
    """List all saved scenarios from the database."""
    return {"scenarios": database.list_scenarios()}


@app.get("/api/scenarios/{scenario_id}")
def api_get_scenario(scenario_id: str):
    """Fetch a saved scenario by ID."""
    scenario = database.get_scenario(scenario_id)
    if not scenario:
        raise HTTPException(status_code=404, detail=f"Scenario '{scenario_id}' not found.")
    return scenario


@app.delete("/api/scenarios/{scenario_id}")
def api_delete_scenario(scenario_id: str):
    """Delete a saved scenario by ID."""
    deleted = database.delete_scenario(scenario_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Scenario '{scenario_id}' not found.")
    return {"deleted": True, "id": scenario_id}


@app.get("/")
def serve_index():
    """Serve the single-page CloudWise web application."""
    return FileResponse(str(STATIC_DIR / "index.html"))


@app.get("/scenario/{scenario_id}")
def serve_scenario_page(scenario_id: str):
    """Serve the web app for a shareable /scenario/{id} link."""
    return FileResponse(str(STATIC_DIR / "index.html"))
