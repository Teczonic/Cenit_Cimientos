"""Antigravity como cerebro del chat (modo plan + sandbox: solo lee).

Cadena: modelos de Antigravity en orden (relevo por cuota) y, si todos están sin cuota, Ollama
local, siempre que la RAM alcance. Medido el 2026-11-26: sin RAM, llama3.1 dejó una respuesta
colgada 623 s; por eso se mide antes de intentarlo.
"""
from __future__ import annotations

from typing import Callable, Iterator

from ... import NOMBRE
from .agy import ConRelevo, OpcionesAgy, ProcesoAgy
from .cuotas import RegistroCuotas, nombre_modelo
from .ollama import Ollama
from .sistema import ram_libre_gb

_MODO_RESPUESTA = ("=== MODO DE ESTA RESPUESTA ===\n"
                   "Estás dentro de la interfaz CENIT en modo solo lectura. NO ejecutes comandos ni scripts: "
                   "el tablero y el último diario ya están arriba, calculados ahora. Si necesitas otra nota, "
                   "léela con tus herramientas de lectura de archivos. Responde directo, sin planes ni artefactos.")


class Antigravity:
    ventana = 8_000  # usa el contexto compacto: el resto lo lee él del vault

    def __init__(self, proceso: ProcesoAgy, cuotas: RegistroCuotas, ollama: Ollama, esfuerzo: str,
                 respaldo: Callable[[str, list[dict]], Iterator[str]]) -> None:
        self.proceso, self.cuotas, self.ollama, self.esfuerzo = proceso, cuotas, ollama, esfuerzo
        self.relevo = ConRelevo(proceso, cuotas)
        self._respaldo = respaldo   # SinModelo.responder: el tablero sin cerebro

    @property
    def nombre(self) -> str:
        libres = self.cuotas.libres()
        if not libres:
            return "Ollama local (Antigravity sin cuota)"
        resto = " → ".join(nombre_modelo(m) for m in libres[1:]) + (" → " if libres[1:] else "")
        return f"Antigravity · {nombre_modelo(libres[0])} (relevo: {resto}Ollama)"

    def disponible(self) -> bool:
        return self.proceso.disponible()

    def responder(self, sistema: str, mensajes: list[dict]) -> Iterator[str]:
        conversacion = "\n\n".join(f"{'MOSHE' if m['role'] == 'user' else NOMBRE}: {m['content']}"
                                   for m in mensajes[-8:])
        prompt = (f"{sistema}\n\n{_MODO_RESPUESTA}\n\n=== CONVERSACIÓN (responde al último mensaje de MOSHE) ===\n"
                  f"{conversacion}\n\n{NOMBRE}:")
        hubo_texto = False
        for e in self.relevo.eventos(prompt, OpcionesAgy(modo="plan", esfuerzo=self.esfuerzo, timeout=300)):
            if e["tipo"] == "texto":
                hubo_texto = True
                yield e["t"]
            elif e["tipo"] == "relevo":
                yield f"_↪ {e['t']}_\n\n"
            elif e["tipo"] == "sin_cuota":
                yield from self._ultimo_eslabon(sistema, mensajes, e["t"])
                return
            elif e["tipo"] == "error":
                yield f"\n\n_Antigravity: {e['t']}_"
            elif e["tipo"] == "fin" and e["estado"] != "SUCCESS" and not hubo_texto:
                yield f"_Antigravity terminó con estado {e['estado']}._\n\n1) Reintentar\n2) Ver el tablero"

    def _ultimo_eslabon(self, sistema: str, mensajes: list[dict], motivo: str) -> Iterator[str]:
        if not self.ollama.disponible():
            yield f"_↪ {motivo}. Ollama no está abierto._\n\n"
            yield from self._respaldo(sistema, mensajes)
            return
        libre, pide = ram_libre_gb(), self.ollama.tamano_gb()
        if libre is not None and pide and libre < pide * 1.1:
            yield (f"_↪ {motivo}._\n\nOllama ({self.ollama.modelo}) necesita unos **{pide:.1f} GB** de RAM y hay "
                   f"**{libre:.1f} GB** libres, así que no lo intento para no dejarte esperando.\n\n"
                   "1) Cerrar apps y reintentar\n2) Instalar un modelo pequeño: `ollama pull llama3.2:3b`\n3) Ver el tablero")
            return
        yield f"_↪ {motivo}. Responde Ollama local ({self.ollama.modelo})._\n\n"
        yield from self.ollama.responder(sistema, mensajes)
