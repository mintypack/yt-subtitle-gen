import asyncio
from pathlib import Path

import httpx
import pytest

from app.db import crud
from app.events import bus
from app.schemas.job import JobCreate
from app.services.llm import LLMError
from app.services.subtitles import Segment
from app.services.translation import Translation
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
    calls = {"transcribe": [], "translate": []}

    monkeypatch.setattr(
        pipeline.youtube, "download_audio", lambda url, dest, stream_id=None: Path("/tmp/a.m4a")
    )

    def transcribe(audio_path, **kw):
        calls["transcribe"].append(kw)
        return [seg(0, 1, "hello"), seg(1, 2, "there")], "en"

    monkeypatch.setattr(pipeline.transcription, "transcribe", transcribe)

    async def translate(client, segments, source_lang, target_lang, context, options, **kw):
        calls["translate"].append({"context": context, "options": options, "kw": kw})
        texts = [s.text for s in segments]
        return Translation(texts=[t.upper() for t in texts], sources=texts)

    async def list_models(self):
        return []

    monkeypatch.setattr(pipeline.translation, "translate", translate)
    monkeypatch.setattr(pipeline.llm.LLMClient, "list_models", list_models)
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


# Translation options from settings


def translate_call(db, video, fake_services, settings=None, **job):
    from app.schemas.settings import SettingsIn

    crud.save_settings(db, settings or SettingsIn())
    created = make_job(db, video, **job)
    run(pipeline.run_job(created.id))
    return fake_services["translate"][0]


def test_default_settings_send_the_built_in_instructions_and_no_optional_parameters(
    db, video, fake_services
):
    options = translate_call(db, video, fake_services)["options"]
    assert options.instructions == pipeline.translation.BUILTIN_INSTRUCTIONS
    assert options.temperature is None
    assert options.reasoning_effort is None
    assert options.fix_source is False


def test_translation_settings_reach_the_options(db, video, fake_services):
    from app.schemas.settings import SettingsIn, TranslationSettings

    cfg = SettingsIn(translation=TranslationSettings(
        set_temperature=True, temperature=0.6, reasoning_effort="low",
        custom_instructions_on=True, custom_instructions="Casual tone.", fix_misheard=True,
    ))
    options = translate_call(db, video, fake_services, cfg)["options"]
    assert (options.temperature, options.reasoning_effort) == (0.6, "low")
    assert options.instructions == "Casual tone."
    assert options.fix_source is True


def test_fixing_misheard_words_never_applies_to_a_published_caption(
    db, video, fake_services, monkeypatch
):
    from app.schemas.settings import SettingsIn, TranslationSettings
    from app.schemas.video import CaptionTrack

    monkeypatch.setattr(pipeline.youtube, "inspect", lambda url: video.model_copy(
        update={"caption_tracks": [CaptionTrack(lang="en", kind="manual")]}))
    monkeypatch.setattr(pipeline.youtube, "fetch_captions",
                        lambda url, lang, kind: [seg(0, 1, "hello")])
    cfg = SettingsIn(translation=TranslationSettings(fix_misheard=True))
    options = translate_call(db, video, fake_services, cfg,
                             transcribe_mode="existing", source_lang="en")["options"]
    assert options.fix_source is False


def test_the_video_title_reaches_the_translation_context(db, video, fake_services):
    context = translate_call(db, video, fake_services)["context"]
    assert context.title == video.title
    assert context.channel == video.channel


# Transcript cache, first-run failures and the original Whisper track


def failing_translate(monkeypatch):
    async def translate(*args, **kw):
        raise pipeline.translation.TranslationError("The model left out lines 2.")

    monkeypatch.setattr(pipeline.translation, "translate", translate)


def test_a_rerun_with_the_same_transcription_settings_skips_whisper(db, video, fake_services):
    job = make_job(db, video)
    run(pipeline.run_job(job.id))
    run(pipeline.run_job(job.id))
    assert len(fake_services["transcribe"]) == 1
    assert len(fake_services["translate"]) == 2


