"""
Generador de recomendaciones textuales para discrepancias de inventario.

Analiza el patrón de cada discrepancia y produce un texto explicativo
para el administrador: posible causa y cómo resolver manualmente.
"""

from datetime import datetime, timedelta
from typing import Optional

from engine.analyzer import DiscrepancyResult

SOURCE_NAMES = {
    "shopify": "Shopify",
    "holded":  "Holded (ERP)",
    "gsheets": "la hoja de cálculo",
}

SHOPIFY = "shopify"
HOLDED  = "holded"
GSHEETS = "gsheets"


class Recommender:

    def generate(
        self,
        disc: DiscrepancyResult,
        first_seen: Optional[datetime] = None,
    ) -> str:
        """
        Devuelve una cadena de texto con la recomendación para el administrador.
        Combina varias reglas para el diagnóstico más preciso posible.
        """
        parts = []

        # --- Regla 1: SKU ausente en una fuente ---
        missing = [s for s, q in disc.all_quantities.items() if q is None or q == -1]
        if missing:
            present = [s for s in disc.all_quantities if s not in missing]
            missing_labels  = " y ".join(SOURCE_NAMES[s] for s in missing)
            present_labels  = " y ".join(SOURCE_NAMES[s] for s in present)
            parts.append(
                f"El producto existe en {present_labels} pero no está dado de alta "
                f"en {missing_labels}. Es necesario crearlo manualmente en esa fuente."
            )
            return " ".join(parts)

        # --- Regla 2: Discrepancia recurrente ---
        if first_seen:
            days_open = (datetime.utcnow() - first_seen).days
            if days_open >= 7:
                parts.append(
                    f"Esta discrepancia lleva {days_open} días sin resolverse, "
                    "lo que sugiere un problema estructural en la integración entre fuentes."
                )

        # --- Regla 3: Delta muy pequeño (posible redondeo) ---
        if disc.delta <= 1:
            parts.append(
                "La diferencia es mínima (≤ 1 unidad). "
                "Podría deberse a un redondeo o a una operación pendiente de sincronización."
            )

        # --- Reglas 4 y 5: diagnóstico específico por par de fuentes ---
        qty = disc.all_quantities
        shopify_qty = qty.get(SHOPIFY)
        holded_qty  = qty.get(HOLDED)
        gsheets_qty = qty.get(GSHEETS)

        pair = (disc.source_a, disc.source_b)
        a, b = disc.qty_a, disc.qty_b

        if pair == (SHOPIFY, HOLDED):
            if a > b:
                parts.append(
                    "Shopify muestra más stock que Holded (ERP). "
                    "Causa probable: ventas canceladas o devoluciones registradas en Shopify "
                    "que no se han reflejado en el ERP, o un ajuste manual en Shopify."
                )
            else:
                parts.append(
                    "Holded (ERP) muestra más stock que Shopify. "
                    "Causa probable: entrada de mercancía registrada en el ERP "
                    "que aún no se ha sincronizado con la tienda online."
                )
        elif pair == (SHOPIFY, GSHEETS):
            if a > b:
                parts.append(
                    "Shopify muestra más stock que la hoja de cálculo. "
                    "Posible edición manual incorrecta en la hoja, o falta de actualización "
                    "tras una devolución o ajuste de inventario en Shopify."
                )
            else:
                parts.append(
                    "La hoja de cálculo muestra más stock que Shopify. "
                    "Puede que la hoja haya sido actualizada manualmente sin reflejar "
                    "las ventas reales procesadas en la tienda online."
                )
        elif pair == (HOLDED, GSHEETS):
            if a > b:
                parts.append(
                    "Holded (ERP) muestra más stock que la hoja de cálculo. "
                    "Puede que la hoja no se haya actualizado tras la última entrada de almacén."
                )
            else:
                parts.append(
                    "La hoja de cálculo muestra más stock que Holded (ERP). "
                    "Posible edición manual en la hoja que no coincide con el ERP."
                )

        # --- Regla 6: Solo la hoja difiere ---
        if (shopify_qty is not None and holded_qty is not None
                and gsheets_qty is not None
                and abs(shopify_qty - holded_qty) == 0
                and gsheets_qty != shopify_qty):
            parts = [  # reemplazar: este es el diagnóstico más preciso
                "Shopify y Holded coinciden pero la hoja de cálculo tiene un valor distinto. "
                "Lo más probable es que la hoja haya sido editada manualmente sin reflejar "
                "el stock real. Revisar y corregir el valor en la hoja."
            ]

        # --- Regla 7: Los tres difieren ---
        if (shopify_qty is not None and holded_qty is not None
                and gsheets_qty is not None
                and len({round(shopify_qty), round(holded_qty), round(gsheets_qty)}) == 3):
            parts = [
                "Ninguna fuente coincide entre sí. "
                "Se recomienda auditoría manual urgente: verificar el stock físico real "
                "y actualizar cada fuente de forma independiente."
            ]

        # --- Regla 8: Delta muy grande ---
        all_valid = [v for v in qty.values() if v is not None and v >= 0]
        if all_valid:
            max_qty = max(all_valid)
            min_qty = min(all_valid)
            if max_qty > 0 and (max_qty - min_qty) / max_qty > 0.2:
                parts.append(
                    f"La diferencia supera el 20% del stock máximo ({disc.delta:.0f} uds). "
                    "Podría indicar un error en una importación masiva o "
                    "una sincronización fallida entre sistemas."
                )

        if not parts:
            parts.append(
                "Discrepancia detectada entre fuentes. "
                "Revise los movimientos recientes de stock en cada sistema para identificar "
                "la operación que no se ha propagado correctamente."
            )

        return " ".join(parts)
