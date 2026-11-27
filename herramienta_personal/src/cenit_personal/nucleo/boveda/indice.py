"""Índice del vault en SQLite (FTS5 + grafo de enlaces), incremental por fecha de modificación.

Antes se borraba y reconstruía entero cada 5 minutos. Ahora `actualizar()` solo reindexa las notas
cuyo mtime cambió y quita las que ya no existen: una pasada sin cambios cuesta un `stat` por nota.
"""
from __future__ import annotations

import re
import threading
from dataclasses import dataclass

from ..db import BaseDatos
from .boveda import Boveda
from .markdown import Documento, wikilinks
from .privacidad import es_xertify

_VACIAS = {
    "para", "como", "esta", "este", "esto", "pero", "porque", "cual", "cuál", "donde", "dónde",
    "tengo", "quiero", "hacer", "puedo", "sobre", "entre", "desde", "hasta", "también", "cuando",
    "hoy", "log", "sabado", "sábado", "riesgo", "cierre", "act", "dame", "dime", "ayuda",
}


@dataclass(frozen=True)
class Resultado:
    ruta: str
    nombre: str
    extracto: str


class IndiceVault:
    def __init__(self, db: BaseDatos, boveda: Boveda) -> None:
        self.db, self.boveda = db, boveda
        self._candado = threading.Lock()

    def actualizar(self) -> dict:
        """Sincroniza el índice con el disco. Devuelve cuántas notas se agregaron, cambiaron o quitaron."""
        with self._candado:
            en_disco = {self.boveda.rel(p): p for p in self.boveda.notas()}
            conocidas = {r["ruta"]: r["mtime"] for r in self.db.consultar("SELECT ruta, mtime FROM notas")}
            cambiadas = [r for r, p in en_disco.items() if conocidas.get(r) != p.stat().st_mtime]
            quitadas = [r for r in conocidas if r not in en_disco]
            with self.db.transaccion() as con:
                for r in quitadas + cambiadas:
                    con.execute("DELETE FROM notas WHERE ruta = ?", (r,))
                    con.execute("DELETE FROM enlaces WHERE origen = ?", (r,))
                    con.execute("DELETE FROM texto WHERE ruta = ?", (r,))
                for r in cambiadas:
                    p = en_disco[r]
                    texto = p.read_text(encoding="utf-8", errors="replace")
                    fm = Documento.desde_texto(texto).frontmatter
                    con.execute(
                        "INSERT INTO notas VALUES (?,?,?,?,?,?,?,?,?)",
                        (r, p.stem, r.split("/")[0] if "/" in r else "", fm.get("tipo"), fm.get("estado"),
                         fm.get("area"), fm.get("actualizado"), p.stat().st_mtime, p.stat().st_size))
                    con.executemany("INSERT OR IGNORE INTO enlaces VALUES (?, ?)",
                                    [(r, d) for d in set(wikilinks(texto))])
                    con.execute("INSERT INTO texto VALUES (?, ?, ?)", (r, p.stem, texto))
            return {"nuevas_o_cambiadas": len(cambiadas), "quitadas": len(quitadas), "total": len(en_disco)}

    @staticmethod
    def _consulta(mensaje: str) -> str:
        palabras: list[str] = []
        for p in re.findall(r"\w{4,}", mensaje.lower()):
            if p not in _VACIAS and p not in palabras:
                palabras.append(p)
        # Comillas dobles: cada palabra se busca literal; FTS5 no interpreta operadores.
        return " OR ".join(f'"{p}"' for p in palabras[:8])

    def buscar(self, mensaje: str, k: int = 4, incluir_xertify: bool = False,
               excluir_prefijos: tuple[str, ...] = ("00-Meta/indice",)) -> list[Resultado]:
        consulta = self._consulta(mensaje)
        if not consulta:
            return []
        filas = self.db.consultar(
            "SELECT ruta, nombre, snippet(texto, 2, '', '', ' … ', 40) AS extracto "
            "FROM texto WHERE texto MATCH ? ORDER BY rank LIMIT ?", (consulta, k * 4))
        salida = []
        for f in filas:
            if f["ruta"].startswith(excluir_prefijos):
                continue
            if not incluir_xertify and es_xertify(f["ruta"], f["extracto"]):
                continue
            salida.append(Resultado(f["ruta"], f["nombre"], f["extracto"]))
            if len(salida) >= k:
                break
        return salida

    def huerfanas(self) -> list[str]:
        filas = self.db.consultar(
            "SELECT n.ruta FROM notas n WHERE n.nombre NOT IN (SELECT destino FROM enlaces) ORDER BY n.ruta")
        return [f["ruta"] for f in filas]
