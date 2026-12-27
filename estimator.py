"""
CloudWise Estimation, Elasticity Simulation & Recommendation Engine (Problem 2).

All formulas and rate-card constants are imported from config.py so that
changing a system parameter in config.py immediately updates all calculations.
"""

import math
from typing import Any, Dict, List
from pydantic import BaseModel, Field, field_validator

import config


class WorkloadInput(BaseModel):
    name: str = Field(default="My Workload", min_length=1, max_length=100)
    hourly_rps: List[float] = Field(..., min_length=24, max_length=24)
    users: int = Field(default=100, ge=1)
    storage_gb: float = Field(default=50.0, ge=0.0)
    transfer_gb: float = Field(default=100.0, ge=0.0)
    iaas_tier: str = Field(default="medium")
    ops_team: str = Field(default="small")  # "none", "small", "dedicated"
    custom_code_needed: bool = Field(default=True)
    compliance_onprem: bool = Field(default=False)

    @field_validator("hourly_rps")
    @classmethod
    def validate_rps(cls, values: List[float]) -> List[float]:
        for v in values:
            if v < 0:
                raise ValueError("Hourly requests/sec cannot be negative.")
        return [float(v) for v in values]

    @field_validator("iaas_tier")
    @classmethod
    def validate_tier(cls, value: str) -> str:
        tier = value.lower()
        if tier not in config.IAAS_TIERS:
            raise ValueError(f"iaas_tier must be one of {list(config.IAAS_TIERS.keys())}")
        return tier

    @field_validator("ops_team")
    @classmethod
    def validate_ops(cls, value: str) -> str:
        ops = value.lower()
        if ops not in {"none", "small", "dedicated"}:
            raise ValueError("ops_team must be 'none', 'small', or 'dedicated'")
        return ops


def instances_required(rps: float, capacity_rps: float) -> int:
    """
    Core scaling formula from spec:
    ceiling(req/s / (instance_capacity * TARGET_UTILISATION)), >= MIN_INSTANCES.
    """
    effective_capacity = capacity_rps * config.TARGET_UTILISATION
    needed = math.ceil(rps / effective_capacity) if rps > 0 else 0
    return max(config.MIN_INSTANCES, needed)


def simulate_elasticity(
    hourly_rps: List[float],
    capacity_rps: float,
    hourly_rate: float,
) -> Dict[str, Any]:
    """
    Simulate 24-hour auto-scaling with a 1-hour scale-up delay vs static peak provisioning.
    """
    needed_per_hour = [instances_required(rps, capacity_rps) for rps in hourly_rps]
    peak_instances = max(needed_per_hour)

    provisioned_per_hour: List[int] = []
    delay = config.SCALE_UP_DELAY_HOURS

    for h in range(24):
        target = needed_per_hour[h]
        if h == 0:
            # Initial baseline matches hour 0 demand
            provisioned_per_hour.append(target)
            continue

        prev = provisioned_per_hour[h - 1]
        if target > prev:
            # Scale-up delay: can only step up to what was already needed `delay` hours ago
            delayed_idx = max(0, h - delay)
            delayed_target = needed_per_hour[delayed_idx]
            current = max(prev, min(target, delayed_target))
        else:
            # Scale-down happens immediately
            current = target
        provisioned_per_hour.append(max(config.MIN_INSTANCES, current))

    # Calculate SLA breaches, capacity, and waste
    sla_breach_hours = []
    provisioned_capacity_rps = []
    static_capacity_rps = []

    for h in range(24):
        cap = provisioned_per_hour[h] * capacity_rps
        provisioned_capacity_rps.append(cap)
        static_capacity_rps.append(peak_instances * capacity_rps)
        if hourly_rps[h] > cap:
            sla_breach_hours.append(h)

    total_demand = sum(hourly_rps)
    total_autoscale_cap = sum(provisioned_capacity_rps)
    total_static_cap = sum(static_capacity_rps)

    autoscale_waste_pct = round(
        max(0.0, (1.0 - total_demand / total_autoscale_cap) * 100.0), 1
    ) if total_autoscale_cap > 0 else 0.0

    static_waste_pct = round(
        max(0.0, (1.0 - total_demand / total_static_cap) * 100.0), 1
    ) if total_static_cap > 0 else 0.0

    autoscale_compute_monthly = round(
        sum(provisioned_per_hour) * hourly_rate * config.DAYS_PER_MONTH, 2
    )
    static_compute_monthly = round(
        peak_instances * 24 * hourly_rate * config.DAYS_PER_MONTH, 2
    )
    money_saved_monthly = round(static_compute_monthly - autoscale_compute_monthly, 2)

    return {
        "needed_instances": needed_per_hour,
        "provisioned_instances": provisioned_per_hour,
        "provisioned_capacity_rps": provisioned_capacity_rps,
        "static_capacity_rps": static_capacity_rps,
        "peak_instances": peak_instances,
        "min_instances": min(needed_per_hour),
        "sla_breach_hours": sla_breach_hours,
        "sla_breach_count": len(sla_breach_hours),
        "autoscale_waste_pct": autoscale_waste_pct,
        "static_waste_pct": static_waste_pct,
        "autoscale_compute_monthly": autoscale_compute_monthly,
        "static_compute_monthly": static_compute_monthly,
        "money_saved_monthly": money_saved_monthly,
    }


