"""Interfaz local del investigador: fuentes manuales y agrupación de independencia.

No ejecuta todavía la búsqueda, extracción ni ranking descritos en el plan.
Uso desde la raíz: python -m coding_tool.investigador.servidor_web
"""

from __future__ import annotations

import argparse
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from .buscador import BusquedaFallida, buscar
from .extractor import recolectar
from .fusion import ordenar
from .independencia import Documento, agrupar

DIRECTORIO_WEB = Path(__file__).resolve().parent / "web"
LIMITE_CUERPO = 2_500_000
LIMITE_FUENTES = 100
# Descargar es espera de red, pero 25 paginas ya son suficientes para una
# investigacion y evitan castigar a los servidores remotos.
LIMITE_URLS = 25
LIMITE_CONSULTA = 2000
ARCHIVOS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/estilo_neon.css": ("estilo_neon.css", "text/css; charset=utf-8"),
}


def comprobar_servicio(url: str, ruta: str, clave: str) -> dict:
    """Consulta solo los servicios configurados; nunca URLs de las fuentes."""
    try:
        peticion = Request(f"{url.rstrip('/')}{ruta}", headers={"Accept": "application/json"})
        with urlopen(peticion, timeout=3) as respuesta:
            datos = json.loads(respuesta.read(500_000).decode("utf-8"))
        disponible = isinstance(datos, dict) and clave in datos
        detalle = "Servicio disponible; integración de investigación pendiente."
        if not disponible:
            detalle = "El servicio no devolvió el formato esperado."
    except (OSError, URLError, HTTPError, ValueError):
        disponible = False
        detalle = "No responde o no permite consultar su API."
    return {"available": disponible, "url": url, "detail": detalle}


def organizar_fuentes(datos: dict) -> dict:
    """Adapta la carga de la interfaz al módulo de independencia existente."""
    fuentes = datos.get("sources")
    if not isinstance(fuentes, list) or not 1 <= len(fuentes) <= LIMITE_FUENTES:
        raise ValueError(f"Envía entre 1 y {LIMITE_FUENTES} fuentes.")
    documentos: list[Documento] = []
    ids: dict[str, str] = {}
    ids_usados: set[str] = set()
    for fuente in fuentes:
        if not isinstance(fuente, dict):
            raise ValueError("Cada fuente debe ser un objeto.")
        for campo in ("id", "url", "title", "text", "scope"):
            if not isinstance(fuente.get(campo), str) or not fuente[campo].strip():
                raise ValueError(f"El campo {campo} es obligatorio.")
        referencia = fuente["url"].strip()
        identificador = fuente["id"]
        if len(fuente["text"]) > 20_000 or len(referencia) > 1500:
            raise ValueError("La fuente supera el límite de texto o referencia.")
        if referencia in ids or identificador in ids_usados:
            raise ValueError("No puede haber referencias ni IDs repetidos.")
        if fuente["scope"] not in {"web", "vault", "repo"}:
            raise ValueError("Tipo de fuente desconocido.")
        fecha = fuente.get("date") or None
        if fecha is not None:
            if not isinstance(fecha, str):
                raise ValueError("La fecha debe tener formato AAAA-MM-DD.")
            date.fromisoformat(fecha)
        if fuente["scope"] == "web":
            ruta = urlparse(referencia)
            if ruta.scheme not in {"http", "https"} or not ruta.hostname:
                raise ValueError("La fuente web necesita una URL HTTP o HTTPS válida.")
        ids[referencia] = identificador
        ids_usados.add(identificador)
        # Los esquemas virtuales locales no representan sitios web. Evitamos
        # que el host del vault o repo agrupe todas sus notas como un dominio.
        url_documento = referencia if fuente["scope"] == "web" else f"local:{identificador}"
        documentos.append(Documento(url_documento, fuente["title"], fuente["text"], fecha))
        if url_documento != referencia:
            ids[url_documento] = identificador
    inicio = time.perf_counter()
    grupos = agrupar(documentos)
    duracion = (time.perf_counter() - inicio) * 1000
    return {
        "groups": [
            {
                "representative": ids[grupo.representante.url],
                "duplicates": [ids[doc.url] for doc in grupo.duplicados],
                "derivatives": [ids[doc.url] for doc in grupo.derivados],
                "reasons": list(grupo.motivos),
            }
            for grupo in grupos
        ],
        "elapsed_ms": round(duracion, 3),
    }


