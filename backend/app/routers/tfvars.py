"""
tfvars.py — REST API router for CRUD operations on a deployment's terraform.tfvars.

Endpoints:
  GET    /tfvars/{deployment_id}          → read current tfvars as JSON
  PUT    /tfvars/{deployment_id}          → full replace (overwrite all keys)
  PATCH  /tfvars/{deployment_id}          → partial update (merge individual keys)
  DELETE /tfvars/{deployment_id}/key/{key}→ remove a single key
  POST   /tfvars/{deployment_id}/reset    → restore tfvars to original generated values

All endpoints are testable via Swagger at http://localhost:8001/docs
"""
import logging
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models.deployment import Deployment
from app.models.user import User
from app.services.tfvars_service import (
    read_deployment_tfvars,
    write_deployment_tfvars,
    serialize_tfvars,
)

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/tfvars",
    tags=["tfvars"],
)


# ── Pydantic schemas ──────────────────────────────────────────────────────────

class TfvarsResponse(BaseModel):
    """Response model for a tfvars read operation."""
    deployment_id: str
    project_name: str
    environment: str
    tfvars: dict[str, Any]
    has_override: bool
    hcl_preview: str


class TfvarsFullUpdateRequest(BaseModel):
    """Request body for PUT (full replace) — provide the complete new set of key-value pairs."""
    tfvars: dict[str, Any]


class TfvarsPatchRequest(BaseModel):
    """Request body for PATCH (partial update) — only the keys you want to change."""
    updates: dict[str, Any]


class TfvarsKeyDeleteResponse(BaseModel):
    deployment_id: str
    deleted_key: str
    tfvars: dict[str, Any]


# ── Helper ────────────────────────────────────────────────────────────────────

def _get_deployment_or_404(deployment_id: str, current_user: User, db: Session) -> Deployment:
    """Fetch deployment by ID and authorise the current user."""
    dep = db.query(Deployment).filter(Deployment.id == deployment_id).first()
    if not dep:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Deployment not found.")
    if current_user.role != "admin" and dep.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorised to access this deployment's tfvars.",
        )
    return dep


def _build_response(dep: Deployment, data: dict) -> TfvarsResponse:
    """Build a standardised TfvarsResponse from a deployment and its tfvars dict."""
    return TfvarsResponse(
        deployment_id=dep.id,
        project_name=dep.project_name,
        environment=dep.environment,
        tfvars=data,
        has_override=dep.tfvars_override is not None,
        hcl_preview=serialize_tfvars(data),
    )


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.get(
    "/{deployment_id}",
    response_model=TfvarsResponse,
    summary="Read tfvars",
    description=(
        "Returns the current terraform.tfvars key-value pairs for a deployment. "
        "If an override exists (set via PUT or PATCH), the override is returned. "
        "Otherwise, the original generated values are returned. "
        "Also includes a `hcl_preview` field showing what the actual .tfvars file would look like."
    ),
)
async def get_tfvars(
    deployment_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    dep = _get_deployment_or_404(deployment_id, current_user, db)
    data = read_deployment_tfvars(deployment_id, db)
    return _build_response(dep, data)


@router.put(
    "/{deployment_id}",
    response_model=TfvarsResponse,
    summary="Full replace tfvars",
    description=(
        "Completely replaces the deployment's tfvars with the supplied dict. "
        "**Warning:** this overwrites all existing keys — use PATCH to update individual keys. "
        "The `hcl_preview` in the response shows the resulting .tfvars content."
    ),
)
async def put_tfvars(
    deployment_id: str,
    body: TfvarsFullUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    dep = _get_deployment_or_404(deployment_id, current_user, db)

    if dep.status in ("running", "queued"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot modify tfvars while deployment is in '{dep.status}' state.",
        )

    write_deployment_tfvars(deployment_id, body.tfvars, db)
    return _build_response(dep, body.tfvars)


@router.patch(
    "/{deployment_id}",
    response_model=TfvarsResponse,
    summary="Partial update tfvars",
    description=(
        "Merges the supplied key-value pairs into the existing tfvars. "
        "Only the provided keys are changed — all other keys remain untouched. "
        "Use this to update individual variables without knowing the full state."
    ),
)
async def patch_tfvars(
    deployment_id: str,
    body: TfvarsPatchRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    dep = _get_deployment_or_404(deployment_id, current_user, db)

    if dep.status in ("running", "queued"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot modify tfvars while deployment is in '{dep.status}' state.",
        )

    # Read current values and merge
    current = read_deployment_tfvars(deployment_id, db)
    merged = {**current, **body.updates}
    write_deployment_tfvars(deployment_id, merged, db)
    return _build_response(dep, merged)


@router.delete(
    "/{deployment_id}/key/{key}",
    response_model=TfvarsKeyDeleteResponse,
    summary="Delete a single tfvars key",
    description=(
        "Removes a single key from the deployment's tfvars. "
        "Raises 404 if the key does not exist. "
        "Raises 409 if the deployment is currently running."
    ),
)
async def delete_tfvars_key(
    deployment_id: str,
    key: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    dep = _get_deployment_or_404(deployment_id, current_user, db)

    if dep.status in ("running", "queued"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot modify tfvars while deployment is in '{dep.status}' state.",
        )

    current = read_deployment_tfvars(deployment_id, db)
    if key not in current:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Key '{key}' not found in tfvars.",
        )

    del current[key]
    write_deployment_tfvars(deployment_id, current, db)

    return TfvarsKeyDeleteResponse(
        deployment_id=deployment_id,
        deleted_key=key,
        tfvars=current,
    )


@router.post(
    "/{deployment_id}/reset",
    response_model=TfvarsResponse,
    summary="Reset tfvars to original generated values",
    description=(
        "Discards any manual overrides and restores the tfvars to the original values "
        "that were auto-generated when the deployment was created. "
        "This clears the `tfvars_override` column — the next read will return the originals."
    ),
)
async def reset_tfvars(
    deployment_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    dep = _get_deployment_or_404(deployment_id, current_user, db)

    if dep.status in ("running", "queued"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot reset tfvars while deployment is in '{dep.status}' state.",
        )

    # Clear the override — next read falls back to original tfvars column
    dep.tfvars_override = None
    db.commit()
    logger.info(f"Reset tfvars_override for deployment {deployment_id}")

    original = dict(dep.tfvars) if dep.tfvars else {}
    return _build_response(dep, original)


@router.get(
    "/{deployment_id}/export",
    summary="Export tfvars as raw HCL text",
    description=(
        "Returns the current tfvars as a raw HCL-formatted .tfvars file body "
        "(plain text, not JSON). Useful for copy-pasting directly into a file or CI pipeline."
    ),
)
async def export_tfvars_hcl(
    deployment_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from fastapi.responses import PlainTextResponse
    _get_deployment_or_404(deployment_id, current_user, db)
    data = read_deployment_tfvars(deployment_id, db)
    hcl = serialize_tfvars(data)
    return PlainTextResponse(
        content=hcl,
        media_type="text/plain",
        headers={"Content-Disposition": f'attachment; filename="terraform-{deployment_id}.tfvars"'},
    )
