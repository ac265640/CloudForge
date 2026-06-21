import asyncio
import json
import logging
import uuid
from typing import Optional
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status, BackgroundTasks
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from pydantic import BaseModel

from app.database import get_db, SessionLocal
from app.models.deployment import Deployment
from app.models.user import User
from app.config import settings
from app.services.notification_service import send_approval_request
from app.dependencies import get_current_user, require_admin

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/deployments", tags=["deployments"])


class ExpiryUpdateSchema(BaseModel):
    expiry_date: Optional[datetime] = None


def queue_deployment_action(deployment_id: str, action: str, background_tasks: BackgroundTasks) -> bool:
    """Helper to send execution jobs to Service Bus queue, or fall back to local background tasks."""
    if not settings.service_bus_connection_string:
        logger.info(
            f"SERVICE_BUS_CONNECTION_STRING is blank. "
            f"Running deployment {deployment_id} ({action}) locally in background."
        )
        from app.workers.deployment_worker import process_deployment
        background_tasks.add_task(process_deployment, deployment_id, action)
        return True

    try:
        from azure.servicebus import ServiceBusClient, ServiceBusMessage
        
        client = ServiceBusClient.from_connection_string(settings.service_bus_connection_string)
        with client:
            sender = client.get_queue_sender(settings.service_bus_queue_name)
            with sender:
                message = ServiceBusMessage(json.dumps({"deployment_id": deployment_id, "action": action}))
                sender.send_messages(message)
        
        logger.info(f"Queued action '{action}' for deployment {deployment_id} to Service Bus.")
        return True
    except Exception as e:
        logger.error(f"Failed to queue to Service Bus: {e}. Falling back to local run.")
        from app.workers.deployment_worker import process_deployment
        background_tasks.add_task(process_deployment, deployment_id, action)
        return False


