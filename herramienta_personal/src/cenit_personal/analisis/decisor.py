"""Puerto `Decisor` y sus adaptadores.

- `Reglas`: determinista, sin dependencias. Línea base y respaldo.
- `Laya`: modelo "System One" local (Convai Innovations, Apache 2.0) como *sidecar* bajo demanda:
  se enciende para un lote y se apaga tras `inactivo` segundos. Escucha solo en 127.0.0.1.

«Relevante» = "sin este fragmento la respuesta empeora" (Moshe, 2026-11-26).
"""
from __future__ import annotations

import json
import math
import os
import re
import subprocess
import threading
import time
import unicodedata
import urllib.error
import urllib.request
from pathlib import Path
from typing import Protocol

from ..nucleo.errores import Invalido, NoDisponible

INSTRUCCION = "Sin este fragmento, ¿empeoraría la respuesta a la pregunta de Moshe? Pregunta: «{pregunta}»"
_STOP = set("""
a al algo ante antes como con contra cual cuando de del desde donde dos el ella ellas ellos en entre
era es esa ese eso esta este esto estos fue ha han hay la las le les lo los mas me mi mis muy nada
ni no nos o otra otro para pero poco por que quien se ser si sin sobre son su sus tambien te tiene
tu tus un una uno unos y ya yo hoy cual cuales the of and to in is for on with
""".split())


def raices(texto: str) -> list[str]:
    """Palabras útiles sin tildes ni vacías, recortadas a 5 letras (estudio ≈ estudiar)."""
    t = "".join(c for c in unicodedata.normalize("NFD", texto.lower()) if unicodedata.category(c) != "Mn")
    return [p[:5] for p in re.findall(r"[a-z0-9ñ]+", t) if len(p) >= 3 and p not in _STOP]


class Decisor(Protocol):
    nombre: str

    def relevancia(self, pregunta: str, fragmentos: list[str]) -> list[float]: ...
    def clasificar(self, texto: str, opciones: dict[str, str], lexico: dict[str, str] | None = None) -> dict[str, float]: ...


class Reglas:
    nombre = "reglas"

    def relevancia(self, pregunta: str, fragmentos: list[str]) -> list[float]:
        """Fracción del peso IDF de la pregunta que aparece en cada fragmento."""
        q = set(raices(pregunta))
        if not q or not fragmentos:
            return [0.0] * len(fragmentos)
        conjuntos = [set(raices(f)) for f in fragmentos]
        n = len(conjuntos)
        # IDF sobre el propio lote: lo que aparece en todos los fragmentos no distingue a ninguno.
        idf = {t: math.log((n + 1) / (1 + sum(t in c for c in conjuntos))) + 1 for t in q}
        total = sum(idf.values())
        return [round(sum(idf[t] for t in q & c) / total, 4) for c in conjuntos]

    def clasificar(self, texto: str, opciones: dict[str, str], lexico: dict[str, str] | None = None) -> dict[str, float]:
        """Cuenta raíces del léxico de cada opción; suavizado para que nada quede en 0 o 1.
        Sin coincidencias, gana la última opción (la de "lo que no encaja")."""
        r = set(raices(texto))
        lexico = lexico or {}
        cuentas = {o: len(r & set(raices(lexico.get(o, d)))) for o, d in opciones.items()}
        if not any(cuentas.values()) and cuentas:
            cuentas[list(cuentas)[-1]] = 1
        total = sum(c + 0.25 for c in cuentas.values())
        return {o: round((c + 0.25) / total, 4) for o, c in cuentas.items()}


