"""Filtro de privacidad: qué notas son de Xertify (trabajo) y no deben salir del PC ni mezclarse.

Medido el 2026-11-26: filtrar solo por `area:` dejaba pasar `semillero-arquitectura` y
`xertify-fasttrack-ux-ui-mejoras`; por eso también se mira el nombre del archivo.
"""
from __future__ import annotations

import re

_RUTA_XERTIFY = re.compile(r"(^|/)(xtf-|[^/]*xertif|[^/]*semillero)", re.I)
_AREA_XERTIFY = re.compile(r"(?m)^area:\s*trabajo-xertify")


def es_xertify(ruta: str, texto: str = "") -> bool:
    return bool(_RUTA_XERTIFY.search(ruta) or _AREA_XERTIFY.search(texto))
