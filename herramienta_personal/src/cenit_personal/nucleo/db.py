"""Base de datos SQLite con migraciones versionadas y Unidad de Trabajo.

- Una conexión por operación (sqlite3 es barato y así no se comparten conexiones entre hilos del
  threadpool de FastAPI). WAL + foreign_keys activados.
- `":memory:"` usa una base compartida con nombre único y una conexión ancla, para que los tests
  vean la misma base desde varias conexiones.
- Migraciones: archivos `migraciones/NNN_*.sql`, aplicados en orden una sola vez (tabla `esquema`).
"""
from __future__ import annotations

import sqlite3
import threading
import uuid
from contextlib import contextmanager
from importlib import resources
from pathlib import Path
from typing import Iterator


class BaseDatos:
    def __init__(self, ruta: Path | str) -> None:
        self._candado = threading.Lock()
        if str(ruta) == ":memory:":
            self._uri = f"file:cenit-{uuid.uuid4().hex}?mode=memory&cache=shared"
            self._ancla: sqlite3.Connection | None = self._abrir()
        else:
            Path(ruta).parent.mkdir(parents=True, exist_ok=True)
            self._uri = Path(ruta).resolve().as_uri() + "?mode=rwc"
            self._ancla = None

    def _abrir(self) -> sqlite3.Connection:
        con = sqlite3.connect(self._uri, uri=True, timeout=10, check_same_thread=False)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys = ON")
        if "mode=memory" not in self._uri:
            con.execute("PRAGMA journal_mode = WAL")
        return con

    @contextmanager
    def transaccion(self) -> Iterator[sqlite3.Connection]:
        """Unidad de Trabajo: todo o nada. Commit al salir; rollback si hubo excepción."""
        con = self._abrir()
        try:
            with con:
                yield con
        finally:
            con.close()

    def consultar(self, sql: str, params: tuple | dict = ()) -> list[sqlite3.Row]:
        with self.transaccion() as con:
            return con.execute(sql, params).fetchall()

    def version(self) -> int:
        with self.transaccion() as con:
            con.execute("CREATE TABLE IF NOT EXISTS esquema (version INTEGER PRIMARY KEY, aplicada TEXT)")
            fila = con.execute("SELECT MAX(version) FROM esquema").fetchone()
            return fila[0] or 0

    def migrar(self) -> list[int]:
        """Aplica las migraciones pendientes. Devuelve las versiones aplicadas."""
        with self._candado:
            actual = self.version()
            aplicadas = []
            carpeta = resources.files("cenit_personal.nucleo") / "migraciones"
            for archivo in sorted(carpeta.iterdir(), key=lambda a: a.name):
                if not archivo.name.endswith(".sql"):
                    continue
                n = int(archivo.name.split("_", 1)[0])
                if n <= actual:
                    continue
                with self.transaccion() as con:
                    con.executescript(archivo.read_text(encoding="utf-8"))
                    con.execute("INSERT INTO esquema VALUES (?, datetime('now'))", (n,))
                aplicadas.append(n)
            return aplicadas

    def cerrar(self) -> None:
        if self._ancla:
            self._ancla.close()
            self._ancla = None
