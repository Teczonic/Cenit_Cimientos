"""Lupa (📊 Modo análisis): mapa de pesos del prompt antes de enviarlo.

`armar()` guarda el prompt tal cual se enviaría y devuelve su árbol bloque → párrafo → línea.
`analizar()` puntúa solo el nivel abierto. Moshe marca ✕, corrige con clic derecho, recalcula y al
aceptar, `ensamblar()` arma el prompt sin lo excluido. Lo analizado es exactamente lo enviado.

Escala: 0–100 % en 10 grupos. Grupos 1–3 (<30 %) son candidatos a ✕ (umbral de Moshe, 2026-11-26).
Palabras: atribución por oclusión (*leave-one-out*). Implementa el puerto `Ensamblador` de consola.
"""
from __future__ import annotations

import re
import threading
import uuid
from collections import OrderedDict

from ..nucleo.errores import Expirado, Invalido
from .calibracion import RepoCalibracion, aplicar, grupo
from .decisor import SelectorDecisor

UMBRAL_X = 0.30
_MAX_PALABRAS = 40
# Frases de regla, no palabras sueltas: «xertify» bloqueó el TABLERO solo por listar frentes xtf-*.
_SEGURIDAD = re.compile(r"credencial|contraseñ|nunca (escribas|copies|muestres|repitas|borres)|"
                        r"no[- ]verify|deepseek|datos privados", re.I)
_CRITERIOS = [
    ("objetivo", "Objetivo", re.compile(
        r"\b(quiero|necesito|objetivo|para (que|qué)|crea|crear|revisa|revisar|lista|listar|cuenta|contar|resume|"
        r"resumir|corrige|corregir|agrega|agregar|cambia|cambiar|explica|explicar|compara|comparar|ordena|ordenar|"
        r"dime|haz|hacer|analiza|analizar|busca|buscar|escribe)\b|\?", re.I),
     "Objetivo: (qué quieres lograr y para qué)"),
    ("entradas", "Entradas", re.compile(
        r"[\w-]+\.(md|py|json|html|ps1|txt|csv)\b|\[\[|/|\\|\b(carpeta|archivo|nota|diario|descargas|vault|repo|en \d{2}-)\b", re.I),
     "Entradas: (archivos, carpetas o notas que debe leer, con su ruta)"),
    ("salidas", "Salidas", re.compile(
        r"\b(tabla|lista|resumen|devuelve|dame|responde con|en formato|markdown|número|cuántos|cuantos|archivo nuevo|"
        r"guarda en|un párrafo|pasos|checklist)\b", re.I),
     "Salida: (formato de la respuesta: tabla, lista, número, archivo…)"),
    ("aceptacion", "Criterio de aceptación", re.compile(
        r"\b(debe|deben|criterio|listo cuando|verifica|comprueba|sin (borrar|tocar|cambiar)|solo|máximo|mínimo|"
        r"al menos|no más de|que cumpla|aceptaci)", re.I),
     "Criterio de aceptación: (cómo sé que quedó bien; qué no debe tocar)"),
]


def tokens(texto: str) -> int:
    """Estimación: ~4 caracteres por token (se muestra con «≈»)."""
    return max(1, round(len(texto) / 4)) if texto.strip() else 0


def calidad(texto: str) -> dict:
    """Qué criterios de spec-prompt cubre el mensaje. Heurística determinista: recordatorio, no juez."""
    checks = [{"id": i, "nombre": n, "ok": bool(rx.search(texto)), "plantilla": pl} for i, n, rx, pl in _CRITERIOS]
    hechos = sum(c["ok"] for c in checks)
    return {"porcentaje": round(100 * hechos / len(checks)), "grupo": grupo(hechos / len(checks) - 1e-9), "checks": checks}


