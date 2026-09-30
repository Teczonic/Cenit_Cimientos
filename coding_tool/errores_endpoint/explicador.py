"""Convierte el catálogo en fichas de texto legibles en una terminal."""

from __future__ import annotations

import os
import sys
import textwrap

from errores_endpoint.catalogo import (
    FAMILIAS,
    HTTP_STATUSES,
    HTTPStatusInfo,
    ejemplo_respuesta,
)
from errores_endpoint.diagnostico import Diagnostico, plan_de_accion
from errores_endpoint.fallos_transporte import FALLOS_TRANSPORTE, FalloTransporte

ANCHO = 78

_COLORES = {
    "Informacional": "\033[36m",
    "Éxito": "\033[32m",
    "Redirección": "\033[35m",
    "Error del cliente": "\033[33m",
    "Error del servidor": "\033[31m",
}
_NEGRITA = "\033[1m"
_TENUE = "\033[2m"
_FIN = "\033[0m"


def color_activo() -> bool:
    """Respeta NO_COLOR y evita códigos de escape cuando la salida está redirigida."""
    if os.getenv("NO_COLOR"):
        return False
    return sys.stdout.isatty()


def _pintar(texto: str, codigo: str) -> str:
    return f"{codigo}{texto}{_FIN}" if color_activo() else texto


def _parrafo(etiqueta: str, texto: str) -> str:
    """Etiqueta en negrita y texto ajustado con sangría colgante alineada."""
    sangria = " " * (len(etiqueta) + 2)
    cuerpo = textwrap.fill(texto, width=ANCHO, initial_indent=sangria, subsequent_indent=sangria)
    return f"{_pintar(etiqueta, _NEGRITA)}: {cuerpo[len(sangria):]}"


def _lista(titulo: str, elementos) -> str:
    lineas = [_pintar(titulo, _NEGRITA)]
    for elemento in elementos:
        lineas.append(textwrap.fill(f"  - {elemento}", width=ANCHO, subsequent_indent="    "))
    return "\n".join(lineas)


def ficha_codigo(item: HTTPStatusInfo, con_ejemplo: bool = True) -> str:
    """Ficha completa de un código del glosario."""
    titulo = _pintar(f"{item.code} {item.name}", _COLORES.get(item.family, "") + _NEGRITA)
    lineas = [
        titulo,
        _pintar(f"Familia: {item.family} · glosario p. {item.source_page}", _TENUE),
        "",
        _parrafo("Qué significa", item.description),
        _parrafo("Uso en APIs", item.api_usage),
        _parrafo("Cuándo usarlo", item.when_to_use),
        _parrafo("Qué hacer", item.action),
    ]
    if con_ejemplo:
        lineas += ["", _pintar("Respuesta de ejemplo", _NEGRITA), ejemplo_respuesta(item)]
    return "\n".join(lineas)


def ficha_fallo(fallo: FalloTransporte) -> str:
    """Ficha de un fallo que no produce código de estado (o lo produce engañoso)."""
    titulo = _pintar(fallo.nombre, _NEGRITA)
    etiqueta = "responde con estado HTTP" if fallo.hay_respuesta_http else "sin respuesta HTTP"
    lineas = [
        titulo,
        _pintar(f"Capa: {fallo.capa} · {etiqueta} · clave: {fallo.clave}", _TENUE),
        "",
        _parrafo("Síntoma", fallo.sintoma),
        _parrafo("Causa habitual", fallo.causa),
        _parrafo("Cómo distinguirlo", fallo.distincion),
        "",
        _lista("Comprobaciones", fallo.comprobaciones),
    ]
    return "\n".join(lineas)


def tabla_codigos(familia: int | None = None) -> str:
    """Listado compacto del glosario, opcionalmente filtrado por familia (1 a 5)."""
    lineas = []
    familia_actual = None
    for code, item in sorted(HTTP_STATUSES.items()):
        if familia and code // 100 != familia:
            continue
        if item.family != familia_actual:
            familia_actual = item.family
            cabecera = f"{code // 100}xx · {item.family}"
            lineas += ["", _pintar(cabecera, _COLORES.get(item.family, "") + _NEGRITA)]
        lineas.append(f"  {code}  {item.name:<24} {item.api_usage}")
    if not lineas:
        return f"No hay códigos de la familia {familia}xx en el glosario."
    return "\n".join(lineas).strip("\n")


def tabla_fallos() -> str:
    """Listado compacto de los fallos de transporte."""
    lineas = [_pintar("Fallos sin código de estado (o con estado engañoso)", _NEGRITA)]
    for fallo in FALLOS_TRANSPORTE.values():
        lineas.append(f"  {fallo.clave:<20} {fallo.nombre:<34} {fallo.capa}")
    return "\n".join(lineas)


def tabla_familias() -> str:
    lineas = [_pintar("Familias de códigos HTTP", _NEGRITA)]
    for digito, (nombre, descripcion) in sorted(FAMILIAS.items()):
        lineas.append(textwrap.fill(
            f"  {digito}xx {nombre}: {descripcion}", width=ANCHO, subsequent_indent="      ",
        ))
    return "\n".join(lineas)


def render_diagnostico(diag: Diagnostico, detalle: bool = True) -> str:
    """Informe de un síntoma: qué se detectó y qué hacer a continuación."""
    bloques = [_pintar("Diagnóstico", _NEGRITA), diag.resumen, ""]

    if detalle:
        for item in diag.codigos:
            bloques += [ficha_codigo(item, con_ejemplo=False), ""]
        for fallo in diag.fallos:
            bloques += [ficha_fallo(fallo), ""]

    bloques.append(_lista("Plan de acción", plan_de_accion(diag)))
    return "\n".join(bloques)
