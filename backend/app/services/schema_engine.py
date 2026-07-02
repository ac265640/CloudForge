"""
Schema Engine — Feature 5a.

Pulls Terraform AzureRM provider schema to auto-generate variables.tf.
Two strategies:
  1. Terraform CLI (preferred): `terraform providers schema -json`
  2. Terraform Registry REST API (fallback): https://registry.terraform.io/v1/providers/hashicorp/azurerm

The generated variables.tf is deterministic and alphabetically ordered (Feature 6).
"""
from __future__ import annotations

import json
import logging
import subprocess
import tempfile
from pathlib import Path
from typing import Optional

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

# ── Pinned registry base URL ──────────────────────────────────────────────────
REGISTRY_BASE = getattr(settings, "terraform_registry_url",
                        "https://registry.terraform.io/v1/providers/hashicorp/azurerm")

# ── Minimal built-in schema for common resources (offline fallback) ───────────
#   Keys = attribute names, values = {"type": str, "required": bool, "default": Any, "description": str}
BUILTIN_SCHEMAS: dict[str, dict[str, dict]] = {
    "azurerm_resource_group": {
        "name":     {"type": "string",  "required": True,  "default": None, "description": "Resource group name"},
        "location": {"type": "string",  "required": True,  "default": None, "description": "Azure region"},
        "tags":     {"type": "map",     "required": False, "default": {},   "description": "Resource tags"},
    },
    "azurerm_virtual_network": {
        "name":                {"type": "string",       "required": True,  "default": None,          "description": "VNet name"},
        "location":            {"type": "string",       "required": True,  "default": None,          "description": "Azure region"},
        "resource_group_name": {"type": "string",       "required": True,  "default": None,          "description": "Resource group"},
        "address_space":       {"type": "list(string)", "required": True,  "default": None,          "description": "CIDR address space"},
        "tags":                {"type": "map",          "required": False, "default": {},            "description": "Resource tags"},
    },
    "azurerm_subnet": {
        "name":                 {"type": "string",       "required": True,  "default": None,   "description": "Subnet name"},
        "resource_group_name":  {"type": "string",       "required": True,  "default": None,   "description": "Resource group"},
        "virtual_network_name": {"type": "string",       "required": True,  "default": None,   "description": "Parent VNet"},
        "address_prefixes":     {"type": "list(string)", "required": True,  "default": None,   "description": "CIDR prefixes"},
    },
    "azurerm_linux_virtual_machine": {
        "name":                {"type": "string",  "required": True,  "default": None,            "description": "VM name"},
        "location":            {"type": "string",  "required": True,  "default": None,            "description": "Azure region"},
        "resource_group_name": {"type": "string",  "required": True,  "default": None,            "description": "Resource group"},
        "size":                {"type": "string",  "required": True,  "default": "Standard_B2s",  "description": "VM SKU"},
        "admin_username":      {"type": "string",  "required": True,  "default": "azureuser",     "description": "Admin username"},
        "network_interface_ids":{"type": "list(string)", "required": True, "default": None,       "description": "NIC resource IDs"},
        "tags":                {"type": "map",     "required": False, "default": {},              "description": "Resource tags"},
    },
    "azurerm_windows_virtual_machine": {
        "name":                {"type": "string",  "required": True,  "default": None,             "description": "VM name"},
        "location":            {"type": "string",  "required": True,  "default": None,             "description": "Azure region"},
        "resource_group_name": {"type": "string",  "required": True,  "default": None,             "description": "Resource group"},
        "size":                {"type": "string",  "required": True,  "default": "Standard_B2s",   "description": "VM SKU"},
        "admin_username":      {"type": "string",  "required": True,  "default": "azureuser",      "description": "Admin username"},
        "admin_password":      {"type": "string",  "required": True,  "default": None,             "description": "Admin password"},
        "network_interface_ids":{"type": "list(string)", "required": True, "default": None,        "description": "NIC resource IDs"},
        "tags":                {"type": "map",     "required": False, "default": {},               "description": "Resource tags"},
    },
    "azurerm_storage_account": {
        "name":                     {"type": "string", "required": True,  "default": None,       "description": "Storage account name"},
        "location":                 {"type": "string", "required": True,  "default": None,       "description": "Azure region"},
        "resource_group_name":      {"type": "string", "required": True,  "default": None,       "description": "Resource group"},
        "account_tier":             {"type": "string", "required": True,  "default": "Standard", "description": "Standard or Premium"},
        "account_replication_type": {"type": "string", "required": True,  "default": "LRS",      "description": "LRS/GRS/ZRS/RAGRS"},
        "tags":                     {"type": "map",    "required": False, "default": {},         "description": "Resource tags"},
    },
    "azurerm_network_security_group": {
        "name":                {"type": "string", "required": True,  "default": None, "description": "NSG name"},
        "location":            {"type": "string", "required": True,  "default": None, "description": "Azure region"},
        "resource_group_name": {"type": "string", "required": True,  "default": None, "description": "Resource group"},
        "tags":                {"type": "map",    "required": False, "default": {},   "description": "Resource tags"},
    },
    "azurerm_public_ip": {
        "name":                 {"type": "string", "required": True,  "default": None,    "description": "Public IP name"},
        "location":             {"type": "string", "required": True,  "default": None,    "description": "Azure region"},
        "resource_group_name":  {"type": "string", "required": True,  "default": None,    "description": "Resource group"},
        "allocation_method":    {"type": "string", "required": True,  "default": "Static","description": "Static or Dynamic"},
        "sku":                  {"type": "string", "required": False, "default": "Standard","description": "Basic or Standard"},
        "tags":                 {"type": "map",    "required": False, "default": {},      "description": "Resource tags"},
    },
    "azurerm_network_interface": {
        "name":                {"type": "string", "required": True,  "default": None, "description": "NIC name"},
        "location":            {"type": "string", "required": True,  "default": None, "description": "Azure region"},
        "resource_group_name": {"type": "string", "required": True,  "default": None, "description": "Resource group"},
        "tags":                {"type": "map",    "required": False, "default": {},   "description": "Resource tags"},
    },
    "azurerm_private_endpoint": {
        "name":                {"type": "string", "required": True,  "default": None, "description": "Private endpoint name"},
        "location":            {"type": "string", "required": True,  "default": None, "description": "Azure region"},
        "resource_group_name": {"type": "string", "required": True,  "default": None, "description": "Resource group"},
        "subnet_id":           {"type": "string", "required": True,  "default": None, "description": "Subnet resource ID"},
        "tags":                {"type": "map",    "required": False, "default": {},   "description": "Resource tags"},
    },
    "azurerm_container_app": {
        "name":                     {"type": "string", "required": True,  "default": None, "description": "Container App name"},
        "resource_group_name":      {"type": "string", "required": True,  "default": None, "description": "Resource group"},
        "container_app_environment_id": {"type": "string", "required": True, "default": None, "description": "Environment ID"},
        "revision_mode":            {"type": "string", "required": True,  "default": "Single", "description": "Single or Multiple"},
        "tags":                     {"type": "map",    "required": False, "default": {},   "description": "Resource tags"},
    },
}


