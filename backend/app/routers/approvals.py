from datetime import datetime, timezone
import json
import logging

from fastapi import APIRouter, Depends, HTTPException, status, BackgroundTasks
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.deployment import Deployment
from app.config import settings

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/approvals", tags=["approvals"])


def get_html_template(title: str, message: str, is_success: bool = True) -> str:
    """Returns a basic premium styled HTML response to render in the browser."""
    color = "#4ade80" if is_success else "#f87171"
    bg = "#0f172a"
    card_bg = "#1e293b"
    return f"""
    <!DOCTYPE html>
    <html>
    <head>
        <title>{title}</title>
        <meta charset="utf-8">
        <meta name="viewport" content="width=device-width, initial-scale=1">
        <style>
            body {{
                font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
                background-color: {bg};
                color: #f1f5f9;
                display: flex;
                align-items: center;
                justify-content: center;
                height: 100vh;
                margin: 0;
            }}
            .card {{
                background-color: {card_bg};
                border: 1px solid #334155;
                border-radius: 16px;
                padding: 32px;
                text-align: center;
                max-width: 450px;
                box-shadow: 0 10px 15px -3px rgba(0, 0, 0, 0.3);
            }}
            .icon {{
                font-size: 48px;
                color: {color};
                margin-bottom: 16px;
            }}
            h1 {{
                font-size: 24px;
                margin-top: 0;
                color: #ffffff;
            }}
            p {{
                font-size: 16px;
                color: #94a3b8;
                line-height: 1.5;
            }}
            .badge {{
                display: inline-block;
                padding: 6px 12px;
                border-radius: 9999px;
                font-size: 12px;
                font-weight: 600;
                background-color: #334155;
                color: {color};
                margin-top: 16px;
            }}
        </style>
    </head>
    <body>
        <div class="card">
            <div class="icon">{"✓" if is_success else "✗"}</div>
            <h1>{title}</h1>
            <p>{message}</p>
            <div class="badge">InfraPlatform Approvals</div>
        </div>
    </body>
    </html>
    """


@router.get("/{token}/approve", response_class=HTMLResponse)
async def approve_deployment(
    token: str,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    """Approves a deployment/decommission and queues it for execution."""
    deployment = db.query(Deployment).filter(Deployment.approval_token == token).first()
    if not deployment:
        return HTMLResponse(
            content=get_html_template("Invalid Token", "The approval token provided is invalid or has expired.", False),
            status_code=404
        )

    if deployment.status not in ("pending_approval", "pending_decommission_approval"):
        return HTMLResponse(
            content=get_html_template(
                "Already Processed",
                f"This deployment has already been processed and is currently '{deployment.status}'.",
                False
            ),
            status_code=400
        )

    action = "destroy" if deployment.status == "pending_decommission_approval" else "apply"

    # Update approval status
    deployment.status = "queued"
    deployment.approved_at = datetime.now(timezone.utc)
    deployment.approved_by = "Teams Approver"
    db.commit()

    logger.info(f"Deployment {deployment.id} approved for '{action}' via token.")

    # Queue execution
    if not settings.service_bus_connection_string:
        logger.info(f"Offline mode: Running deployment {deployment.id} ({action}) via background tasks.")
        from app.workers.deployment_worker import process_deployment
        background_tasks.add_task(process_deployment, deployment.id, action)
        title_action = "Decommission" if action == "destroy" else "Deployment"
        action_msg = "decommissioned" if action == "destroy" else "deployed"
        return HTMLResponse(
            content=get_html_template(
                f"{title_action} Approved",
                f"Project <b>{deployment.project_name}</b> has been approved and queued to be {action_msg} locally."
            )
        )

    try:
        from azure.servicebus import ServiceBusClient, ServiceBusMessage
        
        client = ServiceBusClient.from_connection_string(settings.service_bus_connection_string)
        with client:
            sender = client.get_queue_sender(settings.service_bus_queue_name)
            with sender:
                message = ServiceBusMessage(json.dumps({"deployment_id": deployment.id, "action": action}))
                sender.send_messages(message)
        
        title_action = "Decommission" if action == "destroy" else "Deployment"
        action_msg = "destroyed" if action == "destroy" else "deployed"
        return HTMLResponse(
            content=get_html_template(
                f"{title_action} Approved",
                f"Project <b>{deployment.project_name}</b> has been approved and queued for {action_msg} on Azure Service Bus."
            )
        )
    except Exception as e:
        logger.error(f"Failed to queue approved deployment to Service Bus: {e}. Running locally.")
        from app.workers.deployment_worker import process_deployment
        background_tasks.add_task(process_deployment, deployment.id, action)
        title_action = "Decommission" if action == "destroy" else "Deployment"
        return HTMLResponse(
            content=get_html_template(
                f"{title_action} Approved",
                f"Approved successfully. Service Bus was offline; action '{action}' triggered locally instead."
            )
        )


@router.get("/{token}/reject", response_class=HTMLResponse)
async def reject_deployment(
    token: str,
    db: Session = Depends(get_db),
):
    """Rejects a deployment or decommission request."""
    deployment = db.query(Deployment).filter(Deployment.approval_token == token).first()
    if not deployment:
        return HTMLResponse(
            content=get_html_template("Invalid Token", "The approval token provided is invalid or has expired.", False),
            status_code=404
        )

    if deployment.status not in ("pending_approval", "pending_decommission_approval"):
        return HTMLResponse(
            content=get_html_template(
                "Already Processed",
                f"This deployment request is already in status '{deployment.status}' and cannot be rejected.",
                False
            ),
            status_code=400
        )

    action = "destroy" if deployment.status == "pending_decommission_approval" else "apply"

    # Update status
    if action == "destroy":
        # Rejecting a decommission request keeps the resources active
        deployment.status = "success"
    else:
        deployment.status = "rejected"
        deployment.rejected_at = datetime.now(timezone.utc)
    
    db.commit()

    logger.info(f"Deployment {deployment.id} ({action}) was rejected via token.")

    if action == "destroy":
        return HTMLResponse(
            content=get_html_template(
                "Decommission Rejected",
                f"Decommissioning request for project <b>{deployment.project_name}</b> has been rejected. Resources are kept intact.",
                False
            )
        )
    else:
        return HTMLResponse(
            content=get_html_template(
                "Deployment Rejected",
                f"Deployment request for project <b>{deployment.project_name}</b> has been rejected.",
                False
            )
        )
