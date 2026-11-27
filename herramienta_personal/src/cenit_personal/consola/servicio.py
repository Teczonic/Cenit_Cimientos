"""Casos de uso de la consola: chat de CENIT, Console de Antigravity y diario.

Los servicios reciben sus dependencias por constructor (Dependency Inversion) y no conocen
FastAPI. El prompt aceptado en el 📊 Modo análisis llega por el puerto `Ensamblador` (lo
implementa la Lupa de `analisis/`): la consola no depende de cómo se analiza.
"""
from __future__ import annotations

from pathlib import Path
from typing import Iterator, Protocol

from ..nucleo.diario import RepoDiario
from ..nucleo.errores import Invalido, NoDisponible
from .contexto import Bloques, ConstructorContexto
from .modelos.agy import ConRelevo, OpcionesAgy, ProcesoAgy
from .modelos.puerto import Modelo
from .modelos.selector import SelectorModelo, SinModelo
from .restauracion import ETIQUETAS, PoliticaPermisos, PuntosRestauracion


class Ensamblador(Protocol):
    """Puerto hacia la Lupa: un prompt guardado + lo que Moshe excluyó → el texto a enviar."""

    def extra(self, pid: str) -> dict: ...
    def ensamblar(self, pid: str, excluir: list[str], desbloquear: list[str]) -> str: ...


class ServicioChat:
    def __init__(self, selector: SelectorModelo, contexto: ConstructorContexto, ensamblador: Ensamblador) -> None:
        self.selector, self.contexto, self.ensamblador = selector, contexto, ensamblador

    def modelo(self) -> Modelo:
        return self.selector.elegir()

    def bloques(self, mensajes: list[dict], energia: str, xertify: bool) -> tuple[Modelo, str, Bloques, list[dict]]:
        modelo = self.modelo()
        ultimo = next((m["content"] for m in reversed(mensajes) if m["role"] == "user"), "")
        bloques, fuentes = self.contexto.bloques(modelo.ventana, energia, xertify, ultimo)
        return modelo, ultimo, bloques, fuentes

    def conversar(self, mensajes: list[dict], energia: str = "", xertify: bool = False,
                  prompt: str | None = None, excluir: list[str] | None = None,
                  desbloquear: list[str] | None = None) -> tuple[Modelo, list[dict], Iterator[str]]:
        modelo = self.modelo()
        if prompt:
            extra = self.ensamblador.extra(prompt)
            if extra.get("destino") != "chat":
                raise Invalido("Ese prompt se armó para la Console, no para el chat.")
            sistema = self.ensamblador.ensamblar(prompt, excluir or [], desbloquear or [])
            fuentes = extra.get("fuentes", [])
        else:
            _, _, bloques, fuentes = self.bloques(mensajes, energia, xertify)
            sistema = ConstructorContexto.unir(bloques)
        return modelo, fuentes, modelo.responder(sistema, mensajes[-12:])

    @property
    def listo(self) -> bool:
        return not isinstance(self.modelo(), SinModelo)


def bloques_consola(texto: str, modo: str, politica: PoliticaPermisos, descargas: Path) -> Bloques:
    """El prompt de la Console, una regla por párrafo, para que la Lupa pueda pesarlas.
    Quitar el texto del checklist NO quita su efecto: `hacer_cumplir` lo aplica en código."""
    comandos = politica.permite("comandos")
    entorno = ["=== ENTORNO ===\nEstás en la Console de CENIT, sin pantalla.",
               "Puedes usar run_command (terminal en sandbox) cuando lo necesites." if comandos else
               "La herramienta run_command está BLOQUEADA y si la usas la respuesta se pierde: NO la uses nunca.",
               "Lee archivos concretos por su ruta (INICIO.md, AGENTS.md y 00-Meta/memoria/MEMORY.md son buenos índices)."]
    if not comandos:
        entorno.append("Si necesitas listar una carpeta y no puedes, dilo y sugiere el panel "
                       "'Herramientas del vault' de CENIT.")
    modo_txt = ["=== MODO ==="]
    if modo == "total":
        p = politica.permisos or {}
        modo_txt += ["Moshe activó «Autorización total» con este checklist de permisos:\n" +
                     "\n".join(f"  [{'x' if p[k] else ' '}] {v}" for k, v in ETIQUETAS.items()),
                     "Lo marcado [x] está autorizado: hazlo directamente, sin pedir confirmación (cubre la regla "
                     "8.4 de AGENTS.md). Lo marcado [ ] NO lo hagas: CENIT revierte automáticamente al terminar el "
                     "turno todo cambio no autorizado.",
                     "Nunca escribas valores de credenciales.",
                     "Termina tu respuesta con una lista de verificación en Markdown: '- [x] …' por cada cosa que "
                     "hiciste (con la ruta del archivo) y '- [ ] …' por cada cosa que quedó pendiente."]
        if p.get("descargas"):
            modo_txt.append(f"La carpeta Descargas ({descargas}) está en tu espacio de trabajo. Ahí NO hay punto de "
                            "restauración: nunca borres, muevas ni renombres nada en ella salvo que Moshe lo pida "
                            "de forma explícita en este mensaje.")
    elif modo == "accept-edits":
        modo_txt += ["Moshe activó «Puede editar»: ESA es su confirmación para esta sesión (cubre la regla 8.4 de "
                     "AGENTS.md). Si pide un cambio en un archivo del vault, hazlo directamente, sin volver a "
                     "preguntar, y al final lista qué archivos cambiaste.", "Nunca borres archivos."]
    else:
        modo_txt.append("Modo solo lectura: no edites archivos. Si pide un cambio, muéstralo en texto y dile que "
                        "active «Puede editar» o «Autorización total» para aplicarlo.")
    return [("ENTORNO", "\n\n".join(entorno)), ("MODO", "\n\n".join(modo_txt)),
            ("MENSAJE DE MOSHE", "=== MENSAJE DE MOSHE ===\n" + texto)]


