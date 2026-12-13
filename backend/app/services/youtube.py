"""
yt-dlp wrapper: video metadata, audio and video download and existing YouTube captions.
"""

import os
import re
import shutil
import threading
from datetime import date, datetime
from pathlib import Path

import httpx

from app.schemas.video import AudioStream, CaptionTrack, VideoMetadata
from app.services.subtitles import Segment


class InvalidURLError(Exception):
    """URL is not a valid or supported YouTube link (-> 400)."""


class VideoUnavailableError(Exception):
    """Video is private, removed, or otherwise inaccessible (-> 403)."""


class DownloadFailedError(Exception):
    """yt-dlp could not retrieve the video although it exists (-> 502).

    Covers the failures that say nothing about the video itself: a rejected
    media url, a throttled or blocked request, an extractor that cannot read
    the player. These are worth retrying, unlike VideoUnavailableError.
    """


# youtube.com/watch?v=ID, youtu.be/ID, /shorts/ID, /embed/ID, /live/ID
_VIDEO_ID = r"(?P<id>[\w-]{11})"
_URL_PATTERNS = (
    re.compile(rf"youtube\.com/watch\?(?:.*&)?v={_VIDEO_ID}"),
    re.compile(rf"youtu\.be/{_VIDEO_ID}"),
    re.compile(rf"youtube\.com/(?:shorts|embed|live|v)/{_VIDEO_ID}"),
)

# yt-dlp phrases that mean the link itself is wrong rather than the video gone.
_INVALID_URL_HINTS = ("unsupported url", "is not a valid url", "not a valid url")
_UNAVAILABLE_HINTS = (
    "private video",
    "video unavailable",
    "has been removed",
    "sign in to confirm your age",
    "members-only",
    "this video is not available",
    "account associated with this video has been terminated",
)

# yt-dlp lists every language as an auto translation of the real ASR track.
# Those urls carry a tlang parameter and are dropped.
_TRANSLATED = "tlang="

# Not a subtitle track even though yt-dlp files it under subtitles.
_NOT_A_CAPTION = {"live_chat"}


def video_id_from_url(url: str) -> str | None:
    """Pull the 11 character video id out of a YouTube link, or None."""
    for pattern in _URL_PATTERNS:
        match = pattern.search(url or "")
        if match:
            return match.group("id")
    return None


def inspect(url: str) -> VideoMetadata:
    """Probe a YouTube URL for metadata, audio streams and caption tracks.

    Does not download media. The caller adds cached_job from the database.

    Args:
        url: A YouTube watch, shorts, embed, live or youtu.be link.

    Returns:
        The video metadata with cached_job left as None.

    Raises:
        InvalidURLError: The link is not a recognised YouTube video link.
        VideoUnavailableError: The video is private, removed or age gated.
        DownloadFailedError: The video could not be read for any other reason.
    """
    if video_id_from_url(url) is None:
        raise InvalidURLError("That does not look like a valid YouTube link.")

    info = _extract_info(url)

    return VideoMetadata(
        video_id=info["id"],
        url=url,
        title=info.get("title") or info["id"],
        channel=info.get("channel"),
        subscribers=info.get("channel_follower_count"),
        views=info.get("view_count"),
        uploaded_at=_parse_upload_date(info.get("upload_date")),
        duration_ms=_seconds_to_ms(info.get("duration")),
        thumbnail=info.get("thumbnail"),
        detected_source_lang=info.get("language"),
        description=info.get("description") or None,
        audio_streams=_parse_audio_streams(info),
        caption_tracks=_parse_caption_tracks(info),
        cached_job=None,
    )


