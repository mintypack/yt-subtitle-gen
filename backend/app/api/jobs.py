import json
import re
from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, Query, Response
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy.orm import Session

from app.api.errors import ApiError
from app.config import settings
from app.db import crud
from app.db.session import get_db
from app.events import bus
from app.schemas.job import (
    CueEdit,
    CueOut,
    JobCreate,
    JobOut,
    JobPage,
    RegenerateIn,
    to_job_out,
    to_job_summary,
)
from app.services import media, separate, youtube  # noqa: F401  (youtube is patched in tests through this name)
from app.services.subtitles import Segment, render
from app.worker.queue import job_queue

router = APIRouter(prefix="/jobs", tags=["jobs"])

TERMINAL = {"done", "failed", "canceled"}

MEDIA_TYPES = {
    "srt": "application/x-subrip; charset=utf-8",
    "vtt": "text/vtt; charset=utf-8",
    "txt": "text/plain; charset=utf-8",
}


@router.post("", response_model=JobOut, status_code=201)
def create_job(body: JobCreate, db: Session = Depends(get_db)) -> JobOut:
    """Inspect the video, store the plan and hand the job to the worker."""
    from app.api.videos import inspect_or_raise

    meta = inspect_or_raise(body.url)
    job = crud.create_job(db, meta, body)
    job_queue.enqueue(job.id)
    return to_job_out(job)


