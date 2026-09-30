"""Cruza un síntoma o una línea de log contra el glosario y los fallos de transporte."""

from __future__ import annotations

import re
from dataclasses import dataclass

from errores_endpoint.catalogo import (
    HTTP_STATUSES,
    HTTPStatusInfo,
    buscar_codigos,
    extraer_codigos,
    familia_de,
)
from errores_endpoint.fallos_transporte import (
    FalloTransporte,
    buscar_fallos,
    detectar_fallos,
    normalizar,
)


# Un puerto escrito como host:443 o port=502 no es un código de estado.
_PUERTO = re.compile(r"(?i)(port\s*=\s*|:)(\d{2,5})\b")


def sin_puertos(texto: str) -> str:
    """Quita los números que son puertos para que no se lean como códigos HTTP."""
    return _PUERTO.sub(lambda m: m.group(1), texto)


@dataclass(frozen=True)
class Diagnostico:
    consulta: str
    codigos: tuple[HTTPStatusInfo, ...]
    fallos: tuple[FalloTransporte, ...]
    codigos_fuera_del_glosario: tuple[int, ...]

    @property
    def vacio(self) -> bool:
        return not (self.codigos or self.fallos or self.codigos_fuera_del_glosario)

    @property
    def resumen(self) -> str:
        if self.vacio:
            return "Sin coincidencias en el glosario ni en los fallos de transporte."
        partes = []
        if self.codigos:
            partes.append(", ".join(f"{item.code} {item.name}" for item in self.codigos))
        if self.codigos_fuera_del_glosario:
            partes.append(", ".join(
                f"{code} (fuera del glosario)" for code in self.codigos_fuera_del_glosario
            ))
        if self.fallos:
            partes.append(", ".join(fallo.nombre for fallo in self.fallos))
        return " | ".join(partes)


def _comparte_vocabulario(consulta: str, item: HTTPStatusInfo) -> bool:
    """Exige suficiente vocabulario en común para aceptar una coincidencia difusa.

    Sin este filtro, una frase como "algo raro pasa" arrastra un código cualquiera
    porque comparte una palabra suelta, y un plan de acción inventado es peor que
    ninguno. En consultas largas se piden dos coincidencias; en las cortas basta una.
    """
    pajar = normalizar(" ".join((
        item.name, item.family, item.description,
        item.api_usage, item.when_to_use, item.action,
    )))
    palabras = {p for p in re.findall(r"[a-z0-9]+", normalizar(consulta)) if len(p) > 2}
    if not palabras:
        return False
    aciertos = sum(1 for p in palabras if re.search(rf"\b{re.escape(p)}\b", pajar))
    return aciertos >= (1 if len(palabras) <= 2 else 2)


def diagnosticar(texto: str, limite: int = 3) -> Diagnostico:
    """Analiza texto libre: fallos sin respuesta HTTP y códigos del glosario.

    Un log puede mencionar un código y además un fallo de transporte; se reportan
    ambos porque llevan a comprobaciones distintas. En cambio, si solo hay un fallo
    de transporte y ningún código escrito, no se adivinan códigos: el síntoma ya
    está explicado.
    """
    texto = texto.strip()
    if not texto:
        return Diagnostico(texto, (), (), ())

    limpio = sin_puertos(texto)
    fallos = detectar_fallos(texto)[:limite]
    escritos = extraer_codigos(limpio)
    exactos = [HTTP_STATUSES[code] for code in escritos if code in HTTP_STATUSES]

    if exactos:
        codigos = exactos[:limite]
    elif fallos:
        codigos = []
    else:
        codigos = [
            item for item in buscar_codigos(limpio, limit=limite)
            if _comparte_vocabulario(limpio, item)
        ]
        if not codigos:
            fallos = buscar_fallos(texto, limite=limite)

    desconocidos = tuple(code for code in escritos if code not in HTTP_STATUSES)
    return Diagnostico(texto, tuple(codigos), tuple(fallos), desconocidos)


def plan_de_accion(diag: Diagnostico) -> list[str]:
    """Convierte el diagnóstico en pasos concretos, sin repetir comprobaciones."""
    pasos: list[str] = []

    def agregar(paso: str) -> None:
        if paso not in pasos:
            pasos.append(paso)

    if diag.vacio:
        agregar("Reproduce la llamada con `curl -i` para ver el estado y los encabezados reales.")
        agregar("Si curl no devuelve ningún estado, el fallo es de red o de TLS, no del endpoint.")
        agregar("Revisa los logs del servidor a la hora exacta del intento.")
        return pasos

    for fallo in diag.fallos:
        for comprobacion in fallo.comprobaciones:
            agregar(comprobacion)

    for item in diag.codigos:
        agregar(item.action)
        if item.code >= 500:
            agregar("Como es un fallo del servidor, avisa al equipo con la hora y el identificador de la petición.")

    for code in diag.codigos_fuera_del_glosario:
        # extraer_codigos solo devuelve valores de 100 a 599, así que la familia siempre existe.
        nombre_familia, descripcion = familia_de(code)
        agregar(
            f"El código {code} no está en el glosario, pero pertenece a la familia "
            f"{nombre_familia.lower()}: {descripcion}"
        )

    return pasos
