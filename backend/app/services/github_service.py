"""
GitHub Service — No-op stub.

GitHub integration has been removed. Terraform files are stored directly
in the database (tfvars column) and Azure Blob Storage (Terraform state).
All functions return a skipped result so callers don't need to change.
"""
import logging

logger = logging.getLogger(__name__)


def commit_terraform_files(
    deployment_id: str,
    project_name: str,
    environment: str,
    tf_files: dict,
) -> dict:
    """
    No-op: Terraform files are stored in DB + Azure Blob.
    Returns a skipped result so the router doesn't need any changes.
    """
    logger.info(
        f"[GitHub stub] Skipping GitHub commit for deployment {deployment_id}. "
        "Files are stored in database and Azure Blob Storage."
    )
    return {
        "skipped": True,
        "branch": None,
        "pr_url": None,
    }


def update_file(
    deployment_id: str,
    filename: str,
    content: str,
) -> dict:
    """No-op stub for file updates."""
    logger.info(f"[GitHub stub] Skipping file update for {filename}.")
    return {"skipped": True}
