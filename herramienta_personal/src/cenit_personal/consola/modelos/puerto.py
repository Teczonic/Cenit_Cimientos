"""Puerto `Modelo`: lo único que el chat sabe de un cerebro (Interface Segregation)."""
from __future__ import annotations

from typing import Iterator, Protocol


class Modelo(Protocol):
    nombre: str
    ventana: int     # tokens de contexto: decide si va AGENTS.md completo o el prompt compacto

    def disponible(self) -> bool: ...

    def responder(self, sistema: str, mensajes: list[dict]) -> Iterator[str]: ...
