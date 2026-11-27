"""Endpoints de la agenda."""
from __future__ import annotations

from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from fastapi import Path as P
from pydantic import BaseModel, Field

from ..contenedor import Contenedor
from ..web import contenedor

router = APIRouter(prefix="/agenda", tags=["agenda"])
C = Annotated[Contenedor, Depends(contenedor)]


class PeticionEvento(BaseModel):
    fecha: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    titulo: str = Field(..., min_length=1, max_length=200)
    inicio: str = Field("", pattern=r"^$|^\d{2}:\d{2}$")
    fin: str = Field("", pattern=r"^$|^\d{2}:\d{2}$")
    pilar: Literal["", "creacion", "vitalidad", "conexion", "sabiduria"] = ""
    recordar_min: int | None = Field(None, ge=0, le=10_080)
    en_google: bool = False


@router.get("/dia")
def dia(c: C, fecha: date | None = None) -> dict:
    return c.agenda.dia(fecha)


@router.get("/semana")
def semana(c: C, desde: date | None = None) -> list[dict]:
    return c.agenda.semana(desde)


@router.get("/proximos")
def proximos(c: C, minutos: Annotated[int, Query(ge=1, le=1440)] = 60) -> list[dict]:
    return c.agenda.proximos(minutos)


@router.get("/linea")
def linea(c: C, fecha: date | None = None) -> dict:
    return c.agenda.linea_tiempo(fecha or date.today())


@router.post("/eventos")
def crear(p: PeticionEvento, c: C) -> dict:
    return c.agenda.crear(p.fecha, p.titulo, p.inicio, p.fin, p.pilar, p.recordar_min, p.en_google)


@router.delete("/eventos/{clave}")
def borrar(clave: Annotated[str, P(pattern=r"^ev-[0-9a-f]{8}$")], c: C) -> dict:
    c.agenda.borrar(clave)
    return {"borrado": clave}


@router.get("/google")
def google(c: C) -> dict:
    return c.calendario.estado()


@router.post("/google/conectar")
def google_conectar(c: C) -> dict:
    """Abre el navegador para que Moshe autorice su cuenta personal. CENIT no ve su contraseña."""
    return c.calendario.conectar()


@router.post("/google/traer")
def google_traer(c: C, dias: Annotated[int, Query(ge=1, le=90)] = 14) -> dict:
    return c.agenda.traer_google(dias)
