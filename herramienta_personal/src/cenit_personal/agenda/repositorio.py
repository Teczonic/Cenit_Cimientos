"""Eventos y recordatorios: `00-Meta/agenda/AAAA-MM.md` ⇄ tabla `eventos` (solo los locales).

Formato de línea (legible en Obsidian; el `^id` es una referencia de bloque nativa):
    - 2026-12-01 09:00–10:00 · Revisar PR · #creacion · ⏰15 ^ev-3f9a1c2b
Los eventos traídos de Google viven solo en la base (origen = 'google'): su fuente es Google.
"""
from __future__ import annotations

import re
import uuid
from collections import defaultdict

from ..nucleo.boveda import Boveda
from ..nucleo.cache import CachePorMtime
from ..nucleo.db import BaseDatos

CARPETA = "00-Meta/agenda"
_LINEA = re.compile(
    r"^- (\d{4}-\d{2}-\d{2})(?: (\d{2}:\d{2})(?:–(\d{2}:\d{2}))?)? · (.+?)"
    r"(?: · #(\w+))?(?: · ⏰(\d+))? \^(ev-[0-9a-f]{8})\s*$")
_CAMPOS = ("fecha", "inicio", "fin", "titulo", "pilar", "recordar_min")


def nueva_clave() -> str:
    return f"ev-{uuid.uuid4().hex[:8]}"


def linea(clave: str, r: dict) -> str:
    hora = f" {r['inicio']}" + (f"–{r['fin']}" if r["fin"] else "") if r["inicio"] else ""
    return (f"- {r['fecha']}{hora} · {r['titulo']}" + (f" · #{r['pilar']}" if r["pilar"] else "")
            + (f" · ⏰{r['recordar_min']}" if r["recordar_min"] is not None else "") + f" ^{clave}")


class RepoEventos:
    entidad = "eventos"

    def __init__(self, boveda: Boveda, db: BaseDatos) -> None:
        self.boveda, self.db = boveda, db
        self._cache = CachePorMtime(self._parsear)

    @staticmethod
    def _parsear(ruta) -> dict[str, dict]:
        salida = {}
        for l in ruta.read_text(encoding="utf-8", errors="replace").splitlines():
            if m := _LINEA.match(l.strip()):
                fecha, ini, fin, titulo, pilar, rec, clave = m.groups()
                salida[clave] = {"fecha": fecha, "inicio": ini or "", "fin": fin or "", "titulo": titulo.strip(),
                                 "pilar": pilar or "", "recordar_min": int(rec) if rec else None}
        return salida

    def _archivo(self, mes: str) -> str:
        return f"{CARPETA}/{mes}.md"

    def leer_md(self) -> dict[str, dict]:
        salida = {}
        if self.boveda.existe(CARPETA):
            for p in sorted(self.boveda.ruta(CARPETA).glob("????-??.md")):
                salida.update(self._cache.obtener(p))
        return salida

    def escribir_md(self, cambios: dict[str, dict | None]) -> None:
        actual = self.leer_md()
        meses_tocados = {actual[c]["fecha"][:7] for c in cambios if c in actual}
        meses_tocados |= {r["fecha"][:7] for r in cambios.values() if r}
        for clave, r in cambios.items():
            if r is None:
                actual.pop(clave, None)
            else:
                actual[clave] = r
        por_mes: dict[str, list[tuple[str, dict]]] = defaultdict(list)
        for clave, r in actual.items():
            por_mes[r["fecha"][:7]].append((clave, r))
        for mes in meses_tocados:
            rel = self._archivo(mes)
            previo = self.boveda.leer(rel) if self.boveda.existe(rel) else ""
            otras = [l for l in previo.splitlines() if not _LINEA.match(l.strip())]
            if not any(l.strip() for l in otras):
                otras = [f"# Agenda {mes}", "", "> La escribe CENIT y también se edita a mano. Una línea por evento; "
                         "no borres el `^ev-…` del final.", ""]
            while otras and not otras[-1].strip():
                otras.pop()
            eventos = sorted(por_mes.get(mes, []), key=lambda kv: (kv[1]["fecha"], kv[1]["inicio"] or "99"))
            self.boveda.escribir(rel, "\n".join(otras + [""] + [linea(c, r) for c, r in eventos]) + "\n")

    def leer_db(self) -> dict[str, dict]:
        return {r["clave"]: {k: r[k] for k in _CAMPOS}
                for r in self.db.consultar("SELECT * FROM eventos WHERE origen = 'local'")}

    def escribir_db(self, cambios: dict[str, dict | None]) -> None:
        with self.db.transaccion() as con:
            for clave, r in cambios.items():
                if r is None:
                    con.execute("DELETE FROM eventos WHERE clave = ? AND origen = 'local'", (clave,))
                else:
                    con.execute("INSERT OR REPLACE INTO eventos (clave, fecha, inicio, fin, titulo, pilar, recordar_min, "
                                "origen, google_id) VALUES (?,?,?,?,?,?,?,'local',NULL)",
                                (clave, *(r[k] for k in _CAMPOS)))

    # ------------------------------------------------------------------ Google (solo base)
    def guardar_google(self, eventos: list[dict]) -> int:
        with self.db.transaccion() as con:
            for e in eventos:
                con.execute("INSERT OR REPLACE INTO eventos (clave, fecha, inicio, fin, titulo, pilar, recordar_min, "
                            "origen, google_id) VALUES (?,?,?,?,?,'',NULL,'google',?)",
                            (f"g-{e['google_id']}"[:64], e["fecha"], e["inicio"], e["fin"], e["titulo"][:300], e["google_id"]))
        return len(eventos)

    def del_dia(self, fecha: str) -> list[dict]:
        return [dict(r) for r in self.db.consultar(
            "SELECT clave, fecha, inicio, fin, titulo, pilar, recordar_min, origen FROM eventos WHERE fecha = ? "
            "ORDER BY CASE WHEN inicio = '' THEN '99' ELSE inicio END", (fecha,))]

    def rango(self, desde: str, hasta: str) -> list[dict]:
        return [dict(r) for r in self.db.consultar(
            "SELECT clave, fecha, inicio, fin, titulo, pilar, recordar_min, origen FROM eventos "
            "WHERE fecha BETWEEN ? AND ? ORDER BY fecha, inicio", (desde, hasta))]