@router.get("", response_model=JobPage)
def list_jobs(
    status: str | None = None,
    lang: str | None = None,
    q: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> JobPage:
    """History page. Summaries only, so the list stays light."""
    items, total = crud.list_jobs(db, status=status, lang=lang, q=q, page=page, page_size=page_size)
    return JobPage(
        items=[to_job_summary(job) for job in items],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.get("/{job_id}", response_model=JobOut)
def get_job(job_id: str, db: Session = Depends(get_db)) -> JobOut:
    return to_job_out(_require(db, job_id))


@router.post("/{job_id}/cancel", response_model=JobOut)
def cancel_job(job_id: str, db: Session = Depends(get_db)) -> JobOut:
    """Ask a job to stop. A queued job stops now, a running one at the next step."""
    job = _require(db, job_id)
    if job.status in TERMINAL:
        raise ApiError(409, "not_cancelable", "This job has already finished.")

    job_queue.cancel(job_id)
    if job.status == "queued":
        crud.set_status(db, job, "canceled")
        bus.publish(job_id, {"type": "canceled", "job_id": job_id})
    return to_job_out(job)


@router.post("/{job_id}/regenerate", response_model=JobOut)
def regenerate_job(
    job_id: str, body: RegenerateIn | None = None, db: Session = Depends(get_db)
) -> JobOut:
    """Run the job again. The previous result is replaced when it finishes.

    A body may change the context notes first; leaving the key out keeps them,
    and null clears them.
    """
    job = _require(db, job_id)
    if job.status in ("queued", "running"):
        raise ApiError(409, "already_running", "This job has not finished yet.")

    if body is not None and "context_notes" in body.model_fields_set:
        job.context_notes = body.context_notes

    crud.clear_error(db, job)
    crud.set_progress(db, job, 0, 0)
    job.step = None
    crud.set_status(db, job, "queued")
    job_queue.enqueue(job.id)
    return to_job_out(job)


@router.delete("/{job_id}", status_code=204)
def delete_job(job_id: str, db: Session = Depends(get_db)) -> Response:
    job = _require(db, job_id)
    # Read the audio identity before the row goes, and drop the file only once
    # no other job is using it.
    video_id, audio_stream_id = job.video_id, job.audio_stream_id
    crud.delete_job(db, job_id)
    if not crud.has_job_for_audio(db, video_id, audio_stream_id):
        youtube.audio_cache_path(settings.audio_dir, video_id, audio_stream_id).unlink(
            missing_ok=True
        )
        separate.cleaned_cache_path(settings.audio_dir, video_id, audio_stream_id).unlink(
            missing_ok=True
        )
    if not crud.has_job_for_video(db, video_id):
        for clip in settings.video_dir.glob(f"{video_id}.*p.*"):
            clip.unlink(missing_ok=True)
    return Response(status_code=204)


@router.post("/{job_id}/media", response_model=JobOut)
def fetch_job_media(job_id: str, db: Session = Depends(get_db)) -> JobOut:
    """Download the job's audio, and its video when the setting is on."""
    job = _require(db, job_id)
    try:
        media.fetch_media(job, crud.get_settings(db))
    except youtube.InvalidURLError as exc:
        raise ApiError(400, "invalid_url", str(exc)) from exc
    except youtube.VideoUnavailableError as exc:
        raise ApiError(403, "video_unavailable", str(exc)) from exc
    except youtube.DownloadFailedError as exc:
        raise ApiError(502, "download_failed", str(exc)) from exc
    return to_job_out(job)


_MEDIA_TYPES = {".m4a": "audio/mp4", ".mp4": "video/mp4", ".webm": "video/webm"}


@router.get("/{job_id}/media/{kind}")
def job_media(job_id: str, kind: media.MediaKind, db: Session = Depends(get_db)) -> FileResponse:
    """Serve one player file. FileResponse answers Range requests, so seeking works."""
    path = media.file_for(_require(db, job_id), kind)
    if path is None:
        raise ApiError(404, "no_media", f"No {kind} file for this job.")
    return FileResponse(path, media_type=_MEDIA_TYPES.get(path.suffix, "application/octet-stream"))


@router.patch("/{job_id}/cues/{index}", response_model=CueOut)
def edit_cue(
    job_id: str, index: int, body: CueEdit, db: Session = Depends(get_db)
) -> CueOut:
    """Change the wording of one track on one cue."""
    _require(db, job_id)
    cue = crud.edit_cue(db, job_id, index, track=body.track, text=body.text)
    if cue is None:
        raise ApiError(404, "unknown_cue", f"This job has no cue {index}.")
    return CueOut(index=cue.index, start_ms=cue.start_ms, end_ms=cue.end_ms, text=cue.text or {})


@router.get("/{job_id}/download")
def download_track(
    job_id: str,
    track: str,
    format: Literal["srt", "vtt", "txt"] = "srt",
    db: Session = Depends(get_db),
) -> Response:
    """Render one track as a subtitle file."""
    job = _require(db, job_id)
    if track not in {t.track_id for t in job.tracks}:
        raise ApiError(404, "unknown_track", f"This job has no track {track}.")

    segments = [
        Segment(cue.start_ms / 1000, cue.end_ms / 1000, (cue.text or {}).get(track, ""))
        for cue in job.cues
    ]
    filename = f"{_slug(job.title)}.{track}.{format}"
    return Response(
        content=render(segments, format),
        media_type=MEDIA_TYPES[format],
        headers={"Content-Disposition": _disposition(filename)},
    )


@router.get("/{job_id}/events")
def job_events(job_id: str, db: Session = Depends(get_db)) -> StreamingResponse:
    """Server-sent events for one job.

    The first message is a full snapshot so a client that connects late still
    renders. After that only step and progress deltas are sent, and the stream
    closes on the terminal event.
    """
    job = _require(db, job_id)
    snapshot = to_job_out(job).model_dump(mode="json")
    status = job.status

    async def stream():
        subscription = bus.subscribe(job_id)
        try:
            yield _sse("snapshot", snapshot)
            if status in TERMINAL:
                yield _sse(status, {"type": status, "job_id": job_id})
                return
            while True:
                event = await subscription.get()
                yield _sse(event.get("type", "update"), event)
                if event.get("type") in TERMINAL:
                    return
        finally:
            bus.unsubscribe(job_id, subscription)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


def _require(db: Session, job_id: str):
    job = crud.get_job(db, job_id)
    if job is None:
        raise ApiError(404, "not_found", "No job with that id.")
    return job


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _disposition(filename: str) -> str:
    """Build a Content-Disposition value for a filename.

    Header values are latin-1, so a title that carries characters outside that
    range is sent percent encoded in the RFC 5987 form rather than inline.
    """
    encoded = quote(filename)
    if encoded != filename:
        return f"attachment; filename*=utf-8''{encoded}"
    return f'attachment; filename="{filename}"'


def _slug(title: str) -> str:
    """Make a title safe to use as a filename."""
    cleaned = re.sub(r"[^\w\s-]", "", title or "subtitles").strip()
    return re.sub(r"[\s_]+", "-", cleaned)[:80] or "subtitles"