class ServicioLupa:
    def __init__(self, decisores: SelectorDecisor, calibracion: RepoCalibracion, maximo: int = 20) -> None:
        self.decisores, self.calibracion, self.maximo = decisores, calibracion, maximo
        self._prompts: OrderedDict[str, dict] = OrderedDict()
        self._candado = threading.Lock()

    # ------------------------------------------------------------------ armar / ensamblar
    def armar(self, pregunta: str, bloques: list[tuple[str, str]], extra: dict | None = None) -> dict:
        arbol = []
        for b, (nombre, texto) in enumerate(bloques):
            parrafos = []
            for p, ptexto in enumerate(x for x in re.split(r"\n\s*\n", texto) if x.strip()):
                lineas = [{"id": f"{b}.{p}.{l}", "texto": lt, "tokens": tokens(lt)}
                          for l, lt in enumerate(ptexto.split("\n")) if lt.strip()]
                parrafos.append({"id": f"{b}.{p}", "texto": ptexto, "tokens": tokens(ptexto),
                                 "candado": bool(_SEGURIDAD.search(ptexto)), "lineas": lineas})
            arbol.append({"nombre": nombre, "parrafos": parrafos})
        pid = uuid.uuid4().hex
        with self._candado:
            self._prompts[pid] = {"pregunta": pregunta, "arbol": arbol, "extra": extra or {}}
            while len(self._prompts) > self.maximo:
                self._prompts.popitem(last=False)
        return {"prompt": pid, "pregunta": pregunta, "arbol": arbol,
                "tokens": sum(p["tokens"] for b in arbol for p in b["parrafos"]),
                "umbral": UMBRAL_X, "calidad": calidad(pregunta)}

    def _guardado(self, pid: str) -> dict:
        with self._candado:
            if pid not in self._prompts:
                raise Expirado("Ese prompt ya no está guardado (se reinició CENIT). Vuelve a armarlo.")
            return self._prompts[pid]

    def extra(self, pid: str) -> dict:
        return self._guardado(pid)["extra"]

    @staticmethod
    def _indice(arbol: list[dict]) -> dict[str, dict]:
        idx = {}
        for b in arbol:
            for p in b["parrafos"]:
                idx[p["id"]] = p
                for l in p["lineas"]:
                    idx[l["id"]] = l
        return idx

    def ensamblar(self, pid: str, excluir: list[str], desbloquear: list[str]) -> str:
        """El prompt sin lo excluido. Ids inventados o con 🔒 sin desbloquear → error."""
        g = self._guardado(pid)
        idx = self._indice(g["arbol"])
        fuera, abiertos = set(excluir), set(desbloquear)
        if desconocidos := fuera - set(idx):
            raise Invalido(f"Fragmentos que no existen en este prompt: {sorted(desconocidos)[:5]}")
        for i in fuera:
            padre = idx[i.rsplit(".", 1)[0]] if i.count(".") == 2 else idx[i]
            if padre.get("candado") and padre["id"] not in abiertos:
                raise Invalido(f"El fragmento {i} tiene reglas de seguridad (🔒). Desbloquéalo primero.")
        salida = []
        for b in g["arbol"]:
            ps = []
            for p in b["parrafos"]:
                if p["id"] in fuera:
                    continue
                if ls := [l["texto"] for l in p["lineas"] if l["id"] not in fuera]:
                    ps.append("\n".join(ls))
            if ps:
                salida.append("\n\n".join(ps))
        return "\n\n".join(salida)

    def ahorro(self, pid: str, excluir: list[str]) -> dict:
        g = self._guardado(pid)
        idx = self._indice(g["arbol"])
        total = sum(p["tokens"] for b in g["arbol"] for p in b["parrafos"])
        fuera = set(excluir)
        quitados = sum(idx[i]["tokens"] for i in fuera & set(idx)
                       if not (i.count(".") == 2 and i.rsplit(".", 1)[0] in fuera))
        return {"antes": total, "despues": max(0, total - quitados)}

    # ------------------------------------------------------------------ analizar
    def analizar(self, pid: str, nivel: str = "parrafo", padre: str | None = None) -> dict:
        g = self._guardado(pid)
        idx = self._indice(g["arbol"])
        motor = self.decisores.elegir("relevancia")
        pregunta = g["pregunta"]
        if nivel == "parrafo":
            items = [(p["id"], p["texto"]) for b in g["arbol"] for p in b["parrafos"]]
            crudos = motor.relevancia(pregunta, [t for _, t in items])
        elif nivel == "linea":
            if padre not in idx or padre.count(".") != 1:
                raise Invalido("Párrafo desconocido.")
            items = [(l["id"], l["texto"]) for l in idx[padre]["lineas"]]
            crudos = motor.relevancia(pregunta, [t for _, t in items])
        elif nivel == "palabra":
            if padre not in idx or padre.count(".") != 2:
                raise Invalido("Línea desconocida.")
            palabras = idx[padre]["texto"].split()[:_MAX_PALABRAS]
            variantes = [" ".join(palabras)] + [" ".join(palabras[:i] + palabras[i + 1:]) for i in range(len(palabras))]
            puntos = motor.relevancia(pregunta, variantes)
            base = puntos[0]
            items = [(f"{padre}.{i}", w) for i, w in enumerate(palabras)]
            # Oclusión: fracción de la relevancia de la línea que se pierde sin la palabra.
            crudos = [round(max(0.0, base - p) / base, 4) if base > 0 else 0.0 for p in puntos[1:]]
        else:
            raise Invalido("Nivel inválido.")
        curva = self.calibracion.curva(motor.nombre) if nivel != "palabra" else None
        salida = []
        for (i, texto), c in zip(items, crudos):
            p = aplicar(curva, c) if curva else c
            salida.append({"id": i, "texto": texto, "crudo": c, "p": round(p, 4), "grupo": grupo(p), "quitar": p < UMBRAL_X})
        return {"prompt": pid, "nivel": nivel, "padre": padre, "motor": motor.nombre, "calibrado": bool(curva),
                "items": salida, "correcciones": self.calibracion.contar(motor.nombre)}

    def corregir(self, pid: str, frag_id: str, motor: str, crudo: float, p_moshe: float) -> dict:
        g = self._guardado(pid)
        idx = self._indice(g["arbol"])
        nivel = {1: "parrafo", 2: "linea"}.get(frag_id.count("."))
        if frag_id not in idx or not nivel:
            raise Invalido("Solo se corrigen párrafos o líneas de este prompt.")
        return self.calibracion.corregir(motor, nivel, g["pregunta"], idx[frag_id]["texto"], crudo, p_moshe)
