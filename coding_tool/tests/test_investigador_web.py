"""Contrato del puente web: aislamiento de rutas y adaptación de fuentes reales."""

from __future__ import annotations

import json
import threading
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from investigador.servidor_web import crear_servidor, organizar_fuentes


def fuente(identificador, url, texto, scope="web"):
    return {"id": identificador, "url": url, "title": identificador,
            "text": texto, "scope": scope, "date": "2026-10-15"}


def test_copias_exactas_conservan_ids_para_la_interfaz():
    texto = "Un mismo fragmento sobre investigación y evidencia que permite " * 8
    resultado = organizar_fuentes({"sources": [
        fuente("C1", "https://original.org/articulo", texto),
        fuente("C2", "https://copia.net/nota", texto),
    ]})
    assert len(resultado["groups"]) == 1
    assert resultado["groups"][0]["representative"] == "C1"
    assert resultado["groups"][0]["duplicates"] == ["C2"]
    assert resultado["elapsed_ms"] >= 0


def test_notas_locales_no_se_agrupan_por_el_nombre_del_vault():
    resultado = organizar_fuentes({"sources": [
        fuente("C1", "vault://personal/nota-a.md", "Primera nota breve de lectura.", "vault"),
        fuente("C2", "vault://personal/nota-b.md", "Otro registro de pruebas locales.", "vault"),
    ]})
    assert len(resultado["groups"]) == 2


@pytest.mark.parametrize("sources", [[], [{}], [fuente("C1", "javascript:alert(1)", "Texto")],
    [fuente("C1", "https://a.org", "Texto"), fuente("C1", "https://b.org", "Otro")]])
def test_entrada_invalida_se_rechaza(sources):
    with pytest.raises(ValueError):
        organizar_fuentes({"sources": sources})


@pytest.fixture()
def servidor():
    instancia = crear_servidor(0)
    hilo = threading.Thread(target=instancia.serve_forever, daemon=True)
    hilo.start()
    yield f"http://127.0.0.1:{instancia.server_port}"
    instancia.shutdown()
    instancia.server_close()
    hilo.join(timeout=2)


def test_sirve_frontend_y_no_expone_el_directorio_del_proyecto(servidor):
    with urlopen(servidor) as respuesta:
        assert respuesta.status == 200
        assert "investigador" in respuesta.read().decode("utf-8")
        assert respuesta.headers["X-Content-Type-Options"] == "nosniff"
    with pytest.raises(HTTPError) as error:
        urlopen(f"{servidor}/../../README.md")
    assert error.value.code == 404


def test_api_rechaza_peticion_desde_otro_sitio(servidor):
    peticion = Request(f"{servidor}/api/independencia", data=b"{}",
                       headers={"Origin": "https://otro-sitio.example", "Content-Type": "application/json"})
    with pytest.raises(HTTPError) as error:
        urlopen(peticion)
    assert error.value.code == 403


def test_api_devuelve_agrupacion_real(servidor):
    cuerpo = json.dumps({"sources": [fuente("C1", "https://a.org", "Fragmento manual.")]}).encode()
    peticion = Request(f"{servidor}/api/independencia", data=cuerpo,
                       headers={"Origin": servidor, "Content-Type": "application/json"})
    with urlopen(peticion) as respuesta:
        resultado = json.load(respuesta)
    assert resultado["groups"][0]["representative"] == "C1"


def test_api_rechaza_json_que_no_es_objeto(servidor):
    peticion = Request(f"{servidor}/api/independencia", data=b"[]",
                       headers={"Content-Type": "application/json"})
    with pytest.raises(HTTPError) as error:
        urlopen(peticion)
    assert error.value.code == 400
