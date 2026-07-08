import asyncio

from fastapi import APIRouter, HTTPException

from app.schemas.video import InspectRequest, VideoMetadata
from app.services import youtube

router = APIRouter(prefix="/videos", tags=["video"])


@router.post("/inspect", response_model=VideoMetadata)
async def inspect_video(body: InspectRequest) -> VideoMetadata:
    try:
        return await asyncio.to_thread(youtube.inspect, body.url)
    except youtube.InvalidURLError as e:
        raise HTTPException(
            status_code=400,
            detail={"error": "invalid_url", "message": str(e)},
        )
    except youtube.VideoUnavailableError as e:
        raise HTTPException(
            status_code=403,
            detail={"error": "video_unavailable", "message": str(e)},
        )
