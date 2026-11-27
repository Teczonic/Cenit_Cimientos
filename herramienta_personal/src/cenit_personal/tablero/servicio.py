"""ServicioTablero: calcula los pilares, el WIP y las opciones del día. Con caché TTL porque la
interfaz lo pide cada 60 s y el chat lo mete en cada prompt."""
from __future__ import annotations

from ..nucleo.cache import CacheTTL
from ..nucleo.errores import Invalido
from ..nucleo.sync import MotorSync
from .dominio import ESTADOS, LIMITE_WIP, PILARES, POR_DEFECTO
from .repositorio import RepoFrentes


class ServicioTablero:
    def __init__(self, repo: RepoFrentes, sync: MotorSync, cache: CacheTTL) -> None:
        self.repo, self.sync, self.cache = repo, sync, cache

    def tablero(self) -> dict:
        return self.cache.obtener("tablero", self._calcular)

    def _calcular(self) -> dict:
        self.sync.sincronizar(self.repo.entidad)
        todos = self.repo.todos()
        activos = [f for f in todos if f.estado == "activo"]
        personales = [f for f in activos if not f.laboral]
        pilares = []
        for clave, nombre in PILARES.items():
            del_pilar = [f for f in activos if f.pilar_efectivo == clave]
            personal = next((f for f in personales if f.pilar_efectivo == clave), None)
            pilares.append({
                "id": clave, "nombre": nombre,
                "activos": [{"nombre": f.clave, "laboral": f.laboral, "accion": f.siguiente_accion} for f in del_pilar],
                "opcion": personal.siguiente_accion if personal else POR_DEFECTO[clave],
                "opcion_de": personal.clave if personal else None,
            })
        return {"pilares": pilares, "wip": len(personales), "limite": LIMITE_WIP,
                "en_espera": [f.clave for f in todos if f.estado == "espera"]}

    def en_texto(self) -> str:
        t = self.tablero()
        lineas = [f"WIP personal: {t['wip']} de {t['limite']}."]
        for p in t["pilares"]:
            nombres = ", ".join(a["nombre"] for a in p["activos"]) or "sin frentes activos"
            lineas.append(f"- {p['nombre']}: {nombres}. Opción sugerida: {p['opcion']}")
        if t["en_espera"]:
            lineas.append("En espera (estado sano): " + ", ".join(t["en_espera"]))
        return "\n".join(lineas)

    def cambiar_frente(self, clave: str, estado: str | None = None, siguiente_accion: str | None = None) -> dict:
        if estado and estado not in ESTADOS:
            raise Invalido(f"Estado inválido: {estado}")
        self.sync.sincronizar(self.repo.entidad)
        self.repo.actualizar(clave, **{k: v for k, v in {"estado": estado, "siguiente_accion": siguiente_accion}.items() if v})
        self.sync.sincronizar(self.repo.entidad)   # escribe el progress.md
        self.cache.invalidar("tablero")
        return self.tablero()