class ManejadorWeb(BaseHTTPRequestHandler):
    server_version = "InvestigadorLocal/1"

    def log_message(self, formato, *args):
        pass

    def responder(self, cuerpo: bytes, tipo: str, estado: int = 200) -> None:
        self.send_response(estado)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(cuerpo)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com; script-src 'self'; connect-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        self.end_headers()
        self.wfile.write(cuerpo)

    def json(self, datos: dict, estado: int = 200) -> None:
        self.responder(json.dumps(datos, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8", estado)

    def do_GET(self) -> None:  # noqa: N802
        ruta = urlparse(self.path).path
        if ruta in ARCHIVOS:
            nombre, tipo = ARCHIVOS[ruta]
            self.responder((DIRECTORIO_WEB / nombre).read_bytes(), tipo)
        elif ruta == "/api/estado":
            url_ollama = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
            url_searx = os.getenv("SEARXNG_BASE_URL", "http://localhost:8888")
            with ThreadPoolExecutor(max_workers=2) as pool:
                ollama = pool.submit(comprobar_servicio, url_ollama, "/api/tags", "models")
                searxng = pool.submit(comprobar_servicio, url_searx, "/config", "engines")
                self.json({"server": True, "ollama": ollama.result(), "searxng": searxng.result()})
        else:
            self.json({"error": "Ruta no encontrada."}, 404)

    def do_POST(self) -> None:  # noqa: N802
        ruta = urlparse(self.path).path
        if ruta not in {"/api/independencia", "/api/extraer", "/api/buscar", "/api/ordenar"}:
            self.json({"error": "Ruta no encontrada."}, 404)
            return
        # Las peticiones del navegador deben venir de esta misma instancia local.
        origen = self.headers.get("Origin")
        host = self.headers.get("Host", "")
        if origen and origen != f"http://{host}":
            self.json({"error": "La petición debe proceder de esta interfaz local."}, 403)
            return
        try:
            largo = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self.json({"error": "Longitud inválida."}, 400)
            return
        if not 0 < largo <= LIMITE_CUERPO:
            self.close_connection = True
            self.json({"error": "El cuerpo está vacío o supera el límite de 2,5 MB."}, 413)
            return
        try:
            datos = json.loads(self.rfile.read(largo).decode("utf-8"))
            if not isinstance(datos, dict):
                raise ValueError("El cuerpo debe ser un objeto JSON.")
            if ruta == "/api/buscar":
                resultado = buscar_web(datos)
            elif ruta == "/api/ordenar":
                resultado = ordenar_fuentes(datos)
            elif ruta == "/api/extraer":
                resultado = extraer_urls(datos)
            else:
                resultado = organizar_fuentes(datos)
        except (ValueError, UnicodeDecodeError, BusquedaFallida) as exc:
            self.json({"error": str(exc)}, 400)
            return
        self.json(resultado)


def ordenar_fuentes(datos: dict) -> dict:
    """Ordena las fuentes ya recogidas por relevancia frente a una consulta.

    Devuelve el pasaje ganador de cada fuente, no un resumen: es la cita
    textual que ira al expediente. Una parafrasis podria desviarse de la
    fuente; una cita con su URL, no.
    """
    consulta = datos.get("query")
    if not isinstance(consulta, str) or not consulta.strip():
        raise ValueError("Escribe la pregunta contra la que quieres ordenar.")
    if len(consulta) > LIMITE_CONSULTA:
        raise ValueError(f"La consulta supera los {LIMITE_CONSULTA} caracteres.")

    fuentes = datos.get("sources")
    if not isinstance(fuentes, list) or not 1 <= len(fuentes) <= LIMITE_FUENTES:
        raise ValueError(f"Envia entre 1 y {LIMITE_FUENTES} fuentes.")

    identificadores: list[str] = []
    textos: list[str] = []
    for fuente in fuentes:
        if not isinstance(fuente, dict):
            raise ValueError("Cada fuente debe ser un objeto.")
        for campo in ("id", "text"):
            if not isinstance(fuente.get(campo), str) or not fuente[campo].strip():
                raise ValueError(f"El campo {campo} es obligatorio.")
        if len(fuente["text"]) > 20_000:
            raise ValueError("La fuente supera el limite de texto.")
        if fuente["id"] in identificadores:
            raise ValueError("No puede haber IDs repetidos.")
        identificadores.append(fuente["id"])
        textos.append(fuente["text"])

    # El usuario puede apagar la etapa densa: con Ollama ocupado, BM25 sola
    # responde en milisegundos y suele bastar para una primera pasada.
    usar_embeddings = datos.get("embeddings", True) is not False

    inicio = time.perf_counter()
    clasificacion = ordenar(textos, consulta, usar_embeddings=usar_embeddings)
    duracion = (time.perf_counter() - inicio) * 1000

    return {
        "ranking": [
            {
                "id": identificadores[posicion.documento],
                "rank": posicion.puesto,
                "rrf": posicion.rrf,
                "bm25_rank": posicion.puesto_bm25,
                "dense_rank": posicion.puesto_denso,
                "passage": posicion.pasaje[:600],
            }
            for posicion in clasificacion.posiciones
        ],
        "modes": clasificacion.modos,
        "notice": clasificacion.aviso,
        "elapsed_ms": round(duracion, 3),
    }


def buscar_web(datos: dict) -> dict:
    """Devuelve candidatos de la web. No descarga ni juzga: solo propone.

    El motor viaja en la respuesta porque no es lo mismo un agregador que un
    solo buscador, y esa diferencia pertenece a la trazabilidad del expediente.
    """
    consulta = datos.get("query")
    if not isinstance(consulta, str) or not consulta.strip():
        raise ValueError("Escribe una pregunta o afirmación para buscar.")
    if len(consulta) > LIMITE_CONSULTA:
        raise ValueError(f"La consulta supera los {LIMITE_CONSULTA} caracteres.")
    maximo = datos.get("max", 10)
    if not isinstance(maximo, int) or not 1 <= maximo <= 20:
        raise ValueError("El número de resultados debe estar entre 1 y 20.")

    inicio = time.perf_counter()
    resultados, motor = buscar(consulta.strip(), maximo)
    transcurrido = round((time.perf_counter() - inicio) * 1000)

    return {
        "engine": motor,
        "results": [
            {
                "url": r.url, "title": r.titulo, "snippet": r.fragmento,
                "domain": r.dominio, "position": r.posicion,
            }
            for r in resultados
        ],
        "elapsed_ms": transcurrido,
    }


def extraer_urls(datos: dict) -> dict:
    """Descarga las URLs y devuelve fuentes listas para el expediente.

    Deja el texto ya limpio de plantilla, con el título y la fecha que la propia
    página declara. La fecha importa: en la agrupación decide cuál copia es el
    origen probable.
    """
    urls = datos.get("urls")
    if not isinstance(urls, list) or not 1 <= len(urls) <= LIMITE_URLS:
        raise ValueError(f"Envía entre 1 y {LIMITE_URLS} URLs.")
    limpias: list[str] = []
    for url in urls:
        if not isinstance(url, str) or not url.strip():
            raise ValueError("Cada URL debe ser texto no vacío.")
        ruta = urlparse(url.strip())
        if ruta.scheme not in {"http", "https"} or not ruta.hostname:
            raise ValueError(f"No es una URL HTTP o HTTPS válida: {url.strip()[:80]}")
        limpias.append(url.strip())

    inicio = time.perf_counter()
    documentos, fallos = recolectar(limpias)
    transcurrido = round((time.perf_counter() - inicio) * 1000)

    return {
        "sources": [
            {
                "url": d.url,
                "title": d.titulo,
                "text": d.texto,
                "date": d.fecha,
                "scope": "web",
                "words": d.palabras,
            }
            for d in documentos
        ],
        "failures": [{"url": f.url, "reason": f.motivo} for f in fallos],
        "elapsed_ms": transcurrido,
    }


class ServidorLocal(ThreadingHTTPServer):
    """Servidor que se niega a compartir puerto con otra instancia.

    Python activa SO_REUSEADDR por defecto y en Windows eso permite que DOS
    procesos se peguen al mismo puerto: las peticiones caen en cualquiera de
    los dos. Pasó dos veces el 2026-10-15 y el 2026-10-19 — una instancia vieja
    seguía atendiendo con el código de antes del cambio, y el síntoma era
    desconcertante: el módulo en memoria decía una cosa y el servidor otra.

    Con esto, arrancar sobre un puerto ocupado falla de inmediato y con un
    mensaje claro, en vez de crear una verdad duplicada.
    """

    allow_reuse_address = False
    daemon_threads = True


def crear_servidor(puerto: int = 8766) -> ServidorLocal:
    return ServidorLocal(("127.0.0.1", puerto), ManejadorWeb)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Frontend local del investigador.")
    parser.add_argument("--puerto", type=int, default=8766)
    parser.add_argument("--abrir", action="store_true", help="Abre la interfaz en el navegador.")
    args = parser.parse_args(argv)
    try:
        servidor = crear_servidor(args.puerto)
    except OSError as exc:
        print(f"No se pudo iniciar el servidor: {exc}")
        print(f"Si ya hay una instancia en el puerto {args.puerto}, ciérrala "
              f"o usa otro puerto: --puerto {args.puerto + 1}")
        return 1
    url = f"http://127.0.0.1:{servidor.server_port}/"
    print(f"Investigador disponible en {url}", flush=True)
    print("Ctrl+C para detener.", flush=True)
    if args.abrir:
        import webbrowser

        webbrowser.open(url)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        servidor.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
