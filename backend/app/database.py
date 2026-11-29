from collections.abc import Generator
from pathlib import Path

from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings

BACKEND_DIR = Path(__file__).resolve().parent.parent
BASELINE_REVISION = "0001"


class Base(DeclarativeBase):
    pass


def _make_engine(url: str):
    kwargs: dict = {"pool_pre_ping": True}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
    return create_engine(url, **kwargs)


engine = _make_engine(get_settings().database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def alembic_config():
    from alembic.config import Config

    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    cfg.set_main_option("sqlalchemy.url", get_settings().database_url.replace("%", "%%"))
    cfg.attributes["configure_logger"] = False  # keep the application's logging configuration
    return cfg


def init_db() -> None:
    """Bring the database schema up to date using versioned Alembic migrations.

    - Empty database                        -> all migrations run (0001 baseline, then later ones).
    - Database created by the old prototype -> it already matches 0001, so it is *stamped* 0001
      (no tables touched), then only the newer migrations run. Existing rows are never dropped.
    """
    from alembic import command

    import app.models  # noqa: F401

    cfg = alembic_config()
    tables = set(inspect(engine).get_table_names())
    with engine.begin() as connection:
        cfg.attributes["connection"] = connection
        if "alembic_version" not in tables and "users" in tables:
            command.stamp(cfg, BASELINE_REVISION)
        command.upgrade(cfg, "head")
