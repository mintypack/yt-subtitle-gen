"""
SQLAlchemy engine, session factory and schema creation.
"""

from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings


class Base(DeclarativeBase):
    pass


settings.make_dirs()

# check_same_thread is off because the worker runs DB work in a thread pool.
engine = create_engine(
    f"sqlite:///{settings.db_path}",
    connect_args={"check_same_thread": False},
)

# expire_on_commit is off so ORM objects stay readable after the session commits.
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def init_db() -> None:
    """Create any missing tables."""
    from app.db import models  # noqa: F401  (registers the mappings)

    Base.metadata.create_all(engine)


def get_db() -> Iterator[Session]:
    """FastAPI dependency yielding a session that closes after the request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
