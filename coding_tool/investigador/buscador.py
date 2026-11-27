"""Busca en la web y devuelve candidatos, nunca conclusiones.

Es la etapa 2 del plan. Dos proveedores tras una misma interfaz:

- **SearXNG** autoalojado, el elegido. Agrega varios motores, así que da mejor
  diversidad de fuentes — y la diversidad es justo lo que hace valiosa a una
  investigación, porque cinco resultados del mismo motor suelen compartir sesgo.
- **DuckDuckGo** como respaldo, para que buscar funcione aunque Docker esté
  apagado. Se usa solo si SearXNG no responde.

**Por qué el respaldo y no un error.** Una herramienta que exige levantar un
contenedor antes de su primera búsqueda no se usa. SearXNG toma el relevo solo
cuando está disponible, y el resultado declara qué motor lo produjo para que esa
diferencia quede registrada en el expediente.

Lo que este módulo NO hace: decidir cuál resultado es mejor. Devuelve candidatos
con su posición; quien juzga es la persona, después de leer el texto completo.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass

URL_SEARXNG = os.getenv("SEARXNG_BASE_URL", "http://localhost:8888").rstrip("/")

# Un servicio local debe responder rapido o no esta; no vale la pena esperarlo.
TIEMPO_SONDEO = 3
TIEMPO_BUSQUEDA = 15

# Mas de esto no mejora la investigacion: multiplica las copias del mismo texto,
# que la etapa de independencia va a colapsar igual.
MAXIMO_RESULTADOS = 20

AGENTE = "investigador-local/0.1 (+herramienta personal de investigacion)"

# DuckDuckGo devuelve vacio de forma intermitente — medido el 2026-10-19: la
# misma consulta falla y al repetirla responde. Un reintento corto evita
# reportar al usuario un fallo que no lo es.
REINTENTOS_RESPALDO = 2
ESPERA_REINTENTO = 1.5


class BusquedaFallida(RuntimeError):
    """Ningún proveedor pudo responder, con el motivo en lenguaje claro."""


class SinResultados(BusquedaFallida):
    """Los buscadores respondieron bien, pero la consulta no encuentra nada.

    Es un caso distinto de un fallo de servicio: se arregla reformulando la
    pregunta, no revisando la infraestructura.
    """


@dataclass(frozen=True)
class Resultado:
    """Un candidato. Todavía no es evidencia: hay que descargarlo y leerlo."""

    url: str
    titulo: str
    fragmento: str
    motor: str
    posicion: int

    @property
    def dominio(self) -> str:
        return (urllib.parse.urlparse(self.url).hostname or "").removeprefix("www.")


def _pedir_json(url: str, timeout: int) -> dict:
    peticion = urllib.request.Request(url, headers={"User-Agent": AGENTE})
    with urllib.request.urlopen(peticion, timeout=timeout) as respuesta:
        return json.loads(respuesta.read().decode("utf-8", errors="replace"))


def searxng_disponible(base_url: str = URL_SEARXNG) -> bool:
    """Sondea el servicio. Falso no es un error: significa usar el respaldo."""
    try:
        datos = _pedir_json(f"{base_url}/config", TIEMPO_SONDEO)
        return "engines" in datos
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return False


def _buscar_searxng(consulta: str, maximo: int, base_url: str) -> list[Resultado]:
    parametros = urllib.parse.urlencode({
        "q": consulta,
        "format": "json",
        "language": "es",
        "safesearch": "0",
    })
    datos = _pedir_json(f"{base_url}/search?{parametros}", TIEMPO_BUSQUEDA)
    salida: list[Resultado] = []
    for posicion, fila in enumerate(datos.get("results", [])[:maximo], start=1):
        url = (fila.get("url") or "").strip()
        if not url:
            continue
        salida.append(Resultado(
            url=url,
            titulo=(fila.get("title") or url).strip(),
            fragmento=(fila.get("content") or "").strip(),
            motor="searxng",
            posicion=posicion,
        ))
    return salida


def _buscar_duckduckgo(consulta: str, maximo: int) -> list[Resultado]:
    try:
        from ddgs import DDGS
    except ImportError as exc:  # pragma: no cover - depende del entorno
        raise BusquedaFallida(
            "Falta el respaldo de busqueda. Instalalo con `pip install ddgs`, "
            "o levanta SearXNG con Docker."
        ) from exc

    # ddgs LANZA "No results found" en vez de devolver una lista vacia, asi que
    # el reintento tiene que capturar la excepcion o no se ejecuta nunca.
    ultimo = ""
    for intento in range(REINTENTOS_RESPALDO):
        if intento:
            time.sleep(ESPERA_REINTENTO)
        try:
            with DDGS() as cliente:
                filas = list(cliente.text(consulta, max_results=maximo))
        except Exception as exc:  # noqa: BLE001 - proveedor externo, falla de formas variadas
            ultimo = str(exc)
            continue

        salida = [
            Resultado(
                url=(fila.get("href") or "").strip(),
                titulo=(fila.get("title") or fila.get("href") or "").strip(),
                fragmento=(fila.get("body") or "").strip(),
                motor="duckduckgo",
                posicion=posicion,
            )
            for posicion, fila in enumerate(filas, start=1)
            if (fila.get("href") or "").strip()
        ]
        if salida:
            return salida
        ultimo = "sin resultados"

    # Distinguir ambos casos importa: uno se arregla reformulando la pregunta,
    # el otro revisando la conexion o levantando SearXNG.
    if "no results" in ultimo.lower() or ultimo == "sin resultados":
        raise SinResultados(
            f"Ningún buscador encontró resultados para «{consulta[:60]}». "
            "Prueba con otras palabras o menos términos."
        )
    raise BusquedaFallida(f"El buscador de respaldo falló: {ultimo}")


def buscar(
    consulta: str,
    maximo: int = 10,
    base_url: str = URL_SEARXNG,
    preferir_searxng: bool = True,
) -> tuple[list[Resultado], str]:
    """Devuelve los candidatos y el nombre del motor que los produjo.

    Nunca lanza por que un proveedor este caido: cae al siguiente. Solo falla
    si ninguno responde, y entonces dice cual era el problema.
    """
    consulta = consulta.strip()
    if not consulta:
        raise BusquedaFallida("La consulta está vacía.")
    maximo = max(1, min(maximo, MAXIMO_RESULTADOS))

    problemas: list[str] = []
    if preferir_searxng and searxng_disponible(base_url):
        try:
            resultados = _buscar_searxng(consulta, maximo, base_url)
            if resultados:
                return resultados, "searxng"
            problemas.append("SearXNG no devolvió resultados")
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
            problemas.append(f"SearXNG falló: {exc}")
    else:
        problemas.append("SearXNG no está disponible")

    resultados = _buscar_duckduckgo(consulta, maximo)
    return resultados, "duckduckgo"


def resumen(resultados: list[Resultado], motor: str) -> str:
    """Una línea que nombra el motor: no es lo mismo un agregador que un solo buscador."""
    dominios = len({r.dominio for r in resultados if r.dominio})
    return f"{len(resultados)} candidatos de {dominios} dominios distintos (motor: {motor})"