class Laya:
    """Habla con `laya-serve` en 127.0.0.1. Lo enciende si hace falta y lo apaga por inactividad.

    Supuestos del protocolo (`certeza: hipótesis` hasta la Fase 0): `noul` devuelve
    answers[q]["noul"] (o un número) y `choice` devuelve probabilities/choice.
    """

    nombre = "laya"

    def __init__(self, venv: Path, puerto: int, modelo: str, inactivo: int) -> None:
        self.venv, self.modelo, self.inactivo = venv, modelo, inactivo
        self.url = f"http://127.0.0.1:{puerto}"
        self.puerto = puerto
        self._proc: subprocess.Popen | None = None
        self._timer: threading.Timer | None = None
        self._candado = threading.Lock()
        self.estado = "apagado"
        self.arranque_seg: float | None = None

    @property
    def ejecutable(self) -> Path:
        return self.venv / "Scripts" / "laya-serve.exe"

    def instalado(self) -> bool:
        return self.ejecutable.exists()

    def _vivo(self) -> bool:
        try:
            with urllib.request.urlopen(f"{self.url}/health", timeout=1):
                return True
        except urllib.error.HTTPError:
            return True
        except OSError:
            return False

    def encender(self, espera: int = 180) -> None:
        with self._candado:
            if self._proc and self._proc.poll() is None and self._vivo():
                return
            self.estado, inicio = "encendiendo", time.time()
            # `certeza: hecho` (leído en laya/serve.py 0.5.5, 2026-11-26): laya-serve se configura SOLO
            # por entorno e ignora los argumentos. LAYA_HOST por defecto es 0.0.0.0 (toda la red):
            # sin esta línea quedaría expuesto. LAYA_MODELS limita la carga a un checkpoint (RAM).
            entorno = {**os.environ, "LAYA_HOST": "127.0.0.1", "LAYA_PORT": str(self.puerto),
                       "LAYA_DEVICE": "cpu", "LAYA_PRELOAD": "1", "LAYA_MODELS": self.modelo,
                       "LAYA_DEFAULT_MODEL": self.modelo, "LAYA_MAX_LOADED": "1", "LAYA_LOG_LEVEL": "warning",
                       "USE_TF": "0"}
            # Python del venv directo (no el lanzador laya-serve.exe): así el PID es el del servidor real
            # y apagarlo no puede dejar un hijo huérfano escuchando.
            self._proc = subprocess.Popen([str(self.venv / "Scripts" / "python.exe"), "-c", "from laya.serve import main; main()"],
                                          env=entorno, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            while time.time() - inicio < espera:
                if self._proc.poll() is not None:
                    self.estado = "apagado"
                    raise NoDisponible("laya-serve se cerró al arrancar (¿falta RAM?).")
                if self._vivo():
                    self.arranque_seg, self.estado = round(time.time() - inicio, 1), "listo"
                    return
                time.sleep(0.5)
        self.apagar()
        raise NoDisponible(f"laya-serve no respondió en {espera} s.")

    def apagar(self) -> None:
        if self._timer:
            self._timer.cancel()
            self._timer = None
        if self._proc and self._proc.poll() is None:
            # En Windows el python.exe de un venv es un redirector: matar solo ese PID puede dejar al
            # servidor real vivo (medido el 2026-11-26). Se cierra el árbol completo.
            if os.name == "nt":
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(self._proc.pid)],
                               capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            else:
                self._proc.kill()
            self._proc.wait(timeout=10)
        self._proc, self.estado = None, "apagado"

    def _programar_apagado(self) -> None:
        if self._timer:
            self._timer.cancel()
        if self.inactivo <= 0:
            self.apagar()
            return
        self._timer = threading.Timer(self.inactivo, self.apagar)
        self._timer.daemon = True
        self._timer.start()

    def _post(self, cuerpo: dict) -> dict:
        peticion = urllib.request.Request(f"{self.url}/v1/systemone", data=json.dumps(cuerpo).encode("utf-8"),
                                          headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(peticion, timeout=30) as r:
            return json.load(r)

    def _noul(self, pregunta: str, fragmento: str) -> float:
        datos = self._post({"state": {"pregunta": pregunta, "fragmento": fragmento},
                            "questions": {"r": {"type": "noul", "instructions": INSTRUCCION.format(pregunta=pregunta)}}})
        r = datos["answers"]["r"]
        return max(0.0, min(1.0, float(r.get("noul", r) if isinstance(r, dict) else r)))

    def relevancia(self, pregunta: str, fragmentos: list[str]) -> list[float]:
        self.encender()
        try:
            self.estado = f"analizando {len(fragmentos)} fragmentos"
            return [round(self._noul(pregunta, f), 4) for f in fragmentos]
        finally:
            self.estado = "listo"
            self._programar_apagado()   # corre aunque el lote falle: nunca queda encendido para siempre

    def clasificar(self, texto: str, opciones: dict[str, str], lexico: dict[str, str] | None = None) -> dict[str, float]:
        self.encender()
        try:
            claves = list(opciones)
            r = self._post({"state": {"texto": texto}, "questions": {"s": {
                "type": "choice", "instructions": "¿En qué sección del diario va esta frase?",
                "criteria": {f"o{i}": f"{k}: {opciones[k]}" for i, k in enumerate(claves)}}}})["answers"]["s"]
            probs = r.get("probabilities") or r.get("probs") or {}
            if probs:
                return {k: round(float(probs.get(f"o{i}", 0.0)), 4) for i, k in enumerate(claves)}
            return {k: (1.0 if f"o{i}" == r.get("choice") else 0.0) for i, k in enumerate(claves)}
        finally:
            self._programar_apagado()

    def estado_publico(self) -> dict:
        return {"instalado": self.instalado(), "estado": self.estado, "arranque_seg": self.arranque_seg}


class SelectorDecisor:
    """CENIT_DECISOR = auto | laya | reglas. Cada tarea usa su mejor motor MEDIDO.

    Fase 0 (2026-11-26, `certeza: hecho`): sin entrenar, la relevancia `noul` de Laya dio 0,2–5 % a
    todo y ordenó mal (Vitalidad por encima de Ventana de oro); la calibración isotónica no arregla un
    orden equivocado. En `auto`, la Lupa (relevancia) usa Reglas hasta afinar Laya; el Log
    (clasificar) usa Laya si está instalado.
    """

    def __init__(self, pedido: str, laya: Laya, reglas: Reglas) -> None:
        self.pedido, self.laya, self.reglas = pedido, laya, reglas

    # Log, mismo día (191 frases de 05-Diario): Laya 26,2 % · Reglas 27,2 % · adivinar 28,3 %. Ningún
    # motor pasa la regla de entrada (+15 puntos), así que en `auto` manda Reglas (instantáneo) para
    # todo hasta afinar Laya con los ejemplos que Moshe confirme. `CENIT_DECISOR=laya` lo fuerza.
    LAYA_EN_AUTO: frozenset[str] = frozenset()

    def elegir(self, tarea: str = "clasificar") -> Decisor:
        if self.pedido == "reglas" or not self.laya.instalado():
            return self.reglas
        if self.pedido == "laya" or tarea in self.LAYA_EN_AUTO:
            return self.laya
        return self.reglas

    def por_nombre(self, nombre: str) -> Decisor:
        return self.laya if nombre == "laya" else self.reglas

    def cambiar(self, pedido: str) -> dict:
        """Cambia el motor en caliente desde la interfaz (auto | reglas | laya)."""
        if pedido not in ("auto", "reglas", "laya"):
            raise Invalido(f"Motor desconocido: {pedido}")
        if pedido == "laya" and not self.laya.instalado():
            raise NoDisponible(f"Laya no está instalado en {self.laya.venv}.")
        self.pedido = pedido
        if pedido != "laya":
            self.laya.apagar()      # libera ~1,6 GB de RAM al volver a Reglas
        return self.estado()

    def estado(self) -> dict:
        return {"pedido": self.pedido, "relevancia": self.elegir("relevancia").nombre,
                "clasificar": self.elegir("clasificar").nombre, "laya": self.laya.estado_publico()}
