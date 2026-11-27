"""Log asistido (2 min al día): propone la sección del diario de cada frase; Moshe confirma o corrige.
Cada confirmación es un ejemplo de entrenamiento (tabla `ejemplos_log`)."""
from __future__ import annotations

import re
from datetime import datetime

from ..nucleo.db import BaseDatos
from .decisor import SelectorDecisor

# Secciones de la plantilla diaria que reparte el Log (AGENTS §11.2). Lo que no encaja va a
# "Notas e ideas": por eso va última (Reglas la usa por defecto).
SECCIONES = {
    "Top 3 de hoy": "plan o prioridad para hacer hoy",
    "Enviado / terminado": "algo entregado, enviado, publicado o terminado",
    "Victorias": "un logro o algo que salió bien",
    "Fricciones": "un bloqueo, error, problema, cansancio o algo que costó",
    "Notas e ideas": "una idea, observación, pregunta o nota suelta",
}
LEXICO = {
    "Top 3 de hoy": "hoy voy toca tengo pendiente prioridad planeo quiero hacer preparar revisar llamar",
    "Enviado / terminado": "envie entregue publique termine cerre subi merge deploy desplegue commit listo "
                           "completado hecho push lance mande",
    "Victorias": "logre consegui gane funciono salio bien avance celebr orgullo primera vez mejor resolvi aprendi",
    "Fricciones": "bloqueo bloqueado falle fallo error problema dificil cansado frustr atasc distraj tarde perdi "
                  "rompio roto sin dormir costo no pude nunca vencido",
    "Notas e ideas": "idea podria quiza pensar nota investigar probar pregunta tal vez ver si patron observ",
}


def frases(texto: str) -> list[str]:
    """Una frase por viñeta o línea; las líneas largas se parten por punto seguido."""
    salida = []
    for linea in texto.splitlines():
        linea = re.sub(r"^\s*(?:[-*•]|\d+[.)])\s*", "", linea).strip()
        if not linea:
            continue
        partes = re.split(r"(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚÑ¿¡])", linea) if len(linea) > 160 else [linea]
        salida += [p.strip() for p in partes if len(p.strip()) >= 3]
    return salida[:60]


def por_secciones(filas: list[dict]) -> str:
    """Texto para Aplicar al diario: una sub-sección por sección, en el orden de la plantilla."""
    bloques = []
    for s in SECCIONES:
        if items := [f["frase"] for f in filas if f["seccion"] == s]:
            bloques.append(f"**{s}**\n" + "\n".join(f"- {i}" for i in items))
    return "\n\n".join(bloques)


class ServicioLog:
    def __init__(self, decisores: SelectorDecisor, db: BaseDatos) -> None:
        self.decisores, self.db = decisores, db

    def clasificar(self, texto: str) -> dict:
        motor = self.decisores.elegir("clasificar")
        aviso = None
        try:
            filas = self._clasificar(texto, motor)
        except Exception as e:  # noqa: BLE001 — Laya apagado o con otra respuesta: Reglas siempre responde
            motor, aviso = self.decisores.reglas, f"Laya no respondió ({type(e).__name__}); propuesta con Reglas."
            filas = self._clasificar(texto, motor)
        return {"motor": motor.nombre, "secciones": list(SECCIONES), "frases": filas, "aviso": aviso}

    @staticmethod
    def _clasificar(texto: str, motor) -> list[dict]:
        filas = []
        for f in frases(texto):
            probs = motor.clasificar(f, SECCIONES, LEXICO)
            mejor = max(probs, key=probs.get)
            filas.append({"frase": f, "seccion": mejor, "p": probs[mejor], "probs": probs})
        return filas

    def confirmar(self, motor: str, filas: list[dict]) -> dict:
        ahora = datetime.now().isoformat(timespec="seconds")
        with self.db.transaccion() as con:
            con.executemany("INSERT INTO ejemplos_log (fecha, motor, frase, propuesta, confirmada, p) VALUES (?,?,?,?,?,?)",
                            [(ahora, motor, f["frase"][:500], f["propuesta"], f["seccion"], f.get("p", 0.0)) for f in filas])
        return {"guardados": len(filas), "corregidas": sum(f["propuesta"] != f["seccion"] for f in filas),
                "texto": por_secciones(filas)}
