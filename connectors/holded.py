"""
Conector de solo lectura para Holded API v1.

Endpoints usados:
  GET https://api.holded.com/api/products/v1/products?page=N&limit=500

Paginación: query params page/limit; lista vacía = fin de páginas
Auth: cabecera 'key: {HOLDED_API_KEY}'
"""

from typing import Dict

import requests

from config import settings
from connectors.base import BaseConnector, ConnectorError, NormalizedInventory


class HoldedConnector(BaseConnector):

    _BASE_URL = "https://api.holded.com/api/products/v1"

    def __init__(self):
        if not settings.holded_configured:
            raise ConnectorError("holded", "Credenciales no configuradas en .env")
        self._session = requests.Session()
        self._session.headers.update({"key": settings.holded_api_key})
        self._warehouse_id = settings.holded_warehouse_id or None

    # ------------------------------------------------------------------
    # Interfaz pública
    # ------------------------------------------------------------------

    def fetch_inventory(self) -> Dict[str, NormalizedInventory]:
        """Lee todo el catálogo de productos con su stock desde Holded."""
        inventory: Dict[str, NormalizedInventory] = {}
        page = 1

        while True:
            resp = self._session.get(
                f"{self._BASE_URL}/products",
                params={"page": page, "limit": 500},
            )
            if not resp.ok:
                raise ConnectorError("holded", resp.text, resp.status_code)

            products = resp.json()

            # Holded puede devolver dict con 'data' o lista directa según versión
            if isinstance(products, dict):
                products = products.get("data", [])

            if not products:
                break

            for product in products:
                # Cada producto puede tener variantes con SKU propio
                variants = product.get("variants") or []
                if variants:
                    for variant in variants:
                        self._add_item(inventory, variant, product)
                else:
                    self._add_item(inventory, product, product)

            if len(products) < 500:
                break
            page += 1

        return inventory

    # ------------------------------------------------------------------
    # Helpers privados
    # ------------------------------------------------------------------

    def _add_item(
        self,
        inventory: Dict[str, NormalizedInventory],
        item: dict,
        parent: dict,
    ) -> None:
        sku = (item.get("sku") or parent.get("sku") or "").strip()
        if not sku:
            return

        if self._warehouse_id and "warehouseStock" in item:
            qty = item["warehouseStock"].get(self._warehouse_id, 0) or 0
        else:
            qty = item.get("stock", 0) or parent.get("stock", 0) or 0

        name = parent.get("name") or item.get("name") or ""

        inventory[sku] = NormalizedInventory(
            sku=sku,
            quantity=float(qty),
            source="holded",
            name=name,
            external_id=str(item.get("id") or parent.get("id", "")),
            raw={"id": item.get("id"), "stock": qty},
        )
