"""
Orquestador principal del ciclo de análisis.

Coordina:
  1. Fetch de inventario en las 3 fuentes (tolerante a fallos parciales)
  2. Persistencia de snapshots en BD
  3. Detección de discrepancias
  4. Generación de recomendaciones
  5. Actualización del estado de discrepancias previas
  6. Notificación por email (si está configurado)
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional

from sqlalchemy.orm import Session

from config import settings
from connectors.base import BaseConnector, ConnectorError, NormalizedInventory
from connectors.shopify import ShopifyConnector
from connectors.holded import HoldedConnector
from connectors.google_sheets import GoogleSheetsConnector
from database import (
    Product, InventorySnapshot, Discrepancy, SyncRun,
    DiscrepancyStatus, SyncRunStatus, SourceName,
)
from engine.analyzer import DiscrepancyAnalyzer, DiscrepancyResult
from engine.recommender import Recommender


@dataclass
class SyncResult:
    sync_run_id: int
    status: str
    sources_ok: List[str] = field(default_factory=list)
    sources_failed: Dict[str, str] = field(default_factory=dict)
    products_found: int = 0
    discrepancies_found: int = 0
    discrepancies_resolved: int = 0
    new_discrepancies: int = 0


def _build_connectors() -> Dict[str, BaseConnector]:
    """Instancia solo los conectores cuyas credenciales están configuradas."""
    connectors: Dict[str, BaseConnector] = {}
    if settings.shopify_configured:
        connectors["shopify"] = ShopifyConnector()
    if settings.holded_configured:
        connectors["holded"] = HoldedConnector()
    if settings.gsheets_configured:
        connectors["gsheets"] = GoogleSheetsConnector()
    return connectors


class SyncOrchestrator:

    def __init__(self, db: Session, connectors: Optional[Dict[str, BaseConnector]] = None):
        self._db         = db
        self._connectors = connectors if connectors is not None else _build_connectors()
        self._analyzer   = DiscrepancyAnalyzer()
        self._recommender = Recommender()

    # ------------------------------------------------------------------
    # Punto de entrada principal
    # ------------------------------------------------------------------

    def run_sync(self, triggered_by: str = "scheduler") -> SyncResult:
        sync_run = SyncRun(started_at=datetime.utcnow(), triggered_by=triggered_by)
        self._db.add(sync_run)
        self._db.flush()  # obtener el ID sin hacer commit

        snapshots_by_source: Dict[str, Dict[str, NormalizedInventory]] = {}
        errors: Dict[str, str] = {}

        # 1. Fetch de cada fuente (independiente)
        for source_name, connector in self._connectors.items():
            try:
                data = connector.fetch_inventory()
                snapshots_by_source[source_name] = data
                setattr(sync_run, f"{source_name}_ok", True)
            except ConnectorError as exc:
                errors[source_name] = str(exc)
                setattr(sync_run, f"{source_name}_ok", False)
                setattr(sync_run, f"{source_name}_error", str(exc))
            except Exception as exc:
                errors[source_name] = f"Error inesperado: {exc}"
                setattr(sync_run, f"{source_name}_ok", False)
                setattr(sync_run, f"{source_name}_error", str(exc))

        # 2. Persistir snapshots
        all_skus = self._persist_snapshots(snapshots_by_source, sync_run)

        # 3. Detectar discrepancias (solo si hay al menos 2 fuentes con datos)
        disc_results: List[DiscrepancyResult] = []
        if len(snapshots_by_source) >= 2:
            disc_results = self._analyzer.detect(snapshots_by_source)

        # 4. Actualizar BD de discrepancias
        new_count, resolved_count = self._update_discrepancies(disc_results)

        # 5. Marcar discrepancias antiguas como resueltas si ya no aparecen
        resolved_count += self._resolve_stale_discrepancies(disc_results)

        # 6. Actualizar SyncRun
        ok_sources    = list(snapshots_by_source.keys())
        failed_sources = list(errors.keys())

        if not ok_sources:
            sync_run.status = SyncRunStatus.FAILED
        elif failed_sources:
            sync_run.status = SyncRunStatus.PARTIAL
        else:
            sync_run.status = SyncRunStatus.SUCCESS

        sync_run.finished_at           = datetime.utcnow()
        sync_run.products_found        = len(all_skus)
        sync_run.discrepancies_found   = len(disc_results)
        sync_run.discrepancies_resolved = resolved_count
        self._db.commit()

        return SyncResult(
            sync_run_id=sync_run.id,
            status=sync_run.status.value,
            sources_ok=ok_sources,
            sources_failed=errors,
            products_found=len(all_skus),
            discrepancies_found=len(disc_results),
            discrepancies_resolved=resolved_count,
            new_discrepancies=new_count,
        )

    # ------------------------------------------------------------------
    # Métodos privados
    # ------------------------------------------------------------------

    def _get_or_create_product(self, sku: str, name: Optional[str]) -> Product:
        product = self._db.query(Product).filter_by(sku=sku).first()
        if not product:
            product = Product(sku=sku, name=name)
            self._db.add(product)
            self._db.flush()
        elif name and not product.name:
            product.name = name
        return product

    def _persist_snapshots(
        self,
        snapshots_by_source: Dict[str, Dict[str, NormalizedInventory]],
        sync_run: SyncRun,
    ) -> set:
        all_skus = set()
        for source_name, data in snapshots_by_source.items():
            for sku, inv in data.items():
                all_skus.add(sku)
                product = self._get_or_create_product(sku, inv.name)
                snap = InventorySnapshot(
                    product_id=product.id,
                    source=SourceName(source_name),
                    quantity=inv.quantity,
                    sync_run_id=sync_run.id,
                    captured_at=datetime.utcnow(),
                )
                self._db.add(snap)
        self._db.flush()
        return all_skus

    def _update_discrepancies(
        self, disc_results: List[DiscrepancyResult]
    ) -> tuple[int, int]:
        new_count      = 0
        resolved_count = 0

        for disc in disc_results:
            product = self._db.query(Product).filter_by(sku=disc.sku).first()
            if not product:
                continue

            existing = (
                self._db.query(Discrepancy)
                .filter_by(
                    product_id=product.id,
                    source_a=SourceName(disc.source_a),
                    source_b=SourceName(disc.source_b),
                    status=DiscrepancyStatus.ACTIVE,
                )
                .first()
            )

            if existing:
                # Actualizar valores con los más recientes
                existing.qty_a       = disc.qty_a
                existing.qty_b       = disc.qty_b
                existing.delta       = disc.delta if disc.delta != float("inf") else 9999
                existing.last_seen   = datetime.utcnow()
                existing.recommendation = self._recommender.generate(
                    disc, existing.first_seen
                )
            else:
                recommendation = self._recommender.generate(disc)
                new_disc = Discrepancy(
                    product_id=product.id,
                    source_a=SourceName(disc.source_a),
                    qty_a=disc.qty_a,
                    source_b=SourceName(disc.source_b),
                    qty_b=disc.qty_b,
                    delta=disc.delta if disc.delta != float("inf") else 9999,
                    recommendation=recommendation,
                    first_seen=datetime.utcnow(),
                    last_seen=datetime.utcnow(),
                    status=DiscrepancyStatus.ACTIVE,
                )
                self._db.add(new_disc)
                new_count += 1

        self._db.flush()
        return new_count, resolved_count

    def _resolve_stale_discrepancies(
        self, current_disc_results: List[DiscrepancyResult]
    ) -> int:
        """
        Marca como RESOLVED las discrepancias activas que ya no aparecen
        en el análisis actual (las fuentes han convergido).
        """
        # Construir el conjunto de pares (sku, source_a, source_b) detectados ahora
        current_keys = set()
        for disc in current_disc_results:
            product = self._db.query(Product).filter_by(sku=disc.sku).first()
            if product:
                current_keys.add((product.id, disc.source_a, disc.source_b))

        # Buscar discrepancias activas en BD
        active = (
            self._db.query(Discrepancy)
            .filter_by(status=DiscrepancyStatus.ACTIVE)
            .all()
        )
        resolved_count = 0
        for existing in active:
            key = (existing.product_id, existing.source_a.value, existing.source_b.value)
            if key not in current_keys:
                existing.status      = DiscrepancyStatus.RESOLVED
                existing.resolved_at = datetime.utcnow()
                resolved_count += 1

        self._db.flush()
        return resolved_count
