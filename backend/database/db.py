import sqlite3
from pathlib import Path
from flask import current_app, g

from config import DATABASE_DIR


class _PgRow(dict):
    """Dict-like row that also supports positional integer indexing like sqlite3.Row."""

    def __init__(self, columns, values):
        super().__init__(zip(columns, values))
        self._values = tuple(values)

    def __getitem__(self, key):
        if isinstance(key, (int, slice)):
            return self._values[key]
        return super().__getitem__(key)


def _pg_row_factory(cursor):
    if cursor.description is None:
        return lambda values: values
    columns = [col.name for col in cursor.description]
    return lambda values: _PgRow(columns, values)


def _translate_sql_to_pg(sql: str) -> str:
    """Convert sqlite '?' placeholders to psycopg '%s' outside quoted strings."""
    out = []
    in_single = False
    in_double = False
    i = 0
    n = len(sql)
    while i < n:
        ch = sql[i]
        if ch == "'" and not in_double:
            out.append(ch)
            if in_single and i + 1 < n and sql[i + 1] == "'":
                out.append("'")
                i += 2
                continue
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
            out.append(ch)
        elif ch == "?" and not in_single and not in_double:
            out.append("%s")
        else:
            out.append(ch)
        i += 1
    return "".join(out)


def _split_sql_statements(sql: str, skip_pragma: bool = False) -> list[str]:
    """Split a SQL script on top-level semicolons, optionally skipping PRAGMA statements."""
    statements = []
    buf = []
    in_single = False
    in_double = False
    i = 0
    n = len(sql)
    while i < n:
        ch = sql[i]
        if ch == "'" and not in_double:
            buf.append(ch)
            if in_single and i + 1 < n and sql[i + 1] == "'":
                buf.append("'")
                i += 2
                continue
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
            buf.append(ch)
        elif ch == ";" and not in_single and not in_double:
            stmt = "".join(buf).strip()
            buf = []
            if stmt:
                if skip_pragma and stmt.upper().startswith("PRAGMA "):
                    i += 1
                    continue
                statements.append(stmt)
            i += 1
            continue
        else:
            buf.append(ch)
        i += 1
    tail = "".join(buf).strip()
    if tail and not (skip_pragma and tail.upper().startswith("PRAGMA ")):
        statements.append(tail)
    return statements


def is_unique_violation(exc: Exception) -> bool:
    """Return True for SQLite IntegrityError or Postgres UniqueViolation (23505)."""
    return isinstance(exc, sqlite3.IntegrityError) or (
        getattr(exc, "sqlstate", None) == "23505"
    )


class DBConnection:
    """Thin adapter unifying sqlite3 and psycopg connections behind one interface."""

    def __init__(self, conn, is_postgres: bool = False):
        self._conn = conn
        self.is_postgres = is_postgres

    def execute(self, sql: str, params=()):
        if self.is_postgres:
            pg_sql = _translate_sql_to_pg(sql)
            return self._conn.execute(pg_sql, tuple(params) if params else None)
        return self._conn.execute(sql, tuple(params))

    def insert_returning_id(self, sql: str, params=()) -> int:
        if self.is_postgres:
            pg_sql = _translate_sql_to_pg(sql.rstrip().rstrip(";")) + " RETURNING id"
            row = self._conn.execute(pg_sql, tuple(params)).fetchone()
            return int(row[0])
        cur = self._conn.execute(sql, tuple(params))
        return int(cur.lastrowid)

    def commit(self) -> None:
        self._conn.commit()

    def rollback(self) -> None:
        self._conn.rollback()

    def close(self) -> None:
        self._conn.close()


def _configure_sqlite_connection(conn: sqlite3.Connection) -> None:
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA busy_timeout = 5000;")


def _connect_postgres(db_url: str) -> DBConnection:
    import psycopg

    conn = psycopg.connect(db_url, row_factory=_pg_row_factory, connect_timeout=10)
    return DBConnection(conn, is_postgres=True)


def _connect_sqlite(db_path: str) -> DBConnection:
    conn = sqlite3.connect(db_path)
    _configure_sqlite_connection(conn)
    return DBConnection(conn, is_postgres=False)


def get_db() -> DBConnection:
    if "db" not in g:
        db_url = current_app.config.get("DATABASE_URL") or ""
        if db_url:
            g.db = _connect_postgres(db_url)
        else:
            g.db = _connect_sqlite(current_app.config["DATABASE_PATH"])
    return g.db


def close_db(e=None) -> None:
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def _migrate_existing_sqlite_schema(conn: sqlite3.Connection) -> None:
    """Apply idempotent column additions for SQLite databases created before this schema."""
    user_cols = {
        r["name"] for r in conn.execute("PRAGMA table_info(users)").fetchall()
    }
    if "session_version" not in user_cols:
        conn.execute(
            "ALTER TABLE users ADD COLUMN session_version INTEGER NOT NULL DEFAULT 1"
        )
    if "disabled_at" not in user_cols:
        conn.execute("ALTER TABLE users ADD COLUMN disabled_at TEXT")

    inc_cols = {
        r["name"] for r in conn.execute("PRAGMA table_info(incidents)").fetchall()
    }
    if "evidence_mime" not in inc_cols:
        conn.execute(
            "ALTER TABLE incidents ADD COLUMN evidence_mime TEXT NOT NULL DEFAULT ''"
        )
    if "evidence_data" not in inc_cols:
        conn.execute("ALTER TABLE incidents ADD COLUMN evidence_data BLOB")


def _init_postgres_db(db_url: str, seed: bool = True) -> None:
    schema_sql = (DATABASE_DIR / "schema_postgres.sql").read_text(encoding="utf-8")
    db = _connect_postgres(db_url)
    try:
        # Serialize concurrent cold-start DDL and seeding across serverless instances
        db.execute("SELECT pg_advisory_xact_lock(728391042)")
        for stmt in _split_sql_statements(schema_sql):
            db.execute(stmt)
        # Idempotent migration for existing Postgres databases
        db.execute(
            "ALTER TABLE incidents ADD COLUMN IF NOT EXISTS evidence_mime TEXT NOT NULL DEFAULT ''"
        )
        db.execute(
            "ALTER TABLE incidents ADD COLUMN IF NOT EXISTS evidence_data BYTEA"
        )

        if seed:
            count = db.execute("SELECT COUNT(*) FROM users").fetchone()[0]
            if count == 0:
                seed_file = DATABASE_DIR / "seed.sql"
                if seed_file.exists():
                    seed_sql = seed_file.read_text(encoding="utf-8")
                    for stmt in _split_sql_statements(seed_sql, skip_pragma=True):
                        db.execute(stmt)
                    for tbl in ("users", "incidents", "incident_timeline"):
                        db.execute(
                            f"SELECT setval(pg_get_serial_sequence('{tbl}', 'id'), "
                            f"COALESCE((SELECT MAX(id) FROM {tbl}), 1), "
                            f"(SELECT MAX(id) IS NOT NULL FROM {tbl}))"
                        )
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def _init_sqlite_db(db_path: Path, seed: bool = True) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    schema_sql = (DATABASE_DIR / "schema.sql").read_text(encoding="utf-8")
    conn = sqlite3.connect(str(db_path))
    _configure_sqlite_connection(conn)
    try:
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.executescript(schema_sql)
        _migrate_existing_sqlite_schema(conn)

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


def init_db(app, seed: bool = True) -> None:
    db_url = app.config.get("DATABASE_URL") or ""
    if db_url:
        _init_postgres_db(db_url, seed=seed)
    else:
        _init_sqlite_db(Path(app.config["DATABASE_PATH"]), seed=seed)
