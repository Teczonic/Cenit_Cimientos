"""Pruebas de la cascada de relevancia: bm25 + indice + fusion.

Ninguna necesita Ollama. Las que ejercitan la etapa densa sustituyen
`incrustar` por una funcion determinista, porque lo que hay que verificar es la
ARITMETICA de la cascada, no la calidad del modelo. Depender del modelo haria
estas pruebas lentas y, peor, intermitentes.
"""

from __future__ import annotations

import numpy as np
import pytest

from coding_tool.investigador import fusion, indice
from coding_tool.investigador.bm25 import (
    IndiceBM25,
    frases,
    mejor_pasaje,
    normalizar,
    terminos,
)


# --- Terminos -------------------------------------------------------------

def test_normalizar_quita_tildes_y_baja_a_minusculas():
    assert normalizar("Böhmer") == normalizar("bohmer")
    assert normalizar("Oulasvirta") == "oulasvirta"


def test_los_anios_sobreviven_a_la_longitud_minima():
    # Son los terminos que deciden el caso D del fixture.
    assert "2005" in terminos("Oulasvirta 2005")
    assert "2011" in terminos("Bohmer et al. 2011")


def test_una_letra_suelta_se_descarta_pero_un_digito_no():
    assert terminos("a b 9") == ["9"]


def test_la_puntuacion_no_pega_terminos():
    assert terminos("movil,web;datos") == ["movil", "web", "datos"]


# --- BM25 -----------------------------------------------------------------

def test_bm25_prefiere_el_documento_con_el_termino_raro():
    docs = [
        "uso de moviles y aplicaciones en general",
        "uso de moviles y aplicaciones, segun Bohmer 2011",
        "uso de moviles y aplicaciones en el dia a dia",
    ]
    assert IndiceBM25(docs).ordenar("Bohmer 2011")[0] == 1


def test_un_termino_en_todos_los_documentos_casi_no_puntua():
    docs = ["movil", "movil", "movil"]
    puntajes = IndiceBM25(docs).puntuar("movil")
    assert all(p < 0.6 for p in puntajes)


def test_consulta_sin_coincidencias_da_cero_a_todos():
    assert IndiceBM25(["uno", "dos"]).puntuar("inexistente") == [0.0, 0.0]


def test_el_orden_desempata_por_indice_y_es_reproducible():
    docs = ["igual texto", "igual texto"]
    indice_bm25 = IndiceBM25(docs)
    assert indice_bm25.ordenar("igual") == indice_bm25.ordenar("igual") == [0, 1]


def test_indice_vacio_no_revienta():
    assert IndiceBM25([]).puntuar("algo") == []


# --- Fragmentacion --------------------------------------------------------

def test_documento_corto_da_un_solo_fragmento():
    assert len(indice.fragmentar(["dos palabras"])) == 1


def test_el_solape_repite_palabras_entre_fragmentos():
    texto = " ".join(str(n) for n in range(100))
    fragmentos = indice.fragmentar([texto], tamano=40, solape=10)
    assert len(fragmentos) > 1
    cola = fragmentos[0].texto.split()[-10:]
    assert fragmentos[1].texto.split()[:10] == cola


def test_los_fragmentos_recuerdan_su_documento_de_origen():
    fragmentos = indice.fragmentar(["a b c", "d e f"], tamano=2, solape=0)
    assert sorted({f.documento for f in fragmentos}) == [0, 1]


def test_un_texto_vacio_no_genera_fragmentos():
    assert indice.fragmentar(["", "   "]) == []


def test_tamano_invalido_falla_en_vez_de_colgarse():
    with pytest.raises(ValueError):
        indice.fragmentar(["hola"], tamano=0)


# --- Max-pooling: el caso D ----------------------------------------------

def test_max_pooling_rescata_el_documento_largo_con_la_nota_al_pie():
    """El documento 1 es largo y solo su ULTIMO fragmento es relevante.

    Promediando quedaria detras del documento 0, corto y mediocre en todo.
    Con max-pooling gana, que es lo que salva al caso D del fixture.
    """
    fragmentos = [
        indice.Fragmento(0, 0, "a"),
        indice.Fragmento(1, 0, "b"),
        indice.Fragmento(1, 1, "c"),
        indice.Fragmento(1, 2, "la nota al pie"),
    ]
    matriz = np.array(
        [[0.5, 0.0], [0.1, 0.0], [0.1, 0.0], [1.0, 0.0]], dtype=np.float32
    )
    consulta = np.array([1.0, 0.0], dtype=np.float32)

    puntajes, mejores = indice.puntuar_documentos(fragmentos, matriz, consulta, 2)

    assert puntajes[1] > puntajes[0]
    assert mejores[1] is not None and mejores[1].texto == "la nota al pie"


def test_un_documento_sin_fragmentos_vale_cero_y_no_menos_infinito():
    puntajes, mejores = indice.puntuar_documentos(
        [indice.Fragmento(0, 0, "a")],
        np.array([[1.0]], dtype=np.float32),
        np.array([1.0], dtype=np.float32),
        total_documentos=2,
    )
    assert puntajes[1] == 0.0
    assert mejores[1] is None


# --- RRF ------------------------------------------------------------------

def test_rrf_suma_los_dos_rankings():
    puntajes = fusion.rrf([[0, 1], [1, 0]])
    assert puntajes[0] == pytest.approx(puntajes[1])


def test_rrf_premia_al_que_esta_arriba_en_ambos():
    puntajes = fusion.rrf([[7, 1, 2], [7, 2, 1]])
    assert puntajes[7] > puntajes[1] and puntajes[7] > puntajes[2]


