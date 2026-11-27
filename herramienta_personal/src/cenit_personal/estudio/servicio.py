"""Casos de uso del estudio. Cada escritura va a la base y se sincroniza al Markdown en el mismo
paso (*write-through*); cada lectura sincroniza antes para ver lo editado en Obsidian."""
from __future__ import annotations

from datetime import date, datetime

from ..nucleo.boveda import Boveda
from ..nucleo.boveda import markdown as md
from ..nucleo.errores import Invalido, NoEncontrado
from ..nucleo.sync import MotorSync
from .repositorios import PLAN, RepoLista, RepoSesiones, clave_texto

NOTAS = "03-Recursos/aprendizaje/notas-estudio"
TIPOS = ("avanzar", "consumir")


def _limpio(texto: str, maximo: int = 200) -> str:
    t = " ".join((texto or "").split())
    if not t:
        raise Invalido("Texto vacío.")
    if len(t) > maximo:
        raise Invalido(f"Texto demasiado largo (máximo {maximo}).")
    return t


class ServicioEstudio:
    def __init__(self, listas: dict[str, RepoLista], sesiones: RepoSesiones, sync: MotorSync, boveda: Boveda) -> None:
        self.listas, self.sesiones, self.sync, self.boveda = listas, sesiones, sync, boveda

    def _sincronizar(self) -> list[dict]:
        informes = [self.sync.sincronizar(e)[0] for e in (*self.listas, self.sesiones.entidad)]
        return [i.como_dict() for i in informes if i.conflictos]

    def leer(self) -> dict:
        conflictos = self._sincronizar()
        hoy = self.sesiones.del_dia(date.today().isoformat())
        return {
            **{nombre: repo.items() for nombre, repo in self.listas.items()},
            "hoy": {"min": sum(s["minutos"] for s in hoy),
                    "avanzar": sum(s["minutos"] for s in hoy if s["tipo"] == "avanzar"),
                    "consumir": sum(s["minutos"] for s in hoy if s["tipo"] == "consumir"),
                    "sesiones": hoy},
            "por_curso": self.sesiones.minutos_por_curso(),
            "conflictos": conflictos,
        }

    def _lista(self, nombre: str) -> RepoLista:
        if nombre not in self.listas:
            raise Invalido("Lista inválida.")
        return self.listas[nombre]

    def agregar(self, lista: str, texto: str) -> dict:
        repo = self._lista(lista)
        texto = _limpio(texto)
        self.sync.sincronizar(repo.entidad)
        actuales = repo.leer_db()
        clave, n = clave_texto(texto), 2
        while clave in actuales:
            clave, n = f"{clave_texto(texto)}-{n}", n + 1
        orden = max((r["orden"] for r in actuales.values()), default=-1) + 1
        repo.escribir_db({clave: {"texto": texto, "hecho": False, "orden": orden}})
        self.sync.sincronizar(repo.entidad)
        return self.leer()

    def marcar(self, lista: str, i: int, hecho: bool) -> dict:
        repo = self._lista(lista)
        self.sync.sincronizar(repo.entidad)
        items = repo.items()
        if not 0 <= i < len(items):
            raise NoEncontrado("Índice fuera de rango.")
        clave = items[i]["clave"]
        r = repo.leer_db()[clave]
        repo.escribir_db({clave: {**r, "hecho": hecho}})
        self.sync.sincronizar(repo.entidad)
        return self.leer()

    def registrar_sesion(self, minutos: int, curso: str, tarea: str, tipo: str, ahora: datetime | None = None) -> dict:
        if not 1 <= int(minutos) <= 600:
            raise Invalido("Minutos fuera de rango (1-600).")
        if tipo not in TIPOS:
            raise Invalido("Tipo inválido.")
        ahora = ahora or datetime.now()
        r = {"fecha": ahora.date().isoformat(), "hora": f"{ahora:%H:%M}", "minutos": int(minutos), "tipo": tipo,
             "curso": " ".join((curso or "Sin curso").split())[:120].replace("—", "-") or "Sin curso",
             "tarea": " ".join((tarea or "").split())[:160].replace("(", "[").replace(")", "]")}
        self.sync.sincronizar(self.sesiones.entidad)
        self.sesiones.escribir_db({self.sesiones.clave(r): r})
        self.sync.sincronizar(self.sesiones.entidad)
        return {"ruta": self.sesiones.diario.rel(r["fecha"]), **self.leer()}

    def guardar_nota(self, titulo: str, curso: str, contenido: str) -> str:
        """Nota de profundización nueva (nunca sobrescribe), enlazada desde el plan."""
        titulo = _limpio(titulo, 120)
        curso = " ".join((curso or "").split())[:120]
        contenido = (contenido or "").strip()
        if not contenido:
            raise Invalido("Contenido vacío.")
        if len(contenido) > 60_000:
            raise Invalido("Contenido demasiado largo.")
        hoy = date.today().isoformat()
        rel = self.boveda.crear_sin_pisar(
            f"{NOTAS}/{hoy}-{clave_texto(titulo)[:60]}.md",
            f"---\ntipo: nota-estudio\nfecha: {hoy}\ncurso: {curso or 'sin curso'}\n"
            f"fuente: Gemini Notebook (pegado en CENIT)\n---\n\n# {titulo}\n\n"
            f"> Profundización guardada desde CENIT el {hoy}. Plan: [[plan-estudio]] · Ruta: [[roadmap-platzi]]."
            f"{' Curso: ' + curso + '.' if curso else ''}\n\n{contenido}\n")
        # Enlazarla desde el plan: una nota sin enlaces entrantes es una huérfana del grafo.
        if self.boveda.existe(PLAN):
            texto = self.boveda.leer(PLAN)
            lineas = md.lineas_de_seccion(texto, "## Notas de estudio")
            while lineas and not lineas[-1].strip():
                lineas.pop()
            while lineas and not lineas[0].strip():
                lineas.pop(0)
            nombre = rel.rsplit("/", 1)[-1][:-3]
            lineas.append(f"- [[{nombre}]] — {curso or 'sin curso'} ({hoy})")
            self.boveda.escribir(PLAN, md.reemplazar_seccion(texto, "## Notas de estudio", lineas))
        return rel
