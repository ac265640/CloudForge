import logging
from datetime import datetime, timezone
from sqlalchemy.orm import Session
from app.database import SessionLocal
from app.models.deployment import Deployment
from app.services.notification_service import send_expiry_warning
from app.routers.deployments import queue_deployment_action

logger = logging.getLogger(__name__)


class SchedulerBackgroundTasks:
    def add_task(self, func, *args, **kwargs):
        import asyncio
        try:
            loop = asyncio.get_running_loop()
            loop.create_task(func(*args, **kwargs))
        except RuntimeError:
            # No running loop, run in a new loop or block
            asyncio.run(func(*args, **kwargs))


def check_and_destroy_expired_deployments():
    """
    Cron job to check all active deployments for expiry:
    1. If expiry is within 24 hours and warning hasn't been sent, send warning.
    2. If expiry date has passed, trigger decommission (destroy).
    """
    logger.info("Running auto-destroy scheduler checks...")
    db: Session = SessionLocal()
    try:
        now = datetime.now(timezone.utc)
        # Query deployments that are in active states and have an expiry date set
        active_statuses = ["success", "failed", "destroy_failed"]
        deployments = (
            db.query(Deployment)
            .filter(Deployment.status.in_(active_statuses))
            .filter(Deployment.expiry_date != None)
            .all()
        )

        for dep in deployments:
            expiry = dep.expiry_date
            if expiry.tzinfo is None:
                expiry = expiry.replace(tzinfo=timezone.utc)
            
            time_left = (expiry - now).total_seconds()
            
            # 1. Warning check (within 24 hours and not yet warned)
            if 0 < time_left <= 86400:
                if not dep.expiry_warning_sent:
                    logger.info(
                        f"Deployment {dep.id} ({dep.project_name}) is expiring in "
                        f"{time_left / 3600:.2f} hours. Sending warning."
                    )
                    send_expiry_warning(dep)
                    dep.expiry_warning_sent = True
                    db.commit()
            
            # 2. Expiry check (time passed)
            elif time_left <= 0:
                logger.info(
                    f"Deployment {dep.id} ({dep.project_name}) has expired. "
                    f"Triggering auto-decommission."
                )
                dep.status = "queued"
                db.commit()
                
                # Queue the decommission (action="destroy")
                bg_tasks = SchedulerBackgroundTasks()
                queue_deployment_action(dep.id, "destroy", bg_tasks)
                
    except Exception as e:
        logger.error(f"Error in auto-destroy scheduler: {e}")
        db.rollback()
    finally:
        db.close()
