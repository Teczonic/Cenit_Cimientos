import pytest
import requests

from domain.http_errors import (
    HTTP_STATUSES,
    extract_http_codes,
    family_for,
    response_example,
    search_http_statuses,
)
from ui.ollama_client import OllamaClient, OllamaError


def test_catalogo_contiene_los_22_codigos_del_glosario():
    assert len(HTTP_STATUSES) == 22
    assert min(HTTP_STATUSES) == 100
    assert max(HTTP_STATUSES) == 504


def test_busca_codigo_dentro_de_log():
    results = search_http_statuses("requests.exceptions.HTTPError: 404 Client Error")
    assert [item.code for item in results] == [404]


def test_busca_por_descripcion_en_espanol():
    results = search_http_statuses("mi token expirado no autentica")
    assert results[0].code == 401


def test_familia_para_codigo_no_incluido_en_glosario():
    assert family_for(418)[0] == "Error del cliente"
    assert family_for(999) is None


def test_codigo_explicito_desconocido_no_se_confunde_con_otro_error():
    assert extract_http_codes("HTTPError: 418 Client Error") == [418]
    assert search_http_statuses("HTTPError: 418 Client Error") == []


def test_respuesta_de_error_incluye_status_y_json():
    example = response_example(HTTP_STATUSES[422])
    assert example.startswith("HTTP/1.1 422 Unprocessable Entity")
    assert '"status": 422' in example
    assert "Content-Type: application/json" in example


def test_204_no_inventa_cuerpo_de_respuesta():
    assert response_example(HTTP_STATUSES[204]) == "HTTP/1.1 204 No Content"


class FakeResponse:
    def __init__(self, payload, status_error=None):
        self.payload = payload
        self.status_error = status_error

    def raise_for_status(self):
        if self.status_error:
            raise self.status_error

    def json(self):
        return self.payload


def test_ollama_lista_solo_modelos_de_conversacion(monkeypatch):
    payload = {"models": [
        {"name": "llama3.1:latest", "capabilities": ["completion", "tools"]},
        {"name": "nomic-embed-text:latest", "capabilities": ["embedding"]},
    ]}
    monkeypatch.setattr(requests, "get", lambda *args, **kwargs: FakeResponse(payload))
    assert OllamaClient().list_models() == ["llama3.1:latest"]


def test_ollama_envia_chat_no_streaming_y_devuelve_contenido(monkeypatch):
    captured = {}

    def fake_post(url, json, timeout):
        captured.update(url=url, json=json, timeout=timeout)
        return FakeResponse({"message": {"role": "assistant", "content": "Diagnóstico"}})

    monkeypatch.setattr(requests, "post", fake_post)
    result = OllamaClient(base_url="http://localhost:11434/").analyze(
        HTTP_STATUSES[500], "trace id abc", "llama3.1:latest"
    )
    assert result == "Diagnóstico"
    assert captured["url"] == "http://localhost:11434/api/chat"
    assert captured["json"]["stream"] is False
    assert captured["json"]["messages"][0]["role"] == "system"


def test_ollama_reporta_conexion_fallida(monkeypatch):
    def fail(*args, **kwargs):
        raise requests.ConnectionError("refused")

    monkeypatch.setattr(requests, "get", fail)
    with pytest.raises(OllamaError, match="No fue posible conectar"):
        OllamaClient().list_models()