def download_audio(url: str, dest_dir: Path, audio_stream_id: str | None = None) -> Path:
    """Return one audio stream on disk, downloading it only if it is missing.

    Args:
        url: The video link.
        dest_dir: Directory to write into. Created if missing.
        audio_stream_id: An id from inspect(), e.g. "es-dub". None picks the
            best available audio regardless of language.

    Returns:
        Path to the downloaded m4a file.

    Raises:
        InvalidURLError: The link is not a recognised YouTube video link.
        DownloadFailedError: The audio could not be downloaded.
        VideoUnavailableError: The video is private, removed or age gated.
    """
    dest_dir.mkdir(parents=True, exist_ok=True)

    video_id = video_id_from_url(url)
    if video_id is None:
        raise InvalidURLError("That does not look like a valid YouTube link.")

    # An empty file is the leftover of a run that died mid-conversion.
    cached = audio_cache_path(dest_dir, video_id, audio_stream_id)
    if _present(cached):
        return cached

    with _download_lock:
        # Another caller may have fetched it while this one waited.
        if _present(cached):
            return cached
        staging = _staging_dir(dest_dir, video_id)
        try:
            opts = {
                **_BASE_OPTS,
                "format": _audio_format_selector(audio_stream_id),
                "outtmpl": str(staging / f"%(id)s.{_stream_key(audio_stream_id)}.%(ext)s"),
                "postprocessors": [
                    {"key": "FFmpegExtractAudio", "preferredcodec": "m4a", "preferredquality": "0"}
                ],
            }
            info = _download(url, opts)
            done = audio_cache_path(staging, info["id"], audio_stream_id)
            if not _present(done):
                raise DownloadFailedError(f"Audio download produced no file for {info['id']}.")
            os.replace(done, cached)
        finally:
            shutil.rmtree(staging, ignore_errors=True)
    return cached


def download_video(url: str, dest_dir: Path, max_height: int) -> Path:
    """Return a video-only file for the player, downloading it only if none is kept.

    The stream is H.264 or VP9 so every browser can play it. It has no audio: the
    player plays the job's audio and keeps the video in step with it. A video
    already on disk is reused whatever its height.

    Args:
        url: The video link.
        dest_dir: Directory to write into. Created if missing.
        max_height: The tallest resolution to fetch, e.g. 720.

    Returns:
        Path to the video file, named <video id>.<height>p.<ext>.

    Raises:
        InvalidURLError: The link is not a recognised YouTube video link.
        DownloadFailedError: No suitable stream, or the download failed.
        VideoUnavailableError: The video is private, removed or age gated.
    """
    dest_dir.mkdir(parents=True, exist_ok=True)

    video_id = video_id_from_url(url)
    if video_id is None:
        raise InvalidURLError("That does not look like a valid YouTube link.")

    cached = video_cache_path(dest_dir, video_id)
    if cached is not None:
        return cached

    with _download_lock:
        cached = video_cache_path(dest_dir, video_id)
        if cached is not None:
            return cached
        staging = _staging_dir(dest_dir, video_id)
        try:
            h = max_height
            opts = {
                **_BASE_OPTS,
                "format": (
                    f"bestvideo[height<={h}][vcodec^=avc1]/bestvideo[height<={h}][vcodec^=vp09]"
                    f"/bestvideo[height<={h}][vcodec^=vp9]"
                ),
                "outtmpl": str(staging / f"%(id)s.{h}p.%(ext)s"),
            }
            info = _download(url, opts)
            done = video_cache_path(staging, info["id"])
            if done is None:
                raise DownloadFailedError(f"Video download produced no file for {info['id']}.")
            final = dest_dir / done.name
            os.replace(done, final)
        finally:
            shutil.rmtree(staging, ignore_errors=True)
    return final


def video_cache_path(dest_dir: Path, video_id: str) -> Path | None:
    """The kept video for one video id, the tallest if there are several."""
    found = []
    for path in dest_dir.glob(f"{video_id}.*p.*"):
        parts = path.name.split(".")
        if len(parts) != 3 or not parts[1][:-1].isdigit() or not _present(path):
            continue
        found.append((int(parts[1][:-1]), path))
    return max(found)[1] if found else None


# One download at a time, shared by the pipeline and the player's media fetch,
# so the same file is never fetched twice at once.
_download_lock = threading.Lock()


def _present(path: Path) -> bool:
    return path.exists() and path.stat().st_size > 0


