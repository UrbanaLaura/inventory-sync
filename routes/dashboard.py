from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from database import get_db, Discrepancy, DiscrepancyStatus, SyncRun, InventorySnapshot, SourceName

router     = APIRouter()
templates  = Jinja2Templates(directory="templates")


@router.get("/", response_class=HTMLResponse)
def dashboard(request: Request, db: Session = Depends(get_db)):
    # Última ejecución
    last_run = db.query(SyncRun).order_by(SyncRun.started_at.desc()).first()

    # Discrepancias activas
    active_disc = (
        db.query(Discrepancy)
        .filter_by(status=DiscrepancyStatus.ACTIVE)
        .count()
    )

    # Stock por fuente del último análisis
    source_stats = {}
    for source in ["shopify", "holded", "gsheets"]:
        if last_run:
            snaps = (
                db.query(InventorySnapshot)
                .filter_by(sync_run_id=last_run.id, source=SourceName(source))
                .all()
            )
            total_qty  = sum(s.quantity for s in snaps)
            n_products = len(snaps)
        else:
            total_qty  = 0
            n_products = 0

        ok_attr  = f"{source}_ok"
        err_attr = f"{source}_error"
        source_stats[source] = {
            "total_qty":  total_qty,
            "n_products": n_products,
            "ok":         getattr(last_run, ok_attr, None) if last_run else None,
            "error":      getattr(last_run, err_attr, None) if last_run else None,
        }

    # Últimas 5 ejecuciones para la mini-tabla de estado
    recent_runs = (
        db.query(SyncRun)
        .order_by(SyncRun.started_at.desc())
        .limit(5)
        .all()
    )

    return templates.TemplateResponse(
        "dashboard.html",
        {
            "request":       request,
            "last_run":      last_run,
            "active_disc":   active_disc,
            "source_stats":  source_stats,
            "recent_runs":   recent_runs,
        },
    )


@router.get("/history", response_class=HTMLResponse)
def history(request: Request, page: int = 1, db: Session = Depends(get_db)):
    per_page = 20
    total    = db.query(SyncRun).count()
    runs     = (
        db.query(SyncRun)
        .order_by(SyncRun.started_at.desc())
        .offset((page - 1) * per_page)
        .limit(per_page)
        .all()
    )
    return templates.TemplateResponse(
        "history.html",
        {
            "request":  request,
            "runs":     runs,
            "page":     page,
            "total":    total,
            "per_page": per_page,
            "pages":    max(1, -(-total // per_page)),  # ceil division
        },
    )