class SchemaEngine:
    """
    Pull and cache Terraform AzureRM provider schema to auto-generate variables.tf.

    Usage:
        engine = SchemaEngine()
        schema = engine.get_resource_schema("azurerm_virtual_machine")
        variables_tf = engine.generate_variables_tf("azurerm_virtual_machine", selected_attrs)
    """

    def __init__(self) -> None:
        self._cache: dict[str, dict] = {}

    # ── Schema resolution ─────────────────────────────────────────────────────

    def get_resource_schema(self, resource_type: str) -> dict[str, dict]:
        """
        Return the attribute schema for a given resource type.

        Resolution order:
          1. In-memory cache
          2. Terraform CLI (terraform providers schema -json)
          3. Terraform Registry REST API
          4. Built-in offline schema
          5. Empty dict (graceful degradation)

        Args:
            resource_type: Terraform resource type, e.g. "azurerm_virtual_machine"

        Returns:
            dict mapping attribute_name → {type, required, default, description}
        """
        if resource_type in self._cache:
            return self._cache[resource_type]

        schema = (
            self._from_terraform_cli(resource_type)
            or self._from_registry_api(resource_type)
            or BUILTIN_SCHEMAS.get(resource_type, {})
        )

        self._cache[resource_type] = schema
        return schema

    def _from_terraform_cli(self, resource_type: str) -> Optional[dict[str, dict]]:
        """
        Run `terraform providers schema -json` in a temp dir and parse the result.
        Requires Terraform CLI to be installed and accessible in PATH.

        Returns:
            Attribute schema dict, or None if CLI is unavailable.
        """
        try:
            with tempfile.TemporaryDirectory() as tmp:
                # Minimal provider config to pull schema
                provider_tf = Path(tmp) / "provider.tf"
                provider_tf.write_text(
                    'terraform {\n'
                    '  required_providers {\n'
                    '    azurerm = { source = "hashicorp/azurerm" }\n'
                    '  }\n'
                    '}\n'
                    'provider "azurerm" { features {} skip_provider_registration = true }\n'
                )
                result = subprocess.run(
                    ["terraform", "providers", "schema", "-json"],
                    cwd=tmp,
                    capture_output=True,
                    text=True,
                    timeout=60,
                )
                if result.returncode != 0:
                    return None

                raw = json.loads(result.stdout)
                provider_schemas = (
                    raw.get("provider_schemas", {})
                       .get("registry.terraform.io/hashicorp/azurerm", {})
                )
                resource_schemas = provider_schemas.get("resource_schemas", {})
                res_schema = resource_schemas.get(resource_type, {})
                attrs = res_schema.get("block", {}).get("attributes", {})
                return self._normalise_attrs(attrs)

        except (subprocess.TimeoutExpired, FileNotFoundError, json.JSONDecodeError) as e:
            logger.debug(f"Terraform CLI schema fetch failed: {e}")
            return None

    def _from_registry_api(self, resource_type: str) -> Optional[dict[str, dict]]:
        """
        Fetch schema from the Terraform Registry REST API.

        Args:
            resource_type: Terraform resource type string

        Returns:
            Attribute schema dict, or None on failure.
        """
        try:
            url = f"{REGISTRY_BASE}/docs"
            with httpx.Client(timeout=10) as client:
                resp = client.get(url)
                resp.raise_for_status()
                # Registry docs API — simplified: just return None and fall to builtin
                # Full parsing would require iterating /docs?category=resources
                return None
        except Exception as e:
            logger.debug(f"Registry API schema fetch failed: {e}")
            return None

    def _normalise_attrs(self, attrs: dict) -> dict[str, dict]:
        """
        Normalise Terraform CLI schema attribute dicts to our internal format.

        Terraform CLI gives:
            { "name": { "type": "string", "required": true, ... } }
        We want:
            { "name": { "type": "string", "required": True, "default": None, "description": "" } }
        """
        out: dict[str, dict] = {}
        for attr_name, attr_info in attrs.items():
            if attr_name.startswith("id") and attr_name == "id":
                continue   # skip computed-only id attribute
            out[attr_name] = {
                "type":        str(attr_info.get("type", "string")),
                "required":    bool(attr_info.get("required", False)),
                "default":     attr_info.get("default"),
                "description": attr_info.get("description", ""),
            }
        return out

    # ── variables.tf generation ───────────────────────────────────────────────

    def generate_variable_entry(
        self,
        attr_name: str,
        attr_type: str,
        default,
        description: str,
        required: bool,
    ) -> str:
        """
        Generate one HCL variable block.

        Args:
            attr_name:   Variable name (will be used as HCL identifier)
            attr_type:   Terraform type string ("string", "list(string)", "map", etc.)
            default:     Default value or None
            description: Human-readable description
            required:    If True, no default is included (caller must provide a value)

        Returns:
            Formatted HCL variable block string.
        """
        type_str = self._hcl_type(attr_type)
        lines = [
            f'variable "{attr_name}" {{',
            f'  description = "{description}"',
            f'  type        = {type_str}',
        ]
        if not required and default is not None:
            default_str = self._hcl_default(default, attr_type)
            lines.append(f'  default     = {default_str}')
        lines.append("}")
        return "\n".join(lines)

    def generate_variables_tf(
        self,
        resource_type: str,
        selected_attributes: Optional[list[str]] = None,
    ) -> str:
        """
        Generate a complete variables.tf for the given resource type.

        Args:
            resource_type:        Terraform resource type, e.g. "azurerm_virtual_machine"
            selected_attributes:  If provided, only include these attributes.
                                  If None, include all attributes in the schema.

        Returns:
            Full variables.tf file content as a string.
        """
        schema = self.get_resource_schema(resource_type)
        if not schema:
            return f"# No schema found for {resource_type}\n"

        # Filter to selected attributes or use all
        attrs_to_include = sorted(
            (k for k in schema if selected_attributes is None or k in selected_attributes)
        )  # sorted for Feature 6 determinism

        blocks = [
            f"# Generated by CloudForge SchemaEngine for {resource_type}",
            "# Variables are sorted alphabetically (determinism rule)\n",
        ]

        for attr_name in attrs_to_include:
            attr_info = schema[attr_name]
            blocks.append(
                self.generate_variable_entry(
                    attr_name=attr_name,
                    attr_type=attr_info.get("type", "string"),
                    default=attr_info.get("default"),
                    description=attr_info.get("description", ""),
                    required=attr_info.get("required", False),
                )
            )

        return "\n\n".join(blocks) + "\n"

    # ── Helpers ───────────────────────────────────────────────────────────────

    @staticmethod
    def _hcl_type(python_type: str) -> str:
        """Convert internal type string to HCL type expression."""
        mapping = {
            "string":       "string",
            "number":       "number",
            "bool":         "bool",
            "boolean":      "bool",
            "list":         "list(string)",
            "list(string)": "list(string)",
            "map":          "map(string)",
            "map(string)":  "map(string)",
            "set(string)":  "set(string)",
            "any":          "any",
        }
        return mapping.get(python_type.lower(), "string")

    @staticmethod
    def _hcl_default(value, attr_type: str) -> str:
        """Format a Python default value as HCL literal."""
        if value is None:
            return "null"
        if isinstance(value, bool):
            return "true" if value else "false"
        if isinstance(value, str):
            return f'"{value}"'
        if isinstance(value, (int, float)):
            return str(value)
        if isinstance(value, list):
            items = ", ".join(f'"{v}"' if isinstance(v, str) else str(v) for v in value)
            return f"[{items}]"
        if isinstance(value, dict):
            if not value:
                return "{}"
            lines = "\n".join(f'  {k} = "{v}"' for k, v in sorted(value.items()))
            return f"{{\n{lines}\n}}"
        return f'"{value}"'


# Module-level singleton
schema_engine = SchemaEngine()
