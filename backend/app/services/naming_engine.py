"""
Intelligent Auto-Naming System (Feature 4).

Generates consistent, meaningful Azure resource names from project metadata.
Naming convention:  {prefix}-{project_slug}-{env}-{region_short}-{index:02d}
All names are validated against Azure resource naming rules.
The index auto-increments if a name already exists in the database.
"""
import re
import hashlib
from typing import Optional
from sqlalchemy.orm import Session


# ── Region short-codes ──────────────────────────────────────────────────────
REGION_SHORT: dict[str, str] = {
    "eastus":        "eus",
    "eastus2":       "eus2",
    "westus":        "wus",
    "westus2":       "wus2",
    "centralus":     "cus",
    "northcentralus":"ncus",
    "southcentralus":"scus",
    "westeurope":    "weu",
    "northeurope":   "neu",
    "uksouth":       "uks",
    "ukwest":        "ukw",
    "eastasia":      "eas",
    "southeastasia": "sea",
    "centralindia":  "cin",
    "southindia":    "sin",
    "westindia":     "win",
    "australiaeast": "aue",
    "australiasoutheast": "ause",
    "japaneast":     "jpe",
    "japanwest":     "jpw",
    "koreacentral":  "krc",
    "brazilsouth":   "brs",
    "canadacentral": "cac",
    "francecentral": "frc",
    "germanywestcentral": "gwc",
    "switzerlandnorth": "swn",
    "uaenorth":      "uaen",
    "southafricanorth": "san",
}

# ── Resource-type prefixes ────────────────────────────────────────────────────
RESOURCE_PREFIXES: dict[str, str] = {
    "virtual_machine":        "vm",
    "storage_account":        "st",
    "virtual_network":        "vnet",
    "subnet":                 "snet",
    "public_ip":              "pip",
    "network_interface":      "nic",
    "network_security_group": "nsg",
    "resource_group":         "rg",
    "os_disk":                "disk",
    "private_endpoint":       "pe",
    "load_balancer":          "lb",
    "container_app":          "ca",
    "function_app":           "func",
    "key_vault":              "kv",
    "app_service":            "app",
    "sql_server":             "sql",
    "cosmos_db":              "cosmos",
}

# ── Azure naming constraints per resource type ────────────────────────────────
AZURE_NAME_RULES: dict[str, dict] = {
    "virtual_machine": {
        "max_len": 15,           # Windows; Linux is 64 but 15 is safe cross-OS
        "allowed": r"^[a-zA-Z0-9-]+$",
        "no_hyphens": False,
        "lowercase": False,
    },
    "storage_account": {
        "max_len": 24,
        "min_len": 3,
        "allowed": r"^[a-z0-9]+$",  # no hyphens!
        "no_hyphens": True,
        "lowercase": True,
    },
    "virtual_network": {
        "max_len": 80,
        "allowed": r"^[a-zA-Z0-9_\-\.]+$",
        "no_hyphens": False,
        "lowercase": False,
    },
    "resource_group": {
        "max_len": 90,
        "allowed": r"^[a-zA-Z0-9_\-\(\)\.]+$",
        "no_hyphens": False,
        "lowercase": False,
    },
    "network_security_group": {
        "max_len": 80,
        "allowed": r"^[a-zA-Z0-9_\-\.]+$",
        "no_hyphens": False,
        "lowercase": False,
    },
    "public_ip": {
        "max_len": 80,
        "allowed": r"^[a-zA-Z0-9_\-\.]+$",
        "no_hyphens": False,
        "lowercase": False,
    },
    "network_interface": {
        "max_len": 80,
        "allowed": r"^[a-zA-Z0-9_\-\.]+$",
        "no_hyphens": False,
        "lowercase": False,
    },
    "subnet": {
        "max_len": 80,
        "allowed": r"^[a-zA-Z0-9_\-\.]+$",
        "no_hyphens": False,
        "lowercase": False,
    },
    "private_endpoint": {
        "max_len": 80,
        "allowed": r"^[a-zA-Z0-9_\-\.]+$",
        "no_hyphens": False,
        "lowercase": False,
    },
}


def _slugify(text: str, max_len: int = 15) -> str:
    """Convert any string to a lowercase alphanumeric slug, hyphens allowed."""
    slug = text.lower()
    slug = re.sub(r"[^a-z0-9-]", "-", slug)
    slug = re.sub(r"-+", "-", slug).strip("-")
    return slug[:max_len]


def _region_code(region: str) -> str:
    return REGION_SHORT.get(region, region[:3].lower())