def _staging_dir(dest_dir: Path, video_id: str) -> Path:
    """A private folder where yt-dlp writes and converts before the file is moved in."""
    staging = dest_dir / f".partial-{video_id}"
    shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir(parents=True)
    return staging


def _download(url: str, opts: dict) -> dict:
    from yt_dlp import YoutubeDL

    with YoutubeDL(opts) as ytdl:
        return _guard(lambda: ytdl.extract_info(url, download=True))


def fetch_captions(url: str, lang: str, kind: str = "manual") -> list[Segment]:
    """Download an existing YouTube caption track as timed segments.

    Args:
        url: The video link.
        lang: Language code from inspect()'s caption_tracks.
        kind: "manual" for uploaded captions, "auto" for the ASR track.

    Returns:
        The caption lines as Segments.

    Raises:
        VideoUnavailableError: The requested track is not published.
        DownloadFailedError: The caption track could not be read.
    """
    info = _extract_info(url)
    pool = info.get("subtitles" if kind == "manual" else "automatic_captions") or {}
    entry = _pick_json3(pool, lang)
    if entry is None:
        raise VideoUnavailableError(f"No {kind} captions in {lang} for this video.")

    response = httpx.get(entry["url"], timeout=30.0, follow_redirects=True)
    response.raise_for_status()
    return _parse_json3(response.json())


_BASE_OPTS = {
    "quiet": True,
    "no_warnings": True,
    "noprogress": True,
    # YouTube needs a JS runtime to solve the player challenge. yt-dlp wants node
    # 22 or newer plus the solver script from yt-dlp-ejs; the image carries both.
    "js_runtimes": {"node": {}},
}


def _extract_info(url: str) -> dict:
    """Run yt-dlp metadata extraction, translating its errors into ours."""
    from yt_dlp import YoutubeDL

    with YoutubeDL({**_BASE_OPTS, "skip_download": True}) as ytdl:
        return _guard(lambda: ytdl.extract_info(url, download=False))


def _guard(call):
    """Run a yt-dlp call and re-raise its failures as domain errors."""
    try:
        info = call()
    except Exception as exc:
        raise _error_for(str(exc))(str(exc)) from exc
    if info is None:
        raise DownloadFailedError("yt-dlp returned no information for this video.")
    return info


def _error_for(message: str) -> type[Exception]:
    """Pick the exception type that matches a yt-dlp error message.

    Only the messages that name a reason to believe the video is gone map to
    VideoUnavailableError; anything else is a download failure, so a blocked
    media url is not reported to the user as a private video.
    """
    lowered = message.lower()
    if any(hint in lowered for hint in _INVALID_URL_HINTS):
        return InvalidURLError
    if any(hint in lowered for hint in _UNAVAILABLE_HINTS):
        return VideoUnavailableError
    return DownloadFailedError


def lang_from_stream_id(audio_stream_id: str | None) -> str | None:
    """Read the language back out of an audio stream id.

    Ids are built as "<lang>-orig" or "<lang>-dub". Returns None when the id is
    missing, malformed, or carries the "und" placeholder that _parse_audio_streams
    uses for a stream yt-dlp reports no language for.
    """
    if not audio_stream_id or "-" not in audio_stream_id:
        return None
    lang = audio_stream_id.rsplit("-", 1)[0]
    return lang if lang and lang != "und" else None


# Stream ids reach the filesystem as part of a filename, so anything that is
# not plainly safe there is folded away.
_UNSAFE_IN_NAME = re.compile(r"[^A-Za-z0-9_-]")


def _stream_key(audio_stream_id: str | None) -> str:
    """Filename-safe form of a stream id; "best" stands in for no id."""
    if not audio_stream_id:
        return "best"
    return _UNSAFE_IN_NAME.sub("_", audio_stream_id)


def audio_cache_path(dest_dir: Path, video_id: str, audio_stream_id: str | None) -> Path:
    """Where one video's audio for one stream is kept.

    The stream belongs in the name because a video's dubs are different audio
    under one video id.
    """
    return dest_dir / f"{video_id}.{_stream_key(audio_stream_id)}.m4a"


