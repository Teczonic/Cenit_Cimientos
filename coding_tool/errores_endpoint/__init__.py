"""Explicador local de tipos de error de endpoint (sin dependencias externas)."""

from errores_endpoint.catalogo import (
    FAMILIAS,
    HTTP_STATUSES,
    buscar_codigos,
    ejemplo_respuesta,
    familia_de,
)
from errores_endpoint.fallos_transporte import FALLOS_TRANSPORTE, FalloTransporte

__all__ = [
    "FAMILIAS",
    "FALLOS_TRANSPORTE",
    "HTTP_STATUSES",
    "FalloTransporte",
    "buscar_codigos",
    "ejemplo_respuesta",
    "familia_de",
]
