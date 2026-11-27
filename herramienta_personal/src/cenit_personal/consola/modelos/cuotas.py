"""RegistroCuotas: *Circuit Breaker* por modelo de Antigravity.

Medido el 2026-11-26: la cuota de los modelos Gemini se agotó ("Resets in 162h") mientras
claude-sonnet-4-6 y gpt-oss-120b-medium seguían respondiendo: la cuota es por familia de modelo.
Un modelo sin cuota queda "abierto" (no se intenta) hasta su hora de reinicio.
El archivo vive en ~/.cenit (estado de la máquina, no conocimiento: no va al vault ni a git).
"""
from __future__ import annotations

import json
import re
import threading
import time
from datetime import datetime
from pathlib import Path

NOMBRES = {"claude-sonnet-4-6": "Claude Sonnet 4.6", "gpt-oss-120b-medium": "GPT-OSS 120B",
           "claude-opus-4-6-thinking": "Claude Opus 4.6"}
_REINICIO = re.compile(r"[Rr]esets in (?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s)?")
AGOTADO = re.compile(r"quota reached|RESOURCE_EXHAUSTED|\b429\b", re.I)


def nombre_modelo(m: str) -> str:
    return NOMBRES.get(m, m)


def segundos_reinicio(linea: str) -> int:
    r = _REINICIO.search(linea)
    if not r or not any(r.groups()):
        return 3600  # sin dato: reintenta en una hora
    h, m, s = (int(x or 0) for x in r.groups())
    return h * 3600 + m * 60 + s


class RegistroCuotas:
    def __init__(self, archivo: Path, modelos: list[str]) -> None:
        self.archivo, self.modelos = archivo, modelos
        self._candado = threading.Lock()

    def _bloqueados(self) -> dict[str, float]:
        try:
            datos = json.loads(self.archivo.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        ahora = time.time()
        return {m: hasta for m, hasta in datos.items() if hasta > ahora}

    def bloquear(self, modelo: str, segundos: int) -> None:
        with self._candado:
            datos = self._bloqueados()
            datos[modelo] = time.time() + max(60, segundos)
            self.archivo.parent.mkdir(parents=True, exist_ok=True)
            self.archivo.write_text(json.dumps(datos, indent=1), encoding="utf-8")

    def libres(self) -> list[str]:
        bloqueados = self._bloqueados()
        return [m for m in self.modelos if m not in bloqueados]

    def estado(self) -> list[dict]:
        b = self._bloqueados()
        return [{"modelo": m, "nombre": nombre_modelo(m), "libre": m not in b,
                 "hasta": datetime.fromtimestamp(b[m]).isoformat(timespec="minutes") if m in b else None}
                for m in self.modelos]
