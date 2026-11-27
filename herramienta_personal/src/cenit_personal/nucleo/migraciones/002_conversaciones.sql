-- 002: conversaciones guardadas (chat de CENIT y Console), 2026-11-27.
CREATE TABLE conversaciones (
    id          TEXT PRIMARY KEY,                -- 32 hex
    tipo        TEXT NOT NULL CHECK (tipo IN ('chat', 'consola')),
    titulo      TEXT NOT NULL,
    creada      TEXT NOT NULL,
    actualizada TEXT NOT NULL
);
CREATE INDEX idx_conversaciones_actualizada ON conversaciones(actualizada);
CREATE TABLE mensajes (
    id              INTEGER PRIMARY KEY,
    conversacion_id TEXT NOT NULL REFERENCES conversaciones(id) ON DELETE CASCADE,
    rol             TEXT NOT NULL CHECK (rol IN ('user', 'assistant')),
    contenido       TEXT NOT NULL,
    fuentes         TEXT NOT NULL DEFAULT '[]',  -- JSON [{nombre, ruta}]
    creado          TEXT NOT NULL
);
CREATE INDEX idx_mensajes_conversacion ON mensajes(conversacion_id, id);
