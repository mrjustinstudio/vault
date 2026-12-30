import logging
from collections.abc import Iterator

from sqlalchemy import create_engine, event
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
    """Make or upgrade the database (migrations.py), backing it up first.
    Raises migrations.StartProblem when that can't be done; main.py then
    shows the problem on every page."""
    from . import migrations, models  # noqa: F401  (models registers the tables)

    settings.data_dir.mkdir(parents=True, exist_ok=True)
    migrations.upgrade(settings.db_path)


def get_session() -> Iterator[Session]:
    with SessionLocal() as session:
        yield session
