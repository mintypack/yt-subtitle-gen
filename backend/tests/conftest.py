"""
Shared test setup. Points the app at a throwaway data dir before it is imported.
"""

import os
import tempfile

os.environ["SUBGEN_DATA_DIR"] = tempfile.mkdtemp(prefix="subgen-test-")

import pytest  # noqa: E402

from app.db.session import Base, SessionLocal, engine, init_db  # noqa: E402
from app.schemas.video import VideoMetadata  # noqa: E402


@pytest.fixture(autouse=True)
def fresh_db():
    """Give every test an empty database."""
    init_db()
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield


@pytest.fixture(autouse=True)
def fresh_media():
    """Empty the media caches, which live in one data dir for the whole session."""
    import shutil

    from app.config import settings

    for folder in (settings.audio_dir, settings.data_dir / "video"):
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir(parents=True, exist_ok=True)
    yield


@pytest.fixture
def db():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def video():
    return VideoMetadata(
        video_id="dQw4w9WgXcQ",
        url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        title="Never Gonna Give You Up",
        channel="Rick Astley",
        subscribers=4_000_000,
        views=1_600_000_000,
        duration_ms=213_000,
        thumbnail="https://img.example/thumb.jpg",
        detected_source_lang="en",
    )
