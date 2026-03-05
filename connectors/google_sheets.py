"""
Conector de solo lectura para Google Sheets API v4.

Scope requerido: https://www.googleapis.com/auth/spreadsheets.readonly
Auth: Service Account (archivo JSON de credenciales de Google Cloud)

Formato esperado de la hoja (configurable en .env):
  Columna A (0): SKU
  Columna B (1): Nombre del producto
  Columna C (2): Cantidad en stock
  Fila 1      : Cabecera (se omite)
"""

import os
from typing import Dict

from config import settings
from connectors.base import BaseConnector, ConnectorError, NormalizedInventory


class GoogleSheetsConnector(BaseConnector):

    _SCOPES = ["https://www.googleapis.com/auth/spreadsheets.readonly"]

    def __init__(self):
        if not settings.gsheets_configured:
            raise ConnectorError("gsheets", "Credenciales no configuradas en .env")
        self._spreadsheet_id = settings.google_spreadsheet_id
        self._sheet_name     = settings.google_sheet_name
        self._sku_col        = settings.google_sku_column
        self._qty_col        = settings.google_qty_column
        self._header_rows    = settings.google_header_rows
        self._service        = self._build_service()

    # ------------------------------------------------------------------
    # Interfaz pública
    # ------------------------------------------------------------------

    def fetch_inventory(self) -> Dict[str, NormalizedInventory]:
        """Lee todas las filas de la hoja y devuelve el inventario normalizado."""
        try:
            result = (
                self._service.spreadsheets()
                .values()
                .get(
                    spreadsheetId=self._spreadsheet_id,
                    range=f"{self._sheet_name}!A:Z",
                )
                .execute()
            )
        except Exception as exc:
            status = getattr(getattr(exc, "resp", None), "status", None)
            raise ConnectorError("gsheets", str(exc), status)

        rows = result.get("values", [])
        inventory: Dict[str, NormalizedInventory] = {}

        for row_idx, row in enumerate(rows):
            if row_idx < self._header_rows:
                continue

            sku = (row[self._sku_col].strip() if len(row) > self._sku_col else "")
            if not sku:
                continue

            qty_raw = (
                row[self._qty_col].strip() if len(row) > self._qty_col else "0"
            )
            try:
                qty = float(qty_raw.replace(",", "."))
            except ValueError:
                qty = 0.0

            name = row[1].strip() if len(row) > 1 and self._sku_col != 1 else None

            inventory[sku] = NormalizedInventory(
                sku=sku,
                quantity=qty,
                source="gsheets",
                name=name,
                external_id=str(row_idx + 1),  # número de fila en la hoja
                raw={"row": row_idx + 1},
            )

        return inventory

    # ------------------------------------------------------------------
    # Helpers privados
    # ------------------------------------------------------------------

    def _build_service(self):
        """Construye el cliente autenticado de Google Sheets."""
        try:
            from google.oauth2.service_account import Credentials
            from googleapiclient.discovery import build
        except ImportError as exc:
            raise ConnectorError(
                "gsheets",
                "Dependencias de Google no instaladas. "
                "Ejecuta: pip install google-api-python-client google-auth",
            ) from exc

        creds_file = settings.google_service_account_file
        if not os.path.exists(creds_file):
            raise ConnectorError(
                "gsheets",
                f"Archivo de credenciales no encontrado: {creds_file}. "
                "Descárgalo desde Google Cloud Console.",
            )

        creds = Credentials.from_service_account_file(creds_file, scopes=self._SCOPES)
        return build("sheets", "v4", credentials=creds, cache_discovery=False)