def _cost_row(
    model_id: str,
    name: str,
    compute: float,
    storage: float,
    transfer: float,
    notes: str,
    sla_breach_count: int = 0,
    waste_pct: float = 0.0,
) -> Dict[str, Any]:
    total = round(compute + storage + transfer, 2)
    return {
        "id": model_id,
        "name": name,
        "compute": round(compute, 2),
        "storage": round(storage, 2),
        "transfer": round(transfer, 2),
        "total": total,
        "sla_breach_count": sla_breach_count,
        "waste_pct": waste_pct,
        "notes": notes,
    }


def estimate_workload(workload: WorkloadInput) -> Dict[str, Any]:
    """Run full cost comparison, elasticity simulation, break-even, and recommendation."""
    storage_cost = round(workload.storage_gb * config.STORAGE_RATE_PER_GB_MONTH, 2)
    transfer_cost = round(workload.transfer_gb * config.TRANSFER_RATE_PER_GB, 2)

    tier_cfg = config.IAAS_TIERS[workload.iaas_tier]

    # 1. IaaS On-Demand (Auto-scaling)
    iaas_sim = simulate_elasticity(
        workload.hourly_rps,
        tier_cfg["capacity_rps"],
        tier_cfg["hourly_rate"],
    )

    # 2. Reserved IaaS (40% off, 720 hrs/mo for peak instances)
    reserved_rate = tier_cfg["hourly_rate"] * (1.0 - config.RESERVED_DISCOUNT)
    reserved_compute = round(
        iaas_sim["peak_instances"] * reserved_rate * config.HOURS_PER_MONTH, 2
    )

    # 3. Mixed Plan (Bonus: Reserved for min baseline + On-Demand for spikes)
    base_instances = iaas_sim["min_instances"]
    mixed_base_compute = base_instances * reserved_rate * config.HOURS_PER_MONTH
    mixed_spike_hours = sum(
        max(0, inst - base_instances) for inst in iaas_sim["provisioned_instances"]
    )
    mixed_spike_compute = mixed_spike_hours * tier_cfg["hourly_rate"] * config.DAYS_PER_MONTH
    mixed_compute = round(mixed_base_compute + mixed_spike_compute, 2)

    # 4. PaaS (150 req/s, ₹6/hr, scales 1 at a time)
    paas_sim = simulate_elasticity(
        workload.hourly_rps,
        config.PAAS_CONFIG["capacity_rps"],
        config.PAAS_CONFIG["hourly_rate"],
    )

    # 5. SaaS (₹150/user/mo, unlimited capacity)
    saas_compute = round(workload.users * config.SAAS_CONFIG["rate_per_user_month"], 2)

    # 6. On-Premises (400 req/s per server, ₹2,40,000 / 36 mo + ₹3,000/mo ops)
    peak_rps = max(workload.hourly_rps)
    onprem_servers = instances_required(peak_rps, config.ON_PREM_CONFIG["capacity_rps"])
    onprem_monthly_capex = config.ON_PREM_CONFIG["capex_total"] / config.ON_PREM_CONFIG["amortize_months"]
    onprem_compute = round(
        onprem_servers * (onprem_monthly_capex + config.ON_PREM_CONFIG["monthly_ops"]), 2
    )

    models = [
        _cost_row(
            "iaas_ondemand",
            f"{tier_cfg['name']} (On-Demand)",
            iaas_sim["autoscale_compute_monthly"],
            storage_cost,
            transfer_cost,
            f"Auto-scales 1..{iaas_sim['peak_instances']} instances ({tier_cfg['capacity_rps']} req/s each)",
            sla_breach_count=iaas_sim["sla_breach_count"],
            waste_pct=iaas_sim["autoscale_waste_pct"],
        ),
        _cost_row(
            "iaas_reserved",
            f"{tier_cfg['name']} (Reserved 40% Off)",
            reserved_compute,
            storage_cost,
            transfer_cost,
            f"{iaas_sim['peak_instances']} reserved instances x 720 hrs/mo",
            sla_breach_count=0,
            waste_pct=iaas_sim["static_waste_pct"],
        ),
        _cost_row(
            "mixed_plan",
            f"Mixed ({tier_cfg['name']} Reserved + On-Demand)",
            mixed_compute,
            storage_cost,
            transfer_cost,
            f"{base_instances} reserved base + on-demand spike scaling",
            sla_breach_count=iaas_sim["sla_breach_count"],
            waste_pct=iaas_sim["autoscale_waste_pct"],
        ),
        _cost_row(
            "paas",
            config.PAAS_CONFIG["name"],
            paas_sim["autoscale_compute_monthly"],
            storage_cost,
            transfer_cost,
            f"Zero server ops; scales 1..{paas_sim['peak_instances']} instances (150 req/s each)",
            sla_breach_count=paas_sim["sla_breach_count"],
            waste_pct=paas_sim["autoscale_waste_pct"],
        ),
        _cost_row(
            "saas",
            config.SAAS_CONFIG["name"],
            saas_compute,
            storage_cost,
            transfer_cost,
            f"{workload.users} users x ₹150/mo (unlimited capacity, zero ops)",
            sla_breach_count=0,
            waste_pct=0.0,
        ),
        _cost_row(
            "on_prem",
            config.ON_PREM_CONFIG["name"],
            onprem_compute,
            storage_cost,
            transfer_cost,
            f"{onprem_servers} physical server(s) x ₹2,40,000 upfront + ₹3,000/mo ops",
            sla_breach_count=0,
            waste_pct=iaas_sim["static_waste_pct"],
        ),
    ]

    # Recommendation Engine
    avg_rps = sum(workload.hourly_rps) / 24.0
    spike_ratio = round(peak_rps / avg_rps, 2) if avg_rps > 0 else 1.0

    # Filter eligible models for recommendation
    eligible = []
    for m in models:
        if m["id"] == "saas" and workload.custom_code_needed:
            continue
        if m["id"] == "on_prem" and not workload.compliance_onprem:
            # On-prem is still shown in table, but cloud is preferred unless strict compliance
            continue
        eligible.append(m)

    if not eligible:
        eligible = models

    # If user has no ops team, prefer PaaS/SaaS over raw IaaS unless IaaS/Mixed is >25% cheaper
    cheapest = min(eligible, key=lambda x: x["total"])
    recommended = cheapest

    reasons = []
    if workload.compliance_onprem:
        onprem_row = next(m for m in models if m["id"] == "on_prem")
        recommended = onprem_row
        reasons.append("Strict on-premises compliance/data-residency requirement selected.")
    elif not workload.custom_code_needed:
        saas_row = next(m for m in models if m["id"] == "saas")
        if saas_row["total"] <= cheapest["total"] * 1.15 or workload.ops_team == "none":
            recommended = saas_row
            reasons.append("No custom code needed; SaaS eliminates infrastructure management with unlimited capacity.")
    else:
        if workload.ops_team == "none":
            paas_row = next(m for m in models if m["id"] == "paas")
            if paas_row["total"] <= cheapest["total"] * 1.25:
                recommended = paas_row
                reasons.append("No dedicated ops team; PaaS avoids OS patching and server management.")

    if not reasons:
        reasons.append(f"Lowest monthly TCO at ₹{recommended['total']:,.2f}/mo.")

    if spike_ratio >= 2.0:
        reasons.append(
            f"Traffic is spiky (peak {peak_rps:.0f} req/s vs avg {avg_rps:.1f} req/s, {spike_ratio}x ratio), "
            f"so elastic scaling saves ₹{iaas_sim['money_saved_monthly']:,.2f}/mo vs static provisioning."
        )
    else:
        reasons.append(
            f"Traffic is relatively steady ({spike_ratio}x peak-to-avg ratio), "
            f"making reserved/base capacity cost-effective."
        )

    # Break-even chart (1 to 36 months): On-Prem upfront CapEx vs Best Cloud
    best_cloud = min(
        [m for m in models if m["id"] != "on_prem"],
        key=lambda x: x["total"],
    )
    onprem_upfront = onprem_servers * config.ON_PREM_CONFIG["capex_total"]
    onprem_monthly_running = (
        onprem_servers * config.ON_PREM_CONFIG["monthly_ops"] + storage_cost + transfer_cost
    )

    breakeven_months = list(range(1, 37))
    breakeven_onprem = [
        round(onprem_upfront + m * onprem_monthly_running, 2) for m in breakeven_months
    ]
    breakeven_cloud = [
        round(m * best_cloud["total"], 2) for m in breakeven_months
    ]
    breakeven_month = next(
        (m for m, op, cl in zip(breakeven_months, breakeven_onprem, breakeven_cloud) if op <= cl),
        None,
    )

    return {
        "workload": workload.model_dump(),
        "summary": {
            "peak_rps": round(peak_rps, 1),
            "avg_rps": round(avg_rps, 1),
            "spike_ratio": spike_ratio,
            "storage_cost": storage_cost,
            "transfer_cost": transfer_cost,
            "recommended_id": recommended["id"],
            "recommended_name": recommended["name"],
            "recommended_total": recommended["total"],
            "reasons": reasons,
        },
        "models": models,
        "elasticity": {
            "iaas": iaas_sim,
            "paas": paas_sim,
        },
        "breakeven": {
            "best_cloud_name": best_cloud["name"],
            "best_cloud_monthly": best_cloud["total"],
            "onprem_servers": onprem_servers,
            "onprem_upfront": onprem_upfront,
            "onprem_monthly_running": round(onprem_monthly_running, 2),
            "months": breakeven_months,
            "onprem_cumulative": breakeven_onprem,
            "cloud_cumulative": breakeven_cloud,
            "breakeven_month": breakeven_month,
        },
    }
