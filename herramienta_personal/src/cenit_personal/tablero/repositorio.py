"""Frentes: `01-Proyectos/*/progress.md` (frontmatter) ⇄ tabla `frentes`.

Se sincronizan `estado`, `area`, `pilar` y `siguiente_accion`. Crear o borrar un proyecto es cosa
de Obsidian: desde la base solo se actualizan campos de proyectos que ya existen.
"""
from __future__ import annotations

from datetime import date

from ..nucleo.boveda import Boveda
from ..nucleo.boveda import markdown as md
from ..nucleo.cache import CachePorMtime
from ..nucleo.db import BaseDatos
from ..nucleo.errores import NoEncontrado
from .dominio import Frente

_CAMPOS = ("estado", "area", "pilar", "siguiente_accion")


class RepoFrentes:
    """Sincronizable de la entidad `frentes`."""

    entidad = "frentes"

    def __init__(self, boveda: Boveda, db: BaseDatos) -> None:
        self.boveda, self.db = boveda, db
        self._cache = CachePorMtime(lambda p: md.Documento.desde_texto(p.read_text(encoding="utf-8", errors="replace")).frontmatter)

    # ------------------------------------------------------------------ Markdown
    def leer_md(self) -> dict[str, dict]:
        salida = {}
        for p in sorted(self.boveda.ruta("01-Proyectos").glob("*/progress.md")):
            fm = self._cache.obtener(p)
            salida[p.parent.name] = {c: fm.get(c, "") for c in _CAMPOS}
        return salida

    def escribir_md(self, cambios: dict[str, dict | None]) -> None:
        for clave, registro in cambios.items():
            rel = f"01-Proyectos/{clave}/progress.md"
            if registro is None or not self.boveda.existe(rel):
                continue  # borrar o crear proyectos se hace en Obsidian
            texto = self.boveda.leer(rel)
            existentes = md.Documento.desde_texto(texto).frontmatter
            # Un campo vacío solo se escribe si ya existía: no se ensucia el frontmatter con claves nuevas vacías.
            nuevos = {c: registro.get(c, "") for c in _CAMPOS if registro.get(c) or c in existentes}
            nuevos["actualizado"] = date.today().isoformat()
            self.boveda.escribir(rel, md.con_campos(texto, nuevos))

    # ------------------------------------------------------------------ Base
    def leer_db(self) -> dict[str, dict]:
        return {r["clave"]: {c: r[c] for c in _CAMPOS} for r in self.db.consultar("SELECT * FROM frentes")}

    def escribir_db(self, cambios: dict[str, dict | None]) -> None:
        with self.db.transaccion() as con:
            for clave, r in cambios.items():
                if r is None:
                    con.execute("DELETE FROM frentes WHERE clave = ?", (clave,))
                else:
                    con.execute("INSERT OR REPLACE INTO frentes VALUES (?,?,?,?,?)",
                                (clave, *(r.get(c, "") for c in _CAMPOS)))

    # ------------------------------------------------------------------ consultas
    def todos(self) -> list[Frente]:
        return [Frente(clave, **r) for clave, r in sorted(self.leer_db().items())]

    def actualizar(self, clave: str, **campos: str) -> None:
        actual = self.leer_db().get(clave)
        if actual is None:
            raise NoEncontrado(f"No existe el frente {clave}")
        actual.update({k: v for k, v in campos.items() if k in _CAMPOS})
        self.escribir_db({clave: actual})
