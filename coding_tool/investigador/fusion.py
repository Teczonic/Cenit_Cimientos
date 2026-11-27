"""Fusion de rankings (RRF) y la cascada completa.

**Por que RRF y no normalizar los puntajes y sumarlos.** BM25 no esta acotado
—va de 0 a 30 segun el corpus— y el coseno vive en [-1, 1]. Para sumarlos hay
que normalizarlos, y la normalizacion min-max depende del maximo del lote
actual: **meter un documento atipico cambia el puntaje de todos los demas.** Un
ranking que se mueve porque llego un vecino es un ranking que no se puede
auditar.

Reciprocal Rank Fusion (Cormack, Clarke y Buettcher, 2009) usa solo el *puesto*,
nunca el valor. Es inmune a la escala y a los valores atipicos, y su formula
cabe en una linea:

    puntaje(d) = suma sobre cada ranking de  1 / (k + puesto(d))

La constante k=60 es la del paper. Amortigua los primeros puestos: sin ella, el
puesto 1 valdria el doble que el 2, y un solo ranker podria imponer su primero.

**La cascada.** BM25 ordena todo (microsegundos) y solo sus mejores candidatos
pasan a embeddings (segundos). Se embebe una fraccion del corpus en vez del
total — es la misma idea que `coarse-to-fine` en vision: filtro barato primero,
caro despues.

Si los embeddings no estan disponibles, el resultado declara que corrio solo
con BM25. Degradar diciendolo es correcto; degradar en silencio es una mentira.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from . import indice as mod_indice
from .bm25 import IndiceBM25, mejor_pasaje

K_RRF = 60

# Cuantos candidatos de BM25 pasan a la etapa densa. Con 12 el coste de embeber
# es de segundos; subirlo no mejora el top-5 y si alarga la espera.
CANDIDATOS_DENSOS = 12


@dataclass(frozen=True)
class Posicion:
    """Un documento en el ranking final, con el detalle de como llego ahi."""

    documento: int
    puesto: int
    rrf: float
    puesto_bm25: int
    puesto_denso: int | None
    pasaje: str = ""


@dataclass(frozen=True)
class Clasificacion:
    posiciones: list[Posicion]
    modos: list[str]
    aviso: str = ""
    detalle: dict = field(default_factory=dict)


def rrf(rankings: Sequence[Sequence[int]], k: int = K_RRF) -> dict[int, float]:
    """Suma 1/(k+puesto) sobre cada ranking. El puesto empieza en 1."""
    acumulado: dict[int, float] = {}
    for ranking in rankings:
        for puesto, documento in enumerate(ranking, start=1):
            acumulado[documento] = acumulado.get(documento, 0.0) + 1.0 / (k + puesto)
    return acumulado


def ordenar(
    documentos: Sequence[str],
    consulta: str,
    usar_embeddings: bool = True,
    candidatos: int = CANDIDATOS_DENSOS,
    base_url: str = mod_indice.URL_OLLAMA,
) -> Clasificacion:
    """Ordena los documentos por relevancia frente a la consulta.

    Nunca lanza por que Ollama este caido: cae a BM25 y lo declara en `modos`.
    """
    consulta = consulta.strip()
    if not documentos:
        return Clasificacion([], [], "No hay documentos que ordenar.")
    if not consulta:
        return Clasificacion([], [], "La consulta esta vacia.")

    indice_lexico = IndiceBM25(documentos)
    puntajes_bm25 = indice_lexico.puntuar(consulta)
    orden_bm25 = sorted(
        range(len(documentos)), key=lambda i: (-puntajes_bm25[i], i)
    )
    puesto_bm25 = {doc: puesto for puesto, doc in enumerate(orden_bm25, start=1)}

    rankings: list[Sequence[int]] = [orden_bm25]
    modos = ["bm25"]
    aviso = ""
    orden_denso: list[int] = []
    pasajes: dict[int, str] = {}

    if usar_embeddings:
        seleccion = orden_bm25[: max(1, candidatos)]
        try:
            fragmentos = mod_indice.fragmentar([documentos[i] for i in seleccion])
            if fragmentos:
                matriz = mod_indice.incrustar(
                    [f.texto for f in fragmentos], base_url=base_url
                )
                vector = mod_indice.incrustar([consulta], base_url=base_url)[0]
                puntajes, mejores = mod_indice.puntuar_documentos(
                    fragmentos, matriz, vector, len(seleccion)
                )
                # `puntuar_documentos` trabaja sobre la seleccion, con indices
                # 0..n-1; hay que traducirlos de vuelta a los del corpus.
                orden_local = sorted(
                    range(len(seleccion)), key=lambda i: (-puntajes[i], i)
                )
                orden_denso = [seleccion[i] for i in orden_local]
                # El fragmento gano la comparacion densa; dentro de el, BM25
                # busca la frase. Dos niveles de grueso-a-fino por el precio
                # de uno: el segundo cuesta microsegundos.
                for local, fragmento in enumerate(mejores):
                    if fragmento is not None:
                        pasajes[seleccion[local]] = mejor_pasaje(
                            fragmento.texto, consulta
                        )
                rankings.append(orden_denso)
                modos.append("embeddings")
        except mod_indice.EmbeddingsNoDisponibles as exc:
            aviso = f"Orden solo lexico: {exc}"
        except ValueError as exc:
            aviso = f"Orden solo lexico: {exc}"
    else:
        aviso = "Embeddings desactivados por peticion."

    puesto_denso = {doc: puesto for puesto, doc in enumerate(orden_denso, start=1)}
    puntajes_rrf = rrf(rankings)
    final = sorted(
        puntajes_rrf,
        key=lambda d: (-puntajes_rrf[d], puesto_bm25.get(d, 10**6), d),
    )

    posiciones = [
        Posicion(
            documento=documento,
            puesto=puesto,
            rrf=round(puntajes_rrf[documento], 6),
            puesto_bm25=puesto_bm25.get(documento, 0),
            puesto_denso=puesto_denso.get(documento),
            pasaje=pasajes.get(documento, ""),
        )
        for puesto, documento in enumerate(final, start=1)
    ]
    return Clasificacion(
        posiciones=posiciones,
        modos=modos,
        aviso=aviso,
        detalle={"bm25": [round(p, 4) for p in puntajes_bm25]},
    )
