# ADR 0001: CENIT vive como paquete propio fuera del vault y lee el vault como datos

**Fecha:** 2026-11-26 · **Estado:** aceptada

## Contexto

La consola de `segundo-cerebro/00-Meta/consola/` creció en una tarde a nueve módulos sin tests:
`agente.py` de 862 líneas mezclaba tablero, RAG, prompts, cuatro modelos, cuotas y Console;
`RAIZ = Path(__file__).parents[2]` estaba copiado en nueve archivos; el frontmatter se parseaba con
tres implementaciones; `index.html` tenía 1195 líneas. Moshe pidió SOLID/POO, paquetes por módulo,
base de datos y la ubicación `Cenit_Cimientos/herramienta_personal`.

## Decisión

- Paquete `cenit_personal` (src layout, `pyproject.toml` propio, Python ≥ 3.12) con arquitectura
  hexagonal: puertos (`Modelo`, `Decisor`, `Calendario`, `Sincronizable`, `Ensamblador`) y un único
  *Composition Root* (`contenedor.py`).
- El vault es **datos**: se lee por `CENIT_VAULT` a través de `Boveda` (rutas validadas, escritura atómica).
- El repositorio lleva **solo código**: su remoto es de una organización (Teczonic). `.gitignore` bloquea
  las copias de datos que se hicieron al mover la carpeta.
- Migración *Strangler Fig*: la consola vieja sigue disponible hasta que la nueva demuestre paridad.

## Alternativas descartadas

- **Refactorizar en el sitio (00-Meta/consola):** más simple, pero mezcla código con notas y Moshe pidió
  la nueva ubicación.
- **Repositorio nuevo independiente:** el más limpio, pero son dos repos que mantener; se puede extraer
  después sin cambiar el código (ya no depende de rutas relativas al vault).

## Consecuencias

- \+ Cada pieza se prueba aislada (50 pruebas en < 2 s con vault temporal y base en memoria).
- \+ Cambiar de modelo, decisor o calendario es una clase nueva y una línea en el contenedor.
- − Dos ubicaciones: el código en `Cenit_Cimientos`, los datos en el vault. `CENIT_VAULT` es el contrato.
