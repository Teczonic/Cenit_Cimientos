"""Antigravity CLI (`agy`) como proceso: construir argumentos, ejecutar y traducir su stream-json.

Antes era una sola función de 85 líneas (`_agy_eventos`). Ahora:
- `OpcionesAgy`  → qué se pide (modo, modelo, esfuerzo, conversación, Descargas)
- `TraductorEventos` → una línea de stdout → un evento simple (se prueba sin lanzar procesos)
- `ProcesoAgy`  → lanza el proceso y entrega eventos; `ConRelevo` agrega la cadena de modelos.

Seguridad: siempre `--sandbox`; NUNCA `--dangerously-skip-permissions`. El prompt va como un
único argumento de la lista (sin shell): no hay inyección de comandos.

Eventos: texto · herramienta · error · cuota · fin · relevo · sin_cuota
"""
from __future__ import annotations

import json
import re
import subprocess
import time
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Iterator

from ...nucleo.errores import Invalido
from .cuotas import AGOTADO, RegistroCuotas, nombre_modelo, segundos_reinicio

UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
MAX_ARGV = 24_000  # Windows corta la línea de comandos en 32.767 caracteres
MODOS = ("plan", "accept-edits", "normal")
_RUTA_HERRAMIENTA = re.compile(r"'(?:Path|AbsolutePath|TargetFile|SearchPath|DirectoryPath)': '([^']+)'")


@dataclass(frozen=True)
class OpcionesAgy:
    modo: str = "plan"            # plan (lee) · accept-edits (edita) · normal (sin --mode: corre comandos)
    modelo: str | None = None
    esfuerzo: str | None = None
    conversacion: str | None = None
    descargas: Path | None = None  # carpeta extra con --add-dir
    timeout: int = 600

    def argumentos(self, agy: Path, prompt: str) -> list[str]:
        if self.modo not in MODOS:
            raise Invalido(f"Modo de Antigravity no permitido: {self.modo}")
        args = [str(agy), "-p", prompt[:MAX_ARGV]]
        # Medido el 2026-11-26: "--mode auto is not available for this account"; sin --mode, agy usa
        # su modo por defecto, el único en que corre run_command sin pantalla.
        if self.modo != "normal":
            args += ["--mode", self.modo]
        args += ["--sandbox", "--output-format", "stream-json"]
        if self.descargas and self.descargas.is_dir():
            args += ["--add-dir", str(self.descargas)]
        if self.modelo:
            args += ["--model", self.modelo]
        # Claude y GPT-OSS rechazan --effort ("is not supported for model").
        if self.esfuerzo in ("low", "medium", "high") and (not self.modelo or self.modelo.startswith("gemini")):
            args += ["--effort", self.esfuerzo]
        if self.conversacion:
            if not UUID.match(self.conversacion):
                raise Invalido("Id de conversación inválido.")
            args += ["--conversation", self.conversacion]
        return args


