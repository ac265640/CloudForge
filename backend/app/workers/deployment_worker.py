"""
Deployment Worker — Polls Azure Service Bus for deployment jobs and executes
Terraform inside ephemeral Docker containers using the Docker SDK.
"""
import io
import json
import logging
import tarfile
import asyncio
from datetime import datetime, timezone
import docker

from app.config import settings
from app.database import SessionLocal
from app.models.deployment import Deployment
from app.models.request import InfraRequest
from app.schemas import (
    CreateRequestSchema, VirtualMachineConfig,
    StorageAccountConfig, VirtualNetworkConfig, PrivateEndpointConfig
)
from app.services.form_parser import parse_form_to_tfvars
from app.services.terraform_generator import generate_all
from app.services.ai_service import generate_receipt
from app.services.notification_service import send_deployment_status

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def create_tar_archive(deployment_id: str, files: dict[str, str]) -> bytes:
    """Creates an in-memory tar archive of generated Terraform configuration files and modules."""
    tar_stream = io.BytesIO()
    with tarfile.open(fileobj=tar_stream, mode="w") as tar:
        # Add generated files inside deployments/{deployment_id}/
        for filename, content in files.items():
            content_bytes = content.encode("utf-8")
            tarinfo = tarfile.TarInfo(name=f"deployments/{deployment_id}/{filename}")
            tarinfo.size = len(content_bytes)
            tar.addfile(tarinfo, io.BytesIO(content_bytes))
        
        import os
        modules_path = "/app/terraform-modules"
        if not os.path.exists(modules_path):
            # Fallback for running locally on host
            modules_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "terraform-modules"))
        if os.path.exists(modules_path):
            tar.add(modules_path, arcname="terraform-modules")
        else:
            logger.warning(f"terraform-modules directory not found at {modules_path}!")
            
    return tar_stream.getvalue()


