"""
yt-dlp wrapper for YouTube video metadata and audio streams.
"""

from datetime import date, datetime

from app.schemas.video import AudioStream, CaptionTrack, VideoMetadata


class InvalidURLError(Exception):
    """URL is not a valid or supported YouTube link (-> 400)."""


class VideoUnavailableError(Exception):
    """Video is private, removed, or otherwise inaccessible (-> 403)."""


def inspect(url: str) -> VideoMetadata:
    """Probe a YouTube URL for metadata, audio streams and caption tracks.

    Does not download media. Raises InvalidURLError / VideoUnavailableError
    for the route to translate into HTTP errors.
    """
    info = _extract_info(url)

    return VideoMetadata(
        video_id=info["id"],
        url=url,
        title=info["title"],
        channel=info.get("channel"),
        subscribers=info.get("channel_follower_count"),
        views=info.get("view_count"),
        uploaded_at=_parse_upload_date(info.get("upload_date")),
        duration_ms=_seconds_to_ms(info.get("duration")),
        thumbnail=info.get("thumbnail"),
        detected_source_lang=info.get("language"),
        # audio_streams=_parse_audio_streams(info.get("formats", [])),
        # caption_tracks=_parse_caption_tracks(info),
        cached_job=None,  # dedup lookup added once the DB exists
    )


def _extract_info(url: str) -> dict:
    """Extract metadata from a YouTube URL."""

    from yt_dlp import YoutubeDL

    try:
        with YoutubeDL({"quiet": True, "skip_download": True}) as ytdl:
            return ytdl.extract_info(url, download=False)
    except Exception as e:
        print(f"Error extracting info from {url}: {e}")



def _parse_audio_streams(formats: list[dict]) -> list[AudioStream]:
    """Pick audio-only formats, dedupe by language, flag the original track."""
    # TODO: implement
    #   keep formats where acodec != "none" and vcodec == "none"
    #   group by `language`; mark original via format_note / language_preference
    #   id = f"{lang}-{'orig' if original else 'dub'}"
    raise NotImplementedError


def _parse_caption_tracks(info: dict) -> list[CaptionTrack]:
    """Flatten manual subtitles and automatic captions into one list."""
    # TODO: implement
    #   info["subtitles"]          -> kind="manual"
    #   info["automatic_captions"] -> kind="auto"
    #   each is a dict keyed by lang code
    raise NotImplementedError


def _parse_upload_date(raw: str | None) -> date | None:
    """yt-dlp upload_date is a YYYYMMDD string; convert to a date."""
    if not raw:
        return None
    return datetime.strptime(raw, "%Y%m%d").date()


def _seconds_to_ms(seconds: float | int | None) -> int | None:
    if seconds is None:
        return None
    return int(seconds * 1000)
