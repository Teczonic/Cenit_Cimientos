"""Servidor local que sirve Status_Coding.html y le da acceso a Ollama.

Una página abierta con file:// no puede llamar a Ollama: el navegador manda
`Origin: null` y CORS bloquea la respuesta. Por eso la página se sirve desde
aquí, y este proceso es el que habla con Ollama. Escucha solo en 127.0.0.1.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from errores_endpoint.catalogo import HTTP_STATUSES
from errores_endpoint.diagnostico import Diagnostico, diagnosticar, plan_de_accion
from errores_endpoint.ollama import ClienteOllama, OllamaNoDisponible

PAGINA = Path(__file__).resolve().parents[1] / "Status_Coding.html"
LIMITE_CUERPO = 200_000  # suficiente para una respuesta HTTP pegada completa
# Lo que excede el límite se descarta hasta este tope para poder contestar y cerrar
# con elegancia; más allá se corta la conexión en lugar de seguir leyendo basura.
TOPE_DESCARTE = 2_000_000


@dataclass(frozen=True)
class Ajustes:
    url_ollama: str | None = None
    modelo: str | None = None


def diagnostico_como_dict(diag: Diagnostico) -> dict:
    """Serializa el diagnóstico para la página, sin exponer objetos internos."""
    return {
        "resumen": diag.resumen,
        "vacio": diag.vacio,
        "codigos": [
            {
                "codigo": item.code,
                "nombre": item.name,
                "familia": item.family,
                "significa": item.description,
                "uso": item.api_usage,
                "cuando": item.when_to_use,
                "accion": item.action,
                "pagina": item.source_page,
                "es_error": item.is_error,
            }
            for item in diag.codigos
        ],
        "fallos": [
            {
                "clave": fallo.clave,
                "nombre": fallo.nombre,
                "capa": fallo.capa,
                "sintoma": fallo.sintoma,
                "causa": fallo.causa,
                "distincion": fallo.distincion,
                "comprobaciones": list(fallo.comprobaciones),
                "hay_respuesta_http": fallo.hay_respuesta_http,
            }
            for fallo in diag.fallos
        ],
        "fuera_del_glosario": list(diag.codigos_fuera_del_glosario),
        "plan": plan_de_accion(diag),
    }


def contexto_para_ollama(texto: str, diag: Diagnostico) -> tuple[str, str]:
    """Arma el tema y el contexto del análisis profundo a partir del diagnóstico."""
    codigos = ", ".join(f"{item.code} {item.name}" for item in diag.codigos) or "ninguno"
    fallos = ", ".join(fallo.nombre for fallo in diag.fallos) or "ninguno"
    tema = (
        "Analiza esta respuesta de servidor y explica qué está fallando en el endpoint. "
        "Propón los siguientes pasos concretos, ordenados por probabilidad."
    )
    contexto = (
        f"Códigos del glosario detectados: {codigos}\n"
        f"Fallos de transporte detectados: {fallos}\n"
        f"Plan de acción ya sugerido: {'; '.join(plan_de_accion(diag))}\n\n"
        f"Respuesta del servidor pegada por la persona usuaria:\n{texto}"
    )
    return tema, contexto


class Manejador(BaseHTTPRequestHandler):
    server_version = "ExplicadorErroresEndpoint"
    ajustes = Ajustes()
    silencioso = True

    def log_message(self, formato, *args):  # noqa: A002 - firma de la clase base
        if not self.silencioso:
            super().log_message(formato, *args)

    def _responder_json(self, datos: dict, estado: int = 200, cerrar: bool = False) -> None:
        cuerpo = json.dumps(datos, ensure_ascii=False).encode("utf-8")
        self.send_response(estado)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(cuerpo)))
        if cerrar:
            self.send_header("Connection", "close")
            self.close_connection = True
        self.end_headers()
        self.wfile.write(cuerpo)

    def _descartar_cuerpo(self, largo: int) -> bool:
        """Vacía un cuerpo rechazado para poder responder sin cortar la conexión."""
        if largo > TOPE_DESCARTE:
            return False
        pendiente = largo
        while pendiente > 0:
            trozo = self.rfile.read(min(65536, pendiente))
            if not trozo:
                break
            pendiente -= len(trozo)
        return True

    def _leer_json(self) -> dict | None:
        try:
            largo = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            largo = 0
        if largo <= 0:
            self._responder_json({"error": "El cuerpo de la petición está vacío."}, 400)
            return None
        if largo > LIMITE_CUERPO:
            self._descartar_cuerpo(largo)
            self._responder_json(
                {"error": f"El texto es demasiado grande: el límite es {LIMITE_CUERPO} bytes."},
                413, cerrar=True,
            )
            return None
        try:
            return json.loads(self.rfile.read(largo).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            self._responder_json({"error": "El cuerpo no es JSON válido."}, 400)
            return None

    def do_GET(self) -> None:  # noqa: N802 - nombre exigido por la clase base
        ruta = self.path.split("?", 1)[0]
        if ruta in ("/", "/Status_Coding.html"):
            return self._servir_pagina()
        if ruta == "/api/estado":
            return self._estado()
        if ruta == "/favicon.ico":
            # Sin icono, pero un 404 en el log confunde en una herramienta sobre errores HTTP.
            self.send_response(204)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        self._responder_json({"error": "Ruta no encontrada."}, 404)

    def do_POST(self) -> None:  # noqa: N802 - nombre exigido por la clase base
        ruta = self.path.split("?", 1)[0]
        if ruta == "/api/diagnostico":
            return self._diagnostico()
        if ruta == "/api/profundizar":
            return self._profundizar()
        self._responder_json({"error": "Ruta no encontrada."}, 404)

    def _servir_pagina(self) -> None:
        try:
            cuerpo = PAGINA.read_bytes()
        except OSError:
            self._responder_json({"error": f"No se encontró {PAGINA.name}."}, 500)
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo)

    def _estado(self) -> None:
        """Informa si Ollama está disponible, para que la página no prometa de más."""
        cliente = ClienteOllama(base_url=self.ajustes.url_ollama)
        try:
            modelos = cliente.modelos()
        except OllamaNoDisponible as exc:
            self._responder_json({
                "ollama": False,
                "detalle": str(exc),
                "modelos": [],
                "codigos": len(HTTP_STATUSES),
            })
            return
        self._responder_json({
            "ollama": bool(modelos),
            "detalle": "" if modelos else "Ollama no tiene modelos de conversación instalados.",
            "modelos": modelos,
            "modelo_sugerido": self.ajustes.modelo or (modelos[0] if modelos else ""),
            "codigos": len(HTTP_STATUSES),
        })

    def _diagnostico(self) -> None:
        datos = self._leer_json()
        if datos is None:
            return
        texto = str(datos.get("texto") or "")
        self._responder_json(diagnostico_como_dict(diagnosticar(texto)))

    def _profundizar(self) -> None:
        datos = self._leer_json()
        if datos is None:
            return
        texto = str(datos.get("texto") or "").strip()
        if not texto:
            self._responder_json({"error": "Pega primero la respuesta del servidor."}, 400)
            return

        diag = diagnosticar(texto)
        tema, contexto = contexto_para_ollama(texto, diag)
        cliente = ClienteOllama(base_url=self.ajustes.url_ollama)
        modelo = str(datos.get("modelo") or "").strip() or self.ajustes.modelo
        try:
            respuesta = cliente.profundizar(tema, contexto, modelo)
        except OllamaNoDisponible as exc:
            self._responder_json({"error": str(exc)}, 503)
            return
        self._responder_json({"respuesta": respuesta, "modelo": modelo or "por defecto"})


def crear_servidor(puerto: int = 8765, ajustes: Ajustes | None = None,
                   silencioso: bool = True) -> ThreadingHTTPServer:
    """Crea el servidor atado a localhost. Con puerto 0 el sistema elige uno libre."""
    manejador = type("ManejadorConfigurado", (Manejador,), {
        "ajustes": ajustes or Ajustes(),
        "silencioso": silencioso,
    })
    return ThreadingHTTPServer(("127.0.0.1", puerto), manejador)


def servir(puerto: int = 8765, ajustes: Ajustes | None = None, abrir: bool = False) -> int:
    servidor = crear_servidor(puerto, ajustes, silencioso=False)
    url = f"http://127.0.0.1:{servidor.server_address[1]}/"
    print(f"Status_Coding disponible en {url}")
    print("Detén el servidor con Ctrl+C.")
    if abrir:
        import webbrowser

        webbrowser.open(url)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print("\nServidor detenido.")
    finally:
        servidor.server_close()
    return 0
