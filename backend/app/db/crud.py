"""
Query helpers. Everything that touches the database goes through here.

Timestamps are stored as naive UTC.
"""

from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import func, or_, select
from sqlalchemy import text as sa_text
from sqlalchemy.orm import Session

from app.db.models import AppSettings, Cue, Job, Track
from app.schemas.job import JobCreate
from app.schemas.settings import SettingsIn
from app.schemas.video import VideoMetadata


def utcnow() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def new_id() -> str:
    return uuid4().hex[:12]


def create_job(db: Session, video: VideoMetadata, params: JobCreate) -> Job:
    """Insert a queued job with the video metadata copied onto it."""
    job = Job(
        id=new_id(),
        video_id=video.video_id,
        url=params.url,
        title=video.title,
        channel=video.channel,
        subscribers=video.subscribers,
        views=video.views,
        uploaded_at=video.uploaded_at,
        duration_ms=video.duration_ms,
        thumbnail=video.thumbnail,
        detected_source_lang=video.detected_source_lang,
        description=video.description,
        context_notes=params.context_notes,
        audio_stream_id=params.audio_stream_id,
        source_lang=params.source_lang,
        target_lang=params.target_lang,
        transcribe_mode=params.transcribe_mode,
        translate_mode=params.translate_mode,
        status="queued",
        created_at=utcnow(),
    )
    db.add(job)
    db.commit()
    return job


def get_job(db: Session, job_id: str) -> Job | None:
    return db.get(Job, job_id)


