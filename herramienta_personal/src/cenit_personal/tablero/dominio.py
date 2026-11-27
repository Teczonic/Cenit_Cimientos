"""Entidades del tablero. Misma regla que build-inicio.ps1: el campo `pilar` manda; si falta, se
deduce del área."""
from __future__ import annotations

from dataclasses import dataclass

PILARES = {
    "creacion": "Creación e Ingeniería",
    "vitalidad": "Vitalidad y Salud",
    "conexion": "Conexión y Experiencias",
    "sabiduria": "Expansión y Sabiduría",
}
AREA_A_PILAR = {
    "ingenieria-software": "creacion",
    "trabajo-xertify": "creacion",
    "salud-y-habitos": "vitalidad",
    "conexion-experiencias": "conexion",
    "aprendizaje": "sabiduria",
}
POR_DEFECTO = {
    "creacion": "Elegir la herramienta interna del trimestre y pasarla por Riesgo de ruta",
    "vitalidad": "Una sesión de ejercicio corta o una caminata",
    "conexion": "Proponer el café en familia o buscar un evento de tecnología",
    "sabiduria": "10 minutos en el Jardín o la plantilla ACT si hay bloqueo",
}
ESTADOS = ("activo", "mantenimiento", "espera", "archivado")
LIMITE_WIP = 3


@dataclass(frozen=True, slots=True)
class Frente:
    clave: str              # carpeta del proyecto
    estado: str
    area: str
    pilar: str
    siguiente_accion: str

    @property
    def laboral(self) -> bool:
        return self.area == "trabajo-xertify"

    @property
    def pilar_efectivo(self) -> str:
        return self.pilar or AREA_A_PILAR.get(self.area, "creacion")