def _audio_format_selector(audio_stream_id: str | None) -> str:
    """Build a yt-dlp format string for one audio stream id."""
    lang = lang_from_stream_id(audio_stream_id)
    if lang is None:
        return "bestaudio/best"
    return f"bestaudio[language^={lang}]/bestaudio/best"


def _parse_audio_streams(info: dict) -> list[AudioStream]:
    """Pick audio-only formats, keep one per language, flag the original track.

    Multi-language videos expose one audio format per dub. yt-dlp raises
    language_preference or writes "original" in the note for the source audio;
    when nothing is marked, the video's own language wins.
    """
    audio_only = [
        f
        for f in info.get("formats") or []
        if f.get("acodec") not in (None, "none") and f.get("vcodec") in (None, "none")
    ]
    if not audio_only:
        return []

    by_lang: dict[str, dict] = {}
    for f in audio_only:
        lang = f.get("language") or info.get("language") or "und"
        # Keep the highest bitrate format seen for a language.
        best = by_lang.get(lang)
        if best is None or (f.get("abr") or 0) > (best.get("abr") or 0):
            by_lang[lang] = f

    originals = {
        lang
        for lang, f in by_lang.items()
        if (f.get("language_preference") or 0) >= 10
        or "original" in (f.get("format_note") or "").lower()
    }
    if not originals:
        fallback = info.get("language")
        originals = {fallback} if fallback in by_lang else {next(iter(by_lang))}

    return [
        AudioStream(
            id=f"{lang}-{'orig' if lang in originals else 'dub'}",
            lang=lang,
            original=lang in originals,
        )
        for lang in by_lang
    ]


def _parse_caption_tracks(info: dict) -> list[CaptionTrack]:
    """Flatten uploaded subtitles and the real ASR track into one list.

    Auto translations are skipped, so a video reports at most its uploaded
    languages plus the one language YouTube actually transcribed.
    """
    tracks: dict[str, CaptionTrack] = {}

    # Manual first so an uploaded track wins over the auto one in that language.
    for kind, key in (("manual", "subtitles"), ("auto", "automatic_captions")):
        for raw_lang, entries in (info.get(key) or {}).items():
            if raw_lang in _NOT_A_CAPTION or not entries:
                continue
            if _TRANSLATED in (entries[0].get("url") or ""):
                continue
            lang = _normalise_lang(raw_lang)
            tracks.setdefault(lang, CaptionTrack(lang=lang, kind=kind))

    return list(tracks.values())


def _normalise_lang(raw: str) -> str:
    """Drop yt-dlp's -orig suffix so en-orig and en are the same language."""
    return raw[: -len("-orig")] if raw.endswith("-orig") else raw


def _pick_json3(pool: dict, lang: str) -> dict | None:
    """Find the json3 caption entry for a language, tolerating -orig keys."""
    for key in (lang, f"{lang}-orig"):
        entries = pool.get(key)
        if not entries:
            continue
        for entry in entries:
            if entry.get("ext") == "json3":
                return entry
    return None


def _parse_json3(payload: dict) -> list[Segment]:
    """Turn YouTube's json3 caption payload into timed segments."""
    segments: list[Segment] = []
    for event in payload.get("events") or []:
        text = "".join(seg.get("utf8", "") for seg in event.get("segs") or []).strip()
        if not text:
            continue
        start_ms = event.get("tStartMs") or 0
        duration_ms = event.get("dDurationMs") or 0
        segments.append(Segment(start_ms / 1000, (start_ms + duration_ms) / 1000, text))
    return segments


def _parse_upload_date(raw: str | None) -> date | None:
    """yt-dlp upload_date is a YYYYMMDD string; convert to a date."""
    if not raw:
        return None
    return datetime.strptime(raw, "%Y%m%d").date()


def _seconds_to_ms(seconds: float | int | None) -> int | None:
    if seconds is None:
        return None
    return int(seconds * 1000)
