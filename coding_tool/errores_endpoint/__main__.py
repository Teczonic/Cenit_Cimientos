"""Punto de entrada: `python -m errores_endpoint`."""

import sys
from pathlib import Path

if __package__ in (None, ""):  # permite ejecutarlo tambien como ruta de archivo
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from errores_endpoint.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
