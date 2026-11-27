# CENIT — herramienta personal

Chat, Console (Antigravity), Estudio, Análisis (Lupa + Log) y Agenda, **conectados al segundo cerebro**
(vault de Obsidian). Versión 3: reescrita el 2026-11-26 desde `segundo-cerebro/00-Meta/consola/`.

> **Solo código.** Este repositorio pertenece a una organización: aquí no van datos personales. CENIT lee el
> vault desde `CENIT_VAULT` y guarda su base en `%USERPROFILE%\.cenit\cenit.db`.

## Arrancar

```powershell
.\iniciar.cmd          # la primera vez crea .venv e instala; abre http://127.0.0.1:7373
```

| Comando | Qué hace |
|---|---|
| `python -m cenit_personal servir` | Servidor + navegador (`--sin-navegador` para no abrirlo) |
| `python -m cenit_personal sync` | Una pasada de sincronización Markdown ⇄ SQLite |
| `python -m cenit_personal reconstruir` | Índice FTS + sincronización completa desde el vault |
| `python -m cenit_personal.analisis.evaluar log --motor laya` | Banco de pruebas del Log |
| `pytest` | Pruebas (vault temporal, base en memoria) |

Variables: ver `.env.example` (solo nombres; los valores los pones tú en tu entorno).

## Arquitectura

Hexagonal (*Ports and Adapters*) con *Composition Root*: `contenedor.py` es el único archivo que
conoce las clases concretas; los servicios reciben sus dependencias por constructor.

```
src/cenit_personal/
├─ config.py        Ajustes inmutables desde el entorno
├─ contenedor.py    Composition root (inyección de dependencias)
├─ app.py           FastAPI: TrustedHost, errores uniformes, routers /api/v1, estáticos
├─ nucleo/          errores · db (SQLite + migraciones + Unidad de Trabajo) · cache (por mtime y TTL)
│                   boveda/ (rutas seguras, Markdown, índice FTS5 incremental, privacidad)
│                   sync (three-way merge Markdown ⇄ SQLite) · diario
├─ tablero/         frentes (progress.md ⇄ tabla) y pilares
├─ consola/         modelos/ (puerto Modelo: Gemini · Antigravity con relevo de cuotas · Ollama · SinModelo)
│                   contexto (prompt por bloques + RAG) · restauracion (Memento + checklist) · herramientas
├─ estudio/         cursos y tareas (plan-estudio.md ⇄ tablas) · sesiones (diario ## Estudio ⇄ tabla)
├─ analisis/        decisor (Reglas · Laya sidecar) · lupa · calibracion (isotónica, ECE) · log · evaluar
├─ agenda/          ritmo (AGENTS.md §5) · eventos (00-Meta/agenda/AAAA-MM.md ⇄ tabla) · Google Calendar
└─ static/          index.html · css/ · js/ (ES modules sin compilar, comunicados por un mediador)
```

### Datos

| Dato | Fuente | Sincronización |
|---|---|---|
| Cursos y tareas | `03-Recursos/aprendizaje/plan-estudio.md` | Dos sentidos |
| Sesiones de estudio | `05-Diario/AAAA-MM-DD.md` → `## Estudio` | Dos sentidos |
| Frentes (estado, pilar, siguiente acción) | `01-Proyectos/*/progress.md` | Dos sentidos (crear/borrar proyectos: solo Obsidian) |
| Eventos y recordatorios | `00-Meta/agenda/AAAA-MM.md` (`^ev-…` al final de la línea) | Dos sentidos |
| Eventos de Google | Google Calendar (cuenta personal) | Se traen a la base |
| Calibración, ejemplos del Log, índice | Solo SQLite | — |

**Conflictos:** si el mismo dato cambió en Obsidian y en CENIT desde la última sincronización, no se toca
ningún lado: aparece un aviso y tú eliges (`/api/v1/sync/conflictos`). Ver `docs/adr/0002`.

### API (`/docs` para OpenAPI)

`/api/v1/estado · chat · consola · consola/revertir · diario · herramientas[/ejecutar] · conversaciones[/{id}]`
`/api/v1/tablero · tablero/frentes/{clave} · sync · sync/conflictos[/{id}] · indice/huerfanas`
`/api/v1/estudio · estudio/{lista} · estudio/{lista}/{i} · estudio/sesiones/nueva · estudio/notas/nueva`
`/api/v1/analisis/prompt/{armar,armar-consola,analizar,corregir} · analisis/laya · analisis/calibracion/{motor} · analisis/log[/confirmar]`
`/api/v1/agenda/{dia,semana,proximos,linea} · agenda/eventos[/{clave}] · agenda/google[/conectar,/traer]`

Errores: `{error, detalle}` con 400 (Host ajeno), 404, 409, 410, 422 o 503.

## Seguridad

- Solo `127.0.0.1` (TrustedHost contra *DNS rebinding*). Laya también: `LAYA_HOST=127.0.0.1` (su valor por defecto es `0.0.0.0`).
- Antigravity siempre con `--sandbox`; nunca `--dangerously-skip-permissions`. Prompt como un solo argumento, sin shell.
- Ninguna ruta sale del vault (validación contra path traversal); escritura atómica.
- Notas de Xertify filtradas del chat salvo que las incluyas a propósito.
- Ningún valor de credencial en el repositorio: solo nombres de variables.
