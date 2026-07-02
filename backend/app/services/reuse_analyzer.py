"""
Reuse Analyzer — Stage 2 of the 4-stage cost optimisation pipeline.

Scans the Azure subscription for existing resources that could be reused
instead of creating new ones. Uses azure-mgmt-network and azure-mgmt-compute.
Falls back to static mock data when Azure credentials are not configured.
"""
import logging
from typing import Optional
from app.config import settings

logger = logging.getLogger(__name__)


def _get_azure_credential():
    """Return a ClientSecretCredential if creds are available, else None."""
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


def _scan_existing_vnets(subscription_id: str) -> list[dict]:
    """List all VNets in the subscription with available IP counts."""
    credential = _get_azure_credential()
    if not credential:
        return []
    try:
        from azure.mgmt.network import NetworkManagementClient
        client = NetworkManagementClient(credential, subscription_id)
        results = []
        for vnet in client.virtual_networks.list_all():
            # Count available IPs across subnets
            available = 0
            for subnet in (vnet.subnets or []):
                if subnet.address_prefix:
                    # /24 = 251 usable, /16 = 65531 etc.
                    prefix = int(subnet.address_prefix.split("/")[1])
                    usable = max((2 ** (32 - prefix)) - 5, 0)
                    available += usable
            results.append({
                "name":           vnet.name,
                "location":       vnet.location,
                "resource_group": vnet.id.split("/")[4] if vnet.id else "unknown",
                "address_space":  [s for s in (vnet.address_space.address_prefixes or [])] if vnet.address_space else [],
                "available_ips":  available,
                "resource_id":    vnet.id,
            })
        return results
    except Exception as e:
        logger.warning(f"VNet scan failed: {e}")
        return []


def _scan_existing_load_balancers(subscription_id: str) -> list[dict]:
    """List all load balancers and estimate utilisation."""
    credential = _get_azure_credential()
    if not credential:
        return []
    try:
        from azure.mgmt.network import NetworkManagementClient
        client = NetworkManagementClient(credential, subscription_id)
        results = []
        for lb in client.load_balancers.list_all():
            backend_count = len(lb.backend_address_pools or [])
            # Estimate utilisation based on backend pools (simplified)
            utilisation = min(backend_count * 20, 100)
            results.append({
                "name":           lb.name,
                "location":       lb.location,
                "resource_group": lb.id.split("/")[4] if lb.id else "unknown",
                "backend_pools":  backend_count,
                "utilisation_pct": utilisation,
                "resource_id":    lb.id,
            })
        return results
    except Exception as e:
        logger.warning(f"LB scan failed: {e}")
        return []


def check_reuse_opportunities(
    resource_type: str,
    resource_config: dict,
    subscription_id: Optional[str] = None,
    resource_group: Optional[str] = None,
) -> list[dict]:
    """
    Main entrypoint: returns a list of reuse opportunities for the given resource type.

    Each opportunity has:
        {
            "existing_resource_name": str,
            "existing_resource_id":   str,
            "resource_type":          str,
            "match_score":            int,      # 0–100
            "available_capacity":     str,
            "estimated_saving":       float,    # USD/month
            "suggestion":             str,
        }
    """
    sub_id = subscription_id or settings.azure_subscription_id
    opportunities: list[dict] = []

    if resource_type == "virtual_network":
        vnets = _scan_existing_vnets(sub_id)
        for vnet in vnets:
            if vnet["available_ips"] > 50:
                opportunities.append({
                    "existing_resource_name": vnet["name"],
                    "existing_resource_id":   vnet.get("resource_id", ""),
                    "resource_type":          "virtual_network",
                    "match_score":            min(vnet["available_ips"] // 10, 100),
                    "available_capacity":     f"{vnet['available_ips']} available IPs",
                    "estimated_saving":       18.0,
                    "suggestion": (
                        f"Add a subnet to existing VNet '{vnet['name']}' "
                        f"({vnet['available_ips']} IPs available) instead of creating a new VNet. "
                        "Saves ~$18/month."
                    ),
                })

    elif resource_type == "load_balancer":
        lbs = _scan_existing_load_balancers(sub_id)
        for lb in lbs:
            if lb["utilisation_pct"] < 70:
                opportunities.append({
                    "existing_resource_name": lb["name"],
                    "existing_resource_id":   lb.get("resource_id", ""),
                    "resource_type":          "load_balancer",
                    "match_score":            100 - lb["utilisation_pct"],
                    "available_capacity":     f"{100 - lb['utilisation_pct']}% remaining capacity",
                    "estimated_saving":       15.0,
                    "suggestion": (
                        f"Add your backend pool to existing LB '{lb['name']}' "
                        f"({lb['utilisation_pct']}% utilised). Saves ~$15/month."
                    ),
                })

    # If Azure SDK not configured, return no opportunities (not mock data)
    return sorted(opportunities, key=lambda x: x["match_score"], reverse=True)
