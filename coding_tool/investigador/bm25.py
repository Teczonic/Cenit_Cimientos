"""BM25: ranking lexico, sin modelo y sin dependencias.

Es el primer peldano de la cascada. Cuesta microsegundos y es sorprendentemente
duro de batir: es lo que Lucene y Elasticsearch usan por defecto desde hace
veinte anos.

**Por que empezar por lo lexico y no por los embeddings.** Un embedding entiende
que «telefono» y «movil» son lo mismo; BM25 no. Pero BM25 jamas confunde
«Oulasvirta 2005» con «Bohmer 2011», y los embeddings si los acercan, porque
ambos *se parecen* a una cita de un paper sobre uso movil. En una investigacion
donde lo que hay que verificar es justamente la atribucion, el emparejamiento
exacto de terminos raros no es una limitacion: es la senal.

Por eso la cascada corre los dos y los fusiona, en vez de elegir uno.
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter
from collections.abc import Sequence

# Parametros clasicos de Robertson & Walker. k1 gradua cuanto suma repetir un
# termino (satura rapido); b, cuanto se penaliza al documento largo.
K1 = 1.5
B = 0.75

# Una sola letra no discrimina y multiplica el indice sin aportar.
MINIMO_LONGITUD = 2

# Tope defensivo: una pagina gigante no debe congelar el ranking.
MAXIMO_TERMINOS = 50_000

_SEPARADOR = re.compile(r"[^0-9a-z]+")


def normalizar(texto: str) -> str:
    """Minusculas y sin tildes: «Bohmer» y «Böhmer» deben ser el mismo termino.

    Sin esto, una cita copiada con el acento perdido —que es lo normal en la
    web— contaria como un termino distinto y el documento caeria del ranking.
    """
    descompuesto = unicodedata.normalize("NFD", texto.lower())
    return "".join(c for c in descompuesto if unicodedata.category(c) != "Mn")


def terminos(texto: str) -> list[str]:
    """Trocea en terminos. Los numeros pasan aunque sean cortos.

    «2005» y «2011» son exactamente los terminos que deciden el caso D del
    fixture, asi que la regla de longitud minima no puede comerselos.
    """
    salida = [
        t
        for t in _SEPARADOR.split(normalizar(texto))
        if len(t) >= MINIMO_LONGITUD or t.isdigit()
    ]
    return salida[:MAXIMO_TERMINOS]


class IndiceBM25:
    """Indice invertido en memoria sobre una lista de textos.

    Se construye por investigacion y se tira: con ~20 documentos no hay nada
    que persistir, y un indice persistente seria una copia de la verdad mas
    que puede dejar de coincidir con la verdad.
    """

    def __init__(self, documentos: Sequence[str]) -> None:
        self._frecuencias: list[Counter[str]] = [
            Counter(terminos(d)) for d in documentos
        ]
        self._largos = [sum(f.values()) for f in self._frecuencias]
        total = len(self._frecuencias)
        self._largo_medio = (sum(self._largos) / total) if total else 0.0

        apariciones: Counter[str] = Counter()
        for frecuencia in self._frecuencias:
            apariciones.update(frecuencia.keys())

        # IDF con suavizado: un termino presente en TODOS los documentos pesa
        # casi cero, que es lo correcto — no distingue nada.
        self._idf = {
            termino: math.log(1 + (total - n + 0.5) / (n + 0.5))
            for termino, n in apariciones.items()
        }

    def __len__(self) -> int:
        return len(self._frecuencias)

    def puntuar(self, consulta: str) -> list[float]:
        """Un puntaje por documento, en el mismo orden en que se construyo."""
        consulta_terminos = terminos(consulta)
        puntajes = [0.0] * len(self._frecuencias)
        if not consulta_terminos or not self._largo_medio:
            return puntajes

        for termino in consulta_terminos:
            idf = self._idf.get(termino)
            if idf is None:
                continue
            for i, frecuencia in enumerate(self._frecuencias):
                f = frecuencia.get(termino, 0)
                if not f:
                    continue
                normalizacion = K1 * (
                    1 - B + B * self._largos[i] / self._largo_medio
                )
                puntajes[i] += idf * (f * (K1 + 1)) / (f + normalizacion)
        return puntajes

    def ordenar(self, consulta: str) -> list[int]:
        """Indices de documento, del mas relevante al menos.

        Desempata por indice para que el orden sea reproducible: dos corridas
        sobre los mismos datos deben dar exactamente la misma lista.
        """
        puntajes = self.puntuar(consulta)
        return sorted(range(len(puntajes)), key=lambda i: (-puntajes[i], i))


# Un fragmento de 512 palabras sirve para RANQUEAR, pero no es una cita. Estas
# constantes gobiernan el segundo nivel: encontrar la frase dentro del
# fragmento ganador.
MINIMO_PASAJE = 200
MAXIMO_PASAJE = 600

_FIN_DE_FRASE = re.compile(r"(?<=[.!?])\s+")


def frases(texto: str) -> list[str]:
    """Trocea en frases. Heuristica simple a proposito.

    Un segmentador de verdad (spaCy, nltk) acertaria mas con «et al.» y con las
    abreviaturas, a cambio de una dependencia de cientos de megas. Aqui el coste
    de equivocarse es cortar una cita una frase antes: molesto, no grave.
    """
    return [f.strip() for f in _FIN_DE_FRASE.split(texto.strip()) if f.strip()]


def mejor_pasaje(
    texto: str,
    consulta: str,
    minimo: int = MINIMO_PASAJE,
    maximo: int = MAXIMO_PASAJE,
) -> str:
    """La frase del texto mas cercana a la consulta, con su contexto inmediato.

    **Por que hace falta.** El fragmento ganador puede empezar con 400 palabras
    de relleno y traer lo que importa al final: la correccion de atribucion del
    caso D vive en una nota al pie. Mostrar el principio del fragmento le
    enseñaria al usuario el relleno y escondería la evidencia.

    Es el mismo BM25 de arriba aplicado a una escala menor, asi que no cuesta
    nada ni añade un modelo: *coarse-to-fine* llevado hasta la frase.
    """
    partes = frases(texto)
    if not partes:
        return texto[:maximo]
    if len(partes) == 1:
        return partes[0][:maximo]

    puntajes = IndiceBM25(partes).puntuar(consulta)
    mejor = max(range(len(partes)), key=lambda i: (puntajes[i], -i))
    if puntajes[mejor] <= 0:
        # Nada coincide: devolver el principio es mas honesto que fingir que
        # una frase cualquiera es la relevante.
        return texto[:maximo]

    # Se crece SOLO hacia adelante. Crecer hacia atras para alcanzar una
    # longitud minima arrastra el parrafo anterior, que casi siempre es el
    # relleno del que la frase buena se acababa de distinguir — medido el
    # 2026-10-19: la nota al pie correcta salia precedida de dos frases de
    # relleno, y el usuario leia el relleno primero.
    #
    # Hacia adelante si vale la pena: lo que sigue a una afirmacion suele ser
    # su matiz o su fuente, y la heuristica de «et al.» parte las citas justo
    # ahi. Si no se llega al minimo, se devuelve corto: una cita precisa y
    # breve es mejor que una acolchada.
    pasaje = partes[mejor]
    siguiente = mejor + 1
    while (
        len(pasaje) < minimo
        and siguiente < len(partes)
        and len(pasaje) + len(partes[siguiente]) + 1 <= maximo
    ):
        pasaje = f"{pasaje} {partes[siguiente]}"
        siguiente += 1
    return pasaje[:maximo]
