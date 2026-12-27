"""
System Parameters & Rate Card Configuration for CloudWise (Problem 2).

All tunable hackathon parameters live in this single file so they are easy
to inspect, explain in a viva, and modify live without touching business logic.
"""

import os
import subprocess
from dotenv import load_dotenv

load_dotenv()

# ---------------------------------------------------------------------------
# Hackathon / Health Metadata
# ---------------------------------------------------------------------------
ROLL_NO = os.getenv("ROLL_NO", "2500320100909")  # Student roll number
PROBLEM_NUMBER = 2


def get_short_commit() -> str:
    """Return the short git commit SHA if available, else 'dev'."""
    env_commit = (
        os.getenv("VERCEL_GIT_COMMIT_SHA")
        or os.getenv("RENDER_GIT_COMMIT")
        or os.getenv("GIT_COMMIT")
    )
    if env_commit:
        return env_commit[:7]
    try:
        sha = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        return sha or "dev"
    except Exception:
        return "dev"


# ---------------------------------------------------------------------------
# Elasticity & Scaling Parameters (from Problem 2 Spec)
# ---------------------------------------------------------------------------
TARGET_UTILISATION = 0.70   # 70% target utilisation per instance
MIN_INSTANCES = 1           # Minimum 1 instance running at every hour
SCALE_UP_DELAY_HOURS = 1    # 1-hour delay when scaling up to handle a spike
DAYS_PER_MONTH = 30         # 30-day billing month
HOURS_PER_MONTH = DAYS_PER_MONTH * 24  # 720 hours/month

# ---------------------------------------------------------------------------
# Rate Card (All prices in INR ₹)
# ---------------------------------------------------------------------------
IAAS_TIERS = {
    "small": {
        "name": "IaaS Small",
        "capacity_rps": 100,   # requests per second per instance
        "hourly_rate": 4.0,    # ₹4/hr
    },
    "medium": {
        "name": "IaaS Medium",
        "capacity_rps": 200,
        "hourly_rate": 8.0,    # ₹8/hr
    },
    "large": {
        "name": "IaaS Large",
        "capacity_rps": 400,
        "hourly_rate": 16.0,   # ₹16/hr
    },
}

RESERVED_DISCOUNT = 0.40       # 40% off on-demand IaaS for 720 hrs/mo commitment

PAAS_CONFIG = {
    "name": "PaaS (Managed App)",
    "capacity_rps": 150,       # requests per second per instance
    "hourly_rate": 6.0,        # ₹6/hr, scales 1 instance at a time
}

SAAS_CONFIG = {
    "name": "SaaS (Per-User)",
    "rate_per_user_month": 150.0,  # ₹150/user/month, unlimited capacity
}

ON_PREM_CONFIG = {
    "name": "On-Premises Server",
    "capacity_rps": 400,           # Equivalent to VM Large (400 req/s)
    "capex_total": 240000.0,       # ₹2,40,000 hardware cost
    "amortize_months": 36,         # Amortised over 36 months = ₹6,666.67/mo
    "monthly_ops": 3000.0,         # ₹3,000/mo electricity, cooling & maintenance
}

STORAGE_RATE_PER_GB_MONTH = 2.0    # ₹2/GB-month
TRANSFER_RATE_PER_GB = 5.0         # ₹5/GB outbound data transfer
