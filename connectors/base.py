from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Dict, Optional


@dataclass
class NormalizedInventory:
    """Representación canónica de un producto tras normalizar la respuesta de la API."""
    sku: str
    quantity: float
    source: str
    name: Optional[str] = None
    external_id: Optional[str] = None  # ID en la fuente de origen
    raw: Optional[dict] = field(default=None, repr=False)


class ConnectorError(Exception):
    """Se lanza cuando un conector no puede completar la operación."""
    def __init__(self, source: str, message: str, status_code: int = None):
        self.source      = source
        self.status_code = status_code
        super().__init__(f"[{source}] {message}")


class BaseConnector(ABC):
    """Interfaz de solo lectura que deben implementar todos los conectores."""

    @abstractmethod
    def fetch_inventory(self) -> Dict[str, NormalizedInventory]:
        """
        Devuelve un dict {sku: NormalizedInventory} con el inventario completo.
        Gestiona la paginación internamente.
        Lanza ConnectorError ante cualquier fallo irrecuperable.
        """
        ...