async def process_deployment(deployment_id: str, action: str = "apply"):
    """
    Spins up the ephemeral terraform-worker container, injects TF files,
    runs tf commands, and streams execution output logs to DB in real-time.
    """
    logger.info(f"Starting execution for deployment {deployment_id} ({action})...")
    db = SessionLocal()
    deployment = db.query(Deployment).filter(Deployment.id == deployment_id).first()
    if not deployment:
        logger.error(f"Deployment {deployment_id} not found in database.")
        db.close()
        return

    # Update attempt count & status
    deployment.attempt_count += 1
    if action == "destroy":
        deployment.status = "decommissioning"
    else:
        deployment.status = "running"
    deployment.deployed_at = datetime.now(timezone.utc)
    db.commit()

    req = db.query(InfraRequest).filter(InfraRequest.id == deployment.request_id).first()
    if not req:
        logger.error(f"Originating InfraRequest {deployment.request_id} not found.")
        deployment.status = "failed"
        deployment.terraform_logs = "[ERROR] Originating request not found."
        db.commit()
        db.close()
        return

    # ── Region-aware SKU substitution ──────────────────────────────────────────
    # Some SKUs have capacity restrictions in certain regions. Automatically
    # substitute with an equivalent available SKU to avoid 409 SkuNotAvailable.
    SKU_SUBSTITUTIONS: dict[str, str] = {
        # Standard_B2s is capacity-restricted in centralindia; use B2ms instead
        "Standard_B2s": "Standard_B2ms",
    }

    # Reconstruct request schema to regenerate files
    try:
        vm_config_raw = req.virtual_machine_config
        if vm_config_raw and "size" in vm_config_raw:
            original_sku = vm_config_raw["size"]
            replaced_sku = SKU_SUBSTITUTIONS.get(original_sku)
            if replaced_sku:
                logger.warning(
                    f"SKU substitution: {original_sku} → {replaced_sku} "
                    f"(region: {req.region}). Updating request record."
                )
                vm_config_raw = {**vm_config_raw, "size": replaced_sku}
                # Persist the substitution so future retries also use the new SKU
                from sqlalchemy.orm.attributes import flag_modified
                req.virtual_machine_config = vm_config_raw
                flag_modified(req, "virtual_machine_config")
                db2 = next(get_db())
                db2.merge(req)
                db2.commit()
                db2.close()

        schema = CreateRequestSchema(
            project_name=req.project_name,
            environment=req.environment,
            region=req.region,
            resource_group_name=req.resource_group_name,
            user_id=req.user_id,
            virtual_machine_config=(
                VirtualMachineConfig(**vm_config_raw)
                if vm_config_raw else None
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
        tf_files = generate_all(deployment_id, tfvars)
        # Persist the generated tfvars to DB for CRUD API access
        deployment.tfvars = tfvars
        db.commit()
    except Exception as e:
        logger.error(f"Error generating Terraform files: {e}")
        deployment.status = "failed"
        deployment.terraform_logs = f"[ERROR] Generation failed: {str(e)}"
        db.commit()
        db.close()
        return

    db.close()  # Close active session during prolonged container build/apply

    accumulated_logs = ""
    exit_code = -1
    container = None

    try:
        # Create container command sequence
        # Prints outputs as JSON wrapped in parsed markers
        if action == "destroy":
            cmd = (
                "terraform init -no-color && "
                "terraform destroy -auto-approve -no-color && "
                "echo '===OUTPUTS_START===' && "
                "echo '{}' && "
                "echo '===OUTPUTS_END==='"
            )
        else:
            cmd = (
                "terraform init -no-color && "
                "terraform apply -auto-approve -no-color && "
                "echo '===OUTPUTS_START===' && "
                "terraform output -json && "
                "echo '===OUTPUTS_END==='"
            )

        # Pass Azure SP credentials for Terraform azurerm provider authentication
        container_env = {
            "ARM_CLIENT_ID": settings.arm_client_id or settings.azure_client_id,
            "ARM_CLIENT_SECRET": settings.arm_client_secret or settings.azure_client_secret,
            "ARM_TENANT_ID": settings.arm_tenant_id or settings.azure_tenant_id,
            "ARM_SUBSCRIPTION_ID": settings.arm_subscription_id or settings.azure_subscription_id,
        }

        # Try using Docker daemon first
        use_docker = False
        try:
            docker_client = docker.from_env()
            docker_client.ping()
            use_docker = True
        except Exception as docker_err:
            logger.warning(f"Docker daemon not available: {docker_err}. Falling back to local subprocess Terraform execution.")

        if use_docker:
            logger.info("Creating terraform-worker container...")
            container = docker_client.containers.create(
                image="terraform-worker:latest",
                command=["/bin/bash", "-c", cmd],
                environment=container_env,
                working_dir=f"/workspace/deployments/{deployment_id}",
                detach=True,
            )

            # Inject tar archive files into /workspace
            logger.info("Injecting terraform configuration...")
            tar_data = create_tar_archive(deployment_id, tf_files)
            container.put_archive("/workspace", tar_data)

            # Start execution
            logger.info("Starting container execution...")
            container.start()

            # Stream stdout/stderr logs and commit increments to database
            logs_stream = container.logs(stream=True, follow=True)
            for chunk in logs_stream:
                chunk_str = chunk.decode("utf-8", errors="replace")
                accumulated_logs += chunk_str

                # Update DB with clean stream logs
                db_logs = SessionLocal()
                try:
                    clean_logs = accumulated_logs
                    if "===OUTPUTS_START===" in clean_logs:
                        clean_logs = clean_logs.split("===OUTPUTS_START===")[0]
                    
                    db_logs.query(Deployment).filter(Deployment.id == deployment_id).update({
                        "terraform_logs": clean_logs.strip()
                    })
                    db_logs.commit()
                except Exception as e:
                    logger.error(f"Failed to update logs: {e}")
                finally:
                    db_logs.close()

            # Wait for completion
            wait_result = container.wait()
            exit_code = wait_result.get("StatusCode", 0)
            logger.info(f"Container exited with status code {exit_code}")
        else:
            # Subprocess execution fallback
            import os
            import subprocess
            import shutil

            logger.info("Running Terraform locally via subprocess...")
            workspace_dir = f"/tmp/deployments/{deployment_id}"
            os.makedirs(workspace_dir, exist_ok=True)

            # Write generated files
            for filename, content in tf_files.items():
                file_path = os.path.join(workspace_dir, filename)
                os.makedirs(os.path.dirname(file_path), exist_ok=True)
                with open(file_path, "w") as f:
                    f.write(content)

            # Setup modules directory symlink
            modules_path = "/app/terraform-modules"
            if not os.path.exists(modules_path):
                # Fallback for running locally on host
                modules_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "terraform-modules"))
            
            tmp_modules = "/tmp/terraform-modules"
            if not os.path.exists(tmp_modules) and os.path.exists(modules_path):
                try:
                    os.symlink(modules_path, tmp_modules)
                    logger.info(f"Created symlink: {tmp_modules} -> {modules_path}")
                except Exception as e:
                    logger.warning(f"Failed to create symlink: {e}")

            # Define the command sequence for subprocess
            sub_cmd = "terraform init -no-color && terraform apply -auto-approve -no-color"
            if action == "destroy":
                sub_cmd = "terraform init -no-color && terraform destroy -auto-approve -no-color"

            logger.info(f"Executing: {sub_cmd} in {workspace_dir}")
            env = {**os.environ, **container_env}
            process = await asyncio.create_subprocess_shell(
                sub_cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
                cwd=workspace_dir,
                env=env
            )

            # Read stdout/stderr line by line in real-time
            while True:
                line = await process.stdout.readline()
                if not line:
                    break
                chunk_str = line.decode("utf-8", errors="replace")
                accumulated_logs += chunk_str

                # Update DB with logs in real-time
                db_logs = SessionLocal()
                try:
                    db_logs.query(Deployment).filter(Deployment.id == deployment_id).update({
                        "terraform_logs": accumulated_logs.strip()
                    })
                    db_logs.commit()
                except Exception as e:
                    logger.error(f"Failed to update logs: {e}")
                finally:
                    db_logs.close()

            exit_code = await process.wait()
            logger.info(f"Subprocess exited with code {exit_code}")

            # Fetch output JSON on success (if not a destroy action)
            if exit_code == 0 and action != "destroy":
                output_proc = await asyncio.create_subprocess_shell(
                    "terraform output -json",
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                    cwd=workspace_dir,
                    env=env
                )
                stdout, _ = await output_proc.communicate()
                outputs_str = stdout.decode("utf-8", errors="replace").strip()
                accumulated_logs += f"\n===OUTPUTS_START===\n{outputs_str}\n===OUTPUTS_END==="
            elif exit_code == 0 and action == "destroy":
                accumulated_logs += f"\n===OUTPUTS_START===\n{{}}\n===OUTPUTS_END==="

    except Exception as e:
        logger.error(f"Execution error: {e}")
        accumulated_logs += f"\n[ERROR] Runner execution exception: {str(e)}"
    finally:
        if container:
            try:
                container.remove(force=True)
                logger.info("Container cleaned up.")
            except Exception as e:
                logger.error(f"Failed to remove container: {e}")

    # Commit final status and generate AI plain receipt
    db_final = SessionLocal()
    try:
        deployment = db_final.query(Deployment).filter(Deployment.id == deployment_id).first()
        if not deployment:
            return

        deployment.terraform_logs = accumulated_logs

        if exit_code == 0:
            if action == "destroy":
                deployment.status = "destroyed"
                deployment.destroyed_at = datetime.now(timezone.utc)
                deployment.provisioned_resources = {}
                deployment.terraform_output = {}
                deployment.plain_english_receipt = "🗑️ Resources successfully decommissioned."
            else:
                deployment.status = "success"
                
                # Parse output JSON block
                outputs_json = {}
                try:
                    if "===OUTPUTS_START===" in accumulated_logs:
                        parts = accumulated_logs.split("===OUTPUTS_START===")
                        outputs_block = parts[1].split("===OUTPUTS_END===")[0].strip()
                        outputs_json = json.loads(outputs_block)
                except Exception as e:
                    logger.error(f"Error parsing HCL outputs JSON: {e}")

                # Strip outputs dump from final logs
                if "===OUTPUTS_START===" in accumulated_logs:
                    deployment.terraform_logs = accumulated_logs.split("===OUTPUTS_START===")[0].strip()

                deployment.terraform_output = outputs_json
                
                # Extract provisioned resources map
                resource_map = {}
                for key, val in outputs_json.items():
                    if isinstance(val, dict) and "value" in val:
                        resource_map[key] = val["value"]
                    else:
                        resource_map[key] = val
                deployment.provisioned_resources = resource_map

                # Generate AI receipt
                logger.info("Generating AI receipt...")
                try:
                    receipt = await generate_receipt(
                        outputs_json,
                        deployment.expiry_date.isoformat() if deployment.expiry_date else None
                    )
                    deployment.plain_english_receipt = receipt
                except Exception as e:
                    logger.error(f"Receipt generation failed: {e}")
        else:
            if action == "destroy":
                deployment.status = "destroy_failed"
            else:
                deployment.status = "failed"
            logger.error(f"Deployment failed with exit code {exit_code}")

        db_final.commit()

        # Send completion update notification to Teams
        send_deployment_status(deployment)

    except Exception as e:
        logger.error(f"Finalizing deployment database records failed: {e}")
    finally:
        db_final.close()


