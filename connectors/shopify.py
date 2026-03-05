"""
Conector de solo lectura para Shopify Admin REST API 2024-01.

Endpoints usados:
  GET /products.json?limit=250&fields=id,title,variants
  GET /inventory_levels.json?inventory_item_ids={ids}&location_ids={loc_id}

Paginación: cabecera Link con rel="next"
Rate limit: 2 req/s (leaky bucket), burst de 40 peticiones
"""

import time
import json
from typing import Dict, Optional

import requests

from config import settings
from connectors.base import BaseConnector, ConnectorError, NormalizedInventory


class ShopifyConnector(BaseConnector):

    _API_VERSION = "2024-01"

    def __init__(self):
        if not settings.shopify_configured:
            raise ConnectorError("shopify", "Credenciales no configuradas en .env")
        self._base = (
            f"https://{settings.shopify_shop_name}.myshopify.com"
            f"/admin/api/{self._API_VERSION}"
        )
        self._session = requests.Session()
        self._session.headers.update({
            "X-Shopify-Access-Token": settings.shopify_access_token,
            "Content-Type": "application/json",
        })
        self._location_id = settings.shopify_location_id

    # ------------------------------------------------------------------
    # Interfaz pública
    # ------------------------------------------------------------------

    def fetch_inventory(self) -> Dict[str, NormalizedInventory]:
        """Lee todo el inventario de Shopify para la ubicación configurada."""
        item_id_map = self._build_item_id_map()
        if not item_id_map:
            return {}
        return self._fetch_levels(item_id_map)

    # ------------------------------------------------------------------
    # Métodos privados
    # ------------------------------------------------------------------

    def _get(self, url: str, params: dict = None) -> requests.Response:
        """GET con reintentos automáticos ante rate-limit (429)."""
        for attempt in range(5):
            resp = self._session.get(url, params=params)
            if resp.status_code == 429:
                wait = float(resp.headers.get("Retry-After", 2))
                time.sleep(wait)
                continue
            if not resp.ok:
                raise ConnectorError("shopify", resp.text, resp.status_code)
            return resp
        raise ConnectorError("shopify", "Rate limit excedido tras 5 reintentos", 429)

    def _paginate(self, url: str, key: str, params: dict = None) -> list:
        """Recorre todas las páginas de una lista usando la cabecera Link."""
        results = []
        current_url = url
        current_params = params

        while current_url:
            resp = self._get(current_url, current_params)
            results.extend(resp.json().get(key, []))
            current_url   = self._next_link(resp.headers.get("Link", ""))
            current_params = None  # el link ya lleva todos los params
        return results

    @staticmethod
    def _next_link(link_header: str) -> Optional[str]:
        for part in link_header.split(","):
            part = part.strip()
            if 'rel="next"' in part:
                return part.split(";")[0].strip().strip("<>")
        return None

    def _build_item_id_map(self) -> Dict[str, dict]:
        """Construye el mapa {inventory_item_id: {sku, name, variant_id}}."""
        products = self._paginate(
            f"{self._base}/products.json",
            "products",
            params={"limit": 250, "fields": "id,title,variants"},
        )
        mapping: Dict[str, dict] = {}
        for product in products:
            for variant in product.get("variants", []):
                sku = (variant.get("sku") or "").strip()
                if sku:
                    mapping[str(variant["inventory_item_id"])] = {
                        "sku":        sku,
                        "name":       product.get("title", ""),
                        "variant_id": str(variant["id"]),
                    }
        return mapping

    def _fetch_levels(
        self, item_id_map: Dict[str, dict]
    ) -> Dict[str, NormalizedInventory]:
        """Obtiene los niveles de inventario en lotes de 50 (límite de la API)."""
        inventory: Dict[str, NormalizedInventory] = {}
        item_ids = list(item_id_map.keys())

        for i in range(0, len(item_ids), 50):
            batch = ",".join(item_ids[i : i + 50])
            params = {
                "inventory_item_ids": batch,
                "limit": 250,
            }
            if self._location_id:
                params["location_ids"] = self._location_id

            levels = self._paginate(
                f"{self._base}/inventory_levels.json", "inventory_levels", params
            )
            for level in levels:
                item_id = str(level["inventory_item_id"])
                info    = item_id_map.get(item_id)
                if not info:
                    continue
                sku = info["sku"]
                qty = level.get("available") or 0
                inventory[sku] = NormalizedInventory(
                    sku=sku,
                    quantity=float(qty),
                    source="shopify",
                    name=info["name"],
                    external_id=info["variant_id"],
                    raw=level,
                )
        return inventory
