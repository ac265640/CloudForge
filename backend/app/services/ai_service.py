"""
AI Service — wraps the Google Gemini API (primary with secondary key failover).

Rules:
- Prefers Gemini primary key (GOOGLE_API_KEY).
- Automatically fails over to GOOGLE_API_KEY_SECONDARY if primary fails.
- Gracefully degrades to local mock if both keys are unavailable.
"""
import json
import logging
import httpx
from typing import Optional

from app.config import settings

logger = logging.getLogger(__name__)


# ── Helper for Failover API Calls ────────────────────────────────────────────

async def _call_gemini_api(system_prompt: str, content: str, response_json: bool = False) -> str:
    """
    Calls Google Gemini 2.5 Flash generateContent endpoint.
    Automatically fails over to GOOGLE_API_KEY_SECONDARY if GOOGLE_API_KEY fails.
    """
    keys_to_try = []
    if settings.google_api_key:
        keys_to_try.append((settings.google_api_key, "primary"))
    if settings.google_api_key_secondary:
        keys_to_try.append((settings.google_api_key_secondary, "secondary"))

    if not keys_to_try:
        raise ValueError("No Google API keys configured.")

    last_error = None
    for key, key_type in keys_to_try:
        try:
            logger.info(f"Attempting Gemini API call using {key_type} key...")
            url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={key}"

            payload = {
                "systemInstruction": {
                    "parts": [{"text": system_prompt}]
                },
                "contents": [
                    {"parts": [{"text": content}]}
                ]
            }

            if response_json:
                payload["generationConfig"] = {
                    "responseMimeType": "application/json"
                }

            async with httpx.AsyncClient(timeout=30.0) as client:
                res = await client.post(url, json=payload)
                res.raise_for_status()
                res_json = res.json()

                generated_text = res_json["candidates"][0]["content"]["parts"][0]["text"].strip()
                logger.info(f"Gemini API succeeded using {key_type} key.")
                return generated_text
        except Exception as e:
            logger.warning(f"Gemini API failed with {key_type} key: {e}")
            last_error = e

    raise last_error or RuntimeError("Gemini API failed across all configured keys.")


# ── Natural Language → Form Fields ───────────────────────────────────────────

PARSE_SYSTEM_PROMPT = """You are an Azure infrastructure assistant.
The user will describe what Azure resources they want in plain English.
Extract the requested information and return ONLY a valid JSON object with these exact keys:

{
  "project_name": "<lowercase, hyphens only, e.g. my-project>",
  "environment": "<dev|staging|prod>",
  "region": "<azure region slug e.g. centralindia, eastus, westeurope>",
  "resource_group_name": "<suggested RG name>",
  "virtual_machine": {
    "enabled": true/false,
    "os_type": "Linux|Windows",
    "size": "<azure vm sku e.g. Standard_B2s>",
    "admin_username": "<username>"
  },
  "storage_account": {
    "enabled": true/false,
    "account_tier": "Standard|Premium",
    "replication_type": "LRS|GRS|ZRS"
  },
  "virtual_network": {
    "enabled": true/false,
    "address_space": "10.0.0.0/16",
    "subnet_name": "default",
    "subnet_prefix": "10.0.1.0/24"
  },
  "private_endpoint": {
    "enabled": false,
    "target_resource": "storage|sql",
    "subresource_names": ["blob"]
  },
  "notes": "<any extra info from the user>",
  "expiry_days": <number of days until auto-destroy, or null>
}

If a value is not mentioned, use sensible defaults.
Return ONLY the JSON object, no explanation."""


async def parse_natural_language(text: str) -> dict:
    """
    Call Gemini to parse plain English into structured form fields.
    Falls back to an empty form skeleton if Gemini is unavailable.
    """
    if settings.google_api_key or settings.google_api_key_secondary:
        try:
            raw_text = await _call_gemini_api(
                PARSE_SYSTEM_PROMPT,
                f"User description of resources: {text}",
                response_json=True
            )
            parsed = json.loads(raw_text)
            parsed["_fallback"] = False
            return parsed
        except Exception as e:
            logger.error(f"Gemini natural language parsing failed: {e}")

    logger.warning("Gemini unavailable — returning empty form skeleton")
    return _fallback_parse(text)


def _fallback_parse(text: str) -> dict:
    """Minimal fallback when Gemini is unavailable."""
    return {
        "project_name": "",
        "environment": "dev",
        "region": "centralindia",
        "resource_group_name": "",
        "virtual_machine": {"enabled": False, "os_type": "Linux", "size": "Standard_B2ms", "admin_username": "azureuser"},
        "storage_account": {"enabled": False, "account_tier": "Standard", "replication_type": "LRS"},
        "virtual_network": {"enabled": False, "address_space": "10.0.0.0/16", "subnet_name": "default", "subnet_prefix": "10.0.1.0/24"},
        "private_endpoint": {"enabled": False, "target_resource": "storage", "subresource_names": ["blob"]},
        "notes": text,
        "expiry_days": None,
        "_fallback": True,
    }


# ── Plain English Deployment Receipt ─────────────────────────────────────────

RECEIPT_SYSTEM_PROMPT = """You are an Azure infrastructure assistant.
The user will give you raw Terraform output JSON from a successful deployment.
Convert it into a clear, friendly, non-technical summary that a business user can understand.
Include:
- What resources were created
- Their names and locations
- Any important endpoints or IDs the user should know
- A note that resources will be auto-destroyed on the expiry date (if provided)
Keep it under 200 words. Use plain English, no Terraform jargon."""


async def generate_receipt(terraform_output: dict, expiry_date: Optional[str] = None) -> str:
    """
    Generate a plain English receipt from Terraform output JSON.
    """
    content = json.dumps(terraform_output, indent=2)
    if expiry_date:
        content += f"\n\nAuto-destroy scheduled for: {expiry_date}"

    if settings.google_api_key or settings.google_api_key_secondary:
        try:
            return await _call_gemini_api(RECEIPT_SYSTEM_PROMPT, content, response_json=False)
        except Exception as e:
            logger.error(f"Gemini receipt generation failed: {e}")

    return _fallback_receipt(terraform_output)


def _fallback_receipt(terraform_output: dict) -> str:
    lines = ["Deployment completed successfully.\n\nResources created:"]
    for key, val in terraform_output.items():
        if isinstance(val, dict) and "value" in val:
            lines.append(f"  • {key}: {val['value']}")
        else:
            lines.append(f"  • {key}: {val}")
    return "\n".join(lines)
