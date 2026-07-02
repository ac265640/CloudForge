"""
Smart Resource Recommender (Feature 1).

Analyses form metadata (workload type, user count, stateless flag) and recommends
the best-fit Azure resource type — VM, Container App, or Azure Functions.

Pricing reference (monthly, approximate):
  Azure Functions (Consumption): ~$0   for < 1M executions/month
  Container App:                 ~$3–15 depending on scale
  Standard_B2ms VM:              ~$60/month
  Standard_B4ms VM:              ~$60/month
"""
from typing import Optional


# ── Static cost estimates (monthly USD) ──────────────────────────────────────
COST_ESTIMATES: dict[str, float] = {
    "azure_functions":    0.5,    # practically free at low scale
    "container_app":      5.0,    # minimal always-on container
    "container_app_job":  1.0,    # only runs when triggered
    "Standard_B1s":       7.3,
    "Standard_B2s":      30.0,
    "Standard_B2ms":     60.0,
    "Standard_B4ms":     60.0,
    "Standard_D2s_v3":   70.0,
}

# ── Decision logic ────────────────────────────────────────────────────────────

def _classify_users(expected_users_bucket: str) -> int:
    """Map the dropdown bucket to a numeric mid-point for comparisons."""
    mapping = {
        "1-10":    5,
        "10-50":  30,
        "50-200": 125,
        "200+":   500,
    }
    return mapping.get(expected_users_bucket, 50)


def recommend_resource_type(
    workload_type: str,
    expected_users_bucket: str,
    stateless: bool,
    requested_resource: str,
    vm_size: Optional[str] = "Standard_B2ms",
) -> dict:
    """
    Core recommendation engine.

    Parameters
    ----------
    workload_type       : "always-on" | "occasional" | "scheduled-batch" | "burst-traffic"
    expected_users_bucket: "1-10" | "10-50" | "50-200" | "200+"
    stateless           : True if workload has no local state
    requested_resource  : what the user originally asked for (e.g. "virtual_machine")
    vm_size             : the VM SKU the user currently has selected

    Returns
    -------
    {
        "recommended_resource":          str,
        "display_name":                  str,
        "reason":                        str,
        "estimated_monthly_cost_current": float,
        "estimated_monthly_cost_suggested": float,
        "saving_percent":                float,
        "show_card":                     bool,   # False if recommendation == request
    }
    """
    users = _classify_users(expected_users_bucket)
    current_cost = COST_ESTIMATES.get(vm_size or "Standard_B2ms", 60.0)

    # ── Decision tree ─────────────────────────────────────────────────────────
    recommended = requested_resource   # default: no change
    reason = ""
    suggested_cost = current_cost

    if workload_type == "scheduled-batch":
        recommended = "container_app_job"
        suggested_cost = COST_ESTIMATES["container_app_job"]
        reason = (
            "Scheduled batch workloads are a perfect fit for Azure Container App Jobs. "
            "They run only when triggered and cost nothing when idle — "
            f"~{int((1 - suggested_cost / current_cost) * 100)}% cheaper than a VM."
        )

    elif workload_type == "occasional" or users < 50:
        if stateless:
            recommended = "azure_functions"
            suggested_cost = COST_ESTIMATES["azure_functions"]
            reason = (
                "Your workload is occasional and stateless — Azure Functions (serverless) "
                "would handle this at near-zero cost vs a VM that runs 24/7. "
                f"Estimated saving: ~{int((1 - suggested_cost / current_cost) * 100)}%."
            )
        else:
            recommended = "container_app"
            suggested_cost = COST_ESTIMATES["container_app"]
            reason = (
                "For low-traffic stateful workloads, Azure Container Apps scale to minimum "
                "replicas and are considerably cheaper than a dedicated VM."
            )

    elif workload_type == "burst-traffic":
        if stateless and users < 200:
            recommended = "container_app"
            suggested_cost = COST_ESTIMATES["container_app"]
            reason = (
                "Burst-traffic stateless workloads scale excellently on Azure Container Apps. "
                "They scale to zero between bursts, saving significant cost vs always-on VMs."
            )

    elif workload_type == "always-on" and users >= 100:
        # VM or Container App are both fine — keep user's choice
        recommended = requested_resource
        reason = ""

    # ── Always-on with low user count — Container App is enough
    elif workload_type == "always-on" and users < 100:
        if stateless:
            recommended = "container_app"
            suggested_cost = COST_ESTIMATES["container_app"]
            reason = (
                "Even for always-on workloads under 100 users, a Container App handles "
                "the load at a fraction of the cost if the workload is stateless."
            )

    # Compute saving percent safely
    saving_pct = round((1 - suggested_cost / max(current_cost, 0.01)) * 100, 1)

    # Map internal key to display name
    display_names = {
        "azure_functions":   "Azure Functions (Serverless)",
        "container_app":     "Azure Container App",
        "container_app_job": "Azure Container App Job",
        "virtual_machine":   "Virtual Machine",
    }
    display_name = display_names.get(recommended, recommended.replace("_", " ").title())

    return {
        "recommended_resource": recommended,
        "display_name": display_name,
        "reason": reason,
        "estimated_monthly_cost_current": round(current_cost, 2),
        "estimated_monthly_cost_suggested": round(suggested_cost, 2),
        "saving_percent": max(saving_pct, 0),
        "show_card": (recommended != requested_resource) and bool(reason),
    }
