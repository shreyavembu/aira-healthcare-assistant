"""The SQL files in database/ must match the real models and migrations (no second, conflicting schema)."""
from scripts.export_sql import DATABASE_DIR, render_migrations, render_schema


def test_schema_sql_matches_models():
    assert (DATABASE_DIR / "schema.sql").read_text() == render_schema(), \
        "database/schema.sql is out of date — run: cd backend && .venv/bin/python -m scripts.export_sql"


def test_migration_sql_files_match_alembic():
    rendered = render_migrations()
    on_disk = {p.name: p.read_text() for p in (DATABASE_DIR / "migrations").glob("*.sql")}
    assert on_disk == rendered, "database/migrations/*.sql are out of date — run: cd backend && .venv/bin/python -m scripts.export_sql"


def test_models_and_migrations_agree(tmp_path):
    """Alembic 'check': applying every migration gives exactly the schema the models describe."""
    from alembic import command
    from alembic.config import Config

    from app.database import BACKEND_DIR

    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{tmp_path}/check.db")
    cfg.attributes["configure_logger"] = False
    command.upgrade(cfg, "head")
    command.check(cfg)  # raises if the models contain changes that no migration creates
