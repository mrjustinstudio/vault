import logging
from collections.abc import Iterator

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import settings

log = logging.getLogger(__name__)

# How long a write waits for another one to finish before SQLite gives up
# with "database is locked". Python's own default is 5 seconds.
BUSY_SECONDS = 30


class Base(DeclarativeBase):
    pass


def _engine():
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    eng = create_engine(
        f"sqlite:///{settings.db_path}",
        future=True,
        connect_args={"check_same_thread": False, "timeout": BUSY_SECONDS},
    )

    @event.listens_for(eng, "connect")
    def _pragmas(dbapi_conn, _record):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.execute("PRAGMA journal_mode=WAL")
        cur.close()

    return eng


engine = _engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def init_db() -> None:
    from . import models  # noqa: F401  (registers the tables)

    Base.metadata.create_all(engine)
    _add_missing_columns()


def _add_missing_columns() -> None:
    """Forward-only migration for new nullable columns: create_all makes new
    tables but never alters existing ones."""
    inspector = inspect(engine)
    with engine.begin() as conn:
        for table in Base.metadata.sorted_tables:
            if not inspector.has_table(table.name):
                continue
            existing = {c["name"] for c in inspector.get_columns(table.name)}
            for column in table.columns:
                if column.name in existing:
                    continue
                if not column.nullable:
                    log.warning("schema: cannot add NOT NULL column %s.%s", table.name, column.name)
                    continue
                type_str = column.type.compile(dialect=engine.dialect)
                conn.execute(text(f"ALTER TABLE {table.name} ADD COLUMN {column.name} {type_str}"))
                log.info("schema: added %s.%s (%s)", table.name, column.name, type_str)


def get_session() -> Iterator[Session]:
    with SessionLocal() as session:
        yield session
