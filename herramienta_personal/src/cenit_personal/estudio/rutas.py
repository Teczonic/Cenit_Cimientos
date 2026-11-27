"""Endpoints del estudio."""
from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from fastapi import Path as P
from pydantic import BaseModel, Field

from ..contenedor import Contenedor
from ..web import contenedor

router = APIRouter(prefix="/estudio", tags=["estudio"])
C = Annotated[Contenedor, Depends(contenedor)]
Lista = Literal["cursos", "tareas"]


class PeticionAgregar(BaseModel):
    texto: str = Field(..., min_length=1, max_length=200)


class PeticionMarcar(BaseModel):
    hecho: bool


class PeticionSesion(BaseModel):
    minutos: int = Field(..., ge=1, le=600)
    curso: str = Field("", max_length=200)
    tarea: str = Field("", max_length=200)
    tipo: Literal["avanzar", "consumir"]


class PeticionNota(BaseModel):
    titulo: str = Field(..., min_length=1, max_length=120)
    curso: str = Field("", max_length=200)
    contenido: str = Field(..., min_length=1, max_length=60_000)


@router.get("")
def leer(c: C) -> dict:
    return c.estudio.leer()


@router.post("/{lista}")
def agregar(lista: Lista, p: PeticionAgregar, c: C) -> dict:
    return c.estudio.agregar(lista, p.texto)


@router.patch("/{lista}/{i}")
def marcar(lista: Lista, i: Annotated[int, P(ge=0, le=500)], p: PeticionMarcar, c: C) -> dict:
    return c.estudio.marcar(lista, i, p.hecho)


@router.post("/sesiones/nueva")
def sesion(p: PeticionSesion, c: C) -> dict:
    return c.estudio.registrar_sesion(p.minutos, p.curso, p.tarea, p.tipo)


@router.post("/notas/nueva")
def nota(p: PeticionNota, c: C) -> dict:
    return {"ruta": c.estudio.guardar_nota(p.titulo, p.curso, p.contenido)}
