"""Endpoints de análisis: Lupa del prompt (armar, analizar, corregir), Log por secciones y calibración."""
from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from ..consola.rutas import Mensaje, Permiso
from ..contenedor import Contenedor
from ..web import ID_PROMPT, ID_FRAG, IdFrag, contenedor
from .calibracion import MIN_CALIBRAR
from .log import SECCIONES

router = APIRouter(prefix="/analisis", tags=["analisis"])
C = Annotated[Contenedor, Depends(contenedor)]
Seccion = Literal["Top 3 de hoy", "Enviado / terminado", "Victorias", "Fricciones", "Notas e ideas"]
assert set(Seccion.__args__) == set(SECCIONES)  # una sola fuente: si cambia SECCIONES, falla al importar


class PeticionArmar(BaseModel):
    mensajes: list[Mensaje] = Field(..., min_length=1, max_length=40)
    energia: Literal["", "alta", "media", "baja"] = ""
    xertify: bool = False


class PeticionArmarConsola(BaseModel):
    texto: str = Field(..., min_length=1, max_length=8_000)
    modo: Literal["plan", "accept-edits", "total"] = "plan"
    permisos: dict[Permiso, bool] = {}


class PeticionAnalizar(BaseModel):
    prompt: str = Field(..., pattern=ID_PROMPT)
    nivel: Literal["parrafo", "linea", "palabra"] = "parrafo"
    padre: str | None = Field(None, pattern=ID_FRAG)
    excluir: list[IdFrag] = Field([], max_length=500)


class PeticionCorregir(BaseModel):
    prompt: str = Field(..., pattern=ID_PROMPT)
    id: str = Field(..., pattern=ID_FRAG)
    motor: Literal["reglas", "laya"]
    crudo: float = Field(..., ge=0, le=1)
    p: float = Field(..., ge=0, le=1)


class PeticionLog(BaseModel):
    texto: str = Field(..., min_length=1, max_length=8_000)


class FilaLog(BaseModel):
    frase: str = Field(..., min_length=1, max_length=1_000)
    propuesta: Seccion
    seccion: Seccion
    p: float = Field(0.0, ge=0, le=1)


class PeticionConfirmarLog(BaseModel):
    motor: Literal["reglas", "laya"]
    filas: list[FilaLog] = Field(..., min_length=1, max_length=60)


@router.post("/prompt/armar")
def armar(p: PeticionArmar, c: C) -> dict:
    """Arma el prompt del chat tal cual se enviaría, lo guarda y devuelve su árbol. No envía nada."""
    modelo, ultimo, bloques, fuentes = c.chat.bloques([m.model_dump() for m in p.mensajes], p.energia, p.xertify)
    return {**c.lupa.armar(ultimo, bloques, {"fuentes": fuentes, "destino": "chat"}),
            "motor_chat": modelo.nombre, "decisor": c.decisores.laya.estado_publico()}


@router.post("/prompt/armar-consola")
def armar_consola(p: PeticionArmarConsola, c: C) -> dict:
    bloques, politica = c.consola.bloques(p.texto, p.modo, dict(p.permisos))
    return {**c.lupa.armar(p.texto, bloques, {"destino": "consola", "modo": p.modo, "permisos": politica.permisos or {}}),
            "motor_chat": "Antigravity (Console)", "decisor": c.decisores.laya.estado_publico()}


@router.post("/prompt/analizar")
def analizar(p: PeticionAnalizar, c: C) -> dict:
    """Puntúa el nivel abierto. Con Laya lo enciende si hace falta (puede tardar)."""
    return {**c.lupa.analizar(p.prompt, p.nivel, p.padre), "ahorro": c.lupa.ahorro(p.prompt, p.excluir),
            "decisor": c.decisores.laya.estado_publico(), "min_calibrar": MIN_CALIBRAR}


@router.post("/prompt/corregir")
def corregir(p: PeticionCorregir, c: C) -> dict:
    """Clic derecho de Moshe: su peso real para un fragmento (un ejemplo de calibración)."""
    return c.lupa.corregir(p.prompt, p.id, p.motor, p.crudo, p.p)


class PeticionMotor(BaseModel):
    motor: Literal["auto", "reglas", "laya"]


@router.get("/motor")
def motor(c: C) -> dict:
    """Qué motor usa cada tarea ahora (auto = el mejor medido: hoy Reglas)."""
    return c.decisores.estado()


@router.put("/motor")
def cambiar_motor(p: PeticionMotor, c: C) -> dict:
    """Cambia el motor desde la interfaz. Laya arranca al primer análisis (~22 s, ~1,6 GB de RAM)."""
    return c.decisores.cambiar(p.motor)


@router.get("/laya")
def laya(c: C) -> dict:
    return c.decisores.laya.estado_publico()


@router.get("/calibracion/{motor}")
def calibracion(motor: Literal["reglas", "laya"], c: C) -> dict:
    return c.calibracion.informe(motor)


@router.post("/log")
def log(p: PeticionLog, c: C) -> dict:
    """Propone la sección de cada frase. No escribe nada."""
    return c.log.clasificar(p.texto)


@router.post("/log/confirmar")
def log_confirmar(p: PeticionConfirmarLog, c: C) -> dict:
    """Moshe confirmó o corrigió: se guardan los ejemplos y vuelve el texto por secciones.
    La interfaz lo aplica después con /diario (sigue siendo su clic)."""
    return c.log.confirmar(p.motor, [f.model_dump() for f in p.filas])
