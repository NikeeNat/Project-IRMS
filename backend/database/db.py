
import sqlite3
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

from flask import current_app, g
from config import DATABASE_DIR


def _using_postgres():
    return bool(current_app.config.get("DATABASE_URL"))


def get_db():
    if "db" not in g:
        if _using_postgres():
            g.db = psycopg.connect(
                current_app.config["DATABASE_URL"],
                row_factory=dict_row,
                connect_timeout=10,
            )
        else:
            db_path = Path(current_app.config["DATABASE_PATH"])
            db_path.parent.mkdir(parents=True, exist_ok=True)

            conn = sqlite3.connect(str(db_path))
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON;")
            conn.execute("PRAGMA busy_timeout = 5000;")
            g.db = conn

    return g.db


def close_db(e=None):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def _migrate_existing_schema(conn):
    user_cols = {
        r["name"]
        for r in conn.execute("PRAGMA table_info(users)").fetchall()
    }

    if "session_version" not in user_cols:
        conn.execute(
            "ALTER TABLE users ADD COLUMN session_version "
            "INTEGER NOT NULL DEFAULT 1"
        )

    if "disabled_at" not in user_cols:
        conn.execute(
            "ALTER TABLE users ADD COLUMN disabled_at TEXT"
        )


def init_db(app, seed=True):
    if app.config.get("DATABASE_URL"):
        # Supabase PostgreSQL schema is managed separately.
        # Do not run the SQLite schema or seed file against PostgreSQL.
        conn = psycopg.connect(
            app.config["DATABASE_URL"],
            row_factory=dict_row,
            connect_timeout=10,
        )
        try:
            conn.execute("SELECT 1")
        finally:
            conn.close()

        return

    db_path = Path(app.config["DATABASE_PATH"])
    db_path.parent.mkdir(parents=True, exist_ok=True)

    schema_sql = (
        DATABASE_DIR / "schema.sql"
    ).read_text(encoding="utf-8")

    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")

    try:
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.executescript(schema_sql)
        _migrate_existing_schema(conn)

        if seed:
            count = conn.execute(
                "SELECT COUNT(*) FROM users"
            ).fetchone()[0]

            if count == 0:
                seed_file = DATABASE_DIR / "seed.sql"

                if seed_file.exists():
                    seed_sql = seed_file.read_text(
                        encoding="utf-8"
                    )

                    if seed_sql.strip():
                        conn.executescript(seed_sql)

        conn.commit()
    finally:
        conn.close()
