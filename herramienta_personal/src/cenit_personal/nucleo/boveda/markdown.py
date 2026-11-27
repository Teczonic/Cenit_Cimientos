"""Un solo parser de Markdown para todo CENIT (antes había tres).

Frontmatter YAML simple (clave: valor), secciones `## Título`, casillas `- [ ]` y wikilinks.
Las funciones de edición devuelven texto nuevo y conservan todo lo demás intacto: CENIT nunca
reformatea una nota que Moshe escribió a mano.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

_FM = re.compile(r"\A---\r?\n(.*?)\r?\n---\r?\n?", re.S)
_CAMPO = re.compile(r"^([A-Za-z_][\w-]*):\s*(.*?)\s*$")
_CASILLA = re.compile(r"^\s*- \[([ xX])\]\s+(.*\S)\s*$")
_WIKILINK = re.compile(r"\[\[([^\]|#]+)(?:#[^\]|]*)?(?:\|[^\]]*)?\]\]")


@dataclass(frozen=True)
class Documento:
    frontmatter: dict[str, str]
    cuerpo: str

    @classmethod
    def desde_texto(cls, texto: str) -> "Documento":
        m = _FM.match(texto)
        if not m:
            return cls({}, texto)
        campos = {}
        for linea in m.group(1).splitlines():
            c = _CAMPO.match(linea)
            if c:
                campos[c.group(1)] = c.group(2).strip().strip('"').strip("'")
        return cls(campos, texto[m.end():])


def con_campos(texto: str, cambios: dict[str, str]) -> str:
    """Actualiza (o agrega) campos del frontmatter sin tocar el resto de la nota."""
    m = _FM.match(texto)
    if not m:
        cabecera = "\n".join(f"{k}: {v}" for k, v in cambios.items())
        return f"---\n{cabecera}\n---\n\n{texto}"
    lineas = m.group(1).splitlines()
    pendientes = dict(cambios)
    for i, linea in enumerate(lineas):
        c = _CAMPO.match(linea)
        if c and c.group(1) in pendientes:
            lineas[i] = f"{c.group(1)}: {pendientes.pop(c.group(1))}"
    lineas += [f"{k}: {v}" for k, v in pendientes.items()]
    return "---\n" + "\n".join(lineas) + "\n---\n" + texto[m.end():]


def wikilinks(texto: str) -> list[str]:
    return [m.group(1).strip().split("/")[-1] for m in _WIKILINK.finditer(texto)]


# ---------------------------------------------------------------------- secciones
def rango_seccion(lineas: list[str], titulo: str) -> tuple[int, int] | None:
    """(índice del encabezado, índice donde termina) de `## titulo`, o None si no existe."""
    ini = next((i for i, l in enumerate(lineas) if l.strip() == titulo), None)
    if ini is None:
        return None
    nivel = len(titulo) - len(titulo.lstrip("#"))
    fin = len(lineas)
    for j in range(ini + 1, len(lineas)):
        s = lineas[j].lstrip()
        if s.startswith("#"):
            n = len(s) - len(s.lstrip("#"))
            if n <= nivel and s[n:n + 1] == " ":
                fin = j
                break
    return ini, fin


def lineas_de_seccion(texto: str, titulo: str) -> list[str]:
    lineas = texto.splitlines()
    r = rango_seccion(lineas, titulo)
    return lineas[r[0] + 1:r[1]] if r else []


def reemplazar_seccion(texto: str, titulo: str, nuevas: list[str], crear: bool = True) -> str:
    """Reemplaza el contenido de la sección; si no existe y `crear`, la agrega al final."""
    lineas = texto.splitlines()
    r = rango_seccion(lineas, titulo)
    if r is None:
        if not crear:
            return texto
        cola = "" if texto.endswith("\n") or not texto else "\n"
        return texto + cola + f"\n{titulo}\n\n" + "\n".join(nuevas) + "\n"
    ini, fin = r
    # conserva una línea en blanco antes de la siguiente sección
    bloque = [""] + nuevas + ([""] if fin < len(lineas) else [])
    salida = lineas[:ini + 1] + bloque + lineas[fin:]
    return "\n".join(salida) + ("\n" if texto.endswith("\n") else "")


# ---------------------------------------------------------------------- casillas
@dataclass(frozen=True)
class Casilla:
    texto: str
    hecha: bool


def casillas(lineas: list[str]) -> list[Casilla]:
    salida = []
    for l in lineas:
        m = _CASILLA.match(l)
        if m:
            salida.append(Casilla(m.group(2), m.group(1).lower() == "x"))
    return salida


def linea_casilla(c: Casilla) -> str:
    return f"- [{'x' if c.hecha else ' '}] {c.texto}"


def con_casillas(lineas: list[str], nuevas: list[Casilla]) -> list[str]:
    """Reescribe las casillas de una sección conservando el texto que no es casilla (notas, citas)."""
    otras = [l for l in lineas if not _CASILLA.match(l)]
    while otras and not otras[-1].strip():
        otras.pop()
    while otras and not otras[0].strip():
        otras.pop(0)
    cuerpo = [linea_casilla(c) for c in nuevas]
    return cuerpo + ([""] + otras if otras else [])
