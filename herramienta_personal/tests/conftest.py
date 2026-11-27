"""Fixtures: un vault de juguete en una carpeta temporal y una base en memoria.

Ninguna prueba toca el vault real de Moshe ni ~/.cenit.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from cenit_personal.config import Ajustes
from cenit_personal.nucleo.boveda import Boveda
from cenit_personal.nucleo.db import BaseDatos

AGENTS = """# AGENTS.md

## 5. Ritmo y energía

| Franja | Qué pasa | Energía |
|---|---|---|
| 6:30–8:30 | **Ventana de oro personal** (creación propia, salud o lectura) | Alta |
| 8:30–17:30 | Foco profesional | Laboral |
| 20:00–21:00 | Cierre y reflexión: diario (procedimiento **Log**) | Media |
| 22:15 | Corte de pantallas | — |
| Sábado | Procedimiento **Sábado**, cualquier hora | — |

Nunca escribas credenciales.
"""

PLAN = """---
tipo: recurso
actualizado: 2026-11-26
---

# Plan de estudio

> Nota de cabecera que no se toca.

## Cursos

- [ ] Python Avanzado (~10 h)
- [x] Git y GitHub: fundamentos

## Tareas

- [ ] Ver el primer video (20 min)

## Notas de estudio

Las crea CENIT.
"""

PROGRESS = """---
tipo: proyecto
estado: activo
area: aprendizaje
actualizado: 2026-11-26
siguiente_accion: Escribir el esquema del post 1
responsable: moshe
---

# Jardín — Progreso
"""

DIARIO = """---
fecha: 2026-11-25
---

# 2026-11-25

## Victorias

- Terminé la consola

## Estudio

- ⏱ 25 min · avanzar · Python Avanzado — Ver el primer video (07:10)

## Notas e ideas

- [[jardin]] idea suelta
"""


@pytest.fixture
def vault(tmp_path: Path) -> Path:
    v = tmp_path / "vault"
    (v / "05-Diario").mkdir(parents=True)
    (v / "03-Recursos" / "aprendizaje").mkdir(parents=True)
    (v / "03-Recursos" / "plantillas").mkdir(parents=True)
    (v / "01-Proyectos" / "jardin").mkdir(parents=True)
    (v / "01-Proyectos" / "xtf-semillero").mkdir(parents=True)
    (v / "AGENTS.md").write_text(AGENTS, encoding="utf-8")
    (v / "03-Recursos" / "aprendizaje" / "plan-estudio.md").write_text(PLAN, encoding="utf-8")
    (v / "03-Recursos" / "plantillas" / "diaria.md").write_text("# {{fecha}}\n\n## Victorias\n\n## Notas e ideas\n", encoding="utf-8")
    (v / "01-Proyectos" / "jardin" / "progress.md").write_text(PROGRESS, encoding="utf-8")
    (v / "01-Proyectos" / "xtf-semillero" / "progress.md").write_text(
        PROGRESS.replace("area: aprendizaje", "area: trabajo-xertify"), encoding="utf-8")
    (v / "05-Diario" / "2026-11-25.md").write_text(DIARIO, encoding="utf-8")
    return v


@pytest.fixture
def boveda(vault: Path) -> Boveda:
    return Boveda(vault)


@pytest.fixture
def db() -> BaseDatos:
    base = BaseDatos(":memory:")
    base.migrar()
    yield base
    base.cerrar()


@pytest.fixture
def ajustes(vault: Path, tmp_path: Path) -> Ajustes:
    return Ajustes.desde_entorno(vault=vault, datos=tmp_path / "datos", motor="ninguno",
                                 decisor="reglas", agy=tmp_path / "no-existe" / "agy.exe",
                                 laya_venv=tmp_path / "sin-laya")  # nunca el Laya real de ~/.cenit
