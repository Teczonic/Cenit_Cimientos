"""Cachés en memoria (*cache-aside*).

- `CachePorMtime`: guarda el resultado de procesar un archivo y lo invalida solo cuando cambia su
  fecha de modificación o su tamaño. Así leer 60 diarios cuesta una lectura por archivo editado.
- `CacheTTL`: para cálculos caros que pueden tener unos segundos de antigüedad (el tablero que la
  interfaz pide cada 60 s).
"""
from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Callable, Generic, Hashable, TypeVar

T = TypeVar("T")


class CachePorMtime(Generic[T]):
    def __init__(self, cargar: Callable[[Path], T]) -> None:
        self._cargar = cargar
        self._datos: dict[Path, tuple[tuple[int, int], T]] = {}
        self._candado = threading.Lock()
        self.aciertos = self.fallos = 0

    def obtener(self, ruta: Path) -> T:
        st = ruta.stat()
        firma = (st.st_mtime_ns, st.st_size)
        with self._candado:
            guardado = self._datos.get(ruta)
            if guardado and guardado[0] == firma:
                self.aciertos += 1
                return guardado[1]
        valor = self._cargar(ruta)
        with self._candado:
            self._datos[ruta] = (firma, valor)
            self.fallos += 1
        return valor

    def invalidar(self, ruta: Path | None = None) -> None:
        with self._candado:
            if ruta is None:
                self._datos.clear()
            else:
                self._datos.pop(ruta, None)


class CacheTTL:
    def __init__(self, segundos: float) -> None:
        self.segundos = segundos
        self._datos: dict[Hashable, tuple[float, object]] = {}
        self._candado = threading.Lock()

    def obtener(self, clave: Hashable, fabrica: Callable[[], T]) -> T:
        ahora = time.monotonic()
        with self._candado:
            guardado = self._datos.get(clave)
            if guardado and ahora - guardado[0] < self.segundos:
                return guardado[1]  # type: ignore[return-value]
        valor = fabrica()
        with self._candado:
            self._datos[clave] = (ahora, valor)
        return valor

    def invalidar(self, clave: Hashable | None = None) -> None:
        with self._candado:
            if clave is None:
                self._datos.clear()
            else:
                self._datos.pop(clave, None)
