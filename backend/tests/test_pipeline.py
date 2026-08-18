import asyncio
from pathlib import Path

import httpx
import pytest

from app.db import crud
from app.events import bus
from app.schemas.job import JobCreate
from app.services.llm import LLMError
from app.services.subtitles import Segment
from app.services.youtube import DownloadFailedError, InvalidURLError, VideoUnavailableError
from app.worker import pipeline
from app.worker.queue import job_queue


def run(coro):
    return asyncio.run(coro)


def seg(start, end, text):
    return Segment(start, end, text)


# Aligning an existing caption track onto the cue timeline


def test_align_texts_matches_identical_timings():
    base = [seg(0, 1, "one"), seg(1, 2, "two")]
    other = [seg(0, 1, "uno"), seg(1, 2, "dos")]

    assert pipeline._align_texts(base, other) == ["uno", "dos"]


def test_align_texts_picks_the_cue_with_the_most_overlap():
    base = [seg(0, 1, "one"), seg(1, 3, "two")]
    other = [seg(0.8, 2.5, "mostly the second")]

    assert pipeline._align_texts(base, other) == ["", "mostly the second"]


def test_align_texts_joins_several_lines_landing_on_one_cue():
    base = [seg(0, 4, "long cue")]
    other = [seg(0, 1, "hola"), seg(2, 3, "adios")]

    assert pipeline._align_texts(base, other) == ["hola adios"]


def test_align_texts_leaves_uncovered_cues_empty():
    base = [seg(0, 1, "one"), seg(9, 10, "later")]
    other = [seg(0, 1, "uno")]

    assert pipeline._align_texts(base, other) == ["uno", ""]


# Error classification


@pytest.mark.parametrize(
    "exc, code",
    [
        (InvalidURLError("bad link"), "url"),
        (VideoUnavailableError("private"), "private"),
        (DownloadFailedError("403"), "fetch"),
        (LLMError("no key"), "translate"),
        (httpx.ConnectError("down"), "network"),
        (RuntimeError("CUDA out of memory"), "transcribe"),
    ],
)
def test_classify_maps_exceptions_to_error_codes(exc, code):
    assert pipeline._classify(exc)[0] == code


def test_classify_keeps_the_exception_message():
    assert pipeline._classify(VideoUnavailableError("private video"))[1] == "private video"


# run_job


@pytest.fixture
def fake_services(monkeypatch):
    """Swap the GPU and network services for predictable stand-ins."""
    calls = {"transcribe": [], "translate": [], "review": [], "proofread": []}

    monkeypatch.setattr(
        pipeline.youtube, "download_audio", lambda url, dest, stream_id=None: Path("/tmp/a.m4a")
    )

    def transcribe(audio_path, **kw):
        calls["transcribe"].append(kw)
        return [seg(0, 1, "hello"), seg(1, 2, "there")], "en"

    monkeypatch.setattr(pipeline.transcription, "transcribe", transcribe)

    async def translate(client, model, texts, **kw):
        calls["translate"].append((model, list(texts)))
        return [t.upper() for t in texts]

    async def review(client, model, sources, drafts, **kw):
        calls["review"].append((model, list(drafts)))
        return [d + "!" for d in drafts]

    async def proofread(client, model, texts, language, **kw):
        calls["proofread"].append((model, list(texts)))
        return [t.replace("helo", "hello") for t in texts]

    monkeypatch.setattr(pipeline.translation, "translate", translate)
    monkeypatch.setattr(pipeline.translation, "review", review)
    monkeypatch.setattr(pipeline.translation, "proofread", proofread)
    return calls


def reload(db, job_id):
    """run_job commits through its own session, so drop this one's cached copy."""
    db.expire_all()
    return crud.get_job(db, job_id)


def make_job(db, video, **over):
    body = dict(url=video.url, target_lang="es")
    body.update(over)
    return crud.create_job(db, video, JobCreate(**body))


def test_run_job_finishes_with_both_tracks_and_cues(db, video, fake_services):
    job = make_job(db, video)

    run(pipeline.run_job(job.id))

    done = reload(db, job.id)
    assert done.status == "done"
    assert done.step == "build"
    assert [t.track_id for t in done.tracks] == ["wh-en", "llm-es"]
    assert [c.text for c in done.cues] == [
        {"wh-en": "hello", "llm-es": "HELLO"},
        {"wh-en": "there", "llm-es": "THERE"},
    ]


# Which language reaches the ASR model


def test_run_job_transcribes_in_the_language_of_the_chosen_audio_stream(db, video, fake_services):
    job = make_job(db, video, audio_stream_id="ja-dub")

    run(pipeline.run_job(job.id))

    assert fake_services["transcribe"][0]["language"] == "ja"


def test_run_job_keeps_an_explicit_source_language_over_the_audio_stream(db, video, fake_services):
    job = make_job(db, video, audio_stream_id="ja-dub", source_lang="ko")

    run(pipeline.run_job(job.id))

    assert fake_services["transcribe"][0]["language"] == "ko"


def test_run_job_leaves_the_language_unset_when_the_stream_has_no_language(
    db, video, fake_services
):
    job = make_job(db, video, audio_stream_id="und-orig")

    run(pipeline.run_job(job.id))

    assert fake_services["transcribe"][0]["language"] is None