async def main():
    """Main worker entry point — polls Service Bus deployments queue indefinitely."""
    logger.info("Starting deployment worker loop...")
    if not settings.service_bus_connection_string:
        logger.warning(
            "SERVICE_BUS_CONNECTION_STRING is blank. "
            "Worker will sleep indefinitely. FastAPI API triggers will run local async background tasks."
        )
        while True:
            await asyncio.sleep(3600)

    from azure.servicebus.aio import ServiceBusClient

    while True:
        try:
            client = ServiceBusClient.from_connection_string(settings.service_bus_connection_string)
            async with client:
                receiver = client.get_queue_receiver(settings.service_bus_queue_name)
                async with receiver:
                    logger.info("Polling Service Bus deployments queue...")
                    messages = await receiver.receive_messages(max_message_count=1, max_wait_time=30)
                    for msg in messages:
                        body = str(msg)
                        logger.info(f"Received Service Bus message: {body}")
                        try:
                            data = json.loads(body)
                            dep_id = data.get("deployment_id")
                            action = data.get("action", "apply")
                            if dep_id:
                                await process_deployment(dep_id, action)
                            await receiver.complete_message(msg)
                        except Exception as e:
                            logger.error(f"Error processing message {body}: {e}")
                            await receiver.abandon_message(msg)
        except Exception as e:
            logger.error(f"Service Bus connection error: {e}. Reconnecting in 10s...")
            await asyncio.sleep(10)


if __name__ == "__main__":
    asyncio.run(main())
