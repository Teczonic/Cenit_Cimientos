"""Puntos de restauración de la Console (*Memento*) + política de permisos del checklist.

Antes de cada turno en que Antigravity puede escribir se guarda una copia en memoria de los
archivos del vault (medido el 2026-11-26: 190 archivos, 4,3 MB, 0,02 s). Al terminar:
`cambios()` arma la lista de verificación, `hacer_cumplir()` revierte lo que el checklist no
autorizó y `revertir()` deshace lo que Moshe desmarque.

Límite honesto: cubre solo el vault. Lo que un comando haga fuera de él no se puede deshacer.
"""
from __future__ import annotations

import difflib
import threading
import uuid
from collections import OrderedDict
from dataclasses import dataclass

from ..nucleo.boveda import Boveda
from ..nucleo.boveda.privacidad import es_xertify
from ..nucleo.errores import Expirado

PERMISOS = ("editar", "crear", "borrar", "comandos", "xertify", "descargas")
ETIQUETAS = {
    "editar": "Editar archivos existentes del vault",
    "crear": "Crear archivos nuevos",
    "borrar": "Borrar archivos",
    "comandos": "Ejecutar comandos de terminal (sandbox)",
    "xertify": "Tocar notas de Xertify (xtf-*, Semillero)",
    "descargas": "Usar la carpeta Descargas (fuera del vault: sin punto de restauración)",
}
# «Puede editar» = el checklist de siempre: editar y crear sí; borrar no.
PUEDE_EDITAR = {"editar": True, "crear": True, "borrar": False, "comandos": False, "xertify": True, "descargas": False}
_MOTIVO = {"editar": "editar archivos existentes no estaba autorizado",
           "crear": "crear archivos nuevos no estaba autorizado",
           "borrar": "borrar archivos no estaba autorizado",
           "xertify": "tocar notas de Xertify no estaba autorizado"}
_FUERA = {"00-Meta/indice/vault.db", ".obsidian/workspace.json", ".obsidian/workspace-mobile.json"}
_DIRS_FUERA = {".git", "__pycache__", "node_modules", ".venv", ".trash"}


@dataclass(frozen=True)
class PoliticaPermisos:
    """El checklist normalizado según el modo de la Console. `None` = solo lectura."""

    permisos: dict[str, bool] | None

    @classmethod
    def para(cls, modo: str, pedidos: dict[str, bool] | None) -> "PoliticaPermisos":
        if modo == "total":
            return cls({k: bool((pedidos or {}).get(k)) for k in PERMISOS})
        if modo == "accept-edits":
            return cls(dict(PUEDE_EDITAR))
        return cls(None)

    @property
    def escribe(self) -> bool:
        return self.permisos is not None

    def permite(self, clave: str) -> bool:
        return bool(self.permisos and self.permisos.get(clave))

    def violaciones(self, lista: list[dict]) -> list[dict]:
        malas = []
        for c in lista:
            if c["xertify"] and not self.permite("xertify"):
                malas.append({"ruta": c["ruta"], "motivo": _MOTIVO["xertify"]})
                continue
            clave = {"nuevo": "crear", "editado": "editar", "borrado": "borrar"}[c["estado"]]
            if not self.permite(clave):
                malas.append({"ruta": c["ruta"], "motivo": _MOTIVO[clave]})
        return malas


class PuntosRestauracion:
    def __init__(self, boveda: Boveda, maximo: int = 10, max_bytes: int = 5_000_000, max_diff: int = 120) -> None:
        self.boveda, self.maximo, self.max_bytes, self.max_diff = boveda, maximo, max_bytes, max_diff
        self._puntos: OrderedDict[str, dict[str, bytes]] = OrderedDict()
        self._candado = threading.Lock()

    def _archivos(self) -> dict[str, bytes | None]:
        salida = {}
        raiz = self.boveda.raiz
        for p in raiz.rglob("*"):
            partes = p.relative_to(raiz).parts
            if any(x in _DIRS_FUERA for x in partes) or not p.is_file():
                continue
            rel = "/".join(partes)
            if rel in _FUERA or p.stat().st_size > self.max_bytes:
                continue
            salida[rel] = p
        return salida

    def crear(self) -> str:
        foto = {rel: p.read_bytes() for rel, p in self._archivos().items()}
        pid = uuid.uuid4().hex
        with self._candado:
            self._puntos[pid] = foto
            while len(self._puntos) > self.maximo:
                self._puntos.popitem(last=False)
        return pid

    def _foto(self, pid: str) -> dict[str, bytes]:
        with self._candado:
            if pid not in self._puntos:
                raise Expirado("Ese punto de restauración ya no existe (se reinició CENIT o es muy viejo).")
            return self._puntos[pid]

    def cambios(self, pid: str) -> list[dict]:
        antes, ahora = self._foto(pid), self._archivos()
        lista = []
        for rel in sorted(set(antes) | set(ahora)):
            viejo = antes.get(rel)
            nuevo = ahora[rel].read_bytes() if rel in ahora else None
            if viejo == nuevo:
                continue
            estado = "nuevo" if viejo is None else "borrado" if nuevo is None else "editado"
            lista.append({"ruta": rel, "estado": estado, **self._diff(viejo or b"", nuevo or b""),
                          "xertify": es_xertify(rel, _texto(nuevo if nuevo is not None else viejo) or "")})
        return lista

    def _diff(self, viejo: bytes, nuevo: bytes) -> dict:
        a, b = _texto(viejo), _texto(nuevo)
        if a is None or b is None:
            return {"mas": 0, "menos": 0, "diff": "(archivo binario)"}
        lineas = list(difflib.unified_diff(a.splitlines(), b.splitlines(), "antes", "después", lineterm="", n=2))
        mas = sum(1 for l in lineas if l.startswith("+") and not l.startswith("+++"))
        menos = sum(1 for l in lineas if l.startswith("-") and not l.startswith("---"))
        diff = "\n".join(lineas[:self.max_diff]) + ("\n… (diff recortado)" if len(lineas) > self.max_diff else "")
        return {"mas": mas, "menos": menos, "diff": diff}

    def revertir(self, pid: str, rutas: list[str]) -> list[str]:
        """Solo acepta rutas que de verdad cambiaron: no hay forma de escribir fuera con una ruta inventada."""
        antes = self._foto(pid)
        validas = {c["ruta"] for c in self.cambios(pid)}
        hechas = []
        for rel in rutas:
            if rel not in validas:
                continue
            destino = self.boveda.ruta(rel)
            if rel in antes:
                destino.parent.mkdir(parents=True, exist_ok=True)
                destino.write_bytes(antes[rel])
            elif destino.is_file():
                destino.unlink()  # no existía antes del turno: lo creó el turno
            hechas.append(rel)
        return hechas

    def hacer_cumplir(self, pid: str, politica: PoliticaPermisos) -> tuple[list[dict], list[dict]]:
        malas = politica.violaciones(self.cambios(pid))
        if malas:
            self.revertir(pid, [m["ruta"] for m in malas])
        return self.cambios(pid), malas


def _texto(b: bytes | None) -> str | None:
    if b is None:
        return None
    try:
        return b.decode("utf-8")
    except UnicodeDecodeError:
        return None
