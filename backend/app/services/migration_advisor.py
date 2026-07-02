"""
Migration Advisor — Stage 4 of the 4-stage cost optimisation pipeline.

Proactively analyses active deployments and suggests migrations to cheaper
or better-suited Azure resource types.  Runs weekly as a scheduled job.
"""
import logging
from app.config import settings

logger = logging.getLogger(__name__)

# ── Migration rules ──────────────────────────────────────────────────────────
#
# Each rule is:
#  {
#    "condition": callable(deployment_info) -> bool,
#    "current":   str   (current resource label),
#    "suggested": str   (suggested resource label),
#    "reason":    str,
#    "effort":    "low" | "medium" | "high",
#    "saving_fn": callable(deployment_info) -> float (monthly saving USD),
#    "steps":     list[str],
#  }
# ─────────────────────────────────────────────────────────────────────────────

def _http_only_vm(info: dict) -> bool:
    """VM only exposes port 80/443 and has low CPU."""
    ports = set(info.get("open_ports", []))
    cpu = info.get("cpu_avg_7d", 100)
    return bool({80, 443} & ports) and not ({22, 3389, 1433, 5432} & ports) and cpu < 15

def _idle_vm(info: dict) -> bool:
    cpu = info.get("cpu_avg_7d", 100)
    return cpu < 10

def _hot_storage_rarely_accessed(info: dict) -> bool:
    return info.get("storage_tier") == "hot" and info.get("access_days_since_last", 0) > 30

def _oversized_postgres(info: dict) -> bool:
    return info.get("resource_type") == "postgresql" and info.get("cpu_avg_7d", 100) < 5


MIGRATION_RULES: list[dict] = [
    {
        "condition": _http_only_vm,
        "current":   "Virtual Machine (HTTP only)",
        "suggested": "Azure Container App",
        "reason": (
            "Your VM only serves HTTP traffic (ports 80/443) and averages low CPU. "
            "A Container App handles this better, scales to zero, and costs far less."
        ),
        "effort": "low",
        "saving_fn": lambda info: info.get("estimated_monthly_cost", 30) - 5.0,
        "steps": [
            "Containerise your application with a Dockerfile",
            "Push image to Azure Container Registry",
            "Create Azure Container App with the same environment variables",
            "Update DNS to point to the Container App URL",
            "Destroy the old VM after validating traffic",
        ],
    },
    {
        "condition": _idle_vm,
        "current":   "Virtual Machine",
        "suggested": "Downgraded VM SKU",
        "reason": (
            "Your VM has averaged under 10% CPU for 30 days. "
            "Downgrading to a smaller SKU would save money with no impact on performance."
        ),
        "effort": "low",
        "saving_fn": lambda info: info.get("estimated_monthly_cost", 30) * 0.5,
        "steps": [
            "Stop the VM in the Azure portal",
            "Change size to the recommended SKU",
            "Restart the VM and monitor CPU for 24 hours",
        ],
    },
    {
        "condition": _hot_storage_rarely_accessed,
        "current":   "Storage Account (Hot tier)",
        "suggested": "Storage Account (Cool tier)",
        "reason": (
            "Your storage account is on hot tier but hasn't been accessed in 30+ days. "
            "Switching to cool tier reduces storage costs by ~50%."
        ),
        "effort": "low",
        "saving_fn": lambda info: 3.0,
        "steps": [
            "Go to Storage Account → Lifecycle Management",
            "Add a rule to move blobs to cool tier after 30 days of no access",
            "Optionally set archive tier for data older than 90 days",
        ],
    },
    {
        "condition": _oversized_postgres,
        "current":   "Azure PostgreSQL (current SKU)",
        "suggested": "Azure PostgreSQL (smaller SKU)",
        "reason": (
            "Your PostgreSQL server consistently runs below 5% CPU. "
            "Downgrading to a smaller compute tier would reduce cost significantly."
        ),
        "effort": "medium",
        "saving_fn": lambda info: info.get("estimated_monthly_cost", 50) * 0.4,
        "steps": [
            "Take a database backup",
            "Scale down the compute tier in the Azure portal",
            "Monitor query performance for 48 hours",
        ],
    },
]


def analyse_deployment(deployment_info: dict) -> list[dict]:
    """
    Run all migration rules against a deployment and return matching suggestions.

    deployment_info should contain:
        resource_type, open_ports, cpu_avg_7d, estimated_monthly_cost,
        storage_tier, access_days_since_last, etc.

    Returns list of suggestion dicts ready to write to migration_suggestions table.
    """
    suggestions = []
    deployment_id = deployment_info.get("deployment_id")

    for rule in MIGRATION_RULES:
        try:
            if rule["condition"](deployment_info):
                monthly_saving = rule["saving_fn"](deployment_info)
                current_cost = deployment_info.get("estimated_monthly_cost", 30.0)
                suggested_cost = max(current_cost - monthly_saving, 0)

                suggestions.append({
                    "deployment_id":              deployment_id,
                    "current_resource":           rule["current"],
                    "current_cost_monthly":       round(current_cost, 2),
                    "suggested_resource":         rule["suggested"],
                    "suggested_cost_monthly":     round(suggested_cost, 2),
                    "reason":                     rule["reason"],
                    "effort_level":               rule["effort"],
                    "estimated_monthly_saving":   round(monthly_saving, 2),
                    "migration_steps":            rule["steps"],
                    "status":                     "pending",
                })
        except Exception as e:
            logger.debug(f"Rule evaluation error: {e}")

    return suggestions


def analyse_all_active_deployments(db) -> int:
    """
    Fetch all active deployments from DB, run migration analysis,
    and persist new suggestions.  Returns count of new suggestions added.
    """
    from app.models.deployment import Deployment
    from app.models.optimization import MigrationSuggestion

    active = db.query(Deployment).filter(
        Deployment.status == "success"
    ).all()

    total_added = 0
    for dep in active:
        # Build minimal deployment_info from ORM object
        info = {
            "deployment_id":        dep.id,
            "resource_type":        "virtual_machine",   # simplified; extend with actual resource data
            "estimated_monthly_cost": dep.estimated_daily_cost_usd * 30,
            "open_ports":           [],
            "cpu_avg_7d":           100,   # default safe value — real scan comes from cleanup_analyzer
            "storage_tier":         "hot",
            "access_days_since_last": 0,
        }

        suggestions = analyse_deployment(info)
        for s in suggestions:
            # Don't duplicate existing pending suggestions
            exists = db.query(MigrationSuggestion).filter_by(
                deployment_id=dep.id,
                suggested_resource=s["suggested_resource"],
                status="pending",
            ).first()
            if not exists:
                db.add(MigrationSuggestion(**s))
                total_added += 1

    db.commit()
    return total_added
