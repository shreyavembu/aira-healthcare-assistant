"""Generate the human-readable SQL files in database/ from the real application code.

  database/schema.sql          <- the complete current schema, compiled from the SQLAlchemy models (PostgreSQL dialect)
  database/migrations/*.sql    <- each Alembic migration rendered as plain SQL (Alembic "offline" mode)

The SQL files are generated (not hand-written) so they always match what the application actually uses.
tests/test_sql_files.py fails if someone changes a model or migration without regenerating them.

Usage:  cd backend && .venv/bin/python -m scripts.export_sql
"""
import io
import re
from contextlib import redirect_stdout
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateIndex, CreateTable

import app.models  # noqa: F401
from app.database import BACKEND_DIR, Base

DATABASE_DIR = BACKEND_DIR.parent / "database"


def render_schema() -> str:
    dialect = postgresql.dialect()
    out = [
        "-- =====================================================================",
        "-- AIRA database schema (PostgreSQL) — GENERATED FILE, do not edit by hand.",
        "-- Source of truth: backend/app/models/*.py (SQLAlchemy).",
        "-- Regenerate with: cd backend && .venv/bin/python -m scripts.export_sql",
        "-- To CHANGE the schema, add an Alembic migration (see database/README.md);",
        "-- this file shows the result of applying every migration in database/migrations/.",
        "-- =====================================================================",
        "",
    ]
    for table in Base.metadata.sorted_tables:  # parents before children (foreign-key order)
        out.append(f"-- Table: {table.name}" + (f" — {table.comment}" if table.comment else ""))
        ddl = str(CreateTable(table).compile(dialect=dialect)).strip()
        out.append(re.sub(r"\n\s*\n", "\n", ddl) + ";")
        for index in sorted(table.indexes, key=lambda i: i.name):
            out.append(str(CreateIndex(index).compile(dialect=dialect)).strip() + ";")
        out.append("")
    out += [
        "-- Alembic's bookkeeping table: stores the migration version this database is at.",
        "CREATE TABLE alembic_version (",
        "\tversion_num VARCHAR(32) NOT NULL,",
        "\tCONSTRAINT alembic_version_pkc PRIMARY KEY (version_num)",
        ");",
        "",
    ]
    return "\n".join(out)


def render_migrations() -> dict[str, str]:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    cfg.set_main_option("sqlalchemy.url", "postgresql+psycopg://")  # offline: no connection is made
    cfg.attributes["configure_logger"] = False
    script = ScriptDirectory.from_config(cfg)
    files: dict[str, str] = {}
    for rev in reversed(list(script.walk_revisions())):  # oldest first
        buf = io.StringIO()
        with redirect_stdout(buf):
            command.upgrade(cfg, f"{rev.down_revision or 'base'}:{rev.revision}" if rev.down_revision else rev.revision, sql=True)
        body = re.sub(r"-- Running upgrade.*\n", "", buf.getvalue())
        name = Path(rev.path).stem
        header = (f"-- Migration {rev.revision}: {rev.doc}\n"
                  f"-- GENERATED from backend/migrations/versions/{name}.py (Alembic offline mode). Do not edit by hand.\n"
                  f"-- Previous version: {rev.down_revision or '(empty database)'}\n\n")
        files[f"{name}.sql"] = header + body.strip() + "\n"
    return files


def main() -> None:
    (DATABASE_DIR / "migrations").mkdir(parents=True, exist_ok=True)
    (DATABASE_DIR / "schema.sql").write_text(render_schema())
    for name, sql in render_migrations().items():
        (DATABASE_DIR / "migrations" / name).write_text(sql)
    print(f"Wrote {DATABASE_DIR / 'schema.sql'} and {len(list((DATABASE_DIR / 'migrations').glob('*.sql')))} migration files")


if __name__ == "__main__":
    main()
