"""Ollama: local y privado. Nada sale del PC."""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Iterator


class Ollama:
    def __init__(self, url: str, modelo: str, ventana: int) -> None:
        self.url, self.modelo, self.ventana = url.rstrip("/"), modelo, ventana
        self.nombre = f"Ollama · {modelo} (local)"

    def _tags(self) -> list[dict]:
        with urllib.request.urlopen(f"{self.url}/api/tags", timeout=2) as r:
            return json.load(r).get("models", [])

    def _mio(self, m: dict) -> bool:
        return m.get("name", "").split(":")[0] == self.modelo.split(":")[0]

    def disponible(self) -> bool:
        try:
            return any(self._mio(m) for m in self._tags())
        except (OSError, ValueError):
            return False

    def tamano_gb(self) -> float | None:
        """Tamaño en disco (≈ RAM que pide al cargar)."""
        try:
            return next((m.get("size", 0) / 1024 ** 3 for m in self._tags() if self._mio(m)), None)
        except (OSError, ValueError):
            return None

    def responder(self, sistema: str, mensajes: list[dict]) -> Iterator[str]:
        cuerpo = json.dumps({"model": self.modelo, "stream": True,
                             "messages": [{"role": "system", "content": sistema}, *mensajes],
                             "options": {"num_ctx": self.ventana, "temperature": 0.4}}).encode("utf-8")
        peticion = urllib.request.Request(f"{self.url}/api/chat", data=cuerpo,
                                          headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(peticion, timeout=600) as r:
                for linea in r:
                    if not linea.strip():
                        continue
                    dato = json.loads(linea)
                    if trozo := dato.get("message", {}).get("content", ""):
                        yield trozo
                    if dato.get("done"):
                        break
        except urllib.error.HTTPError as e:
            # Medido el 2026-11-26: con 1 GB de RAM libre, Ollama no carga llama3.1 (~5 GB) y responde 500.
            yield (f"\n\nOllama no pudo cargar **{self.modelo}** (HTTP {e.code}). Lo más probable es "
                   "**falta de RAM**: necesita ~5 GB libres. Cierra apps y reintenta, o usa un modelo "
                   "más pequeño.\n\n1) Reintentar\n2) Ver el tablero")
        except (OSError, ValueError) as e:
            yield f"\n\nOllama no respondió ({type(e).__name__}). ¿Está abierto?\n\n1) Reintentar\n2) Ver el tablero"
