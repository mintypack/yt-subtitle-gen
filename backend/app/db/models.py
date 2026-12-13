"""
ORM tables: Job, Track, Cue and the single settings row.
"""

from datetime import UTC, date, datetime

from sqlalchemy import JSON, Boolean, Date, DateTime, ForeignKey, Integer, String, false
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


def _now() -> datetime:
    return datetime.now(UTC)


class Job(Base):
    """One generation run plus a copy of the video metadata it was created from."""

    __tablename__ = "jobs"

    id: Mapped[str] = mapped_column(String, primary_key=True)

    # Video metadata is copied in at create time so history still renders after
    # the video is taken down.
    video_id: Mapped[str] = mapped_column(String, index=True)
    url: Mapped[str] = mapped_column(String)
    title: Mapped[str] = mapped_column(String)
    channel: Mapped[str | None] = mapped_column(String, nullable=True)
    subscribers: Mapped[int | None] = mapped_column(Integer, nullable=True)
    views: Mapped[int | None] = mapped_column(Integer, nullable=True)
    uploaded_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    thumbnail: Mapped[str | None] = mapped_column(String, nullable=True)
    detected_source_lang: Mapped[str | None] = mapped_column(String, nullable=True)

    # Plan chosen in the metadata phase.
    audio_stream_id: Mapped[str | None] = mapped_column(String, nullable=True)
    source_lang: Mapped[str] = mapped_column(String, default="auto")
    target_lang: Mapped[str] = mapped_column(String)
    transcribe_mode: Mapped[str] = mapped_column(String, default="whisper")
    translate_mode: Mapped[str] = mapped_column(String, default="llm")

    status: Mapped[str] = mapped_column(String, default="queued", index=True)
    step: Mapped[str | None] = mapped_column(String, nullable=True)
    progress_done: Mapped[int] = mapped_column(Integer, default=0)
    progress_total: Mapped[int] = mapped_column(Integer, default=0)
    eta_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)

    error_code: Mapped[str | None] = mapped_column(String, nullable=True)
    error_message: Mapped[str | None] = mapped_column(String, nullable=True)
    error_detail: Mapped[str | None] = mapped_column(String, nullable=True)
    error_step: Mapped[str | None] = mapped_column(String, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now, index=True)
    # Context for translation: the video description and the user's own notes.
    description: Mapped[str | None] = mapped_column(String, nullable=True)
    context_notes: Mapped[str | None] = mapped_column(String, nullable=True)
    # The last transcript and the inputs that produced it, so a rerun that only
    # changes translation can skip transcription.
    # Deferred: history lists load many jobs and never need it.
    transcript: Mapped[dict | None] = mapped_column(JSON, nullable=True, deferred=True)
    # Whether the shown result was transcribed from cleaned (isolated) audio.
    isolated: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # Whether any cue was edited by hand since the last result was written.
    edited: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())

    tracks: Mapped[list["Track"]] = relationship(
        back_populates="job", cascade="all, delete-orphan", order_by="Track.pk"
    )
    cues: Mapped[list["Cue"]] = relationship(
        back_populates="job", cascade="all, delete-orphan", order_by="Cue.index"
    )


class Track(Base):
    """A subtitle track belonging to a job, e.g. the Whisper or LLM output."""

    __tablename__ = "tracks"

    pk: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    track_id: Mapped[str] = mapped_column(String)
    label: Mapped[str] = mapped_column(String)
    lang: Mapped[str] = mapped_column(String)
    kind: Mapped[str] = mapped_column(String)
    source: Mapped[str] = mapped_column(String)

    job: Mapped[Job] = relationship(back_populates="tracks")


class Cue(Base):
    """One timed line. text holds the wording of every track at that timing."""

    __tablename__ = "cues"

    pk: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    index: Mapped[int] = mapped_column("idx", Integer)
    start_ms: Mapped[int] = mapped_column(Integer)
    end_ms: Mapped[int] = mapped_column(Integer)
    text: Mapped[dict] = mapped_column(JSON, default=dict)

    job: Mapped[Job] = relationship(back_populates="cues")


class AppSettings(Base):
    """The single settings document. Always one row, id 1."""

    __tablename__ = "settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    data: Mapped[dict] = mapped_column(JSON, default=dict)
