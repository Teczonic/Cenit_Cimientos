"""Endpoints del tablero y de la sincronización (conflictos)."""
from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from fastapi import Path as P
from pydantic import BaseModel, Field

from ..contenedor import Contenedor
from ..web import contenedor

router = APIRouter(tags=["tablero", "sync"])
C = Annotated[Contenedor, Depends(contenedor)]


class PeticionFrente(BaseModel):
    estado: Literal["activo", "mantenimiento", "espera", "archivado"] | None = None
    siguiente_accion: str | None = Field(None, min_length=1, max_length=300)


class PeticionResolver(BaseModel):
    ganador: Literal["md", "db"]


@router.get("/tablero")
def tablero(c: C) -> dict:
    return c.tablero.tablero()


@router.patch("/tablero/frentes/{clave}")
def frente(clave: Annotated[str, P(pattern=r"^[\w.-]{1,80}$")], p: PeticionFrente, c: C) -> dict:
    return c.tablero.cambiar_frente(clave, p.estado, p.siguiente_accion)


@router.post("/sync")
def sincronizar(c: C) -> list[dict]:
    return [i.como_dict() for i in c.sync.sincronizar()]


@router.get("/sync/conflictos")
def conflictos(c: C) -> list[dict]:
    return c.sync.conflictos()


@router.post("/sync/conflictos/{id_conflicto}")
def resolver(id_conflicto: int, p: PeticionResolver, c: C) -> dict:
    c.sync.resolver(id_conflicto, p.ganador)
    c.tablero.cache.invalidar()
    return {"resuelto": id_conflicto, "ganador": p.ganador}


@router.get("/indice/huerfanas")
def huerfanas(c: C) -> list[str]:
    c.indice.actualizar()
    return c.indice.huerfanas()
