from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker


class Base(DeclarativeBase):
    pass


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def make_sessions(database_url: str) -> sessionmaker:
    is_sqlite = database_url.startswith("sqlite")
    kwargs: dict = {"pool_pre_ping": True, "hide_parameters": True}
    if is_sqlite:
        if database_url.startswith("sqlite:///") and not database_url.startswith("sqlite:///:memory:"):
            db_file = Path(database_url.removeprefix("sqlite:///"))
            db_file.parent.mkdir(parents=True, exist_ok=True)
        kwargs["connect_args"] = {"check_same_thread": False}
    engine = create_engine(database_url, **kwargs)
    if is_sqlite:
        @event.listens_for(engine, "connect")
        def _set_sqlite_pragmas(dbapi_connection, _):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            if database_url != "sqlite://" and ":memory:" not in database_url:
                cursor.execute("PRAGMA journal_mode=WAL")
            cursor.close()
    return sessionmaker(engine)
