"""Repositorios sincronizables del estudio (*Repository* + `Sincronizable`).

- `RepoLista` (cursos, tareas): casillas de una sección de plan-estudio.md ⇄ tabla.
  Clave = texto normalizado (si Moshe renombra en Obsidian, es borrar + crear: sin pérdida).
- `RepoSesiones`: líneas `- ⏱ N min · tipo · curso — tarea (HH:MM)` de `## Estudio` en cada diario
  ⇄ tabla `sesiones`. Clave = fecha|hora|curso|tarea.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import date

from ..nucleo.boveda import Boveda
from ..nucleo.boveda import markdown as md
from ..nucleo.cache import CachePorMtime
from ..nucleo.db import BaseDatos
from ..nucleo.diario import RepoDiario

PLAN = "03-Recursos/aprendizaje/plan-estudio.md"
SECCION_ESTUDIO = "## Estudio"
_SESION = re.compile(r"^- ⏱ (\d+) min · (avanzar|consumir) · ([^—\n]*?)(?: — (.*?))? \((\d\d:\d\d)\)\s*$")


def clave_texto(texto: str) -> str:
    s = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:80] or "item"


class RepoLista:
    """Una lista de casillas (`## Cursos` o `## Tareas`) del plan de estudio."""

    def __init__(self, nombre: str, seccion: str, boveda: Boveda, db: BaseDatos) -> None:
        self.entidad, self.seccion, self.boveda, self.db = nombre, seccion, boveda, db
        self.tabla = nombre  # "cursos" | "tareas" (nombre fijo, no viene del usuario)

    def _casillas_md(self) -> list[md.Casilla]:
        if not self.boveda.existe(PLAN):
            return []
        return md.casillas(md.lineas_de_seccion(self.boveda.leer(PLAN), self.seccion))

    def leer_md(self) -> dict[str, dict]:
        salida: dict[str, dict] = {}
        for orden, c in enumerate(self._casillas_md()):
            clave, n = clave_texto(c.texto), 2
            while clave in salida:          # dos casillas iguales: no se pisan
                clave, n = f"{clave_texto(c.texto)}-{n}", n + 1
            salida[clave] = {"texto": c.texto, "hecho": c.hecha, "orden": orden}
        return salida

    def escribir_md(self, cambios: dict[str, dict | None]) -> None:
        actual = self.leer_md()
        for clave, r in cambios.items():
            if r is None:
                actual.pop(clave, None)
            else:
                actual[clave] = r
        ordenadas = sorted(actual.values(), key=lambda r: r["orden"])
        texto = self.boveda.leer(PLAN)
        lineas = md.lineas_de_seccion(texto, self.seccion)
        nuevo = md.reemplazar_seccion(texto, self.seccion,
                                      md.con_casillas(lineas, [md.Casilla(r["texto"], bool(r["hecho"])) for r in ordenadas]))
        self.boveda.escribir(PLAN, md.con_campos(nuevo, {"actualizado": date.today().isoformat()}))

    def leer_db(self) -> dict[str, dict]:
        return {r["clave"]: {"texto": r["texto"], "hecho": bool(r["hecho"]), "orden": r["orden"]}
                for r in self.db.consultar(f"SELECT * FROM {self.tabla}")}

    def escribir_db(self, cambios: dict[str, dict | None]) -> None:
        with self.db.transaccion() as con:
            for clave, r in cambios.items():
                if r is None:
                    con.execute(f"DELETE FROM {self.tabla} WHERE clave = ?", (clave,))
                else:
                    con.execute(f"INSERT OR REPLACE INTO {self.tabla} VALUES (?,?,?,?)",
                                (clave, r["texto"], int(bool(r["hecho"])), r["orden"]))

    def items(self) -> list[dict]:
        filas = sorted(self.leer_db().items(), key=lambda kv: kv[1]["orden"])
        return [{"i": i, "clave": k, "texto": r["texto"], "hecho": r["hecho"]} for i, (k, r) in enumerate(filas)]


class RepoSesiones:
    entidad = "sesiones"

    def __init__(self, diario: RepoDiario, db: BaseDatos) -> None:
        self.diario, self.db = diario, db
        self._cache = CachePorMtime(self._parsear)

    @staticmethod
    def linea(r: dict) -> str:
        return (f"- ⏱ {r['minutos']} min · {r['tipo']} · {r['curso']}" + (f" — {r['tarea']}" if r["tarea"] else "")
                + f" ({r['hora']})")

    @staticmethod
    def clave(r: dict) -> str:
        return f"{r['fecha']}|{r['hora']}|{r['curso']}|{r['tarea']}"

    @staticmethod
    def _parsear(ruta) -> list[dict]:
        fecha = ruta.stem
        salida = []
        for linea in md.lineas_de_seccion(ruta.read_text(encoding="utf-8", errors="replace"), SECCION_ESTUDIO):
            if m := _SESION.match(linea.strip()):
                salida.append({"fecha": fecha, "hora": m.group(5), "minutos": int(m.group(1)), "tipo": m.group(2),
                               "curso": m.group(3).strip(), "tarea": (m.group(4) or "").strip()})
        return salida

    def leer_md(self, fechas: list[str] | None = None) -> dict[str, dict]:
        salida = {}
        for f in fechas or self.diario.fechas():
            ruta = self.diario.boveda.ruta(self.diario.rel(f))
            if ruta.exists():
                for r in self._cache.obtener(ruta):
                    salida[self.clave(r)] = r
        return salida

    def escribir_md(self, cambios: dict[str, dict | None]) -> None:
        por_fecha: dict[str, dict[str, dict | None]] = {}
        for clave, r in cambios.items():
            por_fecha.setdefault(clave.split("|", 1)[0], {})[clave] = r
        for fecha, cambios_dia in por_fecha.items():
            if all(r is None for r in cambios_dia.values()) and not self.diario.boveda.existe(self.diario.rel(fecha)):
                continue
            self.diario.asegurar(date.fromisoformat(fecha))
            actuales = self.leer_md([fecha])
            for clave, r in cambios_dia.items():
                if r is None:
                    actuales.pop(clave, None)
                else:
                    actuales[clave] = r
            texto = self.diario.leer(fecha)
            otras = [l for l in md.lineas_de_seccion(texto, SECCION_ESTUDIO) if l.strip() and not _SESION.match(l.strip())]
            sesiones = [self.linea(r) for r in sorted(actuales.values(), key=lambda r: r["hora"])]
            cabecera = otras or ["Sesiones registradas por CENIT ([[plan-estudio]])."]
            self.diario.escribir(fecha, md.reemplazar_seccion(texto, SECCION_ESTUDIO, cabecera + [""] + sesiones))

    def leer_db(self) -> dict[str, dict]:
        return {r["clave"]: {k: r[k] for k in ("fecha", "hora", "minutos", "tipo", "curso", "tarea")}
                for r in self.db.consultar("SELECT * FROM sesiones")}

    def escribir_db(self, cambios: dict[str, dict | None]) -> None:
        with self.db.transaccion() as con:
            for clave, r in cambios.items():
                if r is None:
                    con.execute("DELETE FROM sesiones WHERE clave = ?", (clave,))
                else:
                    con.execute("INSERT OR REPLACE INTO sesiones VALUES (?,?,?,?,?,?,?)",
                                (clave, r["fecha"], r["hora"], r["minutos"], r["tipo"], r["curso"], r["tarea"]))

    def del_dia(self, fecha: str) -> list[dict]:
        return [dict(r) for r in self.db.consultar(
            "SELECT fecha, hora, minutos, tipo, curso, tarea FROM sesiones WHERE fecha = ? ORDER BY hora", (fecha,))]

    def minutos_por_curso(self) -> dict[str, int]:
        return {r["curso"]: r["m"] for r in self.db.consultar("SELECT curso, SUM(minutos) AS m FROM sesiones GROUP BY curso")}
