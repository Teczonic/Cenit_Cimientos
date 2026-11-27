"""Piezas comunes de la capa web: acceso al contenedor desde una ruta y esquemas compartidos."""
from __future__ import annotations

from typing import Annotated

from fastapi import Request
from pydantic import Field

from .contenedor import Contenedor

ID_PROMPT = r"^[0-9a-f]{32}$"
ID_FRAG = r"^\d{1,3}\.\d{1,3}(\.\d{1,3})?$"
IdFrag = Annotated[str, Field(pattern=ID_FRAG)]


def contenedor(request: Request) -> Contenedor:
    """Dependencia de FastAPI: el contenedor vive en app.state (inyección, no globales)."""
    return request.app.state.contenedor