class NamingEngine:
    """
    Generate and validate Azure resource names.

    Usage:
        engine = NamingEngine()
        names = engine.generate_all_names(
            project_name="my-app",
            environment="dev",
            region="centralindia",
            resources_requested=["virtual_machine", "storage_account", "virtual_network"],
            db=db_session,     # optional — used to avoid collisions
        )
    """

    def generate_name(
        self,
        resource_type: str,
        project_name: str,
        environment: str,
        region: str,
        index: int = 1,
        suffix: Optional[str] = None,
    ) -> str:
        """
        Build one canonical resource name from parts.
        For storage accounts: strip hyphens and truncate to 24 chars.
        """
        prefix = RESOURCE_PREFIXES.get(resource_type, resource_type[:4])
        project_slug = _slugify(project_name, max_len=12)
        env_short = environment[:3]          # dev / sta / pro
        region_code = _region_code(region)
        idx_str = f"{index:02d}"

        rules = AZURE_NAME_RULES.get(resource_type, {})

        if rules.get("no_hyphens"):
            # Storage account: concatenate without hyphens, strip any existing
            raw = f"{prefix}{project_slug}{env_short}{region_code}{idx_str}"
            raw = re.sub(r"-", "", raw)
            if rules.get("lowercase"):
                raw = raw.lower()
            name = raw[: rules.get("max_len", 24)]
        else:
            parts = [prefix, project_slug, env_short, region_code, idx_str]
            if suffix:
                parts.append(suffix)
            name = "-".join(parts)
            max_len = rules.get("max_len", 80)
            name = name[:max_len]

        return name

    def generate_all_names(
        self,
        project_name: str,
        environment: str,
        region: str,
        resources_requested: list[str],
        db: Optional[Session] = None,
    ) -> dict[str, str]:
        """
        Returns a complete name-map for all requested resources.
        Checks the DB for collisions and auto-increments index if needed.
        """
        names: dict[str, str] = {}

        # Resource Group is always generated
        all_resources = list(dict.fromkeys(["resource_group"] + resources_requested))

        for resource_type in all_resources:
            index = 1
            candidate = self.generate_name(resource_type, project_name, environment, region, index)

            if db is not None:
                # Check resource_name_registry table for collisions
                try:
                    from app.models.optimization import ResourceNameRegistry
                    while db.query(ResourceNameRegistry).filter_by(final_name=candidate).first():
                        index += 1
                        candidate = self.generate_name(resource_type, project_name, environment, region, index)
                except Exception:
                    pass  # Table may not exist yet — skip collision check

            names[resource_type] = candidate

            # For VMs, also generate dependent resource names
            if resource_type == "virtual_machine":
                names["network_interface"] = self.generate_name(
                    "network_interface", project_name, environment, region, index
                )
                names["os_disk"] = self.generate_name(
                    "os_disk", project_name, environment, region, index, suffix="os"
                )
                names["public_ip"] = self.generate_name(
                    "public_ip", project_name, environment, region, index
                )
                names["network_security_group"] = self.generate_name(
                    "network_security_group", project_name, environment, region, index
                )

            if resource_type == "virtual_network":
                names["subnet"] = self.generate_name(
                    "subnet", project_name, environment, region, index
                )

        return names

    def validate_name(self, name: str, resource_type: str) -> dict:
        """
        Validate a name against Azure naming rules for the given resource type.
        Returns {"valid": bool, "errors": [str]}.
        """
        rules = AZURE_NAME_RULES.get(resource_type)
        errors: list[str] = []

        if not rules:
            # No specific rule — just check basic length
            if len(name) > 90:
                errors.append("Name exceeds 90 characters")
            return {"valid": not errors, "errors": errors}

        min_len = rules.get("min_len", 1)
        max_len = rules.get("max_len", 80)
        pattern = rules.get("allowed", r".*")

        if len(name) < min_len:
            errors.append(f"Name must be at least {min_len} characters")
        if len(name) > max_len:
            errors.append(f"Name must be at most {max_len} characters")
        if not re.match(pattern, name):
            errors.append(f"Name contains invalid characters for {resource_type}")
        if rules.get("no_hyphens") and "-" in name:
            errors.append("Hyphens are not allowed in storage account names")
        if rules.get("lowercase") and name != name.lower():
            errors.append("Name must be lowercase")

        return {"valid": not errors, "errors": errors}

    def name_map_from_form(
        self,
        project_name: str,
        environment: str,
        region: str,
        vm_enabled: bool,
        storage_enabled: bool,
        vnet_enabled: bool,
        pe_enabled: bool,
        db: Optional[Session] = None,
    ) -> dict[str, str]:
        """
        Convenience wrapper that translates form toggles into a resource list
        and returns the complete name map.
        """
        resources: list[str] = []
        if vm_enabled:
            resources.append("virtual_machine")
        if storage_enabled:
            resources.append("storage_account")
        if vnet_enabled:
            resources.append("virtual_network")
        if pe_enabled:
            resources.append("private_endpoint")

        return self.generate_all_names(project_name, environment, region, resources, db)

    @staticmethod
    def input_hash(form_data: dict) -> str:
        """SHA-256 hash of the form data dict (sorted keys) for determinism verification."""
        import json
        canonical = json.dumps(form_data, sort_keys=True, default=str)
        return hashlib.sha256(canonical.encode()).hexdigest()


# Module-level singleton
naming_engine = NamingEngine()
