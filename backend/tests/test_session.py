import tempfile
from pathlib import Path

from sqlalchemy import create_engine, inspect, text

from app.db.session import upgrade_schema

# The jobs table as it was before description, context_notes and transcript.
OLD_JOBS = """
CREATE TABLE jobs (
    id VARCHAR PRIMARY KEY, video_id VARCHAR, url VARCHAR, title VARCHAR,
    channel VARCHAR, subscribers INTEGER, views INTEGER, uploaded_at DATE,
    duration_ms INTEGER, thumbnail VARCHAR, detected_source_lang VARCHAR,
    audio_stream_id VARCHAR, source_lang VARCHAR, target_lang VARCHAR,
    transcribe_mode VARCHAR, translate_mode VARCHAR, status VARCHAR,
    step VARCHAR, progress_done INTEGER, progress_total INTEGER, eta_ms INTEGER,
    error_code VARCHAR, error_message VARCHAR, error_detail VARCHAR,
    error_step VARCHAR, created_at DATETIME
)
"""


def old_database():
    path = Path(tempfile.mkdtemp()) / "old.db"
    engine = create_engine(f"sqlite:///{path}")
    with engine.begin() as conn:
        conn.execute(text(OLD_JOBS))
        conn.execute(text("INSERT INTO jobs (id, step, error_step) VALUES ('a', 'review', NULL)"))
        conn.execute(text("INSERT INTO jobs (id, step, error_step) VALUES ('b', 'build', 'verify')"))
    return engine


def test_upgrade_adds_the_new_job_columns():
    engine = old_database()
    upgrade_schema(engine)
    columns = {c["name"] for c in inspect(engine).get_columns("jobs")}
    assert {"description", "context_notes", "transcript"} <= columns


def test_upgrade_moves_retired_steps_to_translate():
    engine = old_database()
    upgrade_schema(engine)
    with engine.connect() as conn:
        rows = dict(conn.execute(text("SELECT id, step FROM jobs")).all())
        errors = dict(conn.execute(text("SELECT id, error_step FROM jobs")).all())
    assert rows == {"a": "translate", "b": "build"}
    assert errors == {"a": None, "b": "translate"}


def test_upgrade_twice_is_harmless():
    engine = old_database()
    upgrade_schema(engine)
    upgrade_schema(engine)
    columns = [c["name"] for c in inspect(engine).get_columns("jobs")]
    assert columns.count("transcript") == 1


def test_old_rows_read_false_for_new_boolean_columns():
    engine = old_database()
    upgrade_schema(engine)
    with engine.connect() as conn:
        rows = conn.execute(text("SELECT isolated, edited FROM jobs ORDER BY id")).all()
    assert [tuple(r) for r in rows] == [(0, 0), (0, 0)]
