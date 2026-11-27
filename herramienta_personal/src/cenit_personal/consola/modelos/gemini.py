"""Gemini por API. Solo se activa si Moshe definió la variable GEMINI_API_KEY en su entorno.
La clave nunca se escribe en archivos: se lee del entorno en cada llamada."""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Iterator

VARIABLE_CLAVE = "GEMINI_API_KEY"


class Gemini:
    ventana = 1_000_000

    def __init__(self, modelo: str) -> None:
        self.modelo = modelo
        self.nombre = f"Gemini · {modelo} (nube)"

    def disponible(self) -> bool:
        return bool(os.environ.get(VARIABLE_CLAVE))

    def responder(self, sistema: str, mensajes: list[dict]) -> Iterator[str]:
        cuerpo = json.dumps({
            "systemInstruction": {"parts": [{"text": sistema}]},
            "contents": [{"role": "model" if m["role"] == "assistant" else "user", "parts": [{"text": m["content"]}]}
                         for m in mensajes],
            "generationConfig": {"temperature": 0.4},
        }).encode("utf-8")
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.modelo}:streamGenerateContent?alt=sse"
        peticion = urllib.request.Request(url, data=cuerpo, headers={
            "Content-Type": "application/json", "x-goog-api-key": os.environ.get(VARIABLE_CLAVE, "")})
        try:
            with urllib.request.urlopen(peticion, timeout=120) as r:
                for linea in r:
                    linea = linea.decode("utf-8", "replace").strip()
                    if not linea.startswith("data:"):
                        continue
                    for cand in json.loads(linea[5:]).get("candidates", []):
                        for parte in cand.get("content", {}).get("parts", []):
                            if parte.get("text"):
                                yield parte["text"]
        except urllib.error.HTTPError as e:
            yield f"\n\n_Aviso: Gemini respondió HTTP {e.code}. Revisa el modelo o la cuota._"
        except (OSError, ValueError) as e:
            yield f"\n\n_Aviso: sin conexión con Gemini ({type(e).__name__})._"
