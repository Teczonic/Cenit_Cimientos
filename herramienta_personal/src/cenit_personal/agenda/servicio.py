"""Casos de uso de la agenda: el día (bloques + eventos), recordatorios próximos, crear y borrar
eventos, traer Google Calendar y la línea de tiempo (diario + sesiones + eventos)."""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta

from ..nucleo.boveda import Boveda
from ..nucleo.boveda import markdown as md
from ..nucleo.diario import RepoDiario
from ..nucleo.errores import Invalido, NoEncontrado
from ..nucleo.sync import MotorSync
from ..estudio.repositorios import RepoSesiones
from .calendario import Calendario
from .repositorio import RepoEventos, nueva_clave
from .ritmo import bloques_de

_HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
PILARES = ("", "creacion", "vitalidad", "conexion", "sabiduria")
SECCIONES_LINEA = ("Top 3 de hoy", "Enviado / terminado", "Victorias", "Fricciones")


class ServicioAgenda:
    def __init__(self, boveda: Boveda, eventos: RepoEventos, sesiones: RepoSesiones, diario: RepoDiario,
                 sync: MotorSync, calendario: Calendario) -> None:
        self.boveda, self.eventos, self.sesiones, self.diario = boveda, eventos, sesiones, diario
        self.sync, self.calendario = sync, calendario

    def _ritmo(self, dia: date) -> list[dict]:
        agents = self.boveda.leer("AGENTS.md") if self.boveda.existe("AGENTS.md") else ""
        return [b.como_dict() for b in bloques_de(agents, dia)]

    def dia(self, fecha: date | None = None) -> dict:
        fecha = fecha or date.today()
        informe = self.sync.sincronizar(self.eventos.entidad)[0]
        return {"fecha": fecha.isoformat(), "bloques": self._ritmo(fecha),
                "eventos": self.eventos.del_dia(fecha.isoformat()),
                "conflictos": informe.conflictos, "google": self.calendario.estado()}

    def semana(self, desde: date | None = None) -> list[dict]:
        desde = desde or date.today()
        self.sync.sincronizar(self.eventos.entidad)
        eventos = self.eventos.rango(desde.isoformat(), (desde + timedelta(days=6)).isoformat())
        return [{"fecha": (desde + timedelta(days=i)).isoformat(),
                 "eventos": [e for e in eventos if e["fecha"] == (desde + timedelta(days=i)).isoformat()]}
                for i in range(7)]

    def crear(self, fecha: str, titulo: str, inicio: str = "", fin: str = "", pilar: str = "",
              recordar_min: int | None = None, en_google: bool = False) -> dict:
        try:
            date.fromisoformat(fecha)
        except ValueError as e:
            raise Invalido("Fecha inválida (AAAA-MM-DD).") from e
        for h in (inicio, fin):
            if h and not _HHMM.match(h):
                raise Invalido("Hora inválida (HH:MM).")
        if fin and not inicio:
            raise Invalido("Si hay hora de fin, falta la de inicio.")
        if inicio and fin and fin <= inicio:
            raise Invalido("La hora de fin debe ser posterior al inicio.")
        if pilar not in PILARES:
            raise Invalido("Pilar inválido.")
        titulo = " ".join((titulo or "").split()).replace("^", "").replace(" · ", " - ")[:200]
        if not titulo:
            raise Invalido("Falta el título.")
        clave = nueva_clave()
        self.sync.sincronizar(self.eventos.entidad)
        self.eventos.escribir_db({clave: {"fecha": fecha, "inicio": inicio, "fin": fin, "titulo": titulo,
                                          "pilar": pilar, "recordar_min": recordar_min}})
        self.sync.sincronizar(self.eventos.entidad)
        google_id = self.calendario.crear(fecha, inicio, fin, titulo) if en_google else None
        return {"clave": clave, "google_id": google_id, **self.dia(date.fromisoformat(fecha))}

    def borrar(self, clave: str) -> None:
        self.sync.sincronizar(self.eventos.entidad)
        if clave not in self.eventos.leer_db():
            raise NoEncontrado(f"No existe el evento {clave}.")
        self.eventos.escribir_db({clave: None})
        self.sync.sincronizar(self.eventos.entidad)

    def proximos(self, minutos: int = 60, ahora: datetime | None = None) -> list[dict]:
        """Recordatorios que vencen en la ventana [ahora, ahora + minutos]. La interfaz los consulta
        cada minuto y avisa con sonido + notificación (mismo mecanismo que la alarma de Estudio)."""
        ahora = ahora or datetime.now()
        salida = []
        for e in self.eventos.rango(ahora.date().isoformat(), (ahora + timedelta(days=1)).date().isoformat()):
            if e["recordar_min"] is None or not e["inicio"]:
                continue
            inicio = datetime.fromisoformat(f"{e['fecha']}T{e['inicio']}")
            aviso = inicio - timedelta(minutes=e["recordar_min"])
            if ahora <= aviso <= ahora + timedelta(minutes=minutos):
                salida.append({**e, "aviso": aviso.isoformat(timespec="minutes")})
        return salida

    def traer_google(self, dias: int = 14) -> dict:
        hoy = date.today()
        eventos = self.calendario.listar(hoy, hoy + timedelta(days=dias))
        return {"traidos": self.eventos.guardar_google(eventos)}

    def linea_tiempo(self, fecha: date) -> dict:
        """Lo que pasó un día: secciones del diario, sesiones de estudio y eventos."""
        self.sync.sincronizar(self.sesiones.entidad)
        diario = {}
        if self.boveda.existe(self.diario.rel(fecha)):
            texto = self.diario.leer(fecha.isoformat())
            for s in SECCIONES_LINEA:
                items = [l.strip()[2:] for l in md.lineas_de_seccion(texto, f"## {s}")
                         if l.strip().startswith(("- ", "* ")) and len(l.strip()) > 2]
                if items:
                    diario[s] = items
        return {"fecha": fecha.isoformat(), "diario": diario,
                "sesiones": self.sesiones.del_dia(fecha.isoformat()),
                "eventos": self.eventos.del_dia(fecha.isoformat())}
