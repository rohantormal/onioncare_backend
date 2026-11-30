"""APScheduler background scheduler and standalone worker entrypoint for reminders."""

import logging
import time

from apscheduler.schedulers.background import BackgroundScheduler

from app.config import get_settings
from app.database import SessionLocal
from app.tasks.reminder_worker import process_due_reminders


logger = logging.getLogger("onioncare.scheduler")
_scheduler: BackgroundScheduler | None = None


def run_reminder_tick() -> None:
    """Execute one scheduled reminder processing cycle using a scoped DB session."""
    db = SessionLocal()
    try:
        stats = process_due_reminders(db)
        if stats["processed"] > 0:
            logger.info("Processed due reminders: %s", stats)
    except Exception as exc:
        db.rollback()
        logger.warning("Reminder tick failed: %s", exc.__class__.__name__)
    finally:
        db.close()


def start_scheduler() -> BackgroundScheduler | None:
    """
    Start APScheduler only when `NOTIFICATION_SCHEDULER_ENABLED=True`.

    For multi-worker production deployments, keep `NOTIFICATION_SCHEDULER_ENABLED=False`
    on API workers and run `python -m app.tasks.notification_scheduler` as a single
    dedicated worker process.
    """
    global _scheduler
    settings = get_settings()
    if not settings.NOTIFICATION_SCHEDULER_ENABLED:
        return None
    if _scheduler is not None and _scheduler.running:
        return _scheduler

    scheduler = BackgroundScheduler(timezone="UTC")
    scheduler.add_job(
        run_reminder_tick,
        trigger="interval",
        seconds=60,
        id="onioncare_due_reminders_job",
        max_instances=1,
        coalesce=True,
        replace_existing=True,
    )
    scheduler.start()
    _scheduler = scheduler
    logger.info("Notification reminder scheduler started (interval=60s).")
    return scheduler


def stop_scheduler() -> None:
    """Gracefully shut down the APScheduler instance if running."""
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None
        logger.info("Notification reminder scheduler stopped.")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    logger.info("Starting standalone OnionCare reminder scheduler worker...")
    scheduler = BackgroundScheduler(timezone="UTC")
    scheduler.add_job(
        run_reminder_tick,
        trigger="interval",
        seconds=60,
        id="onioncare_standalone_reminder_worker",
        max_instances=1,
        coalesce=True,
    )
    scheduler.start()
    try:
        while True:
            time.sleep(5)
    except (KeyboardInterrupt, SystemExit):
        scheduler.shutdown(wait=False)
