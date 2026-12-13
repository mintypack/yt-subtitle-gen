"""
The generation run: fetch, isolate, transcribe, align, translate, build.

Runs on the event loop but pushes the blocking GPU and yt-dlp work into a
thread so the HTTP layer keeps answering. Progress is written to the database
and published on the event bus after every step.
"""

import asyncio
import logging

import httpx

from app.config import settings
from app.db import crud
from app.db.session import SessionLocal
from app.events import bus
from app.schemas.settings import ModelInfo
from app.services import llm, separate, transcription, translation, youtube
from app.services.llm import LLMError
from app.services.subtitles import Segment
from app.services.youtube import DownloadFailedError, InvalidURLError, VideoUnavailableError
from app.worker.queue import job_queue

logger = logging.getLogger(__name__)


# Bump when transcription output changes, so cached transcripts are redone.
TRANSCRIPT_VERSION = 1


class Cancelled(Exception):
    """Raised at a step boundary when the job was asked to stop."""


async def run_job(job_id: str) -> None:
    """Run one job from start to finish, recording every state change."""
    db = SessionLocal()
    try:
        job = crud.get_job(db, job_id)
        if job is None:
            logger.warning("Job %s vanished before it ran", job_id)
            return

        try:
            await _generate(db, job)
        except Cancelled:
            crud.set_status(db, job, "canceled")
            bus.publish(job.id, {"type": "canceled", "job_id": job.id})
        except Exception as exc:
            code, message = _classify(exc)
            crud.set_error(db, job, code=code, message=message, detail=repr(exc), step=job.step)
            logger.exception("Job %s failed during %s", job.id, job.step)
            bus.publish(
                job.id,
                {
                    "type": "failed",
                    "job_id": job.id,
                    "error": {"code": code, "message": message, "step": job.step},
                },
            )
    finally:
        db.close()


async def _generate(db, job) -> None:
    loop = asyncio.get_running_loop()
    cfg = crud.get_settings(db)

    _check_cancel(job.id)
    crud.clear_error(db, job)
    _set_step(db, job, "fetch", status="running")

    source_lang = job.source_lang if job.source_lang != "auto" else None

    # fetch and transcribe
    key = _transcript_key(job, cfg)
    isolate = job.transcribe_mode == "whisper" and cfg.transcription.isolate_vocals
    cleaned = separate.cleaned_cache_path(settings.audio_dir, job.video_id, job.audio_stream_id)
    cached = job.transcript if job.transcript and job.transcript.get("key") == key else None
    if isolate and not _present(cleaned):
        # The player needs the cleaned file, and only a fresh run makes it.
        cached = None
    if job.transcribe_mode == "whisper" and cached is not None:
        # Only translation inputs changed, so the last transcript still holds.
        segments = [Segment(start, end, text, speaker) for start, end, text, speaker in cached["segments"]]
        detected_lang = cached["lang"]
    elif job.transcribe_mode == "whisper":
        # Whisper detects the language from the first 30 seconds only, which is
        # unreliable on music-heavy openings, so prefer the language of the audio
        # track being downloaded. Scoped to this branch: _existing_track reads
        # "auto" as "reuse whatever is published" and must keep doing so.
        asr_lang = source_lang or youtube.lang_from_stream_id(job.audio_stream_id)
        audio_path = await asyncio.to_thread(
            youtube.download_audio, job.url, settings.audio_dir, job.audio_stream_id
        )
        _check_cancel(job.id)
        if isolate:
            if not _present(cleaned):
                _set_step(db, job, "isolate")
                await asyncio.to_thread(
                    separate.isolate_to, audio_path, cleaned, cfg.transcription.device
                )
                _check_cancel(job.id)
            # Whisper hears the kept file, so fresh and cached runs get the same input.
            audio_path = cleaned
        segments, detected_lang = await asyncio.to_thread(
            transcription.transcribe,
            audio_path,
            model_size=cfg.transcription.model,
            device=cfg.transcription.device,
            compute_type=cfg.transcription.compute_type,
            diarize=cfg.transcription.diarize,
            language=asr_lang,
            word_alignment=cfg.transcription.word_alignment,
            # The callback fires on the worker thread, so hop back to the loop
            # before touching the session or the event bus.
            on_step=lambda name: loop.call_soon_threadsafe(_set_step, db, job, name),
        )
        job.transcript = {
            "key": key,
            "lang": detected_lang,
            "segments": [[s.start, s.end, s.text, s.speaker] for s in segments],
        }
        db.commit()
    else:
        lang, kind = _existing_track(job.url, source_lang)
        segments = await asyncio.to_thread(youtube.fetch_captions, job.url, lang, kind)
        detected_lang = lang

    _check_cancel(job.id)
    detected_lang = detected_lang or source_lang or "und"
    raw_texts = [s.text for s in segments]
    texts = raw_texts
    client = llm.client_from_settings(cfg)

    # translate
    try:
        translated = await _translate_step(db, job, cfg, client, segments, detected_lang)
    except Exception as exc:
        # On a first run, keep the transcript visible instead of showing nothing.
        # A job with an earlier result keeps that result untouched.
        if not isinstance(exc, Cancelled) and not job.cues:
            tracks, cues = _build_result(job, detected_lang, segments, raw_texts, None)
            _store_result(db, job, cfg, tracks, cues)
        raise
    if translated is not None and job.translate_mode == "llm":
        texts = translated.sources
        translated = translated.texts
    _check_cancel(job.id)

    # build
    _set_step(db, job, "build")
    original = raw_texts if texts != raw_texts else None
    tracks, cues = _build_result(job, detected_lang, segments, texts, translated, original)
    _store_result(db, job, cfg, tracks, cues)
    if cfg.media.download_video:
        # The player's video is a bonus: a failed download still finishes the job.
        _check_cancel(job.id)
        try:
            await asyncio.to_thread(
                youtube.download_video, job.url, settings.video_dir, cfg.media.max_height
            )
        except (DownloadFailedError, VideoUnavailableError) as exc:
            logger.warning("Video download for job %s failed: %s", job.id, exc)
    crud.set_progress(db, job, len(cues), len(cues))
    crud.set_status(db, job, "done", step="build")
    bus.publish(job.id, {"type": "done", "job_id": job.id})


