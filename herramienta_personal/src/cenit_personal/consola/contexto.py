"""ConstructorContexto: arma el prompt de sistema como bloques con nombre.

Los bloques (INTERFAZ, REGLAS DE MOSHE, HOY, TABLERO, ÚLTIMO DIARIO, NOTAS RELACIONADAS) los usa
la Lupa para pesar y recortar cada parte antes de enviar. Se adapta a la ventana del modelo:
AGENTS.md completo para ventanas grandes; prompt compacto (~600 tokens) para las chicas.
"""
from __future__ import annotations

import re
from datetime import date, datetime
from typing import Callable

from .. import NOMBRE
from ..nucleo.boveda import Boveda
from ..nucleo.boveda.indice import IndiceVault
from ..nucleo.boveda.markdown import Documento
from ..nucleo.boveda.privacidad import es_xertify
from ..nucleo.cache import CachePorMtime
from ..nucleo.diario import RepoDiario

DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
PROMPT_COMPACTO = "03-Recursos/jarvis-prompt-sistema.md"

REGLAS_INTERFAZ = f"""Te llamas {NOMBRE}. Hablas con Moshe dentro de su interfaz local.
FORMATO OBLIGATORIO:
- Markdown sencillo: negritas, listas y tablas cortas.
- Termina SIEMPRE con 2 a 4 opciones numeradas, una por línea, con el formato "1) texto".
  La interfaz las convierte en botones.
- Si propones texto para el diario de hoy, ponlo dentro de un bloque que empiece con ```diario
  y termine con ```. La interfaz mostrará un botón "Aplicar al diario". Nunca digas que ya lo
  guardaste: Moshe decide.
- Cita entre corchetes la nota de donde sacas un dato, por ejemplo [cenit]."""

Bloques = list[tuple[str, str]]


class ConstructorContexto:
    def __init__(self, boveda: Boveda, indice: IndiceVault, diario: RepoDiario,
                 tablero_en_texto: Callable[[], str]) -> None:
        self.boveda, self.indice, self.diario = boveda, indice, diario
        self._tablero = tablero_en_texto
        self._textos = CachePorMtime(lambda p: p.read_text(encoding="utf-8", errors="replace"))

    def _leer(self, rel: str) -> str:
        return self._textos.obtener(self.boveda.ruta(rel)) if self.boveda.existe(rel) else ""

    def reglas(self, grande: bool) -> str:
        if grande:
            return self._leer("AGENTS.md")
        m = re.search(r"```text\r?\n(.*?)```", self._leer(PROMPT_COMPACTO), re.S)
        return m.group(1).strip() if m else self._leer("AGENTS.md")[:4000]

    def fuentes(self, mensaje: str, incluir_xertify: bool, k: int, chars: int) -> list[dict]:
        self.indice.actualizar()
        salida = []
        for r in self.indice.buscar(mensaje, k=k * 3, incluir_xertify=incluir_xertify,
                                    excluir_prefijos=("00-Meta/indice", "INICIO.md")):
            texto = self._leer(r.ruta)
            if not incluir_xertify and es_xertify(r.ruta, texto):
                continue
            salida.append({"nombre": r.nombre, "ruta": r.ruta, "extracto": Documento.desde_texto(texto).cuerpo[:chars]})
            if len(salida) >= k:
                break
        return salida

    def bloques(self, ventana: int, energia: str, incluir_xertify: bool, mensaje: str) -> tuple[Bloques, list[dict]]:
        grande = ventana >= 32_000
        fuentes = self.fuentes(mensaje, incluir_xertify, k=6 if grande else 3, chars=4000 if grande else 1200)
        hoy = date.today()
        bloques: Bloques = [
            ("INTERFAZ", REGLAS_INTERFAZ),
            ("REGLAS DE MOSHE", "=== REGLAS DE MOSHE ===\n" + self.reglas(grande)),
            ("HOY", f"=== HOY ===\n{DIAS[hoy.weekday()]} {hoy.isoformat()}, {datetime.now():%H:%M}. "
                    f"Energía declarada: {energia or 'no declarada (pregúntala si hace falta)'}."),
            ("TABLERO", "=== TABLERO (calculado ahora del vault) ===\n" + self._tablero()),
            ("ÚLTIMO DIARIO", "=== ÚLTIMO DIARIO ===\n" + self.diario.ultimo(3000 if grande else 900)),
        ]
        if fuentes:
            bloques.append(("NOTAS RELACIONADAS", "=== NOTAS RELACIONADAS ===\n" + "\n\n".join(
                f"[{f['nombre']}] ({f['ruta']})\n{f['extracto']}" for f in fuentes)))
        return bloques, fuentes

    @staticmethod
    def unir(bloques: Bloques) -> str:
        return "\n\n".join(t for _, t in bloques)
