"""
Resource Group Analyzer (Feature 3).

Scans an existing Azure Resource Group and:
 - Lists all VMs, their NICs, NSG rules, and open ports
 - Infers what each VM is used for based on port patterns
 - Fetches CPU/memory metrics from Azure Monitor
 - Returns a visual resource map for the frontend

Falls back gracefully when Azure SDK is not configured.
"""
import logging
from typing import Optional
from app.config import settings

logger = logging.getLogger(__name__)

# ── Port → purpose mapping ────────────────────────────────────────────────────
PORT_INFERENCE_MAP: dict[int, str] = {
    22:    "SSH / Linux Admin",
    3389:  "RDP / Windows Admin",
    80:    "HTTP Web Server",
    443:   "HTTPS Web Server",
    1433:  "SQL Server",
    3306:  "MySQL",
    5432:  "PostgreSQL",
    6379:  "Redis Cache",
    27017: "MongoDB",
    8080:  "App Server / API",
    8443:  "HTTPS App Server",
    9200:  "Elasticsearch",
    5601:  "Kibana",
    2181:  "Zookeeper / Kafka",
    9092:  "Apache Kafka",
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


def _infer_purpose(open_ports: list[int]) -> str:
    """Map a list of open ports to a human-readable inferred purpose string."""
    purposes = [PORT_INFERENCE_MAP[p] for p in open_ports if p in PORT_INFERENCE_MAP]
    if not purposes:
        return "Unknown / Custom service"
    return ", ".join(purposes)


def _get_nsg_open_ports(nsg, resource_group_name: str, subscription_id: str, credential) -> list[int]:
    """Extract all allowed inbound destination ports from an NSG."""
    open_ports: list[int] = []
    try:
        for rule in (nsg.security_rules or []):
            if (
                rule.direction == "Inbound"
                and rule.access == "Allow"
                and rule.destination_port_range
            ):
                port_range = rule.destination_port_range
                if port_range == "*":
                    continue
                if "-" in port_range:
                    start, end = port_range.split("-")
                    open_ports.extend(range(int(start), int(end) + 1))
                else:
                    try:
                        open_ports.append(int(port_range))
                    except ValueError:
                        pass
    except Exception as e:
        logger.debug(f"NSG parsing error: {e}")
    return list(set(open_ports))


def _get_vm_metrics(credential, subscription_id: str, vm_id: str) -> dict:
    """Fetch 7-day average CPU and memory from Azure Monitor."""
    from datetime import datetime, timedelta, timezone
    try:
        from azure.mgmt.monitor import MonitorManagementClient
        monitor = MonitorManagementClient(credential, subscription_id)
        end = datetime.now(timezone.utc)
        start = end - timedelta(days=7)
        timespan = f"{start.isoformat()}/{end.isoformat()}"

        def _avg(metric_name: str) -> Optional[float]:
            try:
                result = monitor.metrics.list(
                    vm_id, timespan=timespan, interval="P1D",
                    metricnames=metric_name, aggregation="Average",
                )
                vals = [dp.average for m in result.value for ts in (m.timeseries or [])
                        for dp in (ts.data or []) if dp.average is not None]
                return round(sum(vals) / len(vals), 1) if vals else None
            except Exception:
                return None

        return {
            "cpu_avg_7d":    _avg("Percentage CPU"),
            "memory_avg_7d": _avg("Available Memory Bytes"),   # bytes; convert on frontend
        }
    except Exception as e:
        logger.debug(f"Monitor metrics failed: {e}")
        return {"cpu_avg_7d": None, "memory_avg_7d": None}


def analyze_resource_group(
    resource_group_name: str,
    subscription_id: Optional[str] = None,
) -> dict:
    """
    Full analysis of an Azure Resource Group.

    Returns:
    {
        "resource_group": str,
        "subscription_id": str,
        "resources": [
            {
                "name":          str,
                "type":          str,
                "location":      str,
                "vm_size":       str | None,
                "os_type":       str | None,
                "open_ports":    list[int],
                "inferred_use":  str,
                "cpu_avg_7d":    float | None,
                "memory_avg_7d": float | None,
                "estimated_monthly_cost": float,
                "health":        "healthy" | "warning" | "critical" | "unknown",
                "optimization":  str | None,    # migration suggestion if any
                "resource_id":   str,
            }
        ],
        "total_estimated_monthly_cost": float,
        "optimization_count": int,
    }
    """
    sub_id = subscription_id or settings.azure_subscription_id
    credential = _get_credential()

    if not credential:
        return {
            "resource_group": resource_group_name,
            "subscription_id": sub_id,
            "resources": [],
            "total_estimated_monthly_cost": 0.0,
            "optimization_count": 0,
            "error": "Azure credentials not configured. Set AZURE_TENANT_ID, AZURE_CLIENT_ID, AZURE_CLIENT_SECRET.",
        }

    resources_out: list[dict] = []

    VM_COST_MAP = {
        "Standard_B1s": 7.3, "Standard_B2s": 30.0, "Standard_B4ms": 60.0,
        "Standard_D2s_v3": 70.0, "Standard_D4s_v3": 140.0,
    }

    try:
        from azure.mgmt.compute import ComputeManagementClient
        from azure.mgmt.network import NetworkManagementClient

        compute = ComputeManagementClient(credential, sub_id)
        network = NetworkManagementClient(credential, sub_id)

        # ── VMs ──────────────────────────────────────────────────────────────
        for vm in compute.virtual_machines.list(resource_group_name):
            open_ports: list[int] = []

            # Walk NICs to find NSG rules
            for nic_ref in (vm.network_profile.network_interfaces or []):
                nic_name = nic_ref.id.split("/")[-1]
                try:
                    nic = network.network_interfaces.get(resource_group_name, nic_name)
                    if nic.network_security_group:
                        nsg_name = nic.network_security_group.id.split("/")[-1]
                        nsg = network.network_security_groups.get(resource_group_name, nsg_name)
                        open_ports.extend(_get_nsg_open_ports(nsg, resource_group_name, sub_id, credential))
                except Exception:
                    pass

            vm_size = vm.hardware_profile.vm_size if vm.hardware_profile else "Standard_B2s"
            monthly_cost = VM_COST_MAP.get(vm_size, 30.0)
            metrics = _get_vm_metrics(credential, sub_id, vm.id)
            cpu = metrics.get("cpu_avg_7d")

            # Health assessment
            if cpu is None:
                health = "unknown"
            elif cpu < 5:
                health = "critical"   # likely idle / wasteful
            elif cpu > 80:
                health = "warning"    # near capacity
            else:
                health = "healthy"

            # Quick optimization hint
            optimization = None
            if cpu is not None and cpu < 5:
                optimization = f"⚠️ Idle ({cpu}% avg CPU). Consider destroying or downgrading."
            elif set([80, 443]) & set(open_ports) and not ({22, 3389, 1433, 5432} & set(open_ports)):
                optimization = "💡 HTTP-only workload. Consider migrating to Container App to save ~85%."

            resources_out.append({
                "name":                   vm.name,
                "type":                   "virtual_machine",
                "location":               vm.location,
                "vm_size":                vm_size,
                "os_type":                vm.storage_profile.os_disk.os_type if vm.storage_profile else None,
                "open_ports":             sorted(set(open_ports)),
                "inferred_use":           _infer_purpose(open_ports),
                "cpu_avg_7d":             cpu,
                "memory_avg_7d":          metrics.get("memory_avg_7d"),
                "estimated_monthly_cost": monthly_cost,
                "health":                 health,
                "optimization":           optimization,
                "resource_id":            vm.id,
            })

    except Exception as e:
        logger.error(f"Resource group analysis failed: {e}")
        return {
            "resource_group": resource_group_name,
            "subscription_id": sub_id,
            "resources": [],
            "total_estimated_monthly_cost": 0.0,
            "optimization_count": 0,
            "error": str(e),
        }

    total_cost = sum(r["estimated_monthly_cost"] for r in resources_out)
    opt_count = sum(1 for r in resources_out if r["optimization"])

    return {
        "resource_group": resource_group_name,
        "subscription_id": sub_id,
        "resources": resources_out,
        "total_estimated_monthly_cost": round(total_cost, 2),
        "optimization_count": opt_count,
    }
