-- 001: esquema inicial de CENIT (2026-11-26).
-- Índice del vault (derivado: se reconstruye desde el Markdown)
CREATE TABLE notas (
    ruta        TEXT PRIMARY KEY,
    nombre      TEXT NOT NULL,
    carpeta     TEXT NOT NULL,
    tipo        TEXT, estado TEXT, area TEXT, actualizado TEXT,
    mtime       REAL NOT NULL,
    bytes       INTEGER NOT NULL
);
CREATE INDEX idx_notas_nombre ON notas(nombre);
CREATE TABLE enlaces (
    origen  TEXT NOT NULL,
    destino TEXT NOT NULL,
    PRIMARY KEY (origen, destino)
);
CREATE INDEX idx_enlaces_destino ON enlaces(destino);
CREATE VIRTUAL TABLE texto USING fts5(ruta UNINDEXED, nombre, contenido,
                                      tokenize = 'unicode61 remove_diacritics 2');

-- Sincronización en dos sentidos (three-way merge): huella de la última versión acordada
CREATE TABLE sync_base (
    entidad TEXT NOT NULL,
    clave   TEXT NOT NULL,
    huella  TEXT NOT NULL,
    PRIMARY KEY (entidad, clave)
);
CREATE TABLE conflictos (
    id       INTEGER PRIMARY KEY,
    entidad  TEXT NOT NULL,
    clave    TEXT NOT NULL,
    md       TEXT,               -- JSON del registro en el Markdown (NULL = borrado)
    db       TEXT,               -- JSON del registro en la base (NULL = borrado)
    creado   TEXT NOT NULL,
    resuelto TEXT                -- 'md' | 'db' | NULL mientras esté abierto
);
CREATE UNIQUE INDEX idx_conflicto_abierto ON conflictos(entidad, clave) WHERE resuelto IS NULL;

-- Tablero: frentes (progress.md de cada proyecto)
CREATE TABLE frentes (
    clave            TEXT PRIMARY KEY,   -- carpeta del proyecto
    estado           TEXT NOT NULL,
    area             TEXT NOT NULL DEFAULT '',
    pilar            TEXT NOT NULL DEFAULT '',
    siguiente_accion TEXT NOT NULL DEFAULT ''
);

-- Estudio
CREATE TABLE cursos (
    clave TEXT PRIMARY KEY, texto TEXT NOT NULL, hecho INTEGER NOT NULL DEFAULT 0, orden INTEGER NOT NULL
);
CREATE TABLE tareas (
    clave TEXT PRIMARY KEY, texto TEXT NOT NULL, hecho INTEGER NOT NULL DEFAULT 0, orden INTEGER NOT NULL
);
CREATE TABLE sesiones (
    clave   TEXT PRIMARY KEY,            -- fecha|hora|curso
    fecha   TEXT NOT NULL,
    hora    TEXT NOT NULL,
    minutos INTEGER NOT NULL CHECK (minutos BETWEEN 1 AND 600),
    tipo    TEXT NOT NULL CHECK (tipo IN ('avanzar', 'consumir')),
    curso   TEXT NOT NULL DEFAULT '',
    tarea   TEXT NOT NULL DEFAULT ''
);
CREATE INDEX idx_sesiones_fecha ON sesiones(fecha);

-- Análisis
CREATE TABLE correcciones (
    id INTEGER PRIMARY KEY, fecha TEXT NOT NULL, motor TEXT NOT NULL, nivel TEXT NOT NULL,
    pregunta TEXT NOT NULL, texto TEXT NOT NULL,
    crudo REAL NOT NULL CHECK (crudo BETWEEN 0 AND 1),
    p_moshe REAL NOT NULL CHECK (p_moshe BETWEEN 0 AND 1)
);
CREATE TABLE calibradores (
    motor TEXT PRIMARY KEY, puntos TEXT NOT NULL, n INTEGER NOT NULL, fecha TEXT NOT NULL
);
CREATE TABLE ejemplos_log (
    id INTEGER PRIMARY KEY, fecha TEXT NOT NULL, motor TEXT NOT NULL, frase TEXT NOT NULL,
    propuesta TEXT NOT NULL, confirmada TEXT NOT NULL, p REAL NOT NULL
);

-- Agenda (eventos y recordatorios; los de Google llevan su id)
CREATE TABLE eventos (
    clave        TEXT PRIMARY KEY,       -- ^id del bloque en el Markdown
    fecha        TEXT NOT NULL,
    inicio       TEXT NOT NULL DEFAULT '',
    fin          TEXT NOT NULL DEFAULT '',
    titulo       TEXT NOT NULL,
    pilar        TEXT NOT NULL DEFAULT '',
    recordar_min INTEGER,
    origen       TEXT NOT NULL DEFAULT 'local' CHECK (origen IN ('local', 'google')),
    google_id    TEXT
);
CREATE INDEX idx_eventos_fecha ON eventos(fecha);
