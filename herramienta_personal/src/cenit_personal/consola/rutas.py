"""Endpoints de la consola: estado, chat (streaming), Console (NDJSON), diario y herramientas."""
from __future__ import annotations

import json
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from fastapi import Path as P
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from .. import NOMBRE
from ..contenedor import Contenedor
from ..web import ID_PROMPT, IdFrag, contenedor

router = APIRouter(tags=["consola"])
Permiso = Literal["editar", "crear", "borrar", "comandos", "xertify", "descargas"]
UUID = r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"
C = Annotated[Contenedor, Depends(contenedor)]


class Mensaje(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(..., max_length=12_000)


class PeticionChat(BaseModel):
    mensajes: list[Mensaje] = Field(..., min_length=1, max_length=40)
    energia: Literal["", "alta", "media", "baja"] = ""
    xertify: bool = False
    prompt: str | None = Field(None, pattern=ID_PROMPT)        # 📊 prompt aceptado en la Lupa
    excluir: list[IdFrag] = Field([], max_length=500)
    desbloquear: list[IdFrag] = Field([], max_length=100)
    hilo: str | None = Field(None, pattern=ID_PROMPT)          # conversación guardada a continuar


class PeticionConsola(BaseModel):
    texto: str = Field(..., min_length=1, max_length=8_000)
    modo: Literal["plan", "accept-edits", "total"] = "plan"
    conversacion: str | None = Field(None, pattern=UUID)       # sesión de agy (su memoria)
    permisos: dict[Permiso, bool] = {}
    prompt: str | None = Field(None, pattern=ID_PROMPT)
    excluir: list[IdFrag] = Field([], max_length=500)
    desbloquear: list[IdFrag] = Field([], max_length=100)
    hilo: str | None = Field(None, pattern=ID_PROMPT)          # conversación guardada en CENIT


class MensajeGuardado(BaseModel):
    rol: Literal["user", "assistant"]
    contenido: str = Field(..., min_length=1, max_length=200_000)
    fuentes: list[dict] = Field([], max_length=20)


class PeticionImportar(BaseModel):
    tipo: Literal["chat", "consola"] = "chat"
    mensajes: list[MensajeGuardado] = Field(..., min_length=1, max_length=400)


class PeticionRevertir(BaseModel):
    punto: str = Field(..., pattern=ID_PROMPT)
    rutas: list[str] = Field(..., min_length=1, max_length=200)


class PeticionDiario(BaseModel):
    texto: str = Field(..., min_length=1, max_length=8_000)


class PeticionRun(BaseModel):
    id: str = Field(..., min_length=1, max_length=40, pattern=r"^[a-z][a-z0-9_-]*$")


@router.get("/estado")
def estado(c: C) -> dict:
    modelo = c.chat.modelo()
    return {"agente": NOMBRE, "motor": modelo.nombre, "listo": c.chat.listo, "consola": c.consola.disponible,
            "cuotas": c.cuotas.estado(), "tablero": c.tablero.tablero(), "decisor": c.decisores.laya.estado_publico(),
            "conflictos": len(c.sync.conflictos()), "google": c.calendario.estado()}


@router.post("/chat")
def chat(p: PeticionChat, c: C) -> StreamingResponse:
    """Streaming de texto plano. Fuentes y motor en cabeceras (JSON ASCII) para no ensuciar el cuerpo."""
    mensajes = [m.model_dump() for m in p.mensajes]
    modelo, fuentes, flujo = c.chat.conversar(mensajes, p.energia, p.xertify, p.prompt, p.excluir, p.desbloquear)
    pregunta = next((m["content"] for m in reversed(mensajes) if m["role"] == "user"), "")
    hilo, flujo = c.grabadora.chat(p.hilo, pregunta, flujo, fuentes)   # se guarda mientras se transmite
    cabeceras = {"X-Cenit-Motor": json.dumps(modelo.nombre),
                 "X-Cenit-Fuentes": json.dumps([{"nombre": f["nombre"], "ruta": f["ruta"]} for f in fuentes]),
                 "X-Cenit-Conversacion": hilo, "Cache-Control": "no-store"}
    return StreamingResponse(flujo, media_type="text/plain; charset=utf-8", headers=cabeceras)


@router.post("/consola")
def consola(p: PeticionConsola, c: C) -> StreamingResponse:
    """Antigravity directo. NDJSON: un evento por línea (hilo, texto, herramienta, punto, cambios, fin)."""
    eventos = c.consola.ejecutar(p.texto, p.modo, p.conversacion, dict(p.permisos), p.prompt, p.excluir, p.desbloquear)
    eventos = c.grabadora.consola(p.hilo, p.texto, eventos)
    return StreamingResponse((json.dumps(e, ensure_ascii=False) + "\n" for e in eventos),
                             media_type="application/x-ndjson", headers={"Cache-Control": "no-store"})


# ------------------------------------------------------------------ conversaciones guardadas
@router.get("/conversaciones")
def conversaciones(c: C, tipo: Literal["chat", "consola"] | None = None,
                   q: Annotated[str, Query(max_length=100)] = "") -> list[dict]:
    """Lista para el Historial: las más recientes primero; `q` busca en títulos y mensajes."""
    return c.conversaciones.listar(tipo, q)


@router.get("/conversaciones/{cid}")
def conversacion(cid: Annotated[str, P(pattern=ID_PROMPT)], c: C) -> dict:
    return c.conversaciones.obtener(cid)


@router.delete("/conversaciones/{cid}")
def borrar_conversacion(cid: Annotated[str, P(pattern=ID_PROMPT)], c: C) -> dict:
    c.conversaciones.borrar(cid)
    return {"borrada": cid}


@router.post("/conversaciones")
def importar_conversacion(p: PeticionImportar, c: C) -> dict:
    """Guarda de una vez una conversación que vivía solo en el navegador (migración del localStorage)."""
    return {"id": c.conversaciones.importar(p.tipo, [m.model_dump() for m in p.mensajes])}


@router.post("/consola/revertir")
def revertir(p: PeticionRevertir, c: C) -> dict:
    return {"revertidos": c.consola.revertir(p.punto, p.rutas)}


@router.post("/diario")
def diario(p: PeticionDiario, c: C) -> dict:
    """Solo cuando Moshe pulsa «Aplicar al diario» (human-in-the-loop)."""
    return {"ruta": c.diario.aplicar(p.texto)}


@router.get("/herramientas")
def herramientas(c: C) -> list[dict]:
    return c.herramientas.listar()


@router.post("/herramientas/ejecutar")
def ejecutar(p: PeticionRun, c: C) -> dict:
    r = c.herramientas.ejecutar(p.id)
    return {"id": r.id, "titulo": r.titulo, "salida": r.salida, "fallo": r.fallo, "segundos": r.segundos}