def test_run_job_reuses_any_published_caption_when_the_source_language_is_auto(
    db, video, fake_services, monkeypatch
):
    """The stream language must not narrow which caption track can be reused."""
    from app.schemas.video import CaptionTrack

    video.caption_tracks = [CaptionTrack(lang="en", kind="manual")]
    monkeypatch.setattr(pipeline.youtube, "inspect", lambda url: video)
    monkeypatch.setattr(
        pipeline.youtube, "fetch_captions", lambda url, lang, kind="manual": [seg(0, 1, "hello")]
    )
    job = make_job(db, video, audio_stream_id="ja-dub", transcribe_mode="existing")

    run(pipeline.run_job(job.id))

    done = reload(db, job.id)
    assert done.status == "done"
    assert [t.track_id for t in done.tracks] == ["yt-en", "llm-es"]


def test_run_job_stores_cue_timings_in_milliseconds(db, video, fake_services):
    job = make_job(db, video)

    run(pipeline.run_job(job.id))

    cue = reload(db, job.id).cues[0]
    assert (cue.index, cue.start_ms, cue.end_ms) == (1, 0, 1000)


def test_run_job_publishes_a_done_event(db, video, fake_services):
    job = make_job(db, video)

    async def scenario():
        stream = bus.subscribe(job.id)
        await pipeline.run_job(job.id)
        events = []
        while not stream.empty():
            events.append(stream.get_nowait())
        bus.unsubscribe(job.id, stream)
        return events

    events = run(scenario())

    assert [e["type"] for e in events][-1] == "done"
    assert "fetch" in [e.get("step") for e in events]


def test_run_job_skips_translation_when_the_target_matches_the_source(db, video, fake_services):
    job = make_job(db, video, target_lang="en")

    run(pipeline.run_job(job.id))

    done = reload(db, job.id)
    assert [t.track_id for t in done.tracks] == ["wh-en"]
    assert fake_services["translate"] == []


def test_run_job_produces_only_the_transcript_when_translation_is_skipped(
    db, video, fake_services
):
    job = make_job(db, video, translate_mode="none")

    run(pipeline.run_job(job.id))

    done = reload(db, job.id)
    assert done.status == "done"
    assert [t.track_id for t in done.tracks] == ["wh-en"]
    assert [c.text for c in done.cues] == [{"wh-en": "hello"}, {"wh-en": "there"}]
    assert fake_services["translate"] == []


def test_run_job_never_reaches_the_translate_step_when_translation_is_skipped(
    db, video, fake_services
):
    job = make_job(db, video, translate_mode="none")

    async def scenario():
        stream = bus.subscribe(job.id)
        await pipeline.run_job(job.id)
        seen = []
        while not stream.empty():
            seen.append(stream.get_nowait())
        return seen

    events = run(scenario())

    assert "translate" not in [e.get("step") for e in events]


def test_run_job_skips_the_review_pass_when_translation_is_skipped(db, video, fake_services):
    from app.schemas.settings import SettingsIn, TranslationSettings

    crud.save_settings(db, SettingsIn(translation=TranslationSettings(review_pass=True)))
    job = make_job(db, video, translate_mode="none")

    run(pipeline.run_job(job.id))

    assert fake_services["review"] == []


def test_run_job_runs_the_review_pass_when_enabled(db, video, fake_services):
    from app.schemas.settings import SettingsIn, TranslationSettings

    crud.save_settings(db, SettingsIn(translation=TranslationSettings(review_pass=True)))
    job = make_job(db, video)

    run(pipeline.run_job(job.id))

    assert fake_services["review"]
    assert reload(db, job.id).cues[0].text["llm-es"] == "HELLO!"


def test_run_job_runs_the_verify_pass_when_enabled(db, video, fake_services):
    from app.schemas.settings import SettingsIn, TranscriptionSettings

    crud.save_settings(db, SettingsIn(transcription=TranscriptionSettings(verify_with_api=True)))
    job = make_job(db, video)

    run(pipeline.run_job(job.id))

    assert fake_services["proofread"]


def test_run_job_records_a_failure_with_the_matching_code(db, video, monkeypatch):
    def unavailable(*a, **kw):
        raise VideoUnavailableError("Private video.")

    monkeypatch.setattr(pipeline.youtube, "download_audio", unavailable)
    job = make_job(db, video)

    run(pipeline.run_job(job.id))

    failed = reload(db, job.id)
    assert failed.status == "failed"
    assert failed.error_code == "private"
    assert failed.error_message == "Private video."
    assert failed.error_step == "fetch"


def test_run_job_stops_when_the_job_was_cancelled_before_it_started(db, video, fake_services):
    job = make_job(db, video)
    job_queue.cancel(job.id)
    try:
        run(pipeline.run_job(job.id))
    finally:
        job_queue._cancelled.discard(job.id)

    assert reload(db, job.id).status == "canceled"


def test_run_job_ignores_a_job_that_no_longer_exists():
    run(pipeline.run_job("gone"))


def test_run_job_clears_the_error_from_a_previous_attempt(db, video, fake_services):
    job = make_job(db, video)
    crud.set_error(db, job, code="transcribe", message="boom", step="transcribe")

    run(pipeline.run_job(job.id))

    done = reload(db, job.id)
    assert done.status == "done"
    assert done.error_code is None
