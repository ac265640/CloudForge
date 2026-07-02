"""
Form Parser — converts validated form data (CreateRequestSchema)
into a flat tfvars dictionary ready for the Terraform generator.
"""
from datetime import datetime
from typing import Optional
from app.schemas import CreateRequestSchema
from app.services.naming_engine import naming_engine


def parse_form_to_tfvars(req: CreateRequestSchema, resolved_names: Optional[dict[str, str]] = None) -> dict:
    """
    Takes a validated CreateRequestSchema and returns a flat dict
    that maps directly to Terraform variable values.
    """
    # ── Auto-generate default names using naming_engine if not pre-resolved ───
    if not resolved_names:
        # Determine requested resources
        resources = []
        if req.virtual_machine_config:
            resources.append("virtual_machine")
        if req.storage_account_config:
            resources.append("storage_account")
        if req.virtual_network_config:
            resources.append("virtual_network")
        if req.private_endpoint_config:
            resources.append("private_endpoint")
        
        resolved_names = naming_engine.generate_all_names(
            project_name=req.project_name,
            environment=req.environment,
            region=req.region,
            resources_requested=resources,
            db=None,
        )

    rg_name = (
        resolved_names.get("resource_group")
        or req.resource_group_name
        or f"rg-{req.project_name}-{req.environment}"
    )

    tfvars: dict = {
        # Core
        "project_name":        req.project_name,
        "environment":         req.environment,
        "location":            req.region,
        "resource_group_name": rg_name,

        # Tags applied to all resources
        "tags": {
            "project":      req.project_name,
            "environment":  req.environment,
            "managed-by":   "infra-platform",
            "created-by":   req.user_id,
        },

        # Resource toggles
        "deploy_vm":              req.virtual_machine_config is not None,
        "deploy_storage":         req.storage_account_config is not None,
        "deploy_vnet":            req.virtual_network_config is not None,
        "deploy_private_endpoint": req.private_endpoint_config is not None,
    }

    # ── Virtual Machine ───────────────────────────────────────────────────
    if req.virtual_machine_config:
        vm = req.virtual_machine_config
        vm_name = (
            getattr(vm, "vm_name", None)
            or resolved_names.get("virtual_machine")
            or f"vm-{req.project_name}-{req.environment}"
        )
        tfvars.update({
            "vm_name":          vm_name,
            "vm_os_type":       vm.os_type,
            "vm_size":          vm.size,
            "vm_admin_username": vm.admin_username,
        })

    # ── Storage Account ───────────────────────────────────────────────────
    if req.storage_account_config:
        sa = req.storage_account_config
        sa_name = (
            getattr(sa, "storage_account_name", None)
            or resolved_names.get("storage_account")
            or (req.project_name + req.environment + "sa").replace("-", "")[:24]
        )
        tfvars.update({
            "storage_account_name":       sa_name,
            "storage_account_tier":       sa.account_tier,
            "storage_replication_type":   sa.replication_type,
        })

    # ── Virtual Network ───────────────────────────────────────────────────
    if req.virtual_network_config:
        vnet = req.virtual_network_config
        vnet_name = (
            getattr(vnet, "vnet_name", None)
            or resolved_names.get("virtual_network")
            or f"vnet-{req.project_name}-{req.environment}"
        )
        tfvars.update({
            "vnet_name":     vnet_name,
            "address_space": [vnet.address_space],
            "subnet_name":   vnet.subnet_name,
            "subnet_prefix": vnet.subnet_prefix,
        })

    # ── Private Endpoint ─────────────────────────────────────────────────
    if req.private_endpoint_config:
        pe = req.private_endpoint_config
        pe_name = (
            getattr(pe, "private_endpoint_name", None)
            or resolved_names.get("private_endpoint")
            or f"pe-{req.project_name}-{req.environment}"
        )
        tfvars.update({
            "private_endpoint_name": pe_name,
            "pe_target_resource":    pe.target_resource,
            "pe_subresource_names":  pe.subresource_names,
        })

    # ── Expiry ───────────────────────────────────────────────────────────
    if req.expiry_date:
        tfvars["expiry_date"] = req.expiry_date.isoformat()

    return tfvars


def estimate_daily_cost(req: CreateRequestSchema) -> float:
    """
    Rough per-day cost estimate in USD based on the requested resources.
    Used for the Budget Tracker (Phase 4). Conservative estimates.
    """
    daily = 0.0

    # VM costs (approximate monthly / 30)
    vm_monthly_costs = {
        "Standard_B1s":    0.010 * 24 * 30,   # ~$7.30
        "Standard_B2s":    0.041 * 24 * 30,   # ~$29.50
        "Standard_B2ms":   0.083 * 24 * 30,   # ~$59.76
        "Standard_B4ms":   0.083 * 24 * 30,   # ~$59.76
        "Standard_D2s_v3": 0.096 * 24 * 30,   # ~$69.12
        "Standard_D4s_v3": 0.192 * 24 * 30,   # ~$138.24
    }
    if req.virtual_machine_config:
        monthly = vm_monthly_costs.get(req.virtual_machine_config.size, 60.0)
        daily += monthly / 30

    # Storage Account: ~$1/month for small volumes
    if req.storage_account_config:
        daily += 1.0 / 30

    # VNet: free
    # Private Endpoint: ~$7.30/month
    if req.private_endpoint_config:
        daily += 7.30 / 30

    return round(daily, 4)
