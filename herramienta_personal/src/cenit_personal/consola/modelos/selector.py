"""SinModelo y el selector de cerebro (CENIT_MOTOR = auto | gemini | antigravity | ollama).

En auto: Gemini si hay clave → Antigravity si está instalado → Ollama → sin modelo.
Antigravity va antes que Ollama porque el 2026-11-26 el PC tenía 1 GB de RAM libre.
"""
from __future__ import annotations

from typing import Callable, Iterator

from .puerto import Modelo


class SinModelo:
    nombre = "sin modelo"
    ventana = 0

    def __init__(self, texto_tablero: Callable[[], list[dict]]) -> None:
        self._pilares = texto_tablero

    def disponible(self) -> bool:
        return True

    def responder(self, sistema: str, mensajes: list[dict]) -> Iterator[str]:
        filas = "\n".join(f"| {p['nombre']} | {p['opcion']} |" for p in self._pilares())
        yield ("Ahora mismo no tengo cerebro conectado, pero el tablero sí funciona.\n\n"
               "| Pilar | Opción para hoy |\n|---|---|\n" + filas + "\n\n"
               "Para conversar, abre **Ollama** o espera a que vuelva la cuota de Antigravity.\n\n"
               "1) Reintentar\n2) Ver el tablero completo")


class SelectorModelo:
    def __init__(self, motor: str, candidatos: dict[str, Modelo], respaldo: SinModelo) -> None:
        self.motor, self.candidatos, self.respaldo = motor, candidatos, respaldo

    def elegir(self) -> Modelo:
        for nombre in ("gemini", "antigravity", "ollama"):
            m = self.candidatos.get(nombre)
            if m and self.motor in ("auto", nombre) and m.disponible():
                return m
        return self.respaldo
