import logging
from collections.abc import Iterator

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from clearpath.config import get_settings


class Base(DeclarativeBase):
    pass


_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def get_engine() -> Engine:
    global _engine, _session_factory
    if _engine is None:
        _engine = create_engine(get_settings().database_url, pool_pre_ping=True)
        _session_factory = sessionmaker(bind=_engine, expire_on_commit=False)
    return _engine


def init_db(engine: Engine | None = None) -> None:
    """Create tables (and the pgvector extension on PostgreSQL, when available). Alembic migrations come later."""
    from clearpath import models  # noqa: F401  (register models)

    engine = engine or get_engine()
    if engine.dialect.name == "postgresql":
        # Not used yet (tariff search runs in memory), so a host without pgvector is fine.
        try:
            with engine.begin() as conn:
                conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        except SQLAlchemyError as error:
            logging.getLogger(__name__).warning("pgvector not available: %s", error.__class__.__name__)
    Base.metadata.create_all(engine)


def get_session() -> Iterator[Session]:
    get_engine()
    assert _session_factory is not None
    with _session_factory() as session:
        yield session
