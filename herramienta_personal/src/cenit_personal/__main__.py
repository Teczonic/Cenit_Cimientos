"""python -m cenit_personal [servir | reconstruir | sync | evaluar]

- servir (por defecto): abre CENIT en http://127.0.0.1:7373 y el navegador.
- reconstruir: recrea el índice y sincroniza todo desde el vault.
- sync: una pasada de sincronización y el informe.
"""
from __future__ import annotations

import json
import os
import sys
import threading
import webbrowser

from .config import Ajustes
from .contenedor import construir


def _utf8() -> None:
    for flujo in (sys.stdout, sys.stderr):
        if hasattr(flujo, "reconfigure"):
            flujo.reconfigure(encoding="utf-8", errors="replace")


def main(argv: list[str] | None = None) -> None:
    _utf8()
    orden = (argv or sys.argv[1:] or ["servir"])[0]
    ajustes = Ajustes.desde_entorno()
    c = construir(ajustes)
    if orden == "reconstruir":
        print(json.dumps(c.indice.actualizar(), ensure_ascii=False))
        print(json.dumps([i.como_dict() for i in c.sync.sincronizar()], ensure_ascii=False, indent=1))
        return
    if orden == "sync":
        print(json.dumps([i.como_dict() for i in c.sync.sincronizar()], ensure_ascii=False, indent=1))
        return
    import uvicorn

    from .app import create_app

    url = f"http://{ajustes.host}:{ajustes.puerto}"
    print(f"CENIT {url} · vault: {ajustes.vault} · datos: {ajustes.datos}")
    if "--sin-navegador" not in sys.argv and os.environ.get("CENIT_SIN_NAVEGADOR") != "1":
        threading.Timer(1.0, webbrowser.open, args=(url,)).start()
    uvicorn.run(create_app(c), host=ajustes.host, port=ajustes.puerto, log_level="warning")


if __name__ == "__main__":
    main()
