import logging
import docker
from datetime import datetime, timezone
from sqlalchemy.orm import Session
from app.database import SessionLocal
from app.models.deployment import Deployment
from app.models.request import InfraRequest
from app.schemas import (
    CreateRequestSchema, VirtualMachineConfig,
    StorageAccountConfig, VirtualNetworkConfig, PrivateEndpointConfig
)
from app.services.form_parser import parse_form_to_tfvars
from app.services.terraform_generator import generate_all
from app.workers.deployment_worker import create_tar_archive
from app.config import settings

logger = logging.getLogger(__name__)


def check_drift_for_all_deployments():
    """
    Scans all successful deployments and executes `terraform plan -detailed-exitcode`
    in sibling containers to detect configuration drift.
    """
    logger.info("Starting drift detection run...")
    db: Session = SessionLocal()
    try:
        deployments = db.query(Deployment).filter(Deployment.status == "success").all()
        logger.info(f"Found {len(deployments)} successful deployments to check for drift.")
        
        for dep in deployments:
            logger.info(f"Checking drift for deployment {dep.id} ({dep.project_name})...")
            req = db.query(InfraRequest).filter(InfraRequest.id == dep.request_id).first()
            if not req:
                logger.error(f"Originating InfraRequest {dep.request_id} not found for deployment {dep.id}.")
                continue

            # Generate Terraform files
            try:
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
                    expiry_date=req.expiry_date,
                    notes=req.notes,
                    natural_language_input=req.natural_language_input,
                )
                tfvars = parse_form_to_tfvars(schema)
                tf_files = generate_all(dep.id, tfvars)
            except Exception as e:
                logger.error(f"Failed to generate config files for drift check: {e}")
                continue

            container = None
            try:
                docker_client = docker.from_env()
                container_env = {
                    "ARM_CLIENT_ID": settings.arm_client_id or settings.azure_client_id,
                    "ARM_CLIENT_SECRET": settings.arm_client_secret or settings.azure_client_secret,
                    "ARM_TENANT_ID": settings.arm_tenant_id or settings.azure_tenant_id,
                    "ARM_SUBSCRIPTION_ID": settings.arm_subscription_id or settings.azure_subscription_id,
                }

                # -detailed-exitcode returns 0 for no changes, 2 for drift, and 1 for errors.
                cmd = "terraform init -no-color && terraform plan -detailed-exitcode -no-color"

                container = docker_client.containers.create(
                    image="terraform-worker:latest",
                    command=["/bin/bash", "-c", cmd],
                    environment=container_env,
                    working_dir=f"/workspace/deployments/{dep.id}",
                    detach=True,
                )

                # Inject tar configuration
                tar_data = create_tar_archive(dep.id, tf_files)
                container.put_archive("/workspace", tar_data)

                # Execute
                container.start()
                
                # Stream logs so execution prints in background, and collect logs in case of error
                logs = ""
                for chunk in container.logs(stream=True, follow=True):
                    logs += chunk.decode("utf-8", errors="replace")

                wait_result = container.wait()
                exit_code = wait_result.get("StatusCode", 0)
                logger.info(f"Drift check container for {dep.id} exited with status {exit_code}")

                # Update database based on exit code
                # Fetch fresh deployment record inside sub-transaction context
                db_item = db.query(Deployment).filter(Deployment.id == dep.id).first()
                if db_item:
                    db_item.last_drift_check = datetime.now(timezone.utc)
                    if exit_code == 2:
                        logger.warning(f"Drift detected for deployment {dep.id}!")
                        db_item.drift_detected = True
                    elif exit_code == 0:
                        logger.info(f"No drift detected for deployment {dep.id}.")
                        db_item.drift_detected = False
                    else:
                        logger.error(f"Drift check failed with exit code {exit_code}. Logs: {logs}")
                    db.commit()

            except Exception as ex:
                logger.error(f"Docker drift check execution error: {ex}")
            finally:
                if container:
                    try:
                        container.remove(force=True)
                    except Exception as e:
                        logger.error(f"Failed to remove container: {e}")

    except Exception as e:
        logger.error(f"Error in drift detector scheduler: {e}")
    finally:
        db.close()
