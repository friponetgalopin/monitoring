"""SQLite sans ORM : une connexion par requête, requêtes paramétrées, migrations additives."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager

from app import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

-- Essais ratés du code d'accès, pour bloquer une IP 15 min après 5 échecs.
CREATE TABLE IF NOT EXISTS attempt (
    ip TEXT NOT NULL,
    at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS attempt_ip ON attempt(ip, at);

-- Une ligne par page vue, tirée des journaux Caddy. Jamais d'IP : visitor est une empreinte salée du jour.
CREATE TABLE IF NOT EXISTS view (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    day      TEXT NOT NULL,
    site     TEXT NOT NULL,
    path     TEXT NOT NULL,
    referrer TEXT NOT NULL DEFAULT '',
    device   TEXT NOT NULL,
    visitor  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS view_site_day ON view(site, day);

-- Où on s'est arrêté dans chaque journal (un nouvel inode = fichier renouvelé, on repart de 0).
CREATE TABLE IF NOT EXISTS log_position (
    file   TEXT PRIMARY KEY,
    inode  INTEGER NOT NULL,
    offset INTEGER NOT NULL
);

-- Mesures de la machine, chaque minute (UTC). net_* : octets cumulés depuis le démarrage du VPS.
CREATE TABLE IF NOT EXISTS machine_sample (
    at     TEXT PRIMARY KEY,
    cpu    REAL NOT NULL,
    mem    REAL NOT NULL,
    disk   REAL NOT NULL,
    net_rx INTEGER NOT NULL,
    net_tx INTEGER NOT NULL
);

-- Mesures de chaque projet, chaque minute. cpu_usec : temps CPU cumulé de ses instances (cgroups).
CREATE TABLE IF NOT EXISTS project_sample (
    at       TEXT NOT NULL,
    project  TEXT NOT NULL,
    up       INTEGER NOT NULL,
    mem      INTEGER,
    cpu_usec INTEGER,
    PRIMARY KEY (project, at)
);
"""


def connect() -> sqlite3.Connection:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(config.DB_PATH, timeout=10, isolation_level=None)  # transactions explicites
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=5000")
    conn.execute("PRAGMA synchronous=NORMAL")
    return conn


def get_db() -> Iterator[sqlite3.Connection]:
    """Dépendance FastAPI : conn=Depends(db.get_db)."""
    conn = connect()
    try:
        yield conn
    finally:
        conn.close()


@contextmanager
def transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """Plusieurs écritures liées : with db.transaction(conn): ..."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    conn.execute("COMMIT")


def columns(conn: sqlite3.Connection, table: str) -> set[str]:
    return {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}


def _migrate(conn: sqlite3.Connection) -> None:
    """Évolutions du schéma : uniquement ajouter (colonne absente, ligne absente). Jamais DROP ni RENAME.

    Exemple :
        if "photo" not in columns(conn, "item"):
            conn.execute("ALTER TABLE item ADD COLUMN photo TEXT")
    Chaque migration a son test dans tests/test_migration.py.
    """


def init() -> None:
    """Crée ou met à jour la base. Idempotent : lancé à chaque déploiement."""
    conn = connect()
    try:
        conn.executescript(SCHEMA)
        _migrate(conn)
    finally:
        conn.close()


def setting(conn: sqlite3.Connection, key: str, default: str | None = None) -> str | None:
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else default


def set_setting(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute(
        "INSERT INTO settings(key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value),
    )
