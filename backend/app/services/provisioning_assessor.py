"""
Provisioning Assessor — Stage 1 of the 4-stage cost optimisation pipeline.

Generates targeted Q&A questions for a resource request using Gemini AI,
then analyses the answers and returns a sizing verdict.
"""
import json
import asyncio
import logging
from typing import Optional
from app.config import settings

logger = logging.getLogger(__name__)


# ── Static question bank (fallback when AI is unavailable) ───────────────────
STATIC_QUESTIONS: dict[str, list[dict]] = {
    "virtual_machine": [
        {"id": "q1", "text": "What is the peak number of concurrent users you expect?",
         "type": "select", "options": ["1–10", "10–50", "50–200", "200+"]},
        {"id": "q2", "text": "Will this VM run 24/7 or only during business hours?",
         "type": "select", "options": ["24/7", "Business hours only", "On-demand"]},
        {"id": "q3", "text": "Is this for development/testing or production traffic?",
         "type": "select", "options": ["Development / Testing", "Staging", "Production"]},
        {"id": "q4", "text": "Do you need GPU processing?",
         "type": "select", "options": ["Yes — ML/AI workload", "No — CPU is sufficient"]},
        {"id": "q5", "text": "Expected monthly data transfer volume?",
         "type": "select", "options": ["< 1 GB", "1–10 GB", "10–100 GB", "> 100 GB"]},
    ],
    "storage_account": [
        {"id": "q1", "text": "How frequently will data be accessed?",
         "type": "select", "options": ["Frequently (hot)", "Occasionally (cool)", "Rarely (archive)"]},
        {"id": "q2", "text": "What is the expected storage size?",
         "type": "select", "options": ["< 100 GB", "100 GB – 1 TB", "1 TB – 10 TB", "> 10 TB"]},
        {"id": "q3", "text": "Do you need geo-redundancy?",
         "type": "select", "options": ["Yes — business critical", "No — LRS is fine"]},
    ],
    "virtual_network": [
        {"id": "q1", "text": "How many resources will use this VNet?",
         "type": "select", "options": ["1–5", "5–20", "20+"]},
        {"id": "q2", "text": "Do you need connectivity to on-premises?",
         "type": "select", "options": ["Yes — VPN/ExpressRoute needed", "No — cloud-only"]},
    ],
}


async def _call_gemini_for_questions(resource_config: dict) -> Optional[list[dict]]:
    """Use Gemini to generate context-aware assessment questions."""
    if not (settings.google_api_key or settings.google_api_key_secondary):
        return None
    try:
        from app.services.ai_service import _call_gemini_api
        prompt = (
            f"You are a cloud infrastructure advisor. A user wants to provision: {json.dumps(resource_config)}.\n"
            "Generate exactly 5 targeted questions to validate their resource sizing. "
            "Respond ONLY with a JSON array of objects: "
            '[{"id":"q1","text":"question text","type":"select","options":["opt1","opt2","opt3"]}]. '
            "No explanation, no markdown. Pure JSON only."
        )
        raw = await _call_gemini_api("You are a cloud infrastructure sizing advisor.", prompt, response_json=True)
        return json.loads(raw)
    except Exception as e:
        logger.warning(f"Gemini Q generation failed: {e}")
        return None


def get_assessment_questions(resource_config: dict) -> list[dict]:
    """
    Return assessment questions for the given resource config.
    Tries Gemini first; falls back to static question bank.
    """
    resource_type = resource_config.get("primary_resource", "virtual_machine")

    # Try AI-generated questions (run async in sync context)
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            # We're inside an async context — use the fallback to avoid nesting
            questions = None
        else:
            questions = loop.run_until_complete(_call_gemini_for_questions(resource_config))
        if questions and isinstance(questions, list):
            return questions[:5]
    except Exception as e:
        logger.warning(f"Async question generation unavailable: {e}")

    # Fallback: static questions by resource type
    return STATIC_QUESTIONS.get(resource_type, STATIC_QUESTIONS["virtual_machine"])


async def get_assessment_questions_async(resource_config: dict) -> list[dict]:
    """Async version for use inside FastAPI route handlers."""
    resource_type = resource_config.get("primary_resource", "virtual_machine")
    questions = await _call_gemini_for_questions(resource_config)
    if questions and isinstance(questions, list):
        return questions[:5]
    return STATIC_QUESTIONS.get(resource_type, STATIC_QUESTIONS["virtual_machine"])


def assess_sizing(
    form_data: dict,
    assessment_answers: dict[str, str],
) -> dict:
    """
    Analyse Q&A answers and return a sizing verdict.

    Returns:
        {
            "verdict": "appropriate" | "oversized" | "undersized",
            "recommended_sku": str | None,
            "current_sku": str | None,
            "cost_saving": float,
            "reasoning": str,
            "confidence": "high" | "medium" | "low",
        }
    """
    vm_size = form_data.get("vm_size", "Standard_B2ms")
    current_sku = vm_size

    # ── Rule-based assessment (reliable, no AI needed for sizing logic) ───────
    answers = {q: a.lower() for q, a in assessment_answers.items()}
    verdict = "appropriate"
    recommended_sku = None
    reasoning = "Based on your answers, the selected sizing appears appropriate."
    cost_saving = 0.0
    confidence = "medium"

    is_dev = any("dev" in v or "test" in v for v in answers.values())
    is_gpu = any("ml" in v or "gpu" in v for v in answers.values())
    has_low_users = any("1–10" in v or "10–50" in v for v in answers.values())
    is_biz_hours = any("business hours" in v for v in answers.values())

    vm_costs = {
        "Standard_B1s": 7.3, "Standard_B2s": 30.0,
        "Standard_B2ms": 60.0, "Standard_B4ms": 60.0, "Standard_D2s_v3": 70.0,
    }
    current_cost = vm_costs.get(vm_size, 60.0)

    if is_dev and vm_size in ("Standard_B4ms", "Standard_D2s_v3"):
        verdict = "oversized"
        recommended_sku = "Standard_B2ms"
        cost_saving = round(current_cost - 60.0, 2)
        reasoning = (
            "You indicated this is for development/testing, but selected a large SKU. "
            "Standard_B2ms is more than sufficient for dev work and costs ~$60/month vs "
            f"${current_cost}/month for {vm_size}."
        )
        confidence = "high"

    elif has_low_users and is_biz_hours and vm_size in ("Standard_B4ms", "Standard_D2s_v3", "Standard_B2s", "Standard_B2ms"):
        verdict = "oversized"
        recommended_sku = "Standard_B1s"
        cost_saving = round(current_cost - 7.3, 2)
        reasoning = (
            "You expect under 50 users and only need the VM during business hours. "
            "Standard_B1s (1 vCPU, 1 GB) would handle this load at ~$7/month. "
            "Consider auto-shutdown to save even more."
        )
        confidence = "high"

    elif is_gpu and vm_size in ("Standard_B1s", "Standard_B2s", "Standard_B2ms"):
        verdict = "undersized"
        recommended_sku = "Standard_NC6s_v3"
        cost_saving = -200.0   # negative = extra cost
        reasoning = (
            "You indicated GPU/ML workload but selected a CPU-only SKU. "
            "Consider an NC-series VM for ML workloads."
        )
        confidence = "high"

    return {
        "verdict": verdict,
        "recommended_sku": recommended_sku,
        "current_sku": current_sku,
        "cost_saving": cost_saving,
        "reasoning": reasoning,
        "confidence": confidence,
    }
