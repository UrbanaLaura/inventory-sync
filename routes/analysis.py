from fastapi import APIRouter, Depends, Request, Query
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session, joinedload

from database import (
    get_db, Discrepancy, DiscrepancyStatus, Product,
    InventorySnapshot, SourceName,
)

router    = APIRouter()
templates = Jinja2Templates(directory="templates")

SOURCE_LABELS = {
    "shopify": "Shopify",
    "holded":  "Holded",
    "gsheets": "Hoja de cálculo",
}


@router.get("/discrepancies", response_class=HTMLResponse)
def discrepancies(
    request:  Request,
    status:   str = "active",
    source:   str = "",
    min_delta: float = 0,
    page:     int = 1,
    db:       Session = Depends(get_db),
):
    per_page = 25
    q = db.query(Discrepancy).options(joinedload(Discrepancy.product))

    # Filtros
    status_map = {
        "active":   DiscrepancyStatus.ACTIVE,
        "resolved": DiscrepancyStatus.RESOLVED,
        "ignored":  DiscrepancyStatus.IGNORED,
        "all":      None,
    }
    disc_status = status_map.get(status, DiscrepancyStatus.ACTIVE)
    if disc_status:
        q = q.filter(Discrepancy.status == disc_status)
    if source:
        q = q.filter(
            (Discrepancy.source_a == SourceName(source))
            | (Discrepancy.source_b == SourceName(source))
        )
    if min_delta > 0:
        q = q.filter(Discrepancy.delta >= min_delta)

    total = q.count()
    discs = (
        q.order_by(Discrepancy.delta.desc(), Discrepancy.last_seen.desc())
        .offset((page - 1) * per_page)
        .limit(per_page)
        .all()
    )

    return templates.TemplateResponse(
        "discrepancies.html",
        {
            "request":       request,
            "discrepancies": discs,
            "status":        status,
            "source":        source,
            "min_delta":     min_delta,
            "page":          page,
            "total":         total,
            "per_page":      per_page,
            "pages":         max(1, -(-total // per_page)),
            "source_labels": SOURCE_LABELS,
        },
    )


@router.get("/products/{sku}", response_class=HTMLResponse)
def product_detail(request: Request, sku: str, db: Session = Depends(get_db)):
    product = db.query(Product).filter_by(sku=sku).first()
    if not product:
        return templates.TemplateResponse(
            "404.html", {"request": request, "sku": sku}, status_code=404
        )

    # Últimos 30 snapshots por fuente para el historial
    history: dict = {}
    for src in ["shopify", "holded", "gsheets"]:
        snaps = (
            db.query(InventorySnapshot)
            .filter_by(product_id=product.id, source=SourceName(src))
            .order_by(InventorySnapshot.captured_at.desc())
            .limit(30)
            .all()
        )
        history[src] = list(reversed(snaps))  # cronológico

    # Discrepancias activas de este producto
    active_discs = (
        db.query(Discrepancy)
        .filter_by(product_id=product.id, status=DiscrepancyStatus.ACTIVE)
        .all()
    )

    # Stock actual (snapshot más reciente de cada fuente)
    current_stock: dict = {}
    for src in ["shopify", "holded", "gsheets"]:
        latest = (
            db.query(InventorySnapshot)
            .filter_by(product_id=product.id, source=SourceName(src))
            .order_by(InventorySnapshot.captured_at.desc())
            .first()
        )
        current_stock[src] = latest.quantity if latest else None

    return templates.TemplateResponse(
        "product_detail.html",
        {
            "request":       request,
            "product":       product,
            "history":       history,
            "active_discs":  active_discs,
            "current_stock": current_stock,
            "source_labels": SOURCE_LABELS,
        },
    )
