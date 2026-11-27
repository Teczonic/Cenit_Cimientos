# ADR 0002: SQLite con sincronización en dos sentidos (three-way merge por registro)

**Fecha:** 2026-11-26 · **Estado:** aceptada

## Contexto

Moshe edita su vida en Obsidian (Markdown, git) y ahora también en CENIT. Eligió explícitamente
"SQLite + sincronización" frente a "el Markdown manda". El riesgo conocido de la sincronización en dos
sentidos es perder un cambio cuando los dos lados se editan entre pasadas.

## Decisión

- SQLite (`~/.cenit/cenit.db`, WAL, migraciones versionadas) guarda los registros estructurados:
  cursos, tareas, sesiones, frentes, eventos; más datos de máquina (índice FTS, calibración, ejemplos).
- Cada entidad implementa `Sincronizable` (leer/escribir en Markdown y en la base).
- `MotorSync` compara por clave tres huellas: base (última versión acordada), Markdown y base de datos.
  Un solo lado cambiado → se propaga. Los dos → **conflicto**: no se toca nada y Moshe elige en la
  interfaz. Borrados incluidos.
- El cuerpo libre de diarios y notas **no** se sincroniza: solo se indexa.
- Escrituras de CENIT: *write-through* (base → sync inmediato al Markdown). Lecturas: sync antes.

## Alternativas descartadas

- **El Markdown manda (SQLite derivado):** lo más seguro y simple; descartado por decisión de Moshe.
- **Todo en SQLite:** rompería Obsidian como herramienta de edición.
- **Última escritura gana:** simple, pero pierde datos en silencio.

## Consecuencias

- \+ Invariante probado: nunca se sobrescribe en silencio un lado que cambió.
- \+ La base se reconstruye desde el vault (`python -m cenit_personal reconstruir`).
- − Renombrar una casilla en Obsidian se ve como borrar + crear (la clave es el texto normalizado).
- − Cada formato Markdown sincronizado es un contrato: cambiarlo a mano exige respetar el patrón
  (`- [ ]`, `- ⏱ N min · …`, `^ev-…`).