def test_changing_the_whisper_model_runs_whisper_again(db, video, fake_services):
    from app.schemas.settings import SettingsIn, TranscriptionSettings

    job = make_job(db, video)
    run(pipeline.run_job(job.id))
    crud.save_settings(db, SettingsIn(transcription=TranscriptionSettings(model="medium")))
    run(pipeline.run_job(job.id))
    assert len(fake_services["transcribe"]) == 2


def test_published_captions_are_fetched_again_on_every_run(db, video, fake_services, monkeypatch):
    from app.schemas.video import CaptionTrack

    fetched = []
    monkeypatch.setattr(pipeline.youtube, "inspect", lambda url: video.model_copy(
        update={"caption_tracks": [CaptionTrack(lang="en", kind="manual")]}))

    def fetch(url, lang, kind):
        fetched.append(lang)
        return [seg(0, 1, "hello")]

    monkeypatch.setattr(pipeline.youtube, "fetch_captions", fetch)
    job = make_job(db, video, transcribe_mode="existing", source_lang="en")
    run(pipeline.run_job(job.id))
    run(pipeline.run_job(job.id))
    assert fetched == ["en", "en"]


def test_a_failed_first_translation_keeps_the_transcript_visible(db, video, fake_services, monkeypatch):
    failing_translate(monkeypatch)
    job = make_job(db, video)
    run(pipeline.run_job(job.id))

    done = reload(db, job.id)
    assert done.status == "failed"
    assert done.error_code == "translate"
    assert "left out lines" in done.error_message
    assert [t.track_id for t in done.tracks] == ["wh-en"]
    assert [c.text["wh-en"] for c in done.cues] == ["hello", "there"]


def test_a_failed_rerun_leaves_the_previous_result_untouched(db, video, fake_services, monkeypatch):
    job = make_job(db, video)
    run(pipeline.run_job(job.id))
    failing_translate(monkeypatch)
    run(pipeline.run_job(job.id))

    done = reload(db, job.id)
    assert done.status == "failed"
    assert [t.track_id for t in done.tracks] == ["wh-en", "llm-es"]
    assert done.cues[0].text["llm-es"] == "HELLO"


def test_accepted_corrections_keep_the_original_whisper_text_as_a_last_track(
    db, video, fake_services, monkeypatch
):
    async def translate(client, segments, *args, **kw):
        return Translation(texts=["HOLA", "AHI"], sources=["hello!", "there"])

    monkeypatch.setattr(pipeline.translation, "translate", translate)
    job = make_job(db, video)
    run(pipeline.run_job(job.id))

    done = reload(db, job.id)
    assert [(t.track_id, t.kind) for t in done.tracks] == [
        ("wh-en", "generated"), ("llm-es", "generated"), ("wh-raw-en", "original"),
    ]
    assert done.cues[0].text == {"wh-en": "hello!", "llm-es": "HOLA", "wh-raw-en": "hello"}


def test_no_original_track_without_corrections(db, video, fake_services):
    job = make_job(db, video)
    run(pipeline.run_job(job.id))
    assert [t.track_id for t in reload(db, job.id).tracks] == ["wh-en", "llm-es"]


def test_a_hand_fixed_source_line_feeds_the_next_translation(db, video, fake_services):
    job = make_job(db, video)
    run(pipeline.run_job(job.id))
    crud.edit_cue(db, job.id, 1, "wh-en", "hullo")
    run(pipeline.run_job(job.id))
    assert reload(db, job.id).cues[0].text["llm-es"] == "HULLO"


def test_context_notes_reach_the_translation(db, video, fake_services):
    job = make_job(db, video, context_notes="Furina is a name.")
    run(pipeline.run_job(job.id))
    assert fake_services["translate"][0]["context"].notes == "Furina is a name."
