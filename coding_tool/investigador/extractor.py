"""Descarga páginas y las deja en texto limpio, listo para comparar.

Es la etapa 3 del plan. Convierte la interfaz de "pega el texto a mano" en
"pega las URLs", que es lo que hace usable al investigador.

**Por qué el paralelismo aquí sí es gratis.** Descargar es espera de red, no
cómputo: mientras un hilo espera la respuesta de un servidor, los otros siete
trabajan. Es lo contrario de la generación con un modelo, donde los cuatro
núcleos ya están saturados por una sola secuencia y repartir no acelera nada.

**Los fallos se devuelven, no se lanzan.** Una investigación con diez fuentes no
puede morir porque una dé 404: se reporta cuál falló y se sigue con las nueve.
"""

from __future__ import annotations

import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import trafilatura

from .independencia import Documento

# Identificarse es lo correcto y además evita bloqueos de sitios que rechazan
# clientes anonimos.
AGENTE = "investigador-local/0.1 (+herramienta personal de investigacion)"

# Una pagina de texto rara vez pasa de 2 MB. El tope evita tragarse un PDF
# gigante o un archivo mal servido como HTML.
LIMITE_BYTES = 5_000_000

TIEMPO_ESPERA = 20

# Descargar es espera de red: ocho hilos saturan el ancho de banda domestico
# sin castigar al servidor remoto.
HILOS = 8

# Por debajo de esto no hay articulo: suele ser un muro de pago, un captcha
# o una pagina que carga su contenido por JavaScript.
MINIMO_CARACTERES = 200


class DescargaFallida(RuntimeError):
    """No se pudo obtener o leer la página, con el motivo en lenguaje claro."""


@dataclass(frozen=True)
class Fallo:
    """Una URL que no se pudo convertir en documento, y por qué."""

    url: str
    motivo: str


def descargar(url: str, timeout: int = TIEMPO_ESPERA) -> str:
    """Trae el HTML crudo. Lanza DescargaFallida con un motivo entendible."""
    peticion = urllib.request.Request(url, headers={"User-Agent": AGENTE})
    try:
        with urllib.request.urlopen(peticion, timeout=timeout) as respuesta:
            crudo = respuesta.read(LIMITE_BYTES + 1)
    except urllib.error.HTTPError as exc:
        raise DescargaFallida(f"El servidor respondio {exc.code}.") from exc
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, TimeoutError):
            raise DescargaFallida(f"No respondio en {timeout} segundos.") from exc
        raise DescargaFallida(f"No fue posible conectar: {exc.reason}.") from exc
    except TimeoutError as exc:
        raise DescargaFallida(f"No respondio en {timeout} segundos.") from exc
    except (OSError, ValueError) as exc:
        raise DescargaFallida(f"Fallo la descarga: {exc}.") from exc

    if len(crudo) > LIMITE_BYTES:
        raise DescargaFallida(f"La pagina supera el limite de {LIMITE_BYTES // 1_000_000} MB.")
    return crudo.decode("utf-8", errors="replace")


def extraer(html: str, url: str) -> Documento:
    """Quita plantilla, menus y anuncios; deja el artículo y su fecha si la declara."""
    texto = trafilatura.extract(
        html,
        include_comments=False,
        include_tables=True,
        favor_precision=True,
        url=url,
    )
    if not texto or len(texto) < MINIMO_CARACTERES:
        raise DescargaFallida(
            "No se encontro articulo: puede ser un muro de pago, un captcha "
            "o una pagina que arma su contenido por JavaScript."
        )

    titulo, fecha = url, None
    metadatos = trafilatura.extract_metadata(html, default_url=url)
    if metadatos is not None:
        titulo = (metadatos.title or url).strip()
        # La fecha alimenta la eleccion de representante en independencia.agrupar:
        # ante varias copias, la mas antigua es el origen probable.
        fecha = (metadatos.date or None)

    return Documento(url=url, titulo=titulo, texto=texto, fecha=fecha)


def recolectar(urls: list[str], hilos: int = HILOS) -> tuple[list[Documento], list[Fallo]]:
    """Descarga y limpia varias URLs a la vez. Devuelve lo logrado y lo fallido."""
    unicas = list(dict.fromkeys(u.strip() for u in urls if u.strip()))
    if not unicas:
        return [], []

    def una(url: str) -> Documento | Fallo:
        try:
            return extraer(descargar(url), url)
        except DescargaFallida as exc:
            return Fallo(url, str(exc))
        except Exception as exc:  # noqa: BLE001 - una URL rara no debe tumbar la corrida
            return Fallo(url, f"Error inesperado: {exc}")

    with ThreadPoolExecutor(max_workers=min(hilos, len(unicas))) as piscina:
        resultados = list(piscina.map(una, unicas))

    documentos = [r for r in resultados if isinstance(r, Documento)]
    fallos = [r for r in resultados if isinstance(r, Fallo)]
    return documentos, fallos


def resumen(documentos: list[Documento], fallos: list[Fallo]) -> str:
    """Una línea para la consola o la interfaz."""
    palabras = sum(d.palabras for d in documentos)
    linea = f"{len(documentos)} paginas extraidas ({palabras} palabras)"
    return linea if not fallos else f"{linea}, {len(fallos)} fallidas"
