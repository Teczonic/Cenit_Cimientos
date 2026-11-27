"""Calibración: que los % digan la verdad.

Cada clic derecho de Moshe (su peso real para un fragmento) se guarda en la tabla `correcciones`.
Con 30 o más, se ajusta una regresión isotónica (*Pool Adjacent Violators*, sin dependencias) por
motor y se guarda en `calibradores`. El ECE mide cuánto se equivoca la escala en los 10 grupos.
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from ..nucleo.db import BaseDatos

MIN_CALIBRAR = 30


def grupo(p: float) -> int:
    """0–100 % en 10 grupos: G1 = 0–10 % … G10 = 90–100 %."""
    return min(10, int(max(0.0, p) * 10) + 1)


def pav(pares: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Pool Adjacent Violators: la función no decreciente más cercana a los puntos."""
    bloques: list[list[float]] = []  # [x_min, x_max, suma_y, n]
    for x, y in sorted(pares):
        bloques.append([x, x, y, 1])
        while len(bloques) > 1 and bloques[-2][2] / bloques[-2][3] > bloques[-1][2] / bloques[-1][3]:
            b = bloques.pop()
            a = bloques[-1]
            a[1], a[2], a[3] = b[1], a[2] + b[2], a[3] + b[3]
    puntos: list[tuple[float, float]] = []
    for x0, x1, s, n in bloques:
        puntos += [(x0, s / n), (x1, s / n)]
    return puntos


def aplicar(puntos: list, x: float) -> float:
    """Interpolación lineal sobre la curva; fuera del rango, el extremo más cercano."""
    if x <= puntos[0][0]:
        return puntos[0][1]
    for (x0, y0), (x1, y1) in zip(puntos, puntos[1:]):
        if x0 <= x <= x1:
            return y0 if x1 == x0 else y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return puntos[-1][1]


def ece(pares: list[tuple[float, float]]) -> float:
    """Expected Calibration Error: |media predicha − media de Moshe| por grupo, ponderada."""
    if not pares:
        return 0.0
    total = 0.0
    for g in range(1, 11):
        en = [(p, y) for p, y in pares if grupo(p) == g]
        if en:
            total += len(en) / len(pares) * abs(sum(p for p, _ in en) / len(en) - sum(y for _, y in en) / len(en))
    return round(total, 4)


class RepoCalibracion:
    def __init__(self, db: BaseDatos) -> None:
        self.db = db

    def corregir(self, motor: str, nivel: str, pregunta: str, texto: str, crudo: float, p_moshe: float) -> dict:
        with self.db.transaccion() as con:
            con.execute("INSERT INTO correcciones (fecha, motor, nivel, pregunta, texto, crudo, p_moshe) "
                        "VALUES (?,?,?,?,?,?,?)", (datetime.now().isoformat(timespec="seconds"), motor, nivel,
                                                    pregunta[:500], texto[:2000], round(crudo, 4), round(p_moshe, 4)))
        n = self.contar(motor)
        if n >= MIN_CALIBRAR:
            self.calibrar(motor)
        return {"guardado": True, "correcciones": n, "faltan_para_calibrar": max(0, MIN_CALIBRAR - n)}

    def importar_jsonl(self, ruta: Path) -> int:
        """Trae las correcciones de la consola anterior (00-Meta/estado/calibracion-laya.jsonl).
        Idempotente: una fila con la misma fecha, motor y texto no se repite."""
        if not ruta.exists():
            return 0
        nuevas = 0
        with self.db.transaccion() as con:
            for linea in ruta.read_text(encoding="utf-8").splitlines():
                try:
                    f = json.loads(linea)
                    fila = (f["fecha"], f["motor"], f["nivel"], f["pregunta"][:500], f["texto"][:2000],
                            float(f["crudo"]), float(f["p_moshe"]))
                except (ValueError, KeyError, TypeError):
                    continue
                if con.execute("SELECT 1 FROM correcciones WHERE fecha = ? AND motor = ? AND texto = ?",
                               (fila[0], fila[1], fila[4])).fetchone():
                    continue
                con.execute("INSERT INTO correcciones (fecha, motor, nivel, pregunta, texto, crudo, p_moshe) "
                            "VALUES (?,?,?,?,?,?,?)", fila)
                nuevas += 1
        for motor in {r["motor"] for r in self.db.consultar("SELECT DISTINCT motor FROM correcciones")}:
            self.calibrar(motor)
        return nuevas

    def pares(self, motor: str) -> list[tuple[float, float]]:
        return [(r["crudo"], r["p_moshe"]) for r in self.db.consultar(
            "SELECT crudo, p_moshe FROM correcciones WHERE motor = ? ORDER BY id", (motor,))]

    def contar(self, motor: str) -> int:
        return self.db.consultar("SELECT COUNT(*) AS n FROM correcciones WHERE motor = ?", (motor,))[0]["n"]

    def calibrar(self, motor: str) -> list | None:
        pares = self.pares(motor)
        if len(pares) < MIN_CALIBRAR:
            return None
        puntos = pav(pares)
        with self.db.transaccion() as con:
            con.execute("INSERT OR REPLACE INTO calibradores VALUES (?,?,?,?)",
                        (motor, json.dumps(puntos), len(pares), datetime.now().isoformat(timespec="seconds")))
        return puntos

    def curva(self, motor: str) -> list | None:
        filas = self.db.consultar("SELECT puntos FROM calibradores WHERE motor = ?", (motor,))
        return json.loads(filas[0]["puntos"]) if filas else None

    def informe(self, motor: str) -> dict:
        pares = self.pares(motor)
        salida = {"motor": motor, "n": len(pares), "min": MIN_CALIBRAR, "ece_crudo": ece(pares)}
        if len(pares) >= MIN_CALIBRAR:
            # 80/20 en orden de llegada: se calibra con lo viejo y se mide con lo nuevo.
            corte = int(len(pares) * 0.8)
            curva, prueba = pav(pares[:corte]), pares[corte:]
            salida.update(ece_prueba_antes=ece(prueba), ece_prueba_despues=ece([(aplicar(curva, x), y) for x, y in prueba]))
        return salida
