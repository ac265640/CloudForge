"""
AI router — endpoints for Claude-powered features.
All endpoints gracefully degrade if the Claude API is unavailable.
"""
import logging
from fastapi import APIRouter, HTTPException, Depends
from app.dependencies import get_current_user
from app.models.user import User

from app.schemas import ParseNaturalLanguageRequest, ParseNaturalLanguageResponse
from app.services import ai_service

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/ai", tags=["ai"])


@router.post("/parse-natural-language", response_model=ParseNaturalLanguageResponse)
async def parse_natural_language(
    payload: ParseNaturalLanguageRequest,
    current_user: User = Depends(get_current_user),
):
    """
    Takes plain English text and returns structured form fields.
    Falls back gracefully if Claude API is unavailable.

    Example input:
      "I need a Linux VM (Standard_B2s) and a storage account in Central India
       for a dev project called data-pipeline. Auto-destroy in 7 days."

    Example output:
      { "project_name": "data-pipeline", "environment": "dev", ... }
    """
    try:
        parsed = await ai_service.parse_natural_language(payload.text)
        fallback = parsed.pop("_fallback", False)
        return ParseNaturalLanguageResponse(
            parsed=parsed,
            confidence="high" if not fallback else "low",
            fallback=fallback,
        )
    except Exception as e:
        logger.error(f"NL parse endpoint error: {e}")
        raise HTTPException(status_code=500, detail=f"AI parsing failed: {str(e)}")


@router.post("/generate-receipt")
async def generate_receipt(
    payload: dict,
    current_user: User = Depends(get_current_user),
):
    """
    Takes a Terraform output JSON dict and returns a plain English receipt.
    Falls back to a formatted list if Claude API is unavailable.

    Body: { "terraform_output": {...}, "expiry_date": "2024-12-31" }
    """
    try:
        terraform_output = payload.get("terraform_output", {})
        expiry_date = payload.get("expiry_date")
        receipt = await ai_service.generate_receipt(terraform_output, expiry_date)
        return {"receipt": receipt}
    except Exception as e:
        logger.error(f"Receipt generation endpoint error: {e}")
        raise HTTPException(status_code=500, detail=f"Receipt generation failed: {str(e)}")