@router.get("/")
async def list_deployments(
    status_filter: Optional[str] = None,
    environment_filter: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Retrieve list of deployments for a user with optional filters."""
    query = db.query(Deployment)
    if current_user.role != "admin":
        query = query.filter(Deployment.user_id == current_user.id)
        
    if status_filter:
        query = query.filter(Deployment.status == status_filter)
    if environment_filter:
        query = query.filter(Deployment.environment == environment_filter)
    
    deployments = query.order_by(Deployment.created_at.desc()).all()
    return deployments


@router.get("/{deployment_id}")
async def get_deployment(
    deployment_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Get complete deployment details."""
    deployment = db.query(Deployment).filter(Deployment.id == deployment_id).first()
    if not deployment:
        raise HTTPException(status_code=404, detail="Deployment not found")
    if current_user.role != "admin" and deployment.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized to view this deployment.")
    return deployment


@router.post("/{deployment_id}/trigger")
async def trigger_deployment(
    deployment_id: str,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Triggers deployment execution.
    - If 'prod' environment, sets status to pending_approval and alerts Teams.
    - Otherwise, pushes deployment message to Service Bus (or runs local background task if offline).
    """
    deployment = db.query(Deployment).filter(Deployment.id == deployment_id).first()
    if not deployment:
        raise HTTPException(status_code=404, detail="Deployment not found")

    if current_user.role != "admin" and deployment.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized to trigger this deployment.")

    if deployment.status in ("running", "success"):
        raise HTTPException(
            status_code=400,
            detail=f"Cannot trigger deployment in '{deployment.status}' status."
        )

    # ── Approval Workflow for Prod ────────────────────────────────────────
    if deployment.environment == "prod" and not deployment.approved_at:
        deployment.status = "pending_approval"
        if not deployment.approval_token:
            deployment.approval_token = str(uuid.uuid4())
        db.commit()

        # Send approval request to Teams
        send_approval_request(deployment)

        return {
            "message": "Production deployment requires approval. Teams request sent.",
            "status": "pending_approval",
            "approval_required": True,
        }

    # ── Queue / Run Deployment ────────────────────────────────────────────
    deployment.status = "queued"
    db.commit()

    offline = not settings.service_bus_connection_string
    queue_deployment_action(deployment_id, "apply", background_tasks)

    return {
        "message": "Deployment task queued successfully.",
        "status": "queued",
        "offline_mode": offline,
    }


@router.delete("/{deployment_id}")
async def decommission_deployment(
    deployment_id: str,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Triggers decommission (terraform destroy).
    - Gated by approval if environment is production.
    - Queues destroy action on Service Bus / local execution queue otherwise.
    """
    deployment = db.query(Deployment).filter(Deployment.id == deployment_id).first()
    if not deployment:
        raise HTTPException(status_code=404, detail="Deployment not found")

    if current_user.role != "admin" and deployment.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized to decommission this deployment.")

    if deployment.status in ("pending_approval", "pending_decommission_approval", "running", "decommissioning", "queued"):
        raise HTTPException(
            status_code=400,
            detail=f"Cannot decommission in current state '{deployment.status}'."
        )

    # ── Approval Workflow for Prod Destroy ────────────────────────────────
    if deployment.environment == "prod" and deployment.status != "pending_decommission_approval":
        deployment.status = "pending_decommission_approval"
        deployment.approval_token = str(uuid.uuid4())
        db.commit()

        # Send decommission approval request to Teams
        send_approval_request(deployment)

        return {
            "message": "Production decommissioning requires approval. Teams request sent.",
            "status": "pending_decommission_approval",
            "approval_required": True,
        }

    # ── Queue Decommission ────────────────────────────────────────────────
    deployment.status = "queued"
    db.commit()

    offline = not settings.service_bus_connection_string
    queue_deployment_action(deployment_id, "destroy", background_tasks)

    return {
        "message": "Decommission task queued successfully.",
        "status": "queued",
        "offline_mode": offline,
    }


@router.patch("/{deployment_id}/expiry")
async def update_deployment_expiry(
    deployment_id: str,
    payload: ExpiryUpdateSchema,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Updates the deployment auto-destroy expiry date."""
    deployment = db.query(Deployment).filter(Deployment.id == deployment_id).first()
    if not deployment:
        raise HTTPException(status_code=404, detail="Deployment not found")
    
    if current_user.role != "admin" and deployment.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized to modify this expiry date.")
    
    deployment.expiry_date = payload.expiry_date
    deployment.expiry_warning_sent = False  # Reset warning trigger
    db.commit()
    
    return {
        "message": "Expiry date updated successfully.",
        "expiry_date": deployment.expiry_date,
    }


@router.post("/nuke")
async def nuke_deployments(
    background_tasks: BackgroundTasks,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """
    Emergency Nuke: Trigger destroy workflow for all active non-prod deployments.
    """
    active_deployments = (
        db.query(Deployment)
        .filter(Deployment.environment != "prod")
        .filter(Deployment.status.in_(["success", "failed", "destroy_failed"]))
        .all()
    )

    count = 0
    for dep in active_deployments:
        dep.status = "queued"
        db.add(dep)
        queue_deployment_action(dep.id, "destroy", background_tasks)
        count += 1

    db.commit()
    logger.info(f"Emergency nuke triggered for {count} non-prod deployments.")
    
    return {
        "message": f"Emergency decommission triggered for {count} deployments.",
        "nuked_count": count,
    }


@router.get("/{deployment_id}/status")
async def get_deployment_status(
    deployment_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Fetch light-weight status and telemetry summary."""
    deployment = db.query(Deployment).filter(Deployment.id == deployment_id).first()
    if not deployment:
        raise HTTPException(status_code=404, detail="Deployment not found")
    if current_user.role != "admin" and deployment.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized to view status details.")
    return {
        "id": deployment.id,
        "status": deployment.status,
        "attempt_count": deployment.attempt_count,
        "max_attempts": deployment.max_attempts,
        "created_at": deployment.created_at,
        "deployed_at": deployment.deployed_at,
        "estimated_daily_cost_usd": deployment.estimated_daily_cost_usd,
    }


@router.get("/{deployment_id}/logs")
async def stream_deployment_logs(
    deployment_id: str,
    token: Optional[str] = None,
    db: Session = Depends(get_db),
):
    """
    Server-Sent Events (SSE) endpoint to stream Terraform logs in real time.
    """
    is_offline = not settings.azure_tenant_id or not settings.azure_client_id
    if not is_offline:
        # Require JWT authentication (supports token via query param for EventSource compatibility)
        from fastapi.security import HTTPAuthorizationCredentials
        creds = None
        if token:
            creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)
        
        try:
            current_user = await get_current_user(credentials=creds, db=db)
            dep = db.query(Deployment).filter(Deployment.id == deployment_id).first()
            if not dep:
                raise HTTPException(status_code=404, detail="Deployment not found")
            if current_user.role != "admin" and dep.user_id != current_user.id:
                raise HTTPException(status_code=403, detail="Not authorized to access logs.")
        except Exception as e:
            raise HTTPException(status_code=401, detail=f"Authentication failed: {str(e)}")

    async def log_generator():
        last_pos = 0
        while True:
            # Open and close session inside loop to avoid connection leakage/staleness
            db = SessionLocal()
            try:
                dep = db.query(Deployment).filter(Deployment.id == deployment_id).first()
                if not dep:
                    yield "data: [ERROR] Deployment not found\n\n"
                    break

                logs = dep.terraform_logs or ""
                if len(logs) > last_pos:
                    new_logs = logs[last_pos:]
                    last_pos = len(logs)
                    for line in new_logs.splitlines():
                        yield f"data: {line}\n\n"

                if dep.status in ("success", "failed", "destroyed", "rejected", "destroy_failed"):
                    yield "data: [DONE]\n\n"
                    break
            except Exception as e:
                logger.error(f"Error in log generator SSE: {e}")
                yield f"data: [ERROR] {str(e)}\n\n"
                break
            finally:
                db.close()

            await asyncio.sleep(1)

    return StreamingResponse(log_generator(), media_type="text/event-stream")