class TraductorEventos:
    """Traduce cada línea de stdout de agy a un evento. Sin estado salvo el aviso de cuota único."""

    def __init__(self, raiz: Path) -> None:
        self.raiz = str(raiz)
        self._cuota_avisada = False

    def traducir(self, linea: str) -> dict | None:
        linea = linea.strip()
        if not linea:
            return None
        try:
            e = json.loads(linea)
        except ValueError:
            return self._linea_de_error(linea)
        if e.get("event") == "step_update":
            s = e.get("step_update", {})
            if s.get("step_type") == "agent_response" and s.get("text_delta"):
                return {"tipo": "texto", "t": s["text_delta"]}
            if s.get("step_type") == "tool":
                ruta = _RUTA_HERRAMIENTA.search(str(s.get("tool_info", "")))
                detalle = ruta.group(1).replace("\\\\", "\\").replace(self.raiz + "\\", "") if ruta else ""
                return {"tipo": "herramienta", "nombre": s.get("tool_name", "?"), "detalle": detalle,
                        "estado": s.get("state", ""), "seg": s.get("duration_seconds")}
        elif e.get("event") == "result":
            r = e.get("result", {})
            # `response` es el texto final completo: la interfaz re-pinta con él (un render por
            # fragmentos perdió texto el 2026-11-26).
            return {"tipo": "fin", "conversacion": r.get("conversation_id"), "estado": r.get("status"),
                    "tokens": (r.get("usage") or {}).get("total_tokens"), "respuesta": r.get("response") or ""}
        return None

    def _linea_de_error(self, linea: str) -> dict | None:
        # Solo en líneas no-JSON: si el texto de una respuesta habla de cuotas, no es un fallo de cuota.
        if AGOTADO.search(linea):
            if self._cuota_avisada:      # agy lo repite en varias líneas: se avisa una vez
                return None
            self._cuota_avisada = True
            return {"tipo": "cuota", "segundos": segundos_reinicio(linea), "t": linea[:300]}
        if "permission" in linea and "command" in linea:
            return {"tipo": "error", "t": "Antigravity intentó usar la terminal y el modo seguro lo bloqueó. "
                                          "Pídeselo de otra forma o usa el panel Herramientas del vault."}
        return {"tipo": "error", "t": linea[:300]}


class ProcesoAgy:
    def __init__(self, agy: Path, raiz: Path) -> None:
        self.agy, self.raiz = agy, raiz

    def disponible(self) -> bool:
        return self.agy.exists()

    def eventos(self, prompt: str, op: OpcionesAgy) -> Iterator[dict]:
        args = op.argumentos(self.agy, prompt)
        proc = subprocess.Popen(args, cwd=self.raiz, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        traductor, inicio = TraductorEventos(self.raiz), time.time()
        try:
            for crudo in proc.stdout:  # type: ignore[union-attr]
                if time.time() - inicio > op.timeout:
                    yield {"tipo": "error", "t": f"Se agotó el tiempo ({op.timeout} s)."}
                    break
                if (e := traductor.traducir(crudo.decode("utf-8", "replace"))) is not None:
                    yield e
        finally:
            if proc.poll() is None:
                proc.kill()


class ConRelevo:
    """Cadena de relevo: si un modelo responde "sin cuota" antes de producir nada, se bloquea hasta
    su reinicio y el turno se repite con el siguiente modelo libre."""

    def __init__(self, proceso: ProcesoAgy, cuotas: RegistroCuotas) -> None:
        self.proceso, self.cuotas = proceso, cuotas

    def eventos(self, prompt: str, op: OpcionesAgy) -> Iterator[dict]:
        libres = self.cuotas.libres()
        for i, modelo in enumerate(libres):
            agotado, hubo = None, False
            for e in self.proceso.eventos(prompt, replace(op, modelo=modelo)):
                if e["tipo"] == "cuota":
                    self.cuotas.bloquear(modelo, e["segundos"])
                    agotado = e
                    continue
                if agotado and not hubo and e["tipo"] in ("error", "fin"):
                    continue  # el ruido del fallo de cuota no se muestra: se repite con otro modelo
                hubo = hubo or e["tipo"] in ("texto", "herramienta")
                yield e
            if not (agotado and not hubo):
                return
            hasta = datetime.fromtimestamp(time.time() + agotado["segundos"]).strftime("%d-%m %H:%M")
            siguiente = libres[i + 1] if i + 1 < len(libres) else None
            yield {"tipo": "relevo", "de": modelo, "a": siguiente,
                   "t": f"{nombre_modelo(modelo)} sin cuota hasta el {hasta}"
                        + (f"; sigue {nombre_modelo(siguiente)}." if siguiente else ".")}
        yield {"tipo": "sin_cuota", "t": "Todos los modelos de Antigravity están sin cuota: " + ", ".join(
            f"{c['nombre']} hasta {c['hasta']}" for c in self.cuotas.estado() if not c["libre"])}
