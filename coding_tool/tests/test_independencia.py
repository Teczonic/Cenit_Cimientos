"""Pruebas de la etapa 4: reducir paginas a fuentes realmente independientes.

El criterio de aceptacion del plan: cinco paginas que copian un texto deben
reportarse como UNA fuente, no como cinco.
"""

from __future__ import annotations

import pytest

from investigador.independencia import (
    UMBRAL_DUPLICADO,
    Documento,
    DocumentoInvalido,
    agrupar,
    dominio_registrable,
    huella,
    similitud,
)

TEXTO_ORIGINAL = (
    "El MIT Touch Lab midio la yema del dedo humano y reporto un ancho de entre "
    "diez y catorce milimetros. Esta cifra se usa desde entonces para dimensionar "
    "los objetivos tactiles en interfaces moviles, y aparece citada en multiples "
    "guias de diseno de interaccion publicadas en la ultima decada."
)


def _copia_con_cambio(texto: str, frase: str) -> str:
    return texto.replace("Esta cifra", frase, 1)


class TestDominioRegistrable:
    def test_quita_subdominios_y_www(self):
        assert dominio_registrable("https://www.blog.ejemplo.com/a/b") == "ejemplo.com"

    def test_respeta_sufijos_compuestos(self):
        # Sin esta regla, bbc.co.uk y times.co.uk serian la misma fuente.
        assert dominio_registrable("https://news.bbc.co.uk/x") == "bbc.co.uk"
        assert dominio_registrable("https://www.times.co.uk/y") == "times.co.uk"

    def test_url_sin_host_devuelve_vacio(self):
        assert dominio_registrable("no-es-una-url") == ""


class TestSimilitud:
    def test_es_estable_entre_llamadas(self):
        assert huella(TEXTO_ORIGINAL) == huella(TEXTO_ORIGINAL)

    def test_texto_identico_da_uno(self):
        assert similitud(huella(TEXTO_ORIGINAL), huella(TEXTO_ORIGINAL)) == 1.0

    def test_texto_casi_igual_supera_el_umbral(self):
        copia = _copia_con_cambio(TEXTO_ORIGINAL, "Ese numero")
        assert similitud(huella(TEXTO_ORIGINAL), huella(copia)) >= UMBRAL_DUPLICADO

    def test_texto_vacio_no_revienta(self):
        assert similitud(huella(""), huella(TEXTO_ORIGINAL)) == 0.0

    def test_texto_distinto_queda_lejos(self):
        otro = (
            "Parhi, Karlson y Bederson midieron en 2006 el tamano minimo de un "
            "objetivo tactil para uso con el pulgar a una mano, y obtuvieron nueve "
            "coma dos milimetros en botones discretos, cifra que sostiene las guias "
            "de Apple y de Material Design hasta hoy."
        )
        assert similitud(huella(TEXTO_ORIGINAL), huella(otro)) < UMBRAL_DUPLICADO


class TestDocumento:
    def test_url_vacia_es_invalida(self):
        with pytest.raises(DocumentoInvalido):
            Documento(url="   ", titulo="x", texto="y")

    def test_texto_corto_no_es_comparable(self):
        assert not Documento(url="https://a.com", titulo="t", texto="dos palabras").comparable


class TestAgrupar:
    def test_cinco_copias_son_una_fuente(self):
        """El criterio de aceptacion del plan, textual."""
        docs = [
            Documento(f"https://sitio{i}.com/post", f"Copia {i}",
                      _copia_con_cambio(TEXTO_ORIGINAL, f"La cifra {i}"))
            for i in range(5)
        ]
        fuentes = agrupar(docs)
        assert len(fuentes) == 1
        assert fuentes[0].tamano == 5
        assert not fuentes[0].independiente

    def test_mismo_dominio_se_agrupa_aunque_el_texto_difiera(self):
        docs = [
            Documento("https://ejemplo.com/a", "A", TEXTO_ORIGINAL),
            Documento("https://blog.ejemplo.com/b", "B", "Un texto completamente distinto " * 10),
        ]
        assert len(agrupar(docs)) == 1

    def test_quien_cita_a_otro_no_cuenta_como_independiente(self):
        original = Documento("https://fuenteprimaria.org/paper", "Paper", TEXTO_ORIGINAL)
        eco = Documento(
            "https://blogcualquiera.net/resumen", "Resumen",
            "Segun fuenteprimaria.org, el ancho del dedo esta entre diez y catorce "
            "milimetros, una referencia habitual en diseno movil desde hace anos.",
        )
        fuentes = agrupar([original, eco])
        assert len(fuentes) == 1
        assert fuentes[0].derivados and fuentes[0].derivados[0].url == eco.url

    def test_fuentes_realmente_distintas_no_se_mezclan(self):
        """Control negativo: agrupar de mas es tan malo como no agrupar."""
        docs = [
            Documento("https://unoa.com/x", "A", TEXTO_ORIGINAL),
            Documento("https://dosb.org/y", "B", "Cowan demostro en 2001 que la memoria "
                      "de trabajo retiene cerca de cuatro elementos y no siete, "
                      "corrigiendo la cifra popular de Miller de 1956."),
        ]
        assert len(agrupar(docs)) == 2

    def test_el_representante_es_el_mas_antiguo(self):
        viejo = Documento("https://a.com/x", "viejo", TEXTO_ORIGINAL, fecha="2011-03-01")
        nuevo = Documento("https://b.com/y", "nuevo",
                          _copia_con_cambio(TEXTO_ORIGINAL, "Dicho numero"), fecha="2024-09-10")
        fuentes = agrupar([nuevo, viejo])
        assert len(fuentes) == 1
        assert fuentes[0].representante.url == viejo.url

    def test_lista_vacia_no_revienta(self):
        assert agrupar([]) == []
