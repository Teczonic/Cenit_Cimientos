"""Pruebas de la etapa 3: convertir una URL en texto limpio y comparable.

Nada aqui toca la red: la descarga se sustituye, porque una prueba que depende
de internet falla por motivos que no son el codigo.
"""

from __future__ import annotations

import pytest

from investigador import extractor
from investigador.extractor import (
    MINIMO_CARACTERES,
    DescargaFallida,
    Documento,
    Fallo,
    extraer,
    recolectar,
    resumen,
)

CUERPO = "Texto real del articulo que debe sobrevivir a la limpieza. " * 12


def _pagina(cuerpo: str = CUERPO, titulo: str = "Titulo del articulo", fecha: str = "") -> str:
    meta = f'<meta property="article:published_time" content="{fecha}">' if fecha else ""
    return (
        f"<html><head><title>{titulo}</title>{meta}</head><body>"
        "<nav>inicio contacto suscribete</nav>"
        f"<article><p>{cuerpo}</p></article>"
        "<footer>aviso legal y cookies</footer>"
        "</body></html>"
    )


class TestExtraer:
    def test_quita_menu_y_pie(self):
        texto = extraer(_pagina(), "https://ejemplo.com/a").texto
        assert "suscribete" not in texto
        assert "aviso legal y cookies" not in texto
        assert "Texto real del articulo" in texto

    def test_toma_el_titulo_de_los_metadatos(self):
        doc = extraer(_pagina(titulo="Estudio sobre objetivos tactiles"), "https://ejemplo.com/a")
        assert doc.titulo == "Estudio sobre objetivos tactiles"

    def test_la_fecha_alimenta_al_representante(self):
        """La fecha decide cual copia es el origen en independencia.agrupar."""
        doc = extraer(_pagina(fecha="2011-03-01"), "https://ejemplo.com/a")
        assert doc.fecha is not None and doc.fecha.startswith("2011")

    def test_pagina_sin_articulo_se_rechaza(self):
        """Muro de pago, captcha o contenido montado por JavaScript."""
        with pytest.raises(DescargaFallida):
            extraer("<html><body><p>Suscribete para leer</p></body></html>", "https://x.com/a")

    def test_el_umbral_es_el_declarado(self):
        corto = "a" * (MINIMO_CARACTERES - 50)
        with pytest.raises(DescargaFallida):
            extraer(f"<html><body><article><p>{corto}</p></article></body></html>", "https://x.com")

    def test_devuelve_un_Documento_usable_por_independencia(self):
        doc = extraer(_pagina(), "https://ejemplo.com/a")
        assert isinstance(doc, Documento)
        assert doc.dominio == "ejemplo.com"
        assert doc.comparable


class TestRecolectar:
    def test_deduplica_urls_repetidas(self, monkeypatch):
        llamadas: list[str] = []

        def falsa(url, timeout=0):
            llamadas.append(url)
            return _pagina()

        monkeypatch.setattr(extractor, "descargar", falsa)
        docs, fallos = recolectar(["https://a.com/x", "https://a.com/x", "  "])
        assert len(llamadas) == 1
        assert len(docs) == 1 and not fallos

    def test_una_url_rota_no_tumba_la_corrida(self, monkeypatch):
        def falsa(url, timeout=0):
            if "rota" in url:
                raise DescargaFallida("El servidor respondio 404.")
            return _pagina()

        monkeypatch.setattr(extractor, "descargar", falsa)
        docs, fallos = recolectar(["https://buena.com/a", "https://rota.com/b", "https://otra.com/c"])
        assert len(docs) == 2
        assert len(fallos) == 1
        assert isinstance(fallos[0], Fallo) and "404" in fallos[0].motivo

    def test_un_error_inesperado_tambien_se_captura(self, monkeypatch):
        def falsa(url, timeout=0):
            raise RuntimeError("algo raro del parser")

        monkeypatch.setattr(extractor, "descargar", falsa)
        docs, fallos = recolectar(["https://a.com/x"])
        assert not docs and len(fallos) == 1
        assert "inesperado" in fallos[0].motivo

    def test_lista_vacia_no_revienta(self):
        assert recolectar([]) == ([], [])


class TestResumen:
    def test_menciona_los_fallos_solo_si_existen(self, monkeypatch):
        monkeypatch.setattr(extractor, "descargar", lambda url, timeout=0: _pagina())
        docs, fallos = recolectar(["https://a.com/x"])
        assert "fallidas" not in resumen(docs, fallos)
        assert "fallidas" in resumen(docs, [Fallo("https://b.com", "404")])
