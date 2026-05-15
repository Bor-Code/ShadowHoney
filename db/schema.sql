PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS connections (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id    TEXT NOT NULL UNIQUE,
    src_ip        TEXT NOT NULL,
    src_port      INTEGER,
    dst_port      INTEGER NOT NULL,
    protocol      TEXT NOT NULL,
    country       TEXT,
    city          TEXT,
    lat           REAL,
    lon           REAL,
    started_at    TEXT NOT NULL DEFAULT (datetime('now')),
    ended_at      TEXT,
    duration_sec  REAL,
    status        TEXT DEFAULT 'open'
);

CREATE TABLE IF NOT EXISTS credentials (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id    TEXT NOT NULL REFERENCES connections(session_id),
    src_ip        TEXT NOT NULL,
    protocol      TEXT NOT NULL,
    username      TEXT,
    password      TEXT,
    success       INTEGER DEFAULT 0,
    attempt_no    INTEGER DEFAULT 1,
    captured_at   TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS commands (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id    TEXT NOT NULL REFERENCES connections(session_id),
    src_ip        TEXT NOT NULL,
    command       TEXT NOT NULL,
    response      TEXT,
    is_dangerous  INTEGER DEFAULT 0,
    executed_at   TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS http_requests (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id    TEXT REFERENCES connections(session_id),
    src_ip        TEXT NOT NULL,
    method        TEXT NOT NULL,
    path          TEXT NOT NULL,
    headers       TEXT,
    body          TEXT,
    user_agent    TEXT,
    status_code   INTEGER DEFAULT 200,
    captured_at   TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS alerts (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    alert_type    TEXT NOT NULL,
    severity      TEXT NOT NULL DEFAULT 'medium',
    src_ip        TEXT,
    session_id    TEXT,
    message       TEXT NOT NULL,
    notified      INTEGER DEFAULT 0,
    created_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS ip_stats (
    ip                TEXT PRIMARY KEY,
    first_seen        TEXT NOT NULL DEFAULT (datetime('now')),
    last_seen         TEXT NOT NULL DEFAULT (datetime('now')),
    total_connections INTEGER DEFAULT 1,
    total_credentials INTEGER DEFAULT 0,
    total_commands    INTEGER DEFAULT 0,
    threat_score      REAL DEFAULT 0.0
);
