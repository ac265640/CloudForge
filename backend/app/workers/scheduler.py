import logging
from apscheduler.schedulers.blocking import BlockingScheduler
from app.services.auto_destroy_scheduler import check_and_destroy_expired_deployments
from app.services.drift_detector import check_drift_for_all_deployments

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger(__name__)


def main():
    logger.info("Initializing background scheduler...")
    scheduler = BlockingScheduler()

    # 1. Schedule auto-destroy check to run every hour
    scheduler.add_job(
        check_and_destroy_expired_deployments,
        "interval",
        hours=1,
        id="auto_destroy_check",
        replace_existing=True,
    )
    logger.info("Scheduled auto-destroy checker (every 1 hour).")

    # 2. Schedule drift detection check to run every 24 hours
    scheduler.add_job(
        check_drift_for_all_deployments,
        "interval",
        hours=24,
        id="drift_detector_check",
        replace_existing=True,
    )
    logger.info("Scheduled drift detector (every 24 hours).")

    # Run check immediately at startup to verify and scan
    logger.info("Running initial startup checks...")
    try:
        check_and_destroy_expired_deployments()
    except Exception as e:
        logger.error(f"Initial auto-destroy check failed: {e}")

    try:
        check_drift_for_all_deployments()
    except Exception as e:
        logger.error(f"Initial drift check failed: {e}")

    logger.info("Starting scheduler loop...")
    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        logger.info("Scheduler shutting down.")


if __name__ == "__main__":
    main()
