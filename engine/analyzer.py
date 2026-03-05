"""
Motor de detección de discrepancias entre fuentes de inventario.

Compara todos los pares de fuentes para cada SKU y devuelve
una lista de discrepancias ordenada por gravedad (delta descendente).
"""

from dataclasses import dataclass
from itertools import combinations
from typing import Dict, List, Optional

from connectors.base import NormalizedInventory
from config import settings


@dataclass
class DiscrepancyResult:
    sku: str
    name: Optional[str]
    source_a: str
    qty_a: float
    source_b: str
    qty_b: float
    delta: float
    all_quantities: Dict[str, Optional[float]]  # {source: qty} para los 3 pares


SOURCE_LABELS = {
    "shopify": "Shopify",
    "holded":  "Holded",
    "gsheets": "Hoja de cálculo",
}


class DiscrepancyAnalyzer:

    def detect(
        self,
        snapshots_by_source: Dict[str, Dict[str, NormalizedInventory]],
    ) -> List[DiscrepancyResult]:
        """
        Recibe {source_name: {sku: NormalizedInventory}} y devuelve
        la lista de discrepancias encontradas.

        Algoritmo:
          1. Unión de todos los SKUs presentes en al menos una fuente.
          2. Para cada SKU, recoger la cantidad en cada fuente (None si ausente).
          3. Para cada par de fuentes: si ambas tienen dato y |delta| > threshold → discrepancia.
          4. Ordenar por delta descendente.
        """
        threshold = settings.discrepancy_threshold
        source_names = list(snapshots_by_source.keys())
        all_skus: set = set()
        for source_data in snapshots_by_source.values():
            all_skus.update(source_data.keys())

        results: List[DiscrepancyResult] = []

        for sku in all_skus:
            quantities: Dict[str, Optional[float]] = {}
            name: Optional[str] = None

            for source in source_names:
                record = snapshots_by_source[source].get(sku)
                if record:
                    quantities[source] = record.quantity
                    if name is None:
                        name = record.name
                else:
                    quantities[source] = None

            for source_a, source_b in combinations(source_names, 2):
                qty_a = quantities.get(source_a)
                qty_b = quantities.get(source_b)

                # Si alguna fuente no tiene el producto, es un tipo especial
                if qty_a is None or qty_b is None:
                    # Solo reportar si al menos una tiene datos
                    if qty_a is not None or qty_b is not None:
                        results.append(
                            DiscrepancyResult(
                                sku=sku,
                                name=name,
                                source_a=source_a,
                                qty_a=qty_a if qty_a is not None else -1,
                                source_b=source_b,
                                qty_b=qty_b if qty_b is not None else -1,
                                delta=float("inf"),  # ausencia = discrepancia máxima
                                all_quantities=quantities,
                            )
                        )
                    continue

                delta = abs(qty_a - qty_b)
                if delta > threshold:
                    results.append(
                        DiscrepancyResult(
                            sku=sku,
                            name=name,
                            source_a=source_a,
                            qty_a=qty_a,
                            source_b=source_b,
                            qty_b=qty_b,
                            delta=delta,
                            all_quantities=quantities,
                        )
                    )

        # Ordenar: infinito (ausencias) primero, luego por delta descendente
        results.sort(key=lambda d: (d.delta == float("inf"), d.delta), reverse=True)
        return results
