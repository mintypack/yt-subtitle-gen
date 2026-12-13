from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.errors import ApiError
from app.db import crud
from app.db.session import get_db
from app.schemas.video import CachedJob, InspectRequest, VideoMetadata
from app.services import youtube

router = APIRouter(prefix="/videos", tags=["video"])


@router.post("/inspect", response_model=VideoMetadata)
def inspect_video(body: InspectRequest, db: Session = Depends(get_db)) -> VideoMetadata:
    """Probe a URL for metadata and tell the client if it was processed before."""
    meta = inspect_or_raise(body.url)

    previous = crud.latest_job_for_video(db, meta.video_id)
    if previous is not None:
        meta.cached_job = CachedJob(
            job_id=previous.id,
            created_at=previous.created_at,
            target_lang=previous.target_lang,
            status=previous.status,
            edited=bool(previous.edited),
        )
    return meta


def inspect_or_raise(url: str) -> VideoMetadata:
    """Run inspection, turning the service errors into HTTP responses."""
    try:
        return youtube.inspect(url)
    except youtube.InvalidURLError as exc:
        raise ApiError(400, "invalid_url", str(exc)) from exc
    except youtube.VideoUnavailableError as exc:
        raise ApiError(403, "video_unavailable", str(exc)) from exc
    except youtube.DownloadFailedError as exc:
        raise ApiError(502, "download_failed", str(exc)) from exc
