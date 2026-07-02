"""
TfvarsParser — Feature 5d

Parses uploaded .tfvars / .tf files into a Python dict and maps the keys
back to the CloudForge request form schema.  Supports strings, numbers,
booleans, lists, and simple maps in HCL format.
"""
import re
import logging
from typing import Any

logger = logging.getLogger(__name__)


class TfvarsParser:
    """Parse HCL terraform.tfvars content into a Python dict."""

    # ── Supported type patterns ────────────────────────────────────────────
    _STR_RE    = re.compile(r'^"(.*)"$', re.DOTALL)
    _BOOL_RE   = re.compile(r'^(true|false)$', re.IGNORECASE)
    _NUM_RE    = re.compile(r'^-?\d+(\.\d+)?$')
    _LIST_RE   = re.compile(r'^\[([^\]]*)\]$', re.DOTALL)
    _MAP_RE    = re.compile(r'^\{([^}]*)\}$', re.DOTALL)

    def parse_tfvars_file(self, content: str) -> dict[str, Any]:
        """
        Parse HCL tfvars format into a Python dict.
        Handles: strings, numbers, booleans, lists of strings, simple maps.
        """
        result: dict[str, Any] = {}
        # Remove inline comments
        content = re.sub(r'#.*', '', content)
        content = re.sub(r'//.*', '', content)

        # Match key = value pairs (value may span multiple lines for maps/lists)
        pattern = re.compile(
            r'(\w+)\s*=\s*('          # key =
            r'"(?:[^"\\]|\\.)*"'      # quoted string
            r'|\[[\s\S]*?\]'          # list
            r'|\{[\s\S]*?\}'          # map
            r'|[^\n]+'                # scalar
            r')',
            re.MULTILINE,
        )

        for m in pattern.finditer(content):
            key = m.group(1).strip()
            raw = m.group(2).strip()
            result[key] = self._parse_value(raw)

        return result

    def _parse_value(self, raw: str) -> Any:
        """Convert a raw HCL value string to a Python native type."""
        raw = raw.strip()

        # Boolean
        if self._BOOL_RE.match(raw):
            return raw.lower() == "true"

        # Quoted string
        m = self._STR_RE.match(raw)
        if m:
            return m.group(1).replace('\\"', '"')

        # Number
        if self._NUM_RE.match(raw):
            return float(raw) if "." in raw else int(raw)

        # List  ["a", "b", ...]
        m = self._LIST_RE.match(raw)
        if m:
            inner = m.group(1).strip()
            if not inner:
                return []
            items = re.findall(r'"([^"]*)"', inner)
            if not items:
                # Try comma-split for unquoted values
                items = [x.strip() for x in inner.split(",") if x.strip()]
            return items

        # Map { key = "value" }
        m = self._MAP_RE.match(raw)
        if m:
            inner = m.group(1).strip()
            result: dict[str, Any] = {}
            for kv in re.finditer(r'(\w+)\s*=\s*"([^"]*)"', inner):
                result[kv.group(1)] = kv.group(2)
            return result

        # Fallback — return as string
        return raw

    def map_to_form_data(self, tfvars: dict) -> dict:
        """
        Map tfvars keys → CloudForge request form fields.

        Mapping:
          vm_size / size           → virtual_machine_config.size
          vm_admin_username        → virtual_machine_config.admin_username
          vm_os_type               → virtual_machine_config.os_type
          storage_account_tier     → storage_account_config.account_tier
          storage_replication_type → storage_account_config.replication_type
          vnet_address_space       → virtual_network_config.address_space
          subnet_name              → virtual_network_config.subnet_name
          subnet_prefix            → virtual_network_config.subnet_prefix
          location / region        → region
          environment              → environment
          project_name / project   → project_name
          resource_group_name      → resource_group_name
          expiry_date              → expiry_date
          tags                     → (discarded — managed by platform)
        """
        form: dict = {
            "project_name":        tfvars.get("project_name") or tfvars.get("project", ""),
            "environment":         tfvars.get("environment", "dev"),
            "region":              tfvars.get("location") or tfvars.get("region", "centralindia"),
            "resource_group_name": tfvars.get("resource_group_name", ""),
            "expiry_date":         tfvars.get("expiry_date"),
            "notes":               tfvars.get("notes"),
            "virtual_machine_config":  None,
            "storage_account_config":  None,
            "virtual_network_config":  None,
            "private_endpoint_config": None,
        }

        # Detect VM config from presence of any vm_ keys
        vm_keys = {k: v for k, v in tfvars.items()
                   if k.startswith("vm_") or k in ("size", "admin_username", "os_type")}
        if vm_keys:
            form["virtual_machine_config"] = {
                "size":           tfvars.get("vm_size") or tfvars.get("size", "Standard_B2s"),
                "admin_username": tfvars.get("vm_admin_username") or tfvars.get("admin_username", "azureuser"),
                "os_type":        tfvars.get("vm_os_type") or tfvars.get("os_type", "Linux"),
            }

        # Detect Storage
        storage_keys = {k for k in tfvars if k.startswith("storage_") or k == "account_tier"}
        if storage_keys:
            form["storage_account_config"] = {
                "account_tier":     tfvars.get("storage_account_tier") or tfvars.get("account_tier", "Standard"),
                "replication_type": tfvars.get("storage_replication_type") or tfvars.get("replication_type", "LRS"),
            }

        # Detect VNet
        vnet_keys = {k for k in tfvars if k.startswith("vnet_") or k.startswith("subnet_") or k == "address_space"}
        if vnet_keys:
            form["virtual_network_config"] = {
                "address_space": tfvars.get("vnet_address_space") or tfvars.get("address_space", "10.0.0.0/16"),
                "subnet_name":   tfvars.get("subnet_name") or tfvars.get("vnet_subnet_name", "default"),
                "subnet_prefix": tfvars.get("subnet_prefix") or tfvars.get("vnet_subnet_prefix", "10.0.1.0/24"),
            }

        # Detect Private Endpoint
        if any(k.startswith("pe_") or k.startswith("private_endpoint") for k in tfvars):
            form["private_endpoint_config"] = {
                "target_resource":   tfvars.get("pe_target_resource", "storage"),
                "subresource_names": tfvars.get("pe_subresource_names", ["blob"]),
            }

        return form


# Module-level singleton
tfvars_parser = TfvarsParser()
