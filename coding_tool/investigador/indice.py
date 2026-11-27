"""Fragmentacion y embeddings: el segundo peldano de la cascada.

Lo denso entiende sinonimos y parafrasis, que es justo lo que BM25 no ve. A
cambio es caro, asi que solo se embebe lo que BM25 dejo arriba — la cascada
completa vive en `fusion.ordenar`.

**La decision que mas importa esta aqui: se puntua por fragmento y se reporta
por documento, quedandose con el MEJOR fragmento.**

El nombre de industria del problema es *long-document dilution*: si embebes una
pagina de 8.000 palabras entera, el vector resultante es el promedio de todo lo
que dice, y el parrafo que importa se diluye entre los otros treinta. Promediar
los fragmentos tiene el mismo defecto con otra aritmetica.

Esto no es teorico: el caso D del fixture —la atribucion correcta de la cifra
de 72 segundos— vive en una nota al pie. Con promedio, esa pagina cae del top-5
detras de cinco paginas que hablan de moviles en general. Con *max-pooling*,
sube por su mejor fragmento, y ese fragmento es ademas la cita textual que el
expediente necesita.

Si Ollama no responde, este modulo lanza y la cascada sigue con BM25 sola. Un
ranker que muere porque un servicio local esta apagado no se usa.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

URL_OLLAMA = "http://localhost:11434"

# El endpoint compatible con OpenAI, NO /api/embed: acepta una lista y devuelve
# el lote completo en una sola llamada.
RUTA_EMBEDDINGS = "/v1/embeddings"

MODELO = "nomic-embed-text"
DIMENSIONES = 768

# En palabras, no en tokens. nomic admite 8.192 tokens, asi que 512 palabras
# (~700 tokens) entran con holgura y el solape conserva las frases partidas.
TAMANO_FRAGMENTO = 512
SOLAPE = 50

# Batching: en CPU gana 2-3x por mejor uso de SIMD y cache. No 10x — eso solo
# pasa en GPU, donde una sola secuencia deja computo ocioso.
LOTE = 16

TIEMPO_ESPERA = 120

# Tope defensivo: 400 fragmentos son ~25 paginas largas. Mas que eso indica que
# la etapa de filtrado fallo, y conviene que falle ruidosamente.
MAXIMO_FRAGMENTOS = 400


class EmbeddingsNoDisponibles(RuntimeError):
    """Ollama no respondio o no tiene el modelo. No es fatal: se usa BM25 sola."""


@dataclass(frozen=True)
class Fragmento:
    """Un trozo de un documento, con la referencia para volver a su origen."""

    documento: int
    orden: int
    texto: str


def fragmentar(
    textos: Sequence[str],
    tamano: int = TAMANO_FRAGMENTO,
    solape: int = SOLAPE,
) -> list[Fragmento]:
    """Trocea con ventana deslizante. Un documento corto da un solo fragmento."""
    if tamano <= 0:
        raise ValueError("El tamano del fragmento debe ser positivo.")
    paso = max(1, tamano - max(0, solape))

    salida: list[Fragmento] = []
    for indice, texto in enumerate(textos):
        palabras = texto.split()
        if not palabras:
            continue
        orden = 0
        inicio = 0
        while inicio < len(palabras):
            trozo = palabras[inicio : inicio + tamano]
            salida.append(Fragmento(indice, orden, " ".join(trozo)))
            orden += 1
            if inicio + tamano >= len(palabras):
                break
            inicio += paso
    return salida[:MAXIMO_FRAGMENTOS]


def _pedir_embeddings(textos: Sequence[str], base_url: str, modelo: str) -> list[list[float]]:
    cuerpo = json.dumps({"model": modelo, "input": list(textos)}).encode("utf-8")
    peticion = urllib.request.Request(
        f"{base_url.rstrip('/')}{RUTA_EMBEDDINGS}",
        data=cuerpo,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(peticion, timeout=TIEMPO_ESPERA) as respuesta:
            datos = json.loads(respuesta.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as exc:
        raise EmbeddingsNoDisponibles(
            f"Ollama rechazo la peticion de embeddings ({exc.code}). "
            f"Comprueba que el modelo «{modelo}» este descargado: "
            f"`ollama pull {modelo}`"
        ) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise EmbeddingsNoDisponibles(
            f"Ollama no responde en {base_url}. Levantalo con `ollama serve`."
        ) from exc
    except ValueError as exc:
        raise EmbeddingsNoDisponibles("Ollama devolvio una respuesta ilegible.") from exc

    filas = datos.get("data")
    if not isinstance(filas, list) or len(filas) != len(textos):
        raise EmbeddingsNoDisponibles(
            "Ollama devolvio un numero de vectores distinto al de textos enviados."
        )
    return [fila.get("embedding") or [] for fila in filas]


def incrustar(
    textos: Sequence[str],
    base_url: str = URL_OLLAMA,
    modelo: str = MODELO,
    lote: int = LOTE,
) -> np.ndarray:
    """Devuelve una matriz (n, d) con cada vector ya normalizado.

    Normalizar aqui y no al comparar hace que el producto punto SEA el coseno,
    sin recalcular normas en cada consulta.
    """
    if not textos:
        return np.zeros((0, DIMENSIONES), dtype=np.float32)

    vectores: list[list[float]] = []
    for inicio in range(0, len(textos), max(1, lote)):
        vectores.extend(_pedir_embeddings(textos[inicio : inicio + lote], base_url, modelo))

    anchos = {len(v) for v in vectores}
    if len(anchos) != 1 or not vectores[0]:
        raise EmbeddingsNoDisponibles(
            f"Los vectores devueltos no tienen un ancho uniforme: {sorted(anchos)}"
        )

    matriz = np.asarray(vectores, dtype=np.float32)
    normas = np.linalg.norm(matriz, axis=1, keepdims=True)
    # Un vector nulo dividiria por cero; dejarlo en cero da similitud 0, que es
    # la respuesta honesta para un fragmento sin contenido.
    normas[normas == 0] = 1.0
    return matriz / normas


def puntuar_documentos(
    fragmentos: Sequence[Fragmento],
    matriz: np.ndarray,
    vector_consulta: np.ndarray,
    total_documentos: int,
) -> tuple[list[float], list[Fragmento | None]]:
    """Max-pooling: cada documento se queda con su MEJOR fragmento.

    Devuelve los puntajes y, en paralelo, el fragmento ganador de cada uno —
    que es la cita textual que ira al expediente, no una parafrasis.
    """
    puntajes = [float("-inf")] * total_documentos
    mejores: list[Fragmento | None] = [None] * total_documentos
    if not fragmentos or matriz.size == 0:
        return [0.0] * total_documentos, mejores

    similitudes = matriz @ vector_consulta.reshape(-1)
    for fragmento, similitud in zip(fragmentos, similitudes):
        if fragmento.documento >= total_documentos:
            continue
        if float(similitud) > puntajes[fragmento.documento]:
            puntajes[fragmento.documento] = float(similitud)
            mejores[fragmento.documento] = fragmento

    # Un documento sin ningun fragmento (texto vacio) vale 0, no -inf.
    return [0.0 if p == float("-inf") else p for p in puntajes], mejores
