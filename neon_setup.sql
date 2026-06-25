-- ╔══════════════════════════════════════════════════════════╗
-- ║   Script SQL — Neon (PostgreSQL)                         ║
-- ║   Algoritmo de Cristian — Simulador Web                  ║
-- ╚══════════════════════════════════════════════════════════╝
--
-- Ejecutar con el botón "Run" (▶) en el SQL Editor de Neon.
-- NO usar "Explain".
-- app.py crea estas tablas automáticamente al iniciar,
-- pero puedes correr este script para crearlas manualmente.

-- ── Tabla 1: Sesiones de usuario ───────────────────────────
CREATE TABLE IF NOT EXISTS sesiones_cristian (
    id         SERIAL PRIMARY KEY,
    session_id VARCHAR(64)  NOT NULL UNIQUE,
    creada_en  TIMESTAMP    NOT NULL DEFAULT NOW(),
    ip_origen  VARCHAR(45)  NULL
);

-- ── Tabla 2: Eventos de sincronización ─────────────────────
CREATE TABLE IF NOT EXISTS eventos_cristian (
    id            SERIAL PRIMARY KEY,
    session_id    VARCHAR(64) NOT NULL REFERENCES sesiones_cristian(session_id),
    fecha_hora    TIMESTAMP   NOT NULL DEFAULT NOW(),
    rtt_ms        INTEGER     NOT NULL,
    t_min_ms      INTEGER     NOT NULL,
    precision_ms  FLOAT       NOT NULL,
    t_server      FLOAT       NOT NULL,
    t_new         FLOAT       NOT NULL,
    hora_servidor VARCHAR(20) NOT NULL,
    detalle       VARCHAR(255) NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_eventos_session ON eventos_cristian (session_id);
CREATE INDEX IF NOT EXISTS idx_eventos_fecha   ON eventos_cristian (fecha_hora);

-- ── Consultas útiles ───────────────────────────────────────
-- Ver todas las sesiones:
--   SELECT * FROM sesiones_cristian ORDER BY creada_en DESC;
--
-- Ver eventos recientes:
--   SELECT * FROM eventos_cristian ORDER BY fecha_hora DESC LIMIT 50;
--
-- Ver eventos con su sesión:
--   SELECT e.fecha_hora, e.rtt_ms, e.precision_ms, e.detalle, s.ip_origen
--   FROM eventos_cristian e
--   JOIN sesiones_cristian s ON s.session_id = e.session_id
--   ORDER BY e.fecha_hora DESC LIMIT 50;
