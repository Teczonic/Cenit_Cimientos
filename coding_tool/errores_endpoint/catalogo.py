"""Puente al catálogo del glosario HTTP que ya vive en `domain.http_errors`.

El programa local no redefine los 22 códigos del glosario: los toma del dominio
del proyecto para que la CLI y la vista web nunca se contradigan.
"""

from __future__ import annotations

import sys
from pathlib import Path

_RAIZ_REPO = Path(__file__).resolve().parents[2]
if str(_RAIZ_REPO) not in sys.path:
    sys.path.insert(0, str(_RAIZ_REPO))

from domain.http_errors import (  # noqa: E402  (requiere la raíz del repo en sys.path)
    FAMILIES as FAMILIAS,
    HTTP_STATUSES,
    HTTPStatusInfo,
    extract_http_codes as extraer_codigos,
    family_for as familia_de,
    response_example as ejemplo_respuesta,
    search_http_statuses as buscar_codigos,
)

__all__ = [
    "FAMILIAS",
    "HTTP_STATUSES",
    "HTTPStatusInfo",
    "buscar_codigos",
    "ejemplo_respuesta",
    "extraer_codigos",
    "familia_de",
]
