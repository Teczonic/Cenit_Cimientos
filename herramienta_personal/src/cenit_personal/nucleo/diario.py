"""RepoDiario: las notas diarias `05-Diario/AAAA-MM-DD.md`.

Lo comparten consola (Aplicar al diario), estudio (sesiones en `## Estudio`), análisis (Log por
secciones) y agenda (línea de tiempo). Antes la creación desde plantilla estaba copiada en dos
módulos.
"""
from __future__ import annotations

from datetime import date, datetime

from .boveda import Boveda
from .errores import Invalido

PLANTILLA = "03-Recursos/plantillas/diaria.md"
CARPETA = "05-Diario"


class RepoDiario:
    def __init__(self, boveda: Boveda) -> None:
        self.boveda = boveda

    @staticmethod
    def rel(fecha: date | str) -> str:
        return f"{CARPETA}/{fecha if isinstance(fecha, str) else fecha.isoformat()}.md"

    def asegurar(self, fecha: date | None = None) -> str:
        """Crea la nota del día desde la plantilla si no existe. Devuelve su ruta relativa."""
        fecha = fecha or date.today()
        rel = self.rel(fecha)
        if not self.boveda.existe(rel):
            base = (self.boveda.leer(PLANTILLA) if self.boveda.existe(PLANTILLA)
                    else f"# {fecha.isoformat()}\n")
            self.boveda.escribir(rel, base.replace("{{fecha}}", fecha.isoformat()))
        return rel

    def leer(self, fecha: date | str) -> str:
        return self.boveda.leer(self.rel(fecha))

    def escribir(self, fecha: date | str, texto: str) -> None:
        self.boveda.escribir(self.rel(fecha), texto)

    def agregar_nota(self, texto: str, autor: str = "CENIT") -> str:
        """Agrega una sección al final del diario de hoy. Nunca sobrescribe."""
        texto = texto.strip()
        if not texto:
            raise Invalido("Texto vacío.")
        rel = self.asegurar()
        actual = self.boveda.leer(rel)
        self.boveda.escribir(rel, actual.rstrip("\n") + f"\n\n## Nota de {autor} ({datetime.now():%H:%M})\n\n{texto}\n")
        return rel

    def fechas(self) -> list[str]:
        return sorted(p.stem for p in self.boveda.ruta(CARPETA).glob("20*.md")) if self.boveda.existe(CARPETA) else []

    def ultimo(self, chars: int) -> str:
        fechas = self.fechas()
        if not fechas:
            return ""
        return f"[{fechas[-1]}]\n" + self.leer(fechas[-1])[:chars]
