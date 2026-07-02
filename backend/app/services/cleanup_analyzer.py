"""
Cleanup Analyzer — Stage 3 of the 4-stage cost optimisation pipeline.

Scans Azure resources for idle VMs, unused storage accounts, orphaned load balancers,
and unattached public IPs.  Runs daily as a scheduled job.

Requires: azure-mgmt-compute, azure-mgmt-network, azure-mgmt-monitor, azure-mgmt-resource
"""
import logging
from datetime import datetime, timedelta, timezone
from typing import Optional
from app.config import settings

logger = logging.getLogger(__name__)

# ── Thresholds ────────────────────────────────────────────────────────────────
IDLE_CPU_THRESHOLD: float = 5.0     # %
IDLE_DAYS: int = 7
STORAGE_UNUSED_DAYS: int = 30

# ── Approximate monthly costs for common resources ────────────────────────────
COST_TABLE: dict[str, float] = {
    "Standard_B1s": 7.3, "Standard_B2s": 30.0, "Standard_B4ms": 60.0,
    "Standard_D2s_v3": 70.0, "public_ip": 3.0, "storage_lrs": 3.0,
    "load_balancer": 18.0,
}


def _get_credential():
    try:
        from azure.identity import ClientSecretCredential
        if not all([settings.azure_tenant_id, settings.azure_client_id, settings.azure_client_secret]):
            return None
        return ClientSecretCredential(
            tenant_id=settings.azure_tenant_id,
            client_id=settings.azure_client_id,
            client_secret=settings.azure_client_secret,
        )
    except ImportError:
        return None


def _get_vm_cpu_average(
    credential, subscription_id: str, resource_id: str, days: int = 7
) -> Optional[float]:
    """Fetch average CPU utilisation from Azure Monitor for a VM."""
    try:
        from azure.mgmt.monitor import MonitorManagementClient
        monitor = MonitorManagementClient(credential, subscription_id)
        end = datetime.now(timezone.utc)
        start = end - timedelta(days=days)
        metrics = monitor.metrics.list(
            resource_id,
            timespan=f"{start.isoformat()}/{end.isoformat()}",
            interval="P1D",
            metricnames="Percentage CPU",
            aggregation="Average",
        )
        values = []
        for metric in metrics.value:
            for ts in (metric.timeseries or []):
                for dp in (ts.data or []):
                    if dp.average is not None:
                        values.append(dp.average)
        return round(sum(values) / len(values), 2) if values else None
    except Exception as e:
        logger.debug(f"Monitor fetch failed for {resource_id}: {e}")
        return None


def scan_for_cleanup_candidates(
    subscription_id: Optional[str] = None,
) -> list[dict]:
    """
    Scan the Azure subscription and return a list of cleanup candidates.

    Each item:
    {
        "resource_name": str,
        "resource_type": str,
        "azure_resource_id": str,
        "reason": "idle" | "unattached" | "unused",
        "idle_days": int | None,
        "cpu_avg_percent": float | None,
        "estimated_monthly_waste": float,
        "resource_group": str,
    }
    """
    sub_id = subscription_id or settings.azure_subscription_id
    credential = _get_credential()
    candidates: list[dict] = []

    if not credential:
        logger.info("Azure credentials not configured — cleanup scan skipped")
        return candidates

    try:
        from azure.mgmt.compute import ComputeManagementClient
        from azure.mgmt.network import NetworkManagementClient

        compute = ComputeManagementClient(credential, sub_id)
        network = NetworkManagementClient(credential, sub_id)

        # ── 1. Idle VMs ───────────────────────────────────────────────────────
        for vm in compute.virtual_machines.list_all():
            cpu_avg = _get_vm_cpu_average(credential, sub_id, vm.id, IDLE_DAYS)
            if cpu_avg is not None and cpu_avg < IDLE_CPU_THRESHOLD:
                vm_size = vm.hardware_profile.vm_size if vm.hardware_profile else "Standard_B2s"
                monthly_cost = COST_TABLE.get(vm_size, 30.0)
                rg = vm.id.split("/")[4] if vm.id else "unknown"
                candidates.append({
                    "resource_name":           vm.name,
                    "resource_type":           "virtual_machine",
                    "azure_resource_id":       vm.id,
                    "reason":                  "idle",
                    "idle_days":               IDLE_DAYS,
                    "cpu_avg_percent":         cpu_avg,
                    "estimated_monthly_waste": monthly_cost,
                    "resource_group":          rg,
                    "subscription_id":         sub_id,
                })

        # ── 2. Unattached Public IPs ─────────────────────────────────────────
        for pip in network.public_ip_addresses.list_all():
            if pip.ip_configuration is None:
                rg = pip.id.split("/")[4] if pip.id else "unknown"
                candidates.append({
                    "resource_name":           pip.name,
                    "resource_type":           "public_ip",
                    "azure_resource_id":       pip.id,
                    "reason":                  "unattached",
                    "idle_days":               None,
                    "cpu_avg_percent":         None,
                    "estimated_monthly_waste": COST_TABLE["public_ip"],
                    "resource_group":          rg,
                    "subscription_id":         sub_id,
                })

        # ── 3. Load Balancers with zero backend connections ───────────────────
        for lb in network.load_balancers.list_all():
            has_backends = False
            for pool in (lb.backend_address_pools or []):
                if pool.backend_ip_configurations or pool.load_balancer_backend_addresses:
                    has_backends = True
                    break
            if not has_backends:
                rg = lb.id.split("/")[4] if lb.id else "unknown"
                candidates.append({
                    "resource_name":           lb.name,
                    "resource_type":           "load_balancer",
                    "azure_resource_id":       lb.id,
                    "reason":                  "orphaned",
                    "idle_days":               None,
                    "cpu_avg_percent":         None,
                    "estimated_monthly_waste": COST_TABLE["load_balancer"],
                    "resource_group":          rg,
                    "subscription_id":         sub_id,
                })

    except Exception as e:
        logger.error(f"Cleanup scan error: {e}")

    return candidates


def persist_candidates(candidates: list[dict], db) -> int:
    """
    Write new cleanup candidates to the DB, skipping any that already exist
    (matched by resource name + reason).
    Returns count of newly added records.
    """
    from app.models.optimization import CleanupRecommendation

    added = 0
    for c in candidates:
        exists = (
            db.query(CleanupRecommendation)
            .filter_by(resource_name=c["resource_name"], reason=c["reason"], status="pending")
            .first()
        )
        if not exists:
            rec = CleanupRecommendation(**c)
            db.add(rec)
            added += 1
    db.commit()
    return added
