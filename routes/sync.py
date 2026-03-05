from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from database import get_db, Discrepancy, DiscrepancyStatus
from engine.orchestrator import SyncOrchestrator
from notifier import send_discrepancy_alert

router    = APIRouter()
templates = Jinja2Templates(directory="templates")


@router.post("/sync")
def trigger_sync(request: Request, db: Session = Depends(get_db)):
    """Trigger manual del ciclo de análisis."""
    orchestrator = SyncOrchestrator(db=db)
    result       = orchestrator.run_sync(triggered_by="manual")

    # Enviar email si hay discrepancias activas
    if result.new_discrepancies > 0:
        active_discs = (
            db.query(Discrepancy)
            .filter_by(status=DiscrepancyStatus.ACTIVE)
            .all()
        )
        send_discrepancy_alert(active_discs, result.sync_run_id)

    return JSONResponse({
        "status":                result.status,
        "sync_run_id":           result.sync_run_id,
        "sources_ok":            result.sources_ok,
        "sources_failed":        result.sources_failed,
        "products_found":        result.products_found,
        "discrepancies_found":   result.discrepancies_found,
        "discrepancies_resolved": result.discrepancies_resolved,
        "new_discrepancies":     result.new_discrepancies,
    })
