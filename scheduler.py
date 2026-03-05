"""
Configuración del scheduler diario con APScheduler.
Se inicia en el lifespan de FastAPI.
"""

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from config import settings

_scheduler = BackgroundScheduler(timezone="Europe/Madrid")


def _run_scheduled_sync():
    """Ejecuta el ciclo de análisis como job programado."""
    from database import SessionLocal
    from engine.orchestrator import SyncOrchestrator
    from database import Discrepancy, DiscrepancyStatus
    from notifier import send_discrepancy_alert

    db = SessionLocal()
    try:
        orchestrator = SyncOrchestrator(db=db)
        result = orchestrator.run_sync(triggered_by="scheduler")

        if result.new_discrepancies > 0:
            active = (
                db.query(Discrepancy)
                .filter_by(status=DiscrepancyStatus.ACTIVE)
                .all()
            )
            send_discrepancy_alert(active, result.sync_run_id)
    finally:
        db.close()


def start_scheduler():
    """Registra el job diario e inicia el scheduler."""
    _scheduler.add_job(
        _run_scheduled_sync,
        trigger=CronTrigger(
            hour=settings.sync_cron_hour,
            minute=settings.sync_cron_minute,
        ),
        id="daily_sync",
        replace_existing=True,
        misfire_grace_time=3600,  # si el servidor estaba caído, ejecutar hasta 1h después
    )
    _scheduler.start()


def stop_scheduler():
    """Detiene el scheduler limpiamente."""
    if _scheduler.running:
        _scheduler.shutdown(wait=False)
