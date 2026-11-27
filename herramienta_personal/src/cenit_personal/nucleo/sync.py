"""Sincronización en dos sentidos Markdown ⇄ SQLite (*three-way merge* por registro).

Cada entidad (cursos, tareas, sesiones, frentes, eventos) implementa `Sincronizable`: sabe leer y
escribir sus registros en el Markdown y en la base. El motor compara tres huellas por clave:

    base = la última versión en que los dos lados coincidieron (tabla sync_base)
    md   = lo que dice hoy el Markdown
    db   = lo que dice hoy la base

    md == db                 → nada que hacer (se actualiza la base de comparación)
    solo cambió md           → se copia a la base
    solo cambió db           → se copia al Markdown
    cambiaron los dos        → CONFLICTO: no se toca ningún lado; Moshe elige en la interfaz

Invariante: nunca se sobrescribe en silencio un lado que cambió.
"""
from __future__ import annotations

import hashlib
import json
import threading
from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol

from .db import BaseDatos
from .errores import Invalido, NoEncontrado

Registro = dict  # campos simples serializables a JSON


class Sincronizable(Protocol):
    entidad: str

    def leer_md(self) -> dict[str, Registro]: ...
    def leer_db(self) -> dict[str, Registro]: ...
    def escribir_md(self, cambios: dict[str, Registro | None]) -> None: ...   # None = borrar
    def escribir_db(self, cambios: dict[str, Registro | None]) -> None: ...


def huella(registro: Registro | None) -> str:
    if registro is None:
        return "∅"
    return hashlib.sha1(json.dumps(registro, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


@dataclass
class Informe:
    entidad: str
    a_md: list[str] = field(default_factory=list)
    a_db: list[str] = field(default_factory=list)
    conflictos: list[str] = field(default_factory=list)

    def como_dict(self) -> dict:
        return {"entidad": self.entidad, "a_md": self.a_md, "a_db": self.a_db, "conflictos": self.conflictos}


class MotorSync:
    def __init__(self, db: BaseDatos) -> None:
        self.db = db
        self._entidades: dict[str, Sincronizable] = {}
        self._candado = threading.RLock()

    def registrar(self, entidad: Sincronizable) -> None:
        self._entidades[entidad.entidad] = entidad

    @property
    def entidades(self) -> list[str]:
        return list(self._entidades)

    # ------------------------------------------------------------------ sincronizar
    def sincronizar(self, nombre: str | None = None) -> list[Informe]:
        nombres = [nombre] if nombre else list(self._entidades)
        with self._candado:
            return [self._sincronizar(self._entidad(n)) for n in nombres]

    def _entidad(self, nombre: str) -> Sincronizable:
        if nombre not in self._entidades:
            raise NoEncontrado(f"Entidad de sincronización desconocida: {nombre}")
        return self._entidades[nombre]

    def _sincronizar(self, e: Sincronizable) -> Informe:
        md, db = e.leer_md(), e.leer_db()
        base = {r["clave"]: r["huella"] for r in self.db.consultar(
            "SELECT clave, huella FROM sync_base WHERE entidad = ?", (e.entidad,))}
        abiertos = {r["clave"] for r in self.db.consultar(
            "SELECT clave FROM conflictos WHERE entidad = ? AND resuelto IS NULL", (e.entidad,))}
        informe = Informe(e.entidad)
        a_md: dict[str, Registro | None] = {}
        a_db: dict[str, Registro | None] = {}
        nueva_base: dict[str, str | None] = {}
        nuevos_conflictos = []
        for clave in sorted(set(md) | set(db) | set(base)):
            if clave in abiertos:
                continue
            hm, hd, hb = huella(md.get(clave)), huella(db.get(clave)), base.get(clave, "∅")
            if hm == hd:
                nueva_base[clave] = None if hm == "∅" else hm
            elif hd == hb:               # solo cambió el Markdown
                a_db[clave] = md.get(clave)
                nueva_base[clave] = None if hm == "∅" else hm
                informe.a_db.append(clave)
            elif hm == hb:               # solo cambió la base
                a_md[clave] = db.get(clave)
                nueva_base[clave] = None if hd == "∅" else hd
                informe.a_md.append(clave)
            else:                        # cambiaron los dos
                nuevos_conflictos.append((clave, md.get(clave), db.get(clave)))
                informe.conflictos.append(clave)
        if a_db:
            e.escribir_db(a_db)
        if a_md:
            e.escribir_md(a_md)
        ahora = datetime.now().isoformat(timespec="seconds")
        with self.db.transaccion() as con:
            for clave, h in nueva_base.items():
                if h is None:
                    con.execute("DELETE FROM sync_base WHERE entidad = ? AND clave = ?", (e.entidad, clave))
                else:
                    con.execute("INSERT OR REPLACE INTO sync_base VALUES (?, ?, ?)", (e.entidad, clave, h))
            for clave, rmd, rdb in nuevos_conflictos:
                con.execute("INSERT INTO conflictos (entidad, clave, md, db, creado) VALUES (?,?,?,?,?)",
                            (e.entidad, clave, _json(rmd), _json(rdb), ahora))
        return informe

    # ------------------------------------------------------------------ conflictos
    def conflictos(self) -> list[dict]:
        filas = self.db.consultar(
            "SELECT id, entidad, clave, md, db, creado FROM conflictos WHERE resuelto IS NULL ORDER BY id")
        return [{"id": f["id"], "entidad": f["entidad"], "clave": f["clave"], "creado": f["creado"],
                 "md": json.loads(f["md"]) if f["md"] else None,
                 "db": json.loads(f["db"]) if f["db"] else None} for f in filas]

    def resolver(self, id_conflicto: int, ganador: str) -> None:
        """Aplica el lado elegido al otro lado y cierra el conflicto."""
        if ganador not in ("md", "db"):
            raise Invalido("El ganador debe ser 'md' o 'db'.")
        with self._candado:
            filas = self.db.consultar("SELECT * FROM conflictos WHERE id = ? AND resuelto IS NULL", (id_conflicto,))
            if not filas:
                raise NoEncontrado(f"No hay un conflicto abierto con id {id_conflicto}.")
            f = filas[0]
            e = self._entidad(f["entidad"])
            elegido = json.loads(f[ganador]) if f[ganador] else None
            if ganador == "md":
                e.escribir_db({f["clave"]: elegido})
            else:
                e.escribir_md({f["clave"]: elegido})
            h = huella(elegido)
            with self.db.transaccion() as con:
                con.execute("UPDATE conflictos SET resuelto = ? WHERE id = ?", (ganador, id_conflicto))
                if h == "∅":
                    con.execute("DELETE FROM sync_base WHERE entidad = ? AND clave = ?", (f["entidad"], f["clave"]))
                else:
                    con.execute("INSERT OR REPLACE INTO sync_base VALUES (?, ?, ?)", (f["entidad"], f["clave"], h))


def _json(r: Registro | None) -> str | None:
    return None if r is None else json.dumps(r, ensure_ascii=False, sort_keys=True)