async def _translate_step(db, job, cfg, client, segments, detected_lang):
    """Produce the target language lines, or None when there is nothing to do.

    Returns a list of lines for a reused YouTube caption, a Translation for an
    LLM translation (which may carry corrected source lines), or None.
    """
    if job.translate_mode == "none":
        # Transcript only, so the target language is ignored.
        return None

    if job.translate_mode == "existing":
        _set_step(db, job, "translate")
        lang, kind = _existing_track(job.url, job.target_lang)
        other = await asyncio.to_thread(youtube.fetch_captions, job.url, lang, kind)
        return _align_texts(segments, other)

    if job.target_lang == detected_lang or not segments:
        # Nothing to translate, the transcript is already in the target language.
        return None

    _set_step(db, job, "translate")
    settings_ = cfg.translation
    options = translation.TranslateOptions(
        model=settings_.model,
        instructions=(
            settings_.custom_instructions
            if settings_.custom_instructions_on
            else translation.BUILTIN_INSTRUCTIONS
        ),
        temperature=settings_.temperature if settings_.set_temperature else None,
        reasoning_effort=None if settings_.reasoning_effort == "default" else settings_.reasoning_effort,
        # Corrections only make sense for a Whisper transcript, never a published caption.
        fix_source=settings_.fix_misheard and job.transcribe_mode == "whisper",
    )
    context = translation.VideoContext(
        title=job.title, channel=job.channel, description=job.description, notes=job.context_notes
    )
    return await translation.translate(
        client,
        segments,
        detected_lang,
        job.target_lang,
        context,
        options,
        model_info=await _model_info(client, settings_.model),
        on_progress=lambda done, total: _set_progress(db, job, done, total),
        check_cancel=lambda: _check_cancel(job.id),
    )


async def _model_info(client, model_id: str) -> ModelInfo | None:
    """The model's limits from the provider, or None when it does not say."""
    try:
        models = await client.list_models()
    except LLMError:
        return None
    return next((m for m in models if m.id == model_id), None)


def _existing_track(url: str, lang: str | None) -> tuple[str, str]:
    """Pick which published caption track to reuse.

    Args:
        url: The video link.
        lang: Wanted language code, or None to take whatever is published.

    Returns:
        The language code and kind ("manual" or "auto") of the chosen track.

    Raises:
        VideoUnavailableError: The video publishes no usable caption track.
    """
    meta = youtube.inspect(url)
    tracks = meta.caption_tracks
    if not tracks:
        raise VideoUnavailableError("This video has no captions to reuse.")
    if lang in (None, "auto"):
        return tracks[0].lang, tracks[0].kind
    for track in tracks:
        if track.lang == lang:
            return track.lang, track.kind
    raise VideoUnavailableError(f"This video has no {lang} captions.")


