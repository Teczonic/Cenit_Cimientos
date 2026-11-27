"""Acceso al vault de Obsidian: rutas seguras, Markdown, índice FTS y privacidad."""
from .boveda import Boveda
from .markdown import Casilla, Documento

__all__ = ["Boveda", "Casilla", "Documento"]
