"""create_app: arma FastAPI con el contenedor, la seguridad, los errores y los routers.

- TrustedHostMiddleware: solo 127.0.0.1 / localhost (defensa contra *DNS rebinding*).
- Un único manejador traduce ErrorDominio → HTTP con cuerpo uniforme {error, detalle}.
- La interfaz son archivos estáticos (ES modules, sin compilar) en /static.
"""
from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import __version__
from .agenda.rutas import router as agenda
from .analisis.rutas import router as analisis
from .consola.rutas import router as consola
from .contenedor import Contenedor
from .estudio.rutas import router as estudio
from .nucleo.errores import ErrorDominio
from .tablero.rutas import router as tablero

ESTATICOS = Path(__file__).resolve().parent / "static"
PREFIJO = "/api/v1"


def create_app(contenedor: Contenedor) -> FastAPI:
    @asynccontextmanager
    async def ciclo(app: FastAPI):
        yield
        contenedor.cerrar()   # apaga Laya si quedó encendido

    app = FastAPI(title="CENIT — herramienta personal", version=__version__, lifespan=ciclo,
                  description="Chat, Console, Estudio, Análisis y Agenda conectados al segundo cerebro.")
    app.state.contenedor = contenedor
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    # Sin esto el navegador guarda los .js a su criterio y, tras una actualización, sigue corriendo
    # el código viejo (medido el 2026-11-27: el selector de motor no aparecía). `no-cache` = siempre
    # revalida con ETag; si no cambió, responde 304 sin volver a descargar.
    @app.middleware("http")
    async def sin_cache_vieja(request: Request, call_next):
        respuesta = await call_next(request)
        if request.url.path == "/" or request.url.path.startswith("/static/"):
            respuesta.headers["Cache-Control"] = "no-cache"
        return respuesta

    @app.exception_handler(ErrorDominio)
    async def error_dominio(_: Request, e: ErrorDominio) -> JSONResponse:
        return JSONResponse(status_code=e.codigo, content={"error": e.tipo, "detalle": e.detalle})

    for router in (consola, tablero, estudio, analisis, agenda):
        app.include_router(router, prefix=PREFIJO)

    if ESTATICOS.is_dir():
        app.mount("/static", StaticFiles(directory=ESTATICOS), name="static")

    @app.get("/", include_in_schema=False)
    def pagina() -> FileResponse:
        return FileResponse(ESTATICOS / "index.html")

    return app
