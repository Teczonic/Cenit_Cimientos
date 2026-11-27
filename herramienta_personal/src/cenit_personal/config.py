"""Ajustes de la aplicación: una sola fuente, inmutable, leída del entorno al arrancar.

Solo NOMBRES de variables viven en el código y en `.env.example`; los valores (claves, tokens)
los pone Moshe en su entorno. Nunca se escriben en archivos del repositorio.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field, replace
from pathlib import Path


def _ruta(nombre: str, defecto: Path) -> Path:
    valor = os.environ.get(nombre)
    return Path(valor).expanduser() if valor else defecto


@dataclass(frozen=True)
class Ajustes:
    vault: Path
    datos: Path                      # ~/.cenit: base de datos, cuotas, token de Google, venv de Laya
    host: str = "127.0.0.1"
    puerto: int = 7373
    # Motores de chat
    motor: str = "auto"              # auto | gemini | antigravity | ollama
    agy: Path = field(default_factory=lambda: Path(os.environ.get("LOCALAPPDATA", "")) / "agy" / "bin" / "agy.exe")
    esfuerzo_agy: str = "low"
    # Cadena de relevo por cuota (orden elegido por Moshe el 2026-11-26)
    modelos_agy: tuple[str, ...] = ("claude-sonnet-4-6", "gpt-oss-120b-medium")
    ollama_url: str = "http://127.0.0.1:11434"
    modelo_ollama: str = "llama3.1"
    ventana_ollama: int = 8192
    modelo_gemini: str = "gemini-2.5-flash"
    descargas: Path = field(default_factory=lambda: Path.home() / "Downloads")
    # Análisis (Laya como sidecar local)
    decisor: str = "auto"            # auto | laya | reglas
    laya_venv: Path | None = None
    laya_puerto: int = 8765
    laya_modelo: str = "multilingual"
    laya_inactivo: int = 120
    # Agenda
    google_client_secret: Path | None = None
    # Caché
    ttl_tablero: int = 30

    @property
    def db(self) -> Path:
        return self.datos / "cenit.db"

    @property
    def laya_dir(self) -> Path:
        return self.laya_venv or self.datos / "laya-venv"

    @property
    def google_token(self) -> Path:
        return self.datos / "google-token.json"

    @classmethod
    def desde_entorno(cls, **sobrescribir) -> "Ajustes":
        e = os.environ.get
        base = cls(
            vault=_ruta("CENIT_VAULT", Path.home() / "Documents" / "GitHub" / "segundo-cerebro"),
            datos=_ruta("CENIT_DATOS", Path.home() / ".cenit"),
            puerto=int(e("CENIT_PUERTO", "7373")),
            motor=e("CENIT_MOTOR", "auto").lower(),
            agy=_ruta("CENIT_AGY", Path(e("LOCALAPPDATA", "")) / "agy" / "bin" / "agy.exe"),
            esfuerzo_agy=e("CENIT_AGY_ESFUERZO", "low"),
            modelos_agy=tuple(m.strip() for m in e("CENIT_AGY_MODELOS", "claude-sonnet-4-6,gpt-oss-120b-medium").split(",") if m.strip()),
            ollama_url=e("CENIT_OLLAMA_URL", "http://127.0.0.1:11434"),
            modelo_ollama=e("CENIT_MODELO_OLLAMA", "llama3.1"),
            ventana_ollama=int(e("CENIT_VENTANA_OLLAMA", "8192")),
            modelo_gemini=e("CENIT_MODELO_GEMINI", "gemini-2.5-flash"),
            decisor=e("CENIT_DECISOR", "auto").lower(),
            laya_venv=_ruta("CENIT_LAYA_VENV", Path.home() / ".cenit" / "laya-venv"),
            laya_puerto=int(e("CENIT_LAYA_PUERTO", "8765")),
            laya_modelo=e("CENIT_LAYA_MODELO", "multilingual"),
            laya_inactivo=int(e("CENIT_LAYA_INACTIVO", "120")),
            google_client_secret=_ruta("GOOGLE_CLIENT_SECRET_FILE", Path()) if e("GOOGLE_CLIENT_SECRET_FILE") else None,
        )
        return replace(base, **sobrescribir)
