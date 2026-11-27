"""Banco de pruebas (*evaluation harness*): ¿el decisor acierta mejor que adivinar?

    python -m cenit_personal.analisis.evaluar log [--motor reglas|laya]
    python -m cenit_personal.analisis.evaluar calibrar [--motor reglas|laya]

El conjunto de prueba del Log sale solo del vault: cada viñeta de un diario ya está bajo su sección.
Regla de entrada: Laya se usa en una función solo si supera a la clase mayoritaria por 15 puntos o
más y a Reglas.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from collections import Counter

from ..config import Ajustes
from ..nucleo.boveda import Boveda
from ..nucleo.boveda import markdown as md
from ..nucleo.boveda.privacidad import es_xertify
from .decisor import Decisor, Laya, Reglas
from .log import LEXICO, SECCIONES


def extraer_log(boveda: Boveda) -> list[tuple[str, str]]:
    """(frase, sección) de cada viñeta bajo una sección del Log, sin notas de Xertify."""
    pares = []
    for p in sorted(boveda.ruta("05-Diario").glob("20*.md")):
        texto = p.read_text(encoding="utf-8", errors="replace")
        if es_xertify(boveda.rel(p), texto):
            continue
        for seccion in SECCIONES:
            for linea in md.lineas_de_seccion(texto, f"## {seccion}"):
                if m := re.match(r"^\s*(?:[-*•]|\d+[.)])\s+(.*\S)", linea):
                    frase = re.sub(r"\*\*|`|\[\[|\]\]", "", m.group(1)).strip()
                    if len(frase) >= 8 and not frase.startswith("[ ]"):
                        pares.append((frase, seccion))
    return pares


def evaluar_log(pares: list[tuple[str, str]], motor: Decisor) -> dict:
    mayoritaria, n_may = Counter(s for _, s in pares).most_common(1)[0]
    inicio, aciertos, errores = time.time(), 0, Counter()
    for frase, real in pares:
        probs = motor.clasificar(frase, SECCIONES, LEXICO)
        pred = max(probs, key=probs.get)
        aciertos += pred == real
        if pred != real:
            errores[(real, pred)] += 1
    return {"motor": motor.nombre, "n": len(pares), "acierto": round(aciertos / len(pares), 4),
            "mayoritaria": mayoritaria, "base": round(n_may / len(pares), 4),
            "ms_por_frase": round(1000 * (time.time() - inicio) / len(pares), 1),
            "por_seccion": dict(Counter(s for _, s in pares)),
            "errores": [f"{a} → {b} ({n})" for (a, b), n in errores.most_common(6)]}


def main() -> None:
    for f in (sys.stdout, sys.stderr):
        if hasattr(f, "reconfigure"):
            f.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("que", choices=["log"])
    ap.add_argument("--motor", choices=["reglas", "laya"], default="reglas")
    a = ap.parse_args()
    ajustes = Ajustes.desde_entorno()
    motor: Decisor = Reglas()
    if a.motor == "laya":
        # Encendido durante todo el lote (con inactivo=0 se apagaba tras CADA frase: 22 s de
        # arranque × 191 frases). El `finally` lo apaga al terminar.
        motor = Laya(ajustes.laya_dir, ajustes.laya_puerto, ajustes.laya_modelo, inactivo=3600)
    try:
        r = evaluar_log(extraer_log(Boveda(ajustes.vault)), motor)
    finally:
        if isinstance(motor, Laya):
            motor.apagar()
    r["ventaja_puntos"] = round(100 * (r["acierto"] - r["base"]), 1)
    r["entra"] = r["ventaja_puntos"] >= 15
    print(json.dumps(r, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