def list_jobs(
    db: Session,
    status: str | None = None,
    lang: str | None = None,
    q: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[Job], int]:
    """Filtered history page, newest first. Returns the rows and the total count."""
    stmt = select(Job)
    if status:
        stmt = stmt.where(Job.status == status)
    if lang:
        stmt = stmt.where(or_(Job.source_lang == lang, Job.target_lang == lang))
    if q:
        like = f"%{q.lower()}%"
        stmt = stmt.where(
            or_(
                func.lower(Job.title).like(like),
                func.lower(func.coalesce(Job.channel, "")).like(like),
            )
        )

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0

    # rowid breaks ties between jobs created in the same microsecond so paging
    # stays stable. SQLite only, which is the storage this app uses.
    rows = db.scalars(
        stmt.order_by(Job.created_at.desc(), sa_text("rowid DESC"))
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return list(rows), total


def latest_job_for_video(db: Session, video_id: str) -> Job | None:
    """Most recent job for a video, used for the seen-before banner."""
    return db.scalars(
        select(Job)
        .where(Job.video_id == video_id)
        .order_by(Job.created_at.desc(), sa_text("rowid DESC"))
        .limit(1)
    ).first()


def set_status(db: Session, job: Job, status: str, step: str | None = None) -> Job:
    job.status = status
    if step is not None:
        job.step = step
    db.commit()
    return job


def set_step(db: Session, job: Job, step: str) -> Job:
    job.step = step
    db.commit()
    return job


def set_progress(
    db: Session, job: Job, done: int, total: int, eta_ms: int | None = None
) -> Job:
    job.progress_done = done
    job.progress_total = total
    job.eta_ms = eta_ms
    db.commit()
    return job


def set_error(
    db: Session,
    job: Job,
    code: str,
    message: str,
    detail: str | None = None,
    step: str | None = None,
) -> Job:
    """Record a failure and move the job to the failed state."""
    job.status = "failed"
    job.error_code = code
    job.error_message = message
    job.error_detail = detail
    job.error_step = step or job.step
    db.commit()
    return job


def fail_interrupted(db: Session) -> int:
    """Fail every job left queued or running by a backend that stopped.

    The queue lives in memory, so such jobs would otherwise stay live forever
    and could not be regenerated. Returns how many jobs were marked.
    """
    jobs = db.scalars(select(Job).where(Job.status.in_(("queued", "running")))).all()
    for job in jobs:
        set_error(
            db,
            job,
            code="interrupted",
            message="The backend stopped before this job finished. Regenerate to run it again.",
        )
    return len(jobs)


def clear_error(db: Session, job: Job) -> Job:
    job.error_code = None
    job.error_message = None
    job.error_detail = None
    job.error_step = None
    db.commit()
    return job


def replace_result(db: Session, job: Job, tracks: list[dict], cues: list[dict]) -> Job:
    """Swap in a fresh set of tracks and cues, dropping whatever was there."""
    db.query(Track).filter(Track.job_id == job.id).delete(synchronize_session=False)
    db.query(Cue).filter(Cue.job_id == job.id).delete(synchronize_session=False)

    for t in tracks:
        db.add(
            Track(
                job_id=job.id,
                track_id=t["id"],
                label=t["label"],
                lang=t["lang"],
                kind=t["kind"],
                source=t["source"],
            )
        )
    for c in cues:
        db.add(
            Cue(
                job_id=job.id,
                index=c["index"],
                start_ms=c["start_ms"],
                end_ms=c["end_ms"],
                text=c.get("text") or {},
            )
        )
    job.edited = False
    db.commit()
    db.refresh(job)
    return job


def edit_cue(db: Session, job_id: str, index: int, track: str, text: str) -> Cue | None:
    """Change one track's wording on one cue. Other tracks are left alone."""
    cue = db.scalars(
        select(Cue).where(Cue.job_id == job_id, Cue.index == index)
    ).first()
    if cue is None:
        return None
    # Reassign instead of mutating so SQLAlchemy notices the JSON change.
    cue.text = {**(cue.text or {}), track: text}

    # A hand-fixed Whisper line also fixes the cached transcript, so a rerun
    # that only translates again works from the corrected text.
    job = db.get(Job, job_id)
    if job is not None:
        job.edited = True
    cached = job.transcript if job is not None else None
    is_source = track.startswith("wh-") and not track.startswith("wh-raw-")
    if is_source and cached and 0 < index <= len(cached["segments"]):
        segments = [list(s) for s in cached["segments"]]
        line = segments[index - 1]
        # A failed or canceled rerun can cache a newer transcript while the old
        # cues stay on screen; only write through when this line is the cue's own.
        if int(line[0] * 1000) == cue.start_ms and int(line[1] * 1000) == cue.end_ms:
            line[2] = text
            job.transcript = {**cached, "segments": segments}
    db.commit()
    return cue


def count_cues(db: Session, job_id: str) -> int:
    return db.scalar(select(func.count()).select_from(Cue).where(Cue.job_id == job_id)) or 0


def has_job_for_audio(db: Session, video_id: str, audio_stream_id: str | None) -> bool:
    """Whether any job still uses one video's audio for one stream."""
    stmt = (
        select(Job.id)
        .where(Job.video_id == video_id, Job.audio_stream_id == audio_stream_id)
        .limit(1)
    )
    return db.execute(stmt).first() is not None


def has_job_for_video(db: Session, video_id: str) -> bool:
    """Whether any job still uses one video, whatever its audio stream."""
    return db.execute(select(Job.id).where(Job.video_id == video_id).limit(1)).first() is not None


def delete_job(db: Session, job_id: str) -> bool:
    job = db.get(Job, job_id)
    if job is None:
        return False
    db.delete(job)
    db.commit()
    return True


def get_settings(db: Session) -> SettingsIn:
    """Read the settings document, falling back to defaults on first run."""
    row = db.get(AppSettings, 1)
    if row is None or not row.data:
        return SettingsIn()
    return SettingsIn.model_validate(row.data)


def save_settings(db: Session, incoming: SettingsIn) -> SettingsIn:
    """Persist settings. A missing api key means keep the stored one."""
    current = get_settings(db)
    merged = incoming.model_copy(deep=True)
    if merged.llm.api_key is None:
        merged.llm.api_key = current.llm.api_key

    row = db.get(AppSettings, 1)
    if row is None:
        row = AppSettings(id=1)
        db.add(row)
    row.data = merged.model_dump(mode="json")
    db.commit()
    return merged