def _align_texts(base: list[Segment], other: list[Segment]) -> list[str]:
    """Fit a second caption track onto the cue timeline of the first.

    Two caption tracks for the same video rarely break lines at the same
    moments. Each line of other is dropped onto the base cue it overlaps most,
    and cues that nothing overlaps come back empty.

    Args:
        base: The cues that define the timeline.
        other: The lines to place onto that timeline.

    Returns:
        One string per base cue, in the same order.
    """
    buckets: list[list[str]] = [[] for _ in base]
    for line in other:
        best_index = None
        best_overlap = 0.0
        for index, cue in enumerate(base):
            overlap = min(cue.end, line.end) - max(cue.start, line.start)
            if overlap > best_overlap:
                best_overlap = overlap
                best_index = index
        if best_index is not None:
            buckets[best_index].append(line.text)
    return [" ".join(parts) for parts in buckets]


def _transcript_key(job, cfg) -> dict:
    """The inputs a cached transcript depends on; any change reruns Whisper."""
    t = cfg.transcription
    return {
        "version": TRANSCRIPT_VERSION,
        "transcribe_mode": job.transcribe_mode,
        "audio_stream_id": job.audio_stream_id,
        "source_lang": job.source_lang,
        "model": t.model,
        "compute_type": t.compute_type,
        "word_alignment": t.word_alignment,
        "diarize": t.diarize,
        "isolation": separate.ISOLATION_MODEL if t.isolate_vocals else None,
    }


def _present(path) -> bool:
    """Whether a cached media file exists and holds data."""
    return path.exists() and path.stat().st_size > 0


def _store_result(db, job, cfg, tracks, cues) -> None:
    """Save a result along with whether it came from cleaned audio."""
    job.isolated = job.transcribe_mode == "whisper" and cfg.transcription.isolate_vocals
    crud.replace_result(db, job, tracks, cues)


def _build_result(job, source_lang: str, segments, texts, translated, original=None):
    """Assemble the track list and the cue rows for one finished job.

    original holds the Whisper lines before the model's corrections, kept as
    their own track so the changes stay visible; None when nothing changed.
    """
    if job.transcribe_mode == "whisper":
        source_track = _track(f"wh-{source_lang}", "Whisper", source_lang, "generated", "whisper")
    else:
        source_track = _track(f"yt-{source_lang}", "YouTube", source_lang, "existing", "youtube")

    tracks = [source_track]
    target_track = None
    if translated is not None:
        if job.translate_mode == "llm":
            target_track = _track(
                f"llm-{job.target_lang}", "LLM", job.target_lang, "generated", "llm"
            )
        else:
            target_track = _track(
                f"yt-{job.target_lang}", "YouTube", job.target_lang, "existing", "youtube"
            )
        tracks.append(target_track)

    original_track = None
    if original is not None:
        original_track = _track(
            f"wh-raw-{source_lang}", "Whisper (original)", source_lang, "original", "whisper"
        )
        tracks.append(original_track)

    cues = []
    for index, segment in enumerate(segments):
        text = {source_track["id"]: texts[index]}
        if target_track is not None:
            text[target_track["id"]] = translated[index]
        if original_track is not None:
            text[original_track["id"]] = original[index]
        cues.append(
            {
                "index": index + 1,
                "start_ms": int(segment.start * 1000),
                "end_ms": int(segment.end * 1000),
                "text": text,
            }
        )
    return tracks, cues


def _track(track_id: str, label: str, lang: str, kind: str, source: str) -> dict:
    return {"id": track_id, "label": label, "lang": lang, "kind": kind, "source": source}


def _classify(exc: Exception) -> tuple[str, str]:
    """Map an exception onto the error codes the UI switches on."""
    if isinstance(exc, InvalidURLError):
        return "url", str(exc)
    if isinstance(exc, VideoUnavailableError):
        return "private", str(exc)
    if isinstance(exc, DownloadFailedError):
        return "fetch", str(exc)
    if isinstance(exc, (LLMError, translation.TranslationError)):
        return "translate", str(exc)
    if isinstance(exc, httpx.HTTPError):
        return "network", str(exc)
    return "transcribe", str(exc)


def _check_cancel(job_id: str) -> None:
    if job_queue.is_cancelled(job_id):
        raise Cancelled


def _set_step(db, job, step: str, status: str | None = None) -> None:
    """Record the current step and tell anyone watching."""
    if status:
        crud.set_status(db, job, status, step=step)
    else:
        crud.set_step(db, job, step)
    bus.publish(job.id, {"type": "step", "job_id": job.id, "step": step, "status": job.status})


def _set_progress(db, job, done: int, total: int) -> None:
    crud.set_progress(db, job, done, total)
    bus.publish(
        job.id,
        {"type": "progress", "job_id": job.id, "step": job.step, "done": done, "total": total},
    )
