"""Jerarquía de errores de dominio. `app.py` los traduce a HTTP en UN solo lugar.

Los servicios lanzan errores de dominio; nunca conocen FastAPI ni los códigos HTTP directamente
(Dependency Inversion: la capa web depende del dominio, no al revés).
"""
from __future__ import annotations


class ErrorDominio(Exception):
    codigo = 400
    tipo = "error"

    def __init__(self, detalle: str) -> None:
        super().__init__(detalle)
        self.detalle = detalle


class Invalido(ErrorDominio):
    codigo, tipo = 422, "invalido"


class NoEncontrado(ErrorDominio):
    codigo, tipo = 404, "no_encontrado"


class Conflicto(ErrorDominio):
    codigo, tipo = 409, "conflicto"


class Expirado(ErrorDominio):
    codigo, tipo = 410, "expirado"


class NoDisponible(ErrorDominio):
    codigo, tipo = 503, "no_disponible"