def test_rrf_solo_depende_del_puesto_no_del_puntaje():
    """La propiedad que motiva usar RRF en vez de normalizar y sumar."""
    assert fusion.rrf([[3, 4]]) == fusion.rrf([[3, 4]])


# --- Cascada completa -----------------------------------------------------

def test_la_cascada_degrada_a_bm25_si_ollama_no_responde():
    docs = ["Bohmer 2011 midio sesiones", "texto sobre moviles"]
    # Puerto cerrado a proposito: simula Ollama apagado.
    resultado = fusion.ordenar(docs, "Bohmer 2011", base_url="http://127.0.0.1:1")

    assert resultado.modos == ["bm25"]
    assert resultado.aviso.startswith("Orden solo lexico")
    assert resultado.posiciones[0].documento == 0


def test_la_degradacion_se_declara_nunca_es_silenciosa():
    resultado = fusion.ordenar(["a b", "c d"], "a", usar_embeddings=False)
    assert "embeddings" not in resultado.modos
    assert resultado.aviso


def test_sin_documentos_devuelve_vacio_con_aviso():
    resultado = fusion.ordenar([], "consulta")
    assert resultado.posiciones == [] and resultado.aviso


def test_consulta_vacia_devuelve_aviso_y_no_ordena():
    resultado = fusion.ordenar(["uno"], "   ")
    assert resultado.posiciones == [] and resultado.aviso


def test_la_cascada_fusiona_cuando_los_embeddings_responden(monkeypatch):
    docs = ["gato felino domestico", "perro canino", "pez acuatico"]

    def falso_incrustar(textos, **_):
        # El vector depende solo de si el texto menciona «canino»: fuerza a la
        # etapa densa a preferir el documento 1.
        filas = [[1.0, 0.0] if "canino" in t else [0.0, 1.0] for t in textos]
        matriz = np.asarray(filas, dtype=np.float32)
        return matriz / np.linalg.norm(matriz, axis=1, keepdims=True)

    monkeypatch.setattr(indice, "incrustar", falso_incrustar)
    resultado = fusion.ordenar(docs, "canino")

    assert resultado.modos == ["bm25", "embeddings"]
    assert resultado.posiciones[0].documento == 1
    assert resultado.posiciones[0].puesto_denso == 1


def test_cada_posicion_conserva_su_pasaje_para_citarlo(monkeypatch):
    def falso_incrustar(textos, **_):
        matriz = np.ones((len(textos), 2), dtype=np.float32)
        return matriz / np.linalg.norm(matriz, axis=1, keepdims=True)

    monkeypatch.setattr(indice, "incrustar", falso_incrustar)
    resultado = fusion.ordenar(["texto con contenido real"], "contenido")

    assert resultado.posiciones[0].pasaje == "texto con contenido real"


def test_solo_los_mejores_candidatos_llegan_a_la_etapa_densa(monkeypatch):
    """La razon de ser de la cascada: no embeber el corpus entero."""
    docs = [f"documento numero {n} sobre moviles" for n in range(30)]
    vistos: list[int] = []

    def falso_incrustar(textos, **_):
        vistos.append(len(textos))
        matriz = np.ones((len(textos), 2), dtype=np.float32)
        return matriz / np.linalg.norm(matriz, axis=1, keepdims=True)

    monkeypatch.setattr(indice, "incrustar", falso_incrustar)
    fusion.ordenar(docs, "moviles", candidatos=5)

    # 5 fragmentos (uno por documento corto) + 1 de la consulta. Nunca 30.
    assert vistos == [5, 1]


# --- Pasaje: el segundo nivel de grueso-a-fino ----------------------------

NOTA_AL_PIE = (
    "Relleno uno sobre moviles. Relleno dos sobre moviles. "
    "Footnote 14: the 72-second session figure originates from Boehmer 2011, "
    "not from Oulasvirta 2005 as commonly misattributed."
)


def test_el_pasaje_es_la_nota_al_pie_no_el_relleno_que_la_precede():
    """El caso D, al nivel de la frase.

    Medido el 2026-10-19: el fragmento ganador empezaba con 400 palabras de
    relleno y el usuario leia el relleno. Esta prueba fija el arreglo.
    """
    pasaje = mejor_pasaje(NOTA_AL_PIE, "which paper is the 72 second figure from")
    assert pasaje.startswith("Footnote 14")
    assert "Relleno" not in pasaje


def test_el_pasaje_nunca_crece_hacia_atras():
    texto = "Ruido inicial irrelevante. La respuesta exacta esta aqui."
    assert mejor_pasaje(texto, "respuesta exacta").startswith("La respuesta")


def test_el_pasaje_crece_hacia_adelante_para_recuperar_la_cita_partida():
    # La heuristica parte «et al.» en dos; crecer hacia adelante las reune.
    texto = "Relleno. Segun Boehmer et al. 2011, la sesion dura 72 segundos."
    pasaje = mejor_pasaje(texto, "Boehmer sesion 72 segundos", minimo=60)
    assert "2011" in pasaje and "72" in pasaje


def test_sin_ninguna_coincidencia_devuelve_el_principio_sin_fingir():
    texto = "Una frase. Otra frase. Una tercera."
    assert mejor_pasaje(texto, "xilofono cuantico").startswith("Una frase")


def test_el_pasaje_respeta_el_maximo():
    assert len(mejor_pasaje("palabra " * 500, "palabra", maximo=120)) <= 120


def test_frases_separa_por_puntuacion_final():
    assert frases("Una. Dos! Tres?") == ["Una.", "Dos!", "Tres?"]


def test_texto_vacio_no_revienta():
    assert mejor_pasaje("", "algo") == ""
