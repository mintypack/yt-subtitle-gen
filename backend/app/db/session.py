"""
SQLAlchemy engine, session factory and schema creation.
"""

from collections.abc import Iterator

from sqlalchemy import Engine, bindparam, create_engine, inspect, text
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
    """Create any missing tables and bring older databases up to date."""
    from app.db import models  # noqa: F401  (registers the mappings)

    Base.metadata.create_all(engine)
    upgrade_schema(engine)


# Steps that no longer exist; old rows that stopped on them read as translate.
_RETIRED_STEPS = ("review", "verify")


def upgrade_schema(target: Engine) -> None:
    """Add columns that newer code expects and rewrite retired step names.

    create_all only makes missing tables, so a column added to a model later is
    added here. A column with a server default gets it in the ALTER, so old
    rows read that value; the rest are nullable, since model defaults live in
    Python.
    Safe to run on every start.
    """
    from app.db import models  # noqa: F401  (registers the mappings)

    existing = inspect(target)
    with target.begin() as conn:
        for table in Base.metadata.sorted_tables:
            if not existing.has_table(table.name):
                continue
            present = {column["name"] for column in existing.get_columns(table.name)}
            for column in table.columns:
                if column.name not in present:
                    kind = column.type.compile(target.dialect)
                    default = ""
                    if column.server_default is not None:
                        value = column.server_default.arg.compile(dialect=target.dialect)
                        default = f" DEFAULT {value}"
                    conn.execute(text(
                        f'ALTER TABLE {table.name} ADD COLUMN "{column.name}" {kind}{default}'
                    ))

        if existing.has_table("jobs"):
            for name in ("step", "error_step"):
                update = text(f"UPDATE jobs SET {name} = 'translate' WHERE {name} IN :retired")
                update = update.bindparams(bindparam("retired", expanding=True))
                conn.execute(update, {"retired": list(_RETIRED_STEPS)})


def get_db() -> Iterator[Session]:
    """FastAPI dependency yielding a session that closes after the request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
