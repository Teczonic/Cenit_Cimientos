"""Composition Root: el ÚNICO lugar que conoce las clases concretas y las conecta.

Cambiar un adaptador (otro modelo, otro calendario, otro decisor) se hace aquí y en ningún otro
archivo (Open/Closed + Dependency Inversion). Los tests construyen su propio contenedor con un
vault temporal y una base en memoria.
"""
from __future__ import annotations

from dataclasses import dataclass

from .agenda.calendario import Calendario, GoogleCalendar
from .agenda.repositorio import RepoEventos
from .agenda.servicio import ServicioAgenda
from .analisis.calibracion import RepoCalibracion
from .analisis.decisor import Laya, Reglas, SelectorDecisor
from .analisis.log import ServicioLog
from .analisis.lupa import ServicioLupa
from .config import Ajustes
from .consola.contexto import ConstructorContexto
from .consola.conversaciones import Grabadora, RepoConversaciones
from .consola.herramientas import Herramientas
from .consola.modelos.agy import ConRelevo, ProcesoAgy
from .consola.modelos.antigravity import Antigravity
from .consola.modelos.cuotas import RegistroCuotas
from .consola.modelos.gemini import Gemini
from .consola.modelos.ollama import Ollama
from .consola.modelos.selector import SelectorModelo, SinModelo
from .consola.restauracion import PuntosRestauracion
from .consola.servicio import ServicioChat, ServicioConsola, ServicioDiario
from .estudio.repositorios import RepoLista, RepoSesiones
from .estudio.servicio import ServicioEstudio
from .nucleo.boveda import Boveda
from .nucleo.boveda.indice import IndiceVault
from .nucleo.cache import CacheTTL
from .nucleo.db import BaseDatos
from .nucleo.diario import RepoDiario
from .nucleo.sync import MotorSync
from .tablero.repositorio import RepoFrentes
from .tablero.servicio import ServicioTablero

@dataclass
class Contenedor:
    ajustes: Ajustes
    db: BaseDatos
    boveda: Boveda
    sync: MotorSync
    indice: IndiceVault
    tablero: ServicioTablero
    chat: ServicioChat
    consola: ServicioConsola
    diario: ServicioDiario
    herramientas: Herramientas
    cuotas: RegistroCuotas
    lupa: ServicioLupa
    log: ServicioLog
    calibracion: RepoCalibracion
    decisores: SelectorDecisor
    estudio: ServicioEstudio
    agenda: ServicioAgenda
    calendario: Calendario
    conversaciones: RepoConversaciones
    grabadora: Grabadora

    def cerrar(self) -> None:
        self.decisores.laya.apagar()
        self.db.cerrar()


def construir(ajustes: Ajustes, db: BaseDatos | None = None, calendario: Calendario | None = None,
              modelos_agy: list[str] | None = None) -> Contenedor:
    db = db or BaseDatos(ajustes.db)
    db.migrar()
    boveda = Boveda(ajustes.vault)
    sync = MotorSync(db)
    diario_repo = RepoDiario(boveda)

    # Tablero
    frentes = RepoFrentes(boveda, db)
    sync.registrar(frentes)
    tablero = ServicioTablero(frentes, sync, CacheTTL(ajustes.ttl_tablero))

    # Análisis
    calibracion = RepoCalibracion(db)
    # Correcciones hechas en la consola anterior (clic derecho en la Lupa): no se pierden.
    calibracion.importar_jsonl(boveda.ruta("00-Meta/estado/calibracion-laya.jsonl"))
    decisores = SelectorDecisor(ajustes.decisor, Laya(ajustes.laya_dir, ajustes.laya_puerto, ajustes.laya_modelo,
                                                      ajustes.laya_inactivo), Reglas())
    lupa = ServicioLupa(decisores, calibracion)

    # Consola
    indice = IndiceVault(db, boveda)
    contexto = ConstructorContexto(boveda, indice, diario_repo, tablero.en_texto)
    cuotas = RegistroCuotas(ajustes.datos / "cuotas-ia.json", modelos_agy or list(ajustes.modelos_agy))
    proceso = ProcesoAgy(ajustes.agy, boveda.raiz)
    ollama = Ollama(ajustes.ollama_url, ajustes.modelo_ollama, ajustes.ventana_ollama)
    sin_modelo = SinModelo(lambda: tablero.tablero()["pilares"])
    selector = SelectorModelo(ajustes.motor, {
        "gemini": Gemini(ajustes.modelo_gemini),
        "antigravity": Antigravity(proceso, cuotas, ollama, ajustes.esfuerzo_agy, sin_modelo.responder),
        "ollama": ollama,
    }, sin_modelo)
    chat = ServicioChat(selector, contexto, lupa)
    consola = ServicioConsola(proceso, ConRelevo(proceso, cuotas), PuntosRestauracion(boveda), lupa, ajustes.descargas)

    conversaciones = RepoConversaciones(db)

    # Estudio
    listas = {"cursos": RepoLista("cursos", "## Cursos", boveda, db), "tareas": RepoLista("tareas", "## Tareas", boveda, db)}
    sesiones = RepoSesiones(diario_repo, db)
    for repo in (*listas.values(), sesiones):
        sync.registrar(repo)
    estudio = ServicioEstudio(listas, sesiones, sync, boveda)

    # Agenda
    eventos = RepoEventos(boveda, db)
    sync.registrar(eventos)
    calendario = calendario or GoogleCalendar(ajustes.google_client_secret, ajustes.google_token)
    agenda = ServicioAgenda(boveda, eventos, sesiones, diario_repo, sync, calendario)

    return Contenedor(ajustes=ajustes, db=db, boveda=boveda, sync=sync, indice=indice, tablero=tablero, chat=chat,
                      consola=consola, diario=ServicioDiario(diario_repo), herramientas=Herramientas(boveda.raiz),
                      cuotas=cuotas, lupa=lupa, log=ServicioLog(decisores, db), calibracion=calibracion,
                      decisores=decisores, estudio=estudio, agenda=agenda, calendario=calendario,
                      conversaciones=conversaciones, grabadora=Grabadora(conversaciones))