class ServicioConsola:
    def __init__(self, proceso: ProcesoAgy, relevo: ConRelevo, puntos: PuntosRestauracion,
                 ensamblador: Ensamblador, descargas: Path) -> None:
        self.proceso, self.relevo, self.puntos = proceso, relevo, puntos
        self.ensamblador, self.descargas = ensamblador, descargas

    @property
    def disponible(self) -> bool:
        return self.proceso.disponible()

    def bloques(self, texto: str, modo: str, permisos: dict[str, bool] | None) -> tuple[Bloques, PoliticaPermisos]:
        politica = PoliticaPermisos.para(modo, permisos)
        return bloques_consola(texto, modo, politica, self.descargas), politica

    def ejecutar(self, texto: str, modo: str = "plan", conversacion: str | None = None,
                 permisos: dict[str, bool] | None = None, prompt: str | None = None,
                 excluir: list[str] | None = None, desbloquear: list[str] | None = None) -> Iterator[dict]:
        if not self.disponible:
            raise NoDisponible("Antigravity CLI no está instalado.")
        if prompt:
            extra = self.ensamblador.extra(prompt)
            if extra.get("destino") != "consola":
                raise Invalido("Ese prompt se armó para el chat, no para la Console.")
            # Lo analizado es lo que se envía: modo y permisos salen de lo guardado al armar, no del
            # cliente. Un prompt armado en «Solo leer» no se ejecuta con «Autorización total».
            modo, permisos = extra["modo"], extra["permisos"]
            texto_final = self.ensamblador.ensamblar(prompt, excluir or [], desbloquear or [])
            politica = PoliticaPermisos.para(modo, permisos)
        else:
            bloques, politica = self.bloques(texto, modo, permisos)
            texto_final = ConstructorContexto.unir(bloques)
        return self._turno(texto_final, politica, conversacion)

    def _turno(self, prompt: str, politica: PoliticaPermisos, conversacion: str | None) -> Iterator[dict]:
        def con_relevo(modo_agy: str, descargas: bool) -> Iterator[dict]:
            # La Console no puede caer a Ollama (no tiene herramientas): avisos como líneas ⚠.
            op = OpcionesAgy(modo=modo_agy, conversacion=conversacion,
                             descargas=self.descargas if descargas else None)
            for e in self.relevo.eventos(prompt, op):
                if e["tipo"] == "relevo":
                    yield {"tipo": "error", "t": "↪ " + e["t"]}
                elif e["tipo"] == "sin_cuota":
                    yield {"tipo": "error", "t": e["t"] + ". Usa el chat de CENIT (cae a Ollama)."}
                else:
                    yield e

        if not politica.escribe:
            yield from con_relevo("plan", False)
            return
        punto = self.puntos.crear()
        yield {"tipo": "punto", "id": punto}
        try:
            yield from con_relevo("normal" if politica.permite("comandos") else "accept-edits",
                                  politica.permite("descargas"))
        finally:
            # Corre aunque el turno falle o se corte: lo no autorizado nunca se queda en el vault.
            quedan, revertidos = self.puntos.hacer_cumplir(punto, politica)
        yield {"tipo": "cambios", "punto": punto, "lista": quedan, "revertidos": revertidos}

    def revertir(self, punto: str, rutas: list[str]) -> list[str]:
        return self.puntos.revertir(punto, rutas)


class ServicioDiario:
    def __init__(self, diario: RepoDiario) -> None:
        self.diario = diario

    def aplicar(self, texto: str) -> str:
        return self.diario.agregar_nota(texto)
