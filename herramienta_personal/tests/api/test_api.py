"""La API completa con TestClient: contratos, validación y errores uniformes."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from cenit_personal.agenda.calendario import SinCalendario
from cenit_personal.app import create_app
from cenit_personal.contenedor import construir

V = "/api/v1"


@pytest.fixture
def api(ajustes, db):
    c = construir(ajustes, db=db, calendario=SinCalendario())
    with TestClient(create_app(c), base_url="http://127.0.0.1") as cliente:
        yield cliente


def test_estado_y_host_ajeno(api):
    r = api.get(f"{V}/estado")
    assert r.status_code == 200 and r.json()["agente"] == "CENIT" and r.json()["consola"] is False
    assert api.get(f"{V}/estado", headers={"host": "evil.com"}).status_code == 400


def test_pagina_y_openapi(api):
    assert api.get("/openapi.json").status_code == 200


def test_chat_streaming(api):
    r = api.post(f"{V}/chat", json={"mensajes": [{"role": "user", "content": "hola"}]})
    assert r.status_code == 200 and "tablero" in r.text and r.headers["x-cenit-motor"] == '"sin modelo"'


def test_validaciones_422(api):
    assert api.post(f"{V}/chat", json={"mensajes": []}).status_code == 422
    assert api.post(f"{V}/chat", json={"mensajes": [{"role": "x", "content": "a"}]}).status_code == 422
    assert api.post(f"{V}/consola", json={"texto": "x", "modo": "auto"}).status_code == 422
    assert api.post(f"{V}/consola", json={"texto": "x", "permisos": {"root": True}}).status_code == 422
    assert api.post(f"{V}/analisis/prompt/analizar", json={"prompt": "zz"}).status_code == 422
    assert api.post(f"{V}/herramientas/ejecutar", json={"id": "rm -rf"}).status_code == 422
    assert api.patch(f"{V}/estudio/cursos/999", json={"hecho": True}).status_code == 422


def test_errores_de_dominio_uniformes(api):
    r = api.post(f"{V}/consola", json={"texto": "hola"})
    assert r.status_code == 503 and r.json()["error"] == "no_disponible"          # agy no instalado
    r = api.post(f"{V}/analisis/prompt/analizar", json={"prompt": "0" * 32})
    assert r.status_code == 410 and r.json()["error"] == "expirado"
    assert api.post(f"{V}/herramientas/ejecutar", json={"id": "nada"}).status_code == 404
    assert api.patch(f"{V}/estudio/cursos/50", json={"hecho": True}).status_code == 404
    assert api.post(f"{V}/sync/conflictos/77", json={"ganador": "md"}).status_code == 404
    assert api.post(f"{V}/consola/revertir", json={"punto": "a" * 32, "rutas": ["x"]}).status_code == 410


def test_flujo_lupa_y_chat_con_exclusiones(api):
    a = api.post(f"{V}/analisis/prompt/armar", json={"mensajes": [{"role": "user", "content": "¿Qué estudio hoy en la ventana de oro?"}]}).json()
    assert a["calidad"]["porcentaje"] >= 25 and a["arbol"][0]["nombre"] == "INTERFAZ"
    r = api.post(f"{V}/analisis/prompt/analizar", json={"prompt": a["prompt"], "excluir": ["4.0"]}).json()
    assert r["ahorro"]["despues"] < r["ahorro"]["antes"] and r["motor"] == "reglas"
    assert api.post(f"{V}/chat", json={"mensajes": [{"role": "user", "content": "x"}], "prompt": a["prompt"],
                                       "excluir": ["77.1"]}).status_code == 422
    assert api.post(f"{V}/chat", json={"mensajes": [{"role": "user", "content": "x"}], "prompt": a["prompt"],
                                       "excluir": ["4.0"]}).status_code == 200
    c = api.post(f"{V}/analisis/prompt/armar-consola", json={"texto": "hola", "modo": "total", "permisos": {"editar": True}}).json()
    assert api.post(f"{V}/chat", json={"mensajes": [{"role": "user", "content": "x"}], "prompt": c["prompt"]}).status_code == 422


def test_estudio_agenda_tablero_por_api(api):
    assert api.post(f"{V}/estudio/cursos", json={"texto": "Docker"}).status_code == 200
    e = api.patch(f"{V}/estudio/cursos/0", json={"hecho": True}).json()
    assert e["cursos"][0]["hecho"] is True
    assert api.post(f"{V}/estudio/sesiones/nueva", json={"minutos": 25, "curso": "Docker", "tipo": "avanzar"}).status_code == 200
    ev = api.post(f"{V}/agenda/eventos", json={"fecha": "2026-12-01", "titulo": "Café en familia", "inicio": "17:00",
                                                "pilar": "conexion", "recordar_min": 30}).json()
    assert ev["eventos"][0]["titulo"] == "Café en familia"
    assert api.post(f"{V}/agenda/eventos", json={"fecha": "2026-12-01", "titulo": "x", "inicio": "25:00"}).status_code == 422
    assert api.delete(f"{V}/agenda/eventos/{ev['clave']}").status_code == 200
    assert api.delete(f"{V}/agenda/eventos/ev-00000000").status_code == 404
    assert api.get(f"{V}/agenda/dia", params={"fecha": "2026-11-23"}).json()["bloques"][0]["inicio"] == "06:30"
    assert api.get(f"{V}/agenda/google").json()["conectado"] is False
    assert api.patch(f"{V}/tablero/frentes/jardin", json={"estado": "espera"}).json()["en_espera"] == ["jardin"]
    assert api.post(f"{V}/sync").status_code == 200


def test_log_por_api(api):
    r = api.post(f"{V}/analisis/log", json={"texto": "- Terminé el informe"}).json()
    f = r["frases"][0]
    ok = api.post(f"{V}/analisis/log/confirmar", json={"motor": "reglas", "filas": [
        {"frase": f["frase"], "propuesta": f["seccion"], "seccion": "Victorias", "p": f["p"]}]}).json()
    assert ok["corregidas"] == 1 and "**Victorias**" in ok["texto"]


def test_conversaciones_por_api(api):
    r = api.post(f"{V}/chat", json={"mensajes": [{"role": "user", "content": "hola"}]})
    cid = r.headers["x-cenit-conversacion"]
    r2 = api.post(f"{V}/chat", json={"mensajes": [{"role": "user", "content": "hola"}, {"role": "assistant", "content": r.text},
                                                  {"role": "user", "content": "otra"}], "hilo": cid})
    assert r2.headers["x-cenit-conversacion"] == cid
    lista = api.get(f"{V}/conversaciones").json()
    assert lista[0]["id"] == cid and lista[0]["n"] == 4 and lista[0]["tipo"] == "chat"
    assert len(api.get(f"{V}/conversaciones/{cid}").json()["mensajes"]) == 4
    assert api.get(f"{V}/conversaciones/zz").status_code == 422
    assert api.get(f"{V}/conversaciones/{'0' * 32}").status_code == 404
    assert api.delete(f"{V}/conversaciones/{cid}").status_code == 200
    assert api.post(f"{V}/conversaciones", json={"mensajes": [{"rol": "user", "contenido": "importada"}]}).status_code == 200


def test_cambiar_motor_por_api(api, tmp_path):
    assert api.get(f"{V}/analisis/motor").json()["pedido"] == "reglas"           # el fixture fuerza reglas
    r = api.put(f"{V}/analisis/motor", json={"motor": "laya"})
    assert r.status_code == 503 and r.json()["error"] == "no_disponible"          # Laya no instalado en el test
    assert api.put(f"{V}/analisis/motor", json={"motor": "otro"}).status_code == 422
    e = api.put(f"{V}/analisis/motor", json={"motor": "auto"}).json()
    assert e["pedido"] == "auto" and e["relevancia"] == "reglas" and e["clasificar"] == "reglas"


def test_estaticos_siempre_revalidan(api):
    r = api.get("/static/js/main.js")
    assert r.status_code == 200 and r.headers["cache-control"] == "no-cache" and r.headers.get("etag")
    assert api.get("/static/js/main.js", headers={"if-none-match": r.headers["etag"]}).status_code == 304
    assert api.get("/").headers["cache-control"] == "no-cache"
