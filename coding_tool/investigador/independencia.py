"""Agrupa documentos que en realidad son una sola fuente, sin usar ningún modelo.

Cinco páginas que copian el mismo post no son cinco pruebas: son una contada cinco
veces. Esa confusión es la que convierte una cifra inventada en consenso aparente,
así que detectarla es la etapa de más valor del investigador — y la más barata,
porque es aritmética de hashes y no inferencia.

Se distinguen dos relaciones, porque pesan distinto:

- **Duplicado**: dos textos casi idénticos. Son el mismo documento republicado.
- **Deriva**: A menciona el dominio de B. A no es evidencia independiente de lo
  que afirma B; es su eco.

Ninguna de las dos se resuelve con IA. Un modelo probabilístico aquí sería más
lento, necesitaría calibración y acertaría menos que contar palabras compartidas.

**Por qué Jaccard exacto y no SimHash.** La primera versión usaba SimHash y las
pruebas la tumbaron: sobre un texto de ~50 shingles, una copia con dos palabras
cambiadas quedaba a distancia 10 y un texto ajeno a 32 — separables, pero con un
margen frágil. El Jaccard exacto sobre los mismos textos da **0,843 contra 0,000**.
La razón es que SimHash comprime decenas de rasgos en 64 bits, y esa pérdida existe
para que comparar *miles de millones* de documentos sea viable. Aquí se comparan
~20 por investigación: 190 pares sobre conjuntos pequeños son microsegundos.
Usar la aproximación donde el cálculo exacto es gratis es pagar error sin comprar
nada.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from urllib.parse import urlparse

# Shingles de 3 palabras: una sola palabra genera colisiones entre textos del mismo
# tema, y 5 deja de detectar la copia que cambia una frase de cada parrafo.
TAMANO_SHINGLE = 3

# Similitud de Jaccard por encima de la cual dos textos son el mismo documento.
# Medido: una copia con frases retocadas da 0,84 y dos textos del MISMO tema pero
# escritos aparte dan 0,00 — los shingles de 3 palabras son muy discriminantes.
# 0,6 deja margen para copias bastante editadas sin acercarse a los distintos.
UMBRAL_DUPLICADO = 0.6

# Por debajo de este numero de palabras la comparacion deja de ser fiable: un texto
# corto tiene pocos shingles y cualquier coincidencia pesa demasiado.
MINIMO_PALABRAS = 20

_PALABRAS = re.compile(r"[\w\u00c0-\u024f]+", re.UNICODE)

# Sufijos de segundo nivel frecuentes. Sin esto, "bbc.co.uk" y "times.co.uk"
# compartirian dominio registrable y se agruparian como una sola fuente.
_SUFIJOS_COMPUESTOS = {
    "co.uk", "org.uk", "ac.uk", "gov.uk", "com.au", "net.au", "org.au",
    "com.br", "com.ar", "com.mx", "com.co", "co.jp", "or.jp", "com.es",
}


class DocumentoInvalido(ValueError):
    """El documento no trae lo mínimo para poder compararse."""


@dataclass(frozen=True)
class Documento:
    """Una página descargada y ya limpiada de plantilla."""

    url: str
    titulo: str
    texto: str
    fecha: str | None = None

    def __post_init__(self) -> None:
        if not self.url.strip():
            raise DocumentoInvalido("Un documento sin URL no puede atribuirse a una fuente.")

    @property
    def dominio(self) -> str:
        return dominio_registrable(self.url)

    @property
    def palabras(self) -> int:
        return len(_PALABRAS.findall(self.texto))

    @property
    def comparable(self) -> bool:
        """Textos muy cortos no se agrupan por contenido; solo por dominio."""
        return self.palabras >= MINIMO_PALABRAS


@dataclass(frozen=True)
class Fuente:
    """Un grupo de documentos que cuentan como una sola evidencia."""

    representante: Documento
    duplicados: tuple[Documento, ...] = ()
    derivados: tuple[Documento, ...] = ()
    motivos: tuple[str, ...] = field(default=())

    @property
    def documentos(self) -> tuple[Documento, ...]:
        return (self.representante,) + self.duplicados + self.derivados

    @property
    def tamano(self) -> int:
        return len(self.documentos)

    @property
    def independiente(self) -> bool:
        """Una fuente que nadie copió ni citó aporta evidencia propia."""
        return self.tamano == 1


def dominio_registrable(url: str) -> str:
    """Devuelve el dominio al que se puede atribuir autoría, sin subdominios."""
    host = (urlparse(url).hostname or "").lower().removeprefix("www.")
    if not host:
        return ""
    partes = host.split(".")
    if len(partes) >= 3 and ".".join(partes[-2:]) in _SUFIJOS_COMPUESTOS:
        return ".".join(partes[-3:])
    return ".".join(partes[-2:]) if len(partes) >= 2 else host


def _shingles(texto: str) -> list[str]:
    palabras = [p.lower() for p in _PALABRAS.findall(texto)]
    if len(palabras) < TAMANO_SHINGLE:
        return palabras
    return [
        " ".join(palabras[i:i + TAMANO_SHINGLE])
        for i in range(len(palabras) - TAMANO_SHINGLE + 1)
    ]


def huella(texto: str) -> frozenset[str]:
    """Conjunto de shingles del texto. Es la representación que se compara."""
    return frozenset(_shingles(texto))


def similitud(a: frozenset[str], b: frozenset[str]) -> float:
    """Jaccard: proporción de shingles que dos textos comparten. 1,0 = idénticos."""
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _cita_a(texto: str, dominio: str) -> bool:
    """¿El texto nombra ese dominio? Señal de que repite a otro, no de que investigó."""
    return bool(dominio) and dominio in texto.lower()


def agrupar(documentos: list[Documento]) -> list[Fuente]:
    """Reduce una lista de páginas a las fuentes realmente independientes.

    El representante de cada grupo es el documento con fecha más antigua — el
    origen probable —; si no hay fechas, el primero que llegó.
    """
    pendientes = list(documentos)
    huellas = {d.url: huella(d.texto) for d in pendientes if d.comparable}
    fuentes: list[Fuente] = []
    asignados: set[str] = set()

    for doc in pendientes:
        if doc.url in asignados:
            continue
        duplicados: list[Documento] = []
        derivados: list[Documento] = []
        motivos: list[str] = []
        asignados.add(doc.url)

        for otro in pendientes:
            if otro.url in asignados:
                continue
            if otro.dominio and otro.dominio == doc.dominio:
                duplicados.append(otro)
                motivos.append(f"mismo dominio: {doc.dominio}")
            elif doc.url in huellas and otro.url in huellas and (
                similitud(huellas[doc.url], huellas[otro.url]) >= UMBRAL_DUPLICADO
            ):
                duplicados.append(otro)
                motivos.append(f"texto casi identico (jaccard >= {UMBRAL_DUPLICADO})")
            elif _cita_a(otro.texto, doc.dominio):
                derivados.append(otro)
                motivos.append(f"{otro.dominio} cita a {doc.dominio}")
            else:
                continue
            asignados.add(otro.url)

        grupo = [doc, *duplicados]
        fechados = [d for d in grupo if d.fecha]
        representante = min(fechados, key=lambda d: d.fecha or "") if fechados else doc
        resto = tuple(d for d in grupo if d.url != representante.url)
        fuentes.append(Fuente(representante, resto, tuple(derivados), tuple(dict.fromkeys(motivos))))

    return fuentes


def resumen(fuentes: list[Fuente]) -> str:
    """Una línea para la consola: cuántas páginas eran en realidad cuántas fuentes."""
    paginas = sum(f.tamano for f in fuentes)
    independientes = sum(1 for f in fuentes if f.independiente)
    return (
        f"{paginas} paginas -> {len(fuentes)} fuentes "
        f"({independientes} independientes, {len(fuentes) - independientes} con copias o ecos)"
    )
