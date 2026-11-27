"""Boveda: la única puerta al sistema de archivos del vault.

- Toda ruta se valida contra la raíz: no hay forma de leer o escribir fuera (path traversal).
- Escritura atómica: se escribe un temporal y se reemplaza, para que Obsidian nunca vea un
  archivo a medias.
- Reemplaza los nueve `RAIZ = Path(__file__).parents[2]` de la consola antigua.
"""
from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import Iterator

from ..errores import Invalido, NoEncontrado

_DIRS_FUERA = {".git", ".obsidian", ".trash", "node_modules", "__pycache__", ".venv"}


class Boveda:
    def __init__(self, raiz: Path) -> None:
        self.raiz = Path(raiz).resolve()
        if not self.raiz.is_dir():
            raise NoEncontrado(f"No existe el vault: {self.raiz}")

    # ------------------------------------------------------------------ rutas
    def ruta(self, rel: str | Path) -> Path:
        destino = (self.raiz / rel).resolve()
        if destino != self.raiz and self.raiz not in destino.parents:
            raise Invalido(f"Ruta fuera del vault: {rel}")
        return destino

    def rel(self, ruta: Path) -> str:
        return Path(ruta).resolve().relative_to(self.raiz).as_posix()

    def existe(self, rel: str | Path) -> bool:
        return self.ruta(rel).exists()

    # ------------------------------------------------------------------ lectura
    def leer(self, rel: str | Path) -> str:
        ruta = self.ruta(rel)
        if not ruta.is_file():
            raise NoEncontrado(f"No existe la nota: {rel}")
        return ruta.read_text(encoding="utf-8")

    def notas(self, patron: str = "**/*.md") -> Iterator[Path]:
        for p in self.raiz.glob(patron):
            if p.is_file() and not any(parte in _DIRS_FUERA for parte in p.relative_to(self.raiz).parts):
                yield p

    # ------------------------------------------------------------------ escritura
    def escribir(self, rel: str | Path, texto: str) -> Path:
        ruta = self.ruta(rel)
        ruta.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=ruta.parent, prefix=".cenit-", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
                f.write(texto)
            os.replace(tmp, ruta)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise
        return ruta

    def crear_sin_pisar(self, rel: str | Path, texto: str) -> str:
        """Crea la nota; si existe, agrega -2, -3… Nunca sobrescribe. Devuelve la ruta relativa usada."""
        ruta = self.ruta(rel)
        base, n = ruta.stem, 2
        while ruta.exists():
            ruta = ruta.with_name(f"{base}-{n}{ruta.suffix}")
            n += 1
        relativa = ruta.relative_to(self.raiz).as_posix()
        self.escribir(relativa, texto)
        return relativa
