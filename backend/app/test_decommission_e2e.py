"""
E2E Decommission Integration Test Script — verifying Phase 4 worker destroy action.
Runs locally within the backend container.
"""
import asyncio
import logging
import sys
import uuid
from datetime import datetime, timezone

from app.database import SessionLocal
from app.models.request import InfraRequest
from app.models.deployment import Deployment
from app.workers.deployment_worker import process_deployment

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def run_test():
    logger.info("Initializing database session for decommission E2E test...")
    db = SessionLocal()

    request_id = str(uuid.uuid4())
    deployment_id = str(uuid.uuid4())

    logger.info(f"Seeding mock request {request_id} & deployment {deployment_id}...")
    try:
        # Create request record
        mock_req = InfraRequest(
            id=request_id,
            user_id="dev-user-001",
            project_name="verify-destroy-e2e",
            environment="dev",
            region="centralindia",
            resource_group_name="verify-destroy-e2e-dev-rg",
            virtual_network_config={
                "address_space": "10.0.0.0/16",
                "subnet_name": "default",
                "subnet_prefix": "10.0.1.0/24"
            },
            storage_account_config={
                "account_tier": "Standard",
                "replication_type": "LRS"
            },
            status="submitted"
        )
        db.add(mock_req)
        db.commit()

        # Create deployment record (mocked as already successfully deployed)
        mock_dep = Deployment(
            id=deployment_id,
            request_id=request_id,
            user_id="dev-user-001",
            project_name="verify-destroy-e2e",
            environment="dev",
            region="centralindia",
            resource_group_name="verify-destroy-e2e-dev-rg",
            status="success",
            estimated_daily_cost_usd=0.0333
        )
        db.add(mock_dep)
        db.commit()

        logger.info("Starting process_deployment with destroy action...")
        # Run worker processing for destroy action
        await process_deployment(deployment_id, action="destroy")

        # Retrieve outcome
        db.refresh(mock_dep)
        logger.info(f"Worker destroy execution finished. Final status: {mock_dep.status}")
        
        logs = mock_dep.terraform_logs or ""
        logger.info(f"Captured logs length: {len(logs)} characters")
        
        if len(logs) > 0:
            logger.info("Sample destroy logs output:")
            print("\n" + "="*50 + "\n" + logs + "\n" + "="*50 + "\n")
        
        # Assertions
        # 1. Status should transition to destroyed (since real credentials are now configured and destroy completes with 0 changes)
        # 2. Logs should contain 'Successfully configured the backend "azurerm"!' and 'Destroy complete!'
        assert mock_dep.status == "destroyed", f"Expected 'destroyed' status, got '{mock_dep.status}'"
        assert "Successfully configured the backend" in logs, "Logs do not contain Terraform backend config success output!"
        assert "Destroy complete!" in logs, "Logs do not contain destroy complete output!"
        
        logger.info("✅ DECOMMISSION E2E INTEGRATION TEST SUCCESSFUL! Sibling Docker destroy action verified.")
        sys.exit(0)

    except AssertionError as ae:
        logger.error(f"❌ Assertion Failed: {ae}")
        sys.exit(1)
    except Exception as e:
        logger.error(f"❌ Test encountered an error: {e}")
        sys.exit(1)
    finally:
        # Clean up database records
        logger.info("Cleaning up database test records...")
        try:
            db.query(Deployment).filter(Deployment.id == deployment_id).delete()
            db.query(InfraRequest).filter(InfraRequest.id == request_id).delete()
            db.commit()
        except Exception as cleanup_err:
            logger.error(f"Clean up failed: {cleanup_err}")
        db.close()


if __name__ == "__main__":
    asyncio.run(run_test())
