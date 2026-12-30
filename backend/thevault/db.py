import logging
from collections.abc import Iterator

from sqlalchemy import Executable, create_engine, event
from sqlalchemy.exc import OperationalError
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


# How long a note that doesn't matter (when a sign-in or key was last used)
# waits for the database before it is skipped.
NOTE_WAIT_MS = 100


def note_quietly(db: Session, statement: Executable) -> bool:
    """A small bookkeeping write that must never hold up or fail the request
    it rides on. It goes on a connection of its own, waits at most
    NOTE_WAIT_MS for the database, and is skipped (rolled back) when the
    database is busy. A row deleted meanwhile is simply not updated. Says
    whether it was written."""
    with db.get_bind().engine.connect() as conn:
        conn.exec_driver_sql(f"PRAGMA busy_timeout = {NOTE_WAIT_MS}")
        try:
            conn.execute(statement)
            conn.commit()
            return True
        except OperationalError:
            conn.rollback()
            log.debug("Skipped a note: the database was busy")
            return False
        finally:
            conn.exec_driver_sql(f"PRAGMA busy_timeout = {BUSY_SECONDS * 1000}")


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
