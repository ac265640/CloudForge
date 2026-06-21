"""
Notification Service — Sends alerts and approval requests to Microsoft Teams.
Gracefully degrades if TEAMS_WEBHOOK_URL is not configured.
"""
import logging
import requests
from app.config import settings

logger = logging.getLogger(__name__)


def send_teams_message(payload: dict) -> bool:
    """Helper to send a payload to the configured Teams webhook."""
    if not settings.teams_webhook_url:
        logger.info("Teams webhook not configured — skipping notification")
        return False

    try:
        response = requests.post(
            settings.teams_webhook_url,
            json=payload,
            headers={"Content-Type": "application/json"},
            timeout=10,
        )
        if response.status_code >= 400:
            logger.error(f"Teams webhook returned status {response.status_code}: {response.text}")
            return False
        return True
    except Exception as e:
        logger.error(f"Failed to send Teams notification: {e}")
        return False


def send_approval_request(deployment) -> bool:
    """
    Sends a message card to Teams asking for approval for a production deployment or decommission.
    """
    if not deployment.approval_token:
        logger.warning(f"No approval token for deployment {deployment.id} — skipping notification")
        return False

    approve_url = f"{settings.approval_base_url}/approvals/{deployment.approval_token}/approve"
    reject_url = f"{settings.approval_base_url}/approvals/{deployment.approval_token}/reject"

    is_decom = deployment.status == "pending_decommission_approval"
    theme_color = "d60000" if is_decom else "F8A100"
    title = "Production Decommission Approval Required" if is_decom else "Production Deployment Approval Required"
    summary = (
        f"Decommission Approval Required: {deployment.project_name} ({deployment.environment.upper()})"
        if is_decom
        else f"Approval Required: {deployment.project_name} ({deployment.environment.upper()})"
    )
    action_text = "DECOMMISSION (DESTROY)" if is_decom else "DEPLOY (APPLY)"

    payload = {
        "@type": "MessageCard",
        "@context": "http://schema.org/extensions",
        "themeColor": theme_color,
        "summary": summary,
        "title": title,
        "sections": [
            {
                "activityTitle": f"Project: {deployment.project_name}",
                "activitySubtitle": f"Requested by {deployment.user_id}",
                "facts": [
                    {"name": "Action", "value": action_text},
                    {"name": "Environment", "value": deployment.environment.upper()},
                    {"name": "Region", "value": deployment.region},
                    {"name": "Resource Group", "value": deployment.resource_group_name},
                    {"name": "Est. Daily Cost", "value": f"${deployment.estimated_daily_cost_usd:.4f} USD"},
                    {"name": "Expiry Date", "value": str(deployment.expiry_date) if deployment.expiry_date else "Never"},
                ],
                "markdown": True,
            }
        ],
        "potentialAction": [
            {
                "@type": "OpenUri",
                "name": "Approve",
                "targets": [{"os": "default", "uri": approve_url}],
            },
            {
                "@type": "OpenUri",
                "name": "Reject",
                "targets": [{"os": "default", "uri": reject_url}],
            },
        ],
    }

    logger.info(f"Sending approval request for deployment {deployment.id} ({action_text})")
    return send_teams_message(payload)


def send_deployment_status(deployment) -> bool:
    """
    Sends a status card to Teams after a deployment completes or fails.
    """
    status = deployment.status.upper()
    color = "00B900"  # Green
    title = f"Deployment Success: {deployment.project_name}"

    if deployment.status == "failed":
        color = "d60000"  # Red
        title = f"Deployment Failed: {deployment.project_name}"
    elif deployment.status == "destroyed":
        color = "808080"  # Grey
        title = f"Deployment Decommissioned: {deployment.project_name}"

    detail_url = f"http://localhost:3001/deployments/{deployment.id}"

    payload = {
        "@type": "MessageCard",
        "@context": "http://schema.org/extensions",
        "themeColor": color,
        "summary": f"Deployment {deployment.project_name} is {status}",
        "title": title,
        "sections": [
            {
                "activityTitle": f"Deployment ID: {deployment.id}",
                "facts": [
                    {"name": "Environment", "value": deployment.environment.upper()},
                    {"name": "Status", "value": status},
                    {"name": "Region", "value": deployment.region},
                    {"name": "Resource Group", "value": deployment.resource_group_name},
                    {"name": "Est. Daily Cost", "value": f"${deployment.estimated_daily_cost_usd:.4f} USD"},
                ],
                "markdown": True,
            }
        ],
        "potentialAction": [
            {
                "@type": "OpenUri",
                "name": "View in Console",
                "targets": [{"os": "default", "uri": detail_url}],
            }
        ],
    }

    # If there is a PR, add it as a link
    if deployment.github_pr_url:
        payload["potentialAction"].append({
            "@type": "OpenUri",
            "name": "View GitHub PR",
            "targets": [{"os": "default", "uri": deployment.github_pr_url}],
        })

    logger.info(f"Sending status update ({status}) for deployment {deployment.id}")
    return send_teams_message(payload)


def send_expiry_warning(deployment) -> bool:
    """
    Sends a warning alert to Teams indicating deployment is expiring within 24 hours.
    """
    detail_url = f"http://localhost:3001/deployments/{deployment.id}"
    payload = {
        "@type": "MessageCard",
        "@context": "http://schema.org/extensions",
        "themeColor": "E0A800",  # Dark yellow / gold
        "summary": f"Decommission Warning: {deployment.project_name} expires soon",
        "title": "Decommission Warning: Expiring within 24 hours",
        "sections": [
            {
                "activityTitle": f"Project: {deployment.project_name}",
                "activitySubtitle": f"Deploy ID: {deployment.id}",
                "facts": [
                    {"name": "Environment", "value": deployment.environment.upper()},
                    {"name": "Resource Group", "value": deployment.resource_group_name},
                    {"name": "Expiry Date", "value": str(deployment.expiry_date)},
                ],
                "markdown": True,
            }
        ],
        "potentialAction": [
            {
                "@type": "OpenUri",
                "name": "Extend Expiry",
                "targets": [{"os": "default", "uri": detail_url}],
            }
        ],
    }
    logger.info(f"Sending decommissioning warning for deployment {deployment.id}")
    return send_teams_message(payload)
