import sqlite3
from pathlib import Path
from flask import current_app, g

from config import DATABASE_DIR


def _configure_connection(conn: sqlite3.Connection) -> None:
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA busy_timeout = 5000;")


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        conn = sqlite3.connect(current_app.config["DATABASE_PATH"])
        _configure_connection(conn)
        g.db = conn
    return g.db


def close_db(e=None) -> None:
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def _migrate_existing_schema(conn: sqlite3.Connection) -> None:
    """Apply idempotent column additions for databases created before this schema."""
    user_cols = {
        r["name"] for r in conn.execute("PRAGMA table_info(users)").fetchall()
    }
    if "session_version" not in user_cols:
        conn.execute(
            "ALTER TABLE users ADD COLUMN session_version INTEGER NOT NULL DEFAULT 1"
        )
    if "disabled_at" not in user_cols:
        conn.execute("ALTER TABLE users ADD COLUMN disabled_at TEXT")


def init_db(app, seed: bool = True) -> None:
    db_path = Path(app.config["DATABASE_PATH"])
    db_path.parent.mkdir(parents=True, exist_ok=True)

    schema_sql = (DATABASE_DIR / "schema.sql").read_text(encoding="utf-8")
    conn = sqlite3.connect(str(db_path))
    _configure_connection(conn)
    try:
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.executescript(schema_sql)
        _migrate_existing_schema(conn)

        if seed:
            count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
            if count == 0:
                seed_file = DATABASE_DIR / "seed.sql"
                if seed_file.exists():
                    seed_sql = seed_file.read_text(encoding="utf-8")
                    if seed_sql.strip():
                        conn.executescript(seed_sql)
        conn.commit()
    finally:
        conn.close()
