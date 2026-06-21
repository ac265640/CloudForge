"""
Requests router — handles submission and retrieval of infrastructure requests.

POST /requests/        → validate form, save to DB, generate Terraform, push to GitHub
GET  /requests/        → list all requests for the current user
GET  /requests/{id}    → get a single request
"""
import logging
import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.request import InfraRequest
from app.models.deployment import Deployment
from app.models.user import User
from app.schemas import CreateRequestSchema, RequestResponseSchema
from app.services.form_parser import parse_form_to_tfvars, estimate_daily_cost
from app.services.terraform_generator import generate_all
from app.services.github_service import commit_terraform_files
from app.dependencies import get_current_user

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/requests", tags=["requests"])


@router.post("/", response_model=dict, status_code=status.HTTP_201_CREATED)
async def create_request(
    payload: CreateRequestSchema,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Full request creation flow:
    1. Validate the form payload
    2. Save InfraRequest to database (assigned to current JWT user)
    3. Convert form → tfvars
    4. Generate Terraform files
    5. Commit to GitHub (if configured)
    6. Create a Deployment record (status=pending)
    7. Return the deployment ID for status tracking
    """
    # ── 1. Save request to DB ─────────────────────────────────────────────
    request_id = str(uuid.uuid4())
    infra_request = InfraRequest(
        id=request_id,
        user_id=current_user.id,
        project_name=payload.project_name,
        environment=payload.environment,
        region=payload.region,
        resource_group_name=payload.resource_group_name,
        virtual_machine_config=(
            payload.virtual_machine_config.model_dump()
            if payload.virtual_machine_config else None
        ),
        storage_account_config=(
            payload.storage_account_config.model_dump()
            if payload.storage_account_config else None
        ),
        virtual_network_config=(
            payload.virtual_network_config.model_dump()
            if payload.virtual_network_config else None
        ),
        private_endpoint_config=(
            payload.private_endpoint_config.model_dump()
            if payload.private_endpoint_config else None
        ),
        expiry_date=payload.expiry_date,
        notes=payload.notes,
        natural_language_input=payload.natural_language_input,
        status="submitted",
    )
    db.add(infra_request)
    db.flush()  # Get the ID without committing

    # ── 2. Generate Terraform ─────────────────────────────────────────────
    deployment_id = str(uuid.uuid4())
    tfvars = parse_form_to_tfvars(payload)
    tf_files = generate_all(deployment_id, tfvars)
    daily_cost = estimate_daily_cost(payload)

    # ── 3. Commit to GitHub ───────────────────────────────────────────────
    github_result = commit_terraform_files(
        deployment_id=deployment_id,
        project_name=payload.project_name,
        environment=payload.environment,
        tf_files=tf_files,
    )

    # ── 4. Create Deployment record ───────────────────────────────────────
    deployment = Deployment(
        id=deployment_id,
        request_id=request_id,
        user_id=current_user.id,
        project_name=payload.project_name,
        environment=payload.environment,
        region=payload.region,
        resource_group_name=payload.resource_group_name,
        status="pending",
        github_branch=github_result.get("branch"),
        github_pr_url=github_result.get("pr_url"),
        expiry_date=payload.expiry_date,
        estimated_daily_cost_usd=daily_cost,
        approval_token=str(uuid.uuid4()) if payload.environment == "prod" else None,
    )
    db.add(deployment)
    db.commit()

    logger.info(
        f"Created request {request_id} → deployment {deployment_id} "
        f"[{payload.project_name}/{payload.environment}]"
    )

    return {
        "request_id": request_id,
        "deployment_id": deployment_id,
        "status": "pending",
        "github_pr_url": github_result.get("pr_url"),
        "github_branch": github_result.get("branch"),
        "github_skipped": github_result.get("skipped", False),
        "terraform_files_generated": list(tf_files.keys()),
        "estimated_daily_cost_usd": daily_cost,
        "message": (
            "Request submitted. Deployment is pending approval."
            if payload.environment == "prod"
            else "Request submitted. Deployment queued."
        ),
    }


@router.get("/", response_model=list[RequestResponseSchema])
async def list_requests(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List all requests. Filters to current user's requests unless they are admin."""
    query = db.query(InfraRequest)
    if current_user.role != "admin":
        query = query.filter(InfraRequest.user_id == current_user.id)
    
    requests = query.order_by(InfraRequest.created_at.desc()).all()
    return requests


@router.get("/{request_id}", response_model=RequestResponseSchema)
async def get_request(
    request_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Get a single request by ID. Restricts access to owner / admin."""
    req = db.query(InfraRequest).filter(InfraRequest.id == request_id).first()
    if not req:
        raise HTTPException(status_code=404, detail="Request not found")
    if current_user.role != "admin" and req.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized to view this request.")
    return req


@router.get("/{request_id}/terraform")
async def get_terraform_preview(
    request_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Re-generate and return the Terraform files for a given request
    (useful for previewing before applying). Restricts access to owner / admin.
    """
    req = db.query(InfraRequest).filter(InfraRequest.id == request_id).first()
    if not req:
        raise HTTPException(status_code=404, detail="Request not found")
    if current_user.role != "admin" and req.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized to preview this request.")

    # Reconstruct the schema from stored data
    from app.schemas import (
        CreateRequestSchema, VirtualMachineConfig,
        StorageAccountConfig, VirtualNetworkConfig, PrivateEndpointConfig
    )
    schema = CreateRequestSchema(
        project_name=req.project_name,
        environment=req.environment,
        region=req.region,
        resource_group_name=req.resource_group_name,
        user_id=req.user_id,
        virtual_machine_config=(
            VirtualMachineConfig(**req.virtual_machine_config)
            if req.virtual_machine_config else None
        ),
        storage_account_config=(
            StorageAccountConfig(**req.storage_account_config)
            if req.storage_account_config else None
        ),
        virtual_network_config=(
            VirtualNetworkConfig(**req.virtual_network_config)
            if req.virtual_network_config else None
        ),
        private_endpoint_config=(
            PrivateEndpointConfig(**req.private_endpoint_config)
            if req.private_endpoint_config else None
        ),
    )
    tfvars = parse_form_to_tfvars(schema)
    # Use request_id as placeholder deployment_id for preview
    tf_files = generate_all(f"preview-{request_id[:8]}", tfvars)
    return {"files": tf_files, "tfvars": tfvars}
