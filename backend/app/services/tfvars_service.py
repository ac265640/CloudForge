"""
tfvars_service.py — Utility service for parsing and serialising Terraform .tfvars files.

Provides:
  - parse_tfvars(content)   : HCL tfvars text  →  Python dict
  - serialize_tfvars(data)  : Python dict       →  HCL tfvars text
  - read_tfvars(deployment_id, db)  : reads from DB-stored tfvars JSON, or GitHub fallback
  - write_tfvars(deployment_id, data, db) : writes back to DB and optionally to GitHub
"""
import json
import logging
import re
from typing import Any

logger = logging.getLogger(__name__)


# ── HCL tfvars Parser ─────────────────────────────────────────────────────────

def parse_tfvars(content: str) -> dict:
    """
    Parse a Terraform .tfvars file into a Python dict.

    Supports:
      - String values:  key = "value"
      - Numbers:        key = 42 / 3.14
      - Booleans:       key = true / false
      - Lists:          key = ["a", "b"]
      - Simple maps:    key = { k = "v" }
      - Comments (#)
    """
    result: dict[str, Any] = {}

    # Strip comments and blank lines
    clean_lines = []
    for line in content.splitlines():
        stripped = line.strip()
        if stripped.startswith("#") or stripped == "":
            continue
        # Inline comments
        stripped = re.sub(r'\s*#.*$', '', stripped)
        clean_lines.append(stripped)

    text = "\n".join(clean_lines)

    # Match key = "string"
    for m in re.finditer(r'(\w+)\s*=\s*"([^"]*)"', text):
        result[m.group(1)] = m.group(2)

    # Match key = number (int or float) — only if not already captured as string
    for m in re.finditer(r'(\w+)\s*=\s*(-?\d+(?:\.\d+)?)\b', text):
        key = m.group(1)
        if key not in result:
            raw = m.group(2)
            result[key] = float(raw) if '.' in raw else int(raw)

    # Match key = true | false
    for m in re.finditer(r'(\w+)\s*=\s*(true|false)\b', text):
        key = m.group(1)
        if key not in result:
            result[key] = m.group(2) == "true"

    # Match key = ["a", "b", ...]
    for m in re.finditer(r'(\w+)\s*=\s*\[([^\]]*)\]', text):
        key = m.group(1)
        raw_items = m.group(2).strip()
        items = [i.strip().strip('"') for i in raw_items.split(",") if i.strip()]
        result[key] = items

    # Match key = { k = "v" ... }  (shallow maps only)
    for m in re.finditer(r'(\w+)\s*=\s*\{([^}]*)\}', text):
        key = m.group(1)
        inner = m.group(2).strip()
        sub: dict[str, str] = {}
        for kv in re.finditer(r'(\w+)\s*=\s*"([^"]*)"', inner):
            sub[kv.group(1)] = kv.group(2)
        if sub:
            result[key] = sub

    return result


def serialize_tfvars(data: dict) -> str:
    """
    Serialise a Python dict back to HCL .tfvars format.
    Handles strings, numbers, booleans, lists, and shallow maps.
    """
    lines = ["# Managed by InfraPlatform tfvars API — manual edits may be overwritten\n"]

    for key, value in data.items():
        if isinstance(value, bool):
            lines.append(f'{key} = {str(value).lower()}')
        elif isinstance(value, str):
            lines.append(f'{key} = "{value}"')
        elif isinstance(value, (int, float)):
            lines.append(f'{key} = {value}')
        elif isinstance(value, list):
            items = ", ".join(f'"{v}"' if isinstance(v, str) else str(v) for v in value)
            lines.append(f'{key} = [{items}]')
        elif isinstance(value, dict):
            kv_lines = "\n".join(f'  {k} = "{v}"' for k, v in value.items())
            lines.append(f'{key} = {{\n{kv_lines}\n}}')
        elif value is None:
            pass  # skip null values
        else:
            lines.append(f'{key} = {value}')

    return "\n".join(lines) + "\n"


# ── Persistence Helpers ────────────────────────────────────────────────────────

def read_deployment_tfvars(deployment_id: str, db) -> dict:
    """
    Read the current tfvars dict for a deployment.

    Resolution order:
    1. `deployment.tfvars_override` column (JSON string stored in DB)
    2. `deployment.tfvars` column (original generated JSON)
    3. Empty dict if neither exists
    """
    from app.models.deployment import Deployment
    dep = db.query(Deployment).filter(Deployment.id == deployment_id).first()
    if not dep:
        return {}

    # Prefer the override column if it exists and has content
    override_col = getattr(dep, "tfvars_override", None)
    if override_col:
        try:
            return json.loads(override_col)
        except (json.JSONDecodeError, TypeError):
            logger.warning(f"Could not parse tfvars_override for {deployment_id}")

    # Fall back to the original tfvars column
    base_col = getattr(dep, "tfvars", None)
    if base_col:
        try:
            return json.loads(base_col)
        except (json.JSONDecodeError, TypeError):
            logger.warning(f"Could not parse tfvars for {deployment_id}")

    return {}


def write_deployment_tfvars(deployment_id: str, data: dict, db) -> None:
    """
    Persist the tfvars dict back to the deployment's `tfvars_override` DB column.
    Also attempts to update GitHub if github_service is available and configured.
    """
    from app.models.deployment import Deployment
    from app.config import settings

    dep = db.query(Deployment).filter(Deployment.id == deployment_id).first()
    if not dep:
        raise ValueError(f"Deployment {deployment_id} not found")

    # Persist to DB override column
    dep.tfvars_override = json.dumps(data)
    db.commit()
    logger.info(f"Saved tfvars_override for deployment {deployment_id}")

    # Best-effort GitHub sync
    if settings.github_token and settings.github_org:
        try:
            from app.services.github_service import update_file
            hcl_content = serialize_tfvars(data)
            update_file(
                path=f"deployments/{deployment_id}/terraform.tfvars",
                content=hcl_content,
                message=f"chore: update tfvars for {deployment_id} via API",
            )
            logger.info(f"Synced tfvars to GitHub for {deployment_id}")
        except Exception as e:
            logger.warning(f"GitHub sync failed for {deployment_id} (non-fatal): {e}")
