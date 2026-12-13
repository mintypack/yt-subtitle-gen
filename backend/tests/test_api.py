from urllib.parse import quote, unquote

import pytest
from fastapi.testclient import TestClient

from app.db import crud
from app.main import app
from app.schemas.job import JobCreate
from app.services.youtube import InvalidURLError, VideoUnavailableError
from app.worker.queue import job_queue


@pytest.fixture
def client():
    # No context manager, so the lifespan does not start the background worker
    # and jobs created here stay queued.
    return TestClient(app)


@pytest.fixture(autouse=True)
def quiet_queue():
    yield
    job_queue._cancelled.clear()
    while not job_queue._queue.empty():
        job_queue._queue.get_nowait()
        job_queue._queue.task_done()


@pytest.fixture
def stub_inspect(monkeypatch, video):
    from app.api import jobs, videos

    def inspect(url):
        if "vimeo" in url:
            raise InvalidURLError("That does not look like a valid YouTube link.")
        if "private" in url:
            raise VideoUnavailableError("Private video.")
        return video.model_copy(deep=True)

    monkeypatch.setattr(videos.youtube, "inspect", inspect)
    monkeypatch.setattr(jobs.youtube, "inspect", inspect)
    return video


def make_job(db, video, **over):
    body = dict(url=video.url, target_lang="es")
    body.update(over)
    return crud.create_job(db, video, JobCreate(**body))


def finished_job(db, video, **over):
    job = make_job(db, video, **over)
    crud.replace_result(
        db,
        job,
        tracks=[
            dict(id="wh-en", label="Whisper", lang="en", kind="generated", source="whisper"),
            dict(id="llm-es", label="LLM", lang="es", kind="generated", source="llm"),
        ],
        cues=[
            dict(index=1, start_ms=0, end_ms=1500, text={"wh-en": "Hello", "llm-es": "Hola"}),
            dict(index=2, start_ms=1500, end_ms=3000, text={"wh-en": "there", "llm-es": "que tal"}),
        ],
    )
    crud.set_status(db, job, "done", step="build")
    return job


# Video inspection


def test_inspect_returns_the_metadata(client, stub_inspect):
    response = client.post("/api/videos/inspect", json={"url": stub_inspect.url})

    assert response.status_code == 200
    assert response.json()["video_id"] == "dQw4w9WgXcQ"


def test_inspect_reports_an_invalid_link_at_the_top_level(client, stub_inspect):
    response = client.post("/api/videos/inspect", json={"url": "https://vimeo.com/1"})

    assert response.status_code == 400
    assert response.json()["error"] == "invalid_url"
    assert response.json()["message"]


def test_inspect_reports_a_private_video(client, stub_inspect):
    response = client.post("/api/videos/inspect", json={"url": "https://youtu.be/private0000"})

    assert response.status_code == 403
    assert response.json()["error"] == "video_unavailable"


def test_inspect_reports_a_job_the_video_already_has(client, stub_inspect, db, video):
    job = make_job(db, video, target_lang="ja")

    body = client.post("/api/videos/inspect", json={"url": video.url}).json()

    assert body["cached_job"]["job_id"] == job.id
    assert body["cached_job"]["target_lang"] == "ja"
    assert body["cached_job"]["edited"] is False


def test_inspect_reports_no_cached_job_for_a_new_video(client, stub_inspect):
    assert client.post("/api/videos/inspect", json={"url": stub_inspect.url}).json()["cached_job"] is None


# Creating jobs


def test_create_job_returns_a_queued_job(client, stub_inspect):
    response = client.post(
        "/api/jobs", json={"url": stub_inspect.url, "target_lang": "es"}
    )

    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "queued"
    assert body["target_lang"] == "es"
    assert body["video"]["title"] == "Never Gonna Give You Up"
    assert body["progress"] == {"done": 0, "total": 0, "eta_ms": None}


def test_create_job_puts_it_on_the_worker_queue(client, stub_inspect):
    before = job_queue.pending()

    client.post("/api/jobs", json={"url": stub_inspect.url, "target_lang": "es"})

    assert job_queue.pending() == before + 1


def test_create_job_accepts_a_transcribe_only_plan(client, stub_inspect):
    response = client.post(
        "/api/jobs",
        json={"url": stub_inspect.url, "target_lang": "en", "translate_mode": "none"},
    )

    assert response.status_code == 201
    assert response.json()["translate_mode"] == "none"


def test_create_job_rejects_a_bad_link(client, stub_inspect):
    response = client.post("/api/jobs", json={"url": "https://vimeo.com/1", "target_lang": "es"})

    assert response.status_code == 400
    assert response.json()["error"] == "invalid_url"


def test_create_job_requires_a_target_language(client, stub_inspect):
    assert client.post("/api/jobs", json={"url": stub_inspect.url}).status_code == 422


# Reading jobs


def test_get_job_returns_tracks_and_cues(client, db, video):
    job = finished_job(db, video)

    body = client.get(f"/api/jobs/{job.id}").json()

    assert body["status"] == "done"
    assert [t["id"] for t in body["tracks"]] == ["wh-en", "llm-es"]
    assert body["cues"][0]["text"] == {"wh-en": "Hello", "llm-es": "Hola"}


def test_get_job_returns_404_for_an_unknown_id(client):
    assert client.get("/api/jobs/nope").status_code == 404


def test_list_jobs_returns_summaries_without_cues(client, db, video):
    finished_job(db, video)

    body = client.get("/api/jobs").json()

    assert body["total"] == 1
    assert body["items"][0]["title"] == "Never Gonna Give You Up"
    assert "cues" not in body["items"][0]


def test_list_jobs_summaries_carry_the_translate_mode(client, db, video):
    finished_job(db, video, translate_mode="none")

    body = client.get("/api/jobs").json()

    assert body["items"][0]["translate_mode"] == "none"


def test_list_jobs_filters_by_status(client, db, video):
    finished_job(db, video)
    make_job(db, video)

    assert client.get("/api/jobs", params={"status": "done"}).json()["total"] == 1
    assert client.get("/api/jobs", params={"status": "queued"}).json()["total"] == 1


def test_list_jobs_searches_by_text(client, db, video):
    finished_job(db, video)

    assert client.get("/api/jobs", params={"q": "astley"}).json()["total"] == 1
    assert client.get("/api/jobs", params={"q": "nothing"}).json()["total"] == 0


def test_list_jobs_pages(client, db, video):
    for _ in range(3):
        make_job(db, video)

    body = client.get("/api/jobs", params={"page": 2, "page_size": 2}).json()

    assert body["page"] == 2
    assert len(body["items"]) == 1


# Cancel, regenerate, delete


def test_cancel_marks_a_queued_job_canceled(client, db, video):
    job = make_job(db, video)

    body = client.post(f"/api/jobs/{job.id}/cancel").json()

    assert body["status"] == "canceled"
    assert job_queue.is_cancelled(job.id)


def test_cancel_leaves_a_running_job_for_the_worker_to_stop(client, db, video):
    job = make_job(db, video)
    crud.set_status(db, job, "running", step="transcribe")

    body = client.post(f"/api/jobs/{job.id}/cancel").json()

    assert body["status"] == "running"
    assert job_queue.is_cancelled(job.id)


def test_cancel_rejects_a_finished_job(client, db, video):
    job = finished_job(db, video)

    assert client.post(f"/api/jobs/{job.id}/cancel").status_code == 409


def test_regenerate_requeues_a_finished_job(client, db, video):
    job = finished_job(db, video)
    before = job_queue.pending()

    body = client.post(f"/api/jobs/{job.id}/regenerate").json()

    assert body["status"] == "queued"
    assert body["step"] is None
    assert job_queue.pending() == before + 1


def test_regenerate_rejects_a_job_that_is_already_running(client, db, video):
    job = make_job(db, video)
    crud.set_status(db, job, "running", step="translate")

    assert client.post(f"/api/jobs/{job.id}/regenerate").status_code == 409


def test_delete_removes_the_job(client, db, video):
    job = finished_job(db, video)

    assert client.delete(f"/api/jobs/{job.id}").status_code == 204
    assert client.get(f"/api/jobs/{job.id}").status_code == 404


def test_delete_returns_404_for_an_unknown_id(client):
    assert client.delete("/api/jobs/nope").status_code == 404


# Editing cues


def test_edit_cue_changes_one_track(client, db, video):
    job = finished_job(db, video)

    body = client.patch(
        f"/api/jobs/{job.id}/cues/1", json={"track": "llm-es", "text": "Buenas"}
    ).json()

    assert body["text"] == {"wh-en": "Hello", "llm-es": "Buenas"}


def test_edit_cue_returns_404_for_an_unknown_index(client, db, video):
    job = finished_job(db, video)

    assert client.patch(f"/api/jobs/{job.id}/cues/99", json={"track": "a", "text": "b"}).status_code == 404


# Download


def test_download_renders_the_chosen_track_as_srt(client, db, video):
    job = finished_job(db, video)

    response = client.get(f"/api/jobs/{job.id}/download", params={"track": "llm-es"})

    assert response.status_code == 200
    assert "1\n00:00:00,000 --> 00:00:01,500\nHola" in response.text
    assert "attachment" in response.headers["content-disposition"]


def test_download_supports_vtt_and_txt(client, db, video):
    job = finished_job(db, video)

    vtt = client.get(f"/api/jobs/{job.id}/download", params={"track": "wh-en", "format": "vtt"})
    txt = client.get(f"/api/jobs/{job.id}/download", params={"track": "wh-en", "format": "txt"})

    assert vtt.text.startswith("WEBVTT")
    assert txt.text == "Hello\nthere\n"


def test_download_keeps_a_plain_filename_for_an_ascii_title(client, db, video):
    job = finished_job(db, video)

    response = client.get(f"/api/jobs/{job.id}/download", params={"track": "llm-es"})

    assert response.headers["content-disposition"] == (
        'attachment; filename="Never-Gonna-Give-You-Up.llm-es.srt"'
    )


def test_download_encodes_a_non_latin1_title(client, db, video):
    job = finished_job(db, video.model_copy(update={"title": "日本語のタイトル"}))

    response = client.get(f"/api/jobs/{job.id}/download", params={"track": "llm-es"})

    assert response.status_code == 200
    disposition = response.headers["content-disposition"]
    # RFC 5987 form, so the title survives instead of being stripped.
    assert disposition == (
        "attachment; filename*=utf-8''" + quote("日本語のタイトル.llm-es.srt")
    )
    assert unquote(disposition.split("''")[1]) == "日本語のタイトル.llm-es.srt"
    disposition.encode("latin-1")


def test_download_rejects_an_unknown_track(client, db, video):
    job = finished_job(db, video)

    assert client.get(f"/api/jobs/{job.id}/download", params={"track": "nope"}).status_code == 404


def test_download_rejects_an_unknown_format(client, db, video):
    job = finished_job(db, video)

    response = client.get(
        f"/api/jobs/{job.id}/download", params={"track": "wh-en", "format": "ass"}
    )

    assert response.status_code == 422


# Progress stream


def test_events_stream_closes_on_a_finished_job(client, db, video):
    job = finished_job(db, video)

    with client.stream("GET", f"/api/jobs/{job.id}/events") as response:
        assert response.headers["content-type"].startswith("text/event-stream")
        body = "".join(response.iter_text())

    assert "event: snapshot" in body
    assert "event: done" in body


def test_events_stream_returns_404_for_an_unknown_job(client):
    assert client.get("/api/jobs/nope/events").status_code == 404


# Settings


def test_get_settings_returns_defaults_on_first_run(client):
    body = client.get("/api/settings").json()

    assert body["llm"]["provider"] == "openrouter"
    assert body["defaults"]["output_format"] == "srt"


def test_get_settings_never_returns_the_api_key(client):
    client.put("/api/settings", json={"llm": {"api_key": "secret"}})

    body = client.get("/api/settings").json()

    assert "api_key" not in body["llm"]
    assert body["llm"]["has_api_key"] is True


def test_put_settings_saves_the_document(client):
    client.put("/api/settings", json={"translation": {"model": "x/y", "temperature": 0.9}})

    body = client.get("/api/settings").json()

    assert body["translation"]["model"] == "x/y"
    assert body["translation"]["temperature"] == 0.9


def test_put_settings_keeps_the_key_when_it_is_not_resent(client):
    client.put("/api/settings", json={"llm": {"api_key": "secret"}})

    client.put("/api/settings", json={"llm": {"base_url": "http://localhost:11434/v1"}})

    assert client.get("/api/settings").json()["llm"]["has_api_key"] is True


def test_test_connection_reports_the_result(client, monkeypatch):
    from app.api import settings as settings_api
    from app.schemas.settings import ConnectionTestResult

    async def ok(self):
        return ConnectionTestResult(ok=True)

    monkeypatch.setattr(settings_api.LLMClient, "test_connection", ok)

    assert client.post("/api/settings/test-connection").json() == {"ok": True, "message": None}


# Meta


def test_models_lists_what_the_provider_offers(client, monkeypatch):
    from app.api import meta
    from app.schemas.settings import ModelInfo

    async def models(self):
        return [ModelInfo(id="a/b", name="A B")]

    monkeypatch.setattr(meta.LLMClient, "list_models", models)

    assert client.get("/api/models").json() == [{
        "id": "a/b", "name": "A B", "efforts": None, "effort_required": False,
        "default_effort": None, "max_output": None, "context_length": None,
    }]


def test_models_reports_a_provider_failure(client, monkeypatch):
    from app.api import meta
    from app.services.llm import LLMError

    async def boom(self):
        raise LLMError("401: bad key")

    monkeypatch.setattr(meta.LLMClient, "list_models", boom)

    response = client.get("/api/models")

    assert response.status_code == 502
    assert response.json()["error"] == "provider_error"


def test_languages_returns_the_picker_list(client):
    body = client.get("/api/languages").json()

    codes = [item["code"] for item in body]
    assert "en" in codes and "ja" in codes
    assert all(item["name"] for item in body)


def test_delete_prunes_the_cached_audio(client, db, video):
    from app.config import settings
    from app.services.separate import cleaned_cache_path
    from app.services.youtube import audio_cache_path

    job = finished_job(db, video, audio_stream_id="en-orig")
    cached = audio_cache_path(settings.audio_dir, video.video_id, "en-orig")
    cached.parent.mkdir(parents=True, exist_ok=True)
    cached.write_bytes(b"audio")
    cleaned = cleaned_cache_path(settings.audio_dir, video.video_id, "en-orig")
    cleaned.write_bytes(b"cleaned")

    assert client.delete(f"/api/jobs/{job.id}").status_code == 204
    assert not cached.exists()
    assert not cleaned.exists()


def test_delete_keeps_audio_another_job_still_uses(client, db, video):
    from app.config import settings
    from app.services.separate import cleaned_cache_path
    from app.services.youtube import audio_cache_path

    doomed = finished_job(db, video, audio_stream_id="en-orig", target_lang="es")
    keeper = finished_job(db, video, audio_stream_id="en-orig", target_lang="ja")
    cached = audio_cache_path(settings.audio_dir, video.video_id, "en-orig")
    cached.parent.mkdir(parents=True, exist_ok=True)
    cached.write_bytes(b"audio")
    cleaned = cleaned_cache_path(settings.audio_dir, video.video_id, "en-orig")
    cleaned.write_bytes(b"cleaned")

    assert client.delete(f"/api/jobs/{doomed.id}").status_code == 204
    assert cached.exists() and cleaned.exists()
    assert client.delete(f"/api/jobs/{keeper.id}").status_code == 204
    assert not cached.exists() and not cleaned.exists()


# Step validation


def test_job_out_accepts_every_step_the_pipeline_can_emit(db, video):
    from typing import get_args

    from app.schemas.job import JobStep, to_job_out

    job = make_job(db, video)
    for step in get_args(JobStep):
        job.step = step
        assert to_job_out(job).step == step


def test_job_out_rejects_a_step_that_is_not_declared(db, video):
    from pydantic import ValidationError

    from app.schemas.job import to_job_out

    job = make_job(db, video)
    job.step = "not-a-step"

    with pytest.raises(ValidationError):
        to_job_out(job)


def test_job_out_accepts_every_status_the_backend_can_set(db, video):
    from typing import get_args

    from app.schemas.job import JobStatus, to_job_out

    job = make_job(db, video)
    for status in get_args(JobStatus):
        job.status = status
        assert to_job_out(job).status == status


def test_job_out_rejects_a_status_that_is_not_declared(db, video):
    from pydantic import ValidationError

    from app.schemas.job import to_job_out

    job = make_job(db, video)
    job.status = "not-a-status"

    with pytest.raises(ValidationError):
        to_job_out(job)


def test_job_summary_rejects_a_status_that_is_not_declared(db, video):
    from pydantic import ValidationError

    from app.schemas.job import to_job_summary

    job = make_job(db, video)
    job.status = "not-a-status"

    with pytest.raises(ValidationError):
        to_job_summary(job)


def test_settings_saved_before_the_rework_still_load(client, db):
    from app.db.models import AppSettings

    db.add(AppSettings(id=1, data={
        "transcription": {"verify_with_api": True, "verify_model": "a/b"},
        "translation": {"model": "x/y", "batch_size": 40, "review_pass": True, "review_model": "c/d"},
    }))
    db.commit()

    body = client.get("/api/settings").json()

    assert body["translation"]["model"] == "x/y"
    assert body["translation"]["fix_misheard"] is False
    assert body["translation"]["reasoning_effort"] == "default"
    assert "batch_size" not in body["translation"]
    assert "verify_with_api" not in body["transcription"]


def test_custom_instructions_cannot_be_turned_on_empty(client):
    response = client.put("/api/settings", json={
        "translation": {"custom_instructions_on": True, "custom_instructions": "   "},
    })

    assert response.status_code == 422


def test_the_built_in_translation_instructions_are_served(client):
    from app.services.translation import BUILTIN_INSTRUCTIONS

    assert client.get("/api/translation/instructions").json() == {"builtin": BUILTIN_INSTRUCTIONS}


def test_create_job_stores_context_notes(client, stub_inspect):
    body = client.post("/api/jobs", json={
        "url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ", "target_lang": "es",
        "context_notes": "Names: Furina.",
    }).json()
    assert body["context_notes"] == "Names: Furina."


def test_regenerate_can_change_the_notes(client, db, video):
    job = finished_job(db, video)
    response = client.post(f"/api/jobs/{job.id}/regenerate", json={"context_notes": "New notes"})
    assert response.json()["context_notes"] == "New notes"


def test_regenerate_without_a_body_keeps_the_notes(client, db, video):
    job = finished_job(db, video)
    job.context_notes = "Keep me"
    db.commit()
    assert client.post(f"/api/jobs/{job.id}/regenerate").json()["context_notes"] == "Keep me"


def test_regenerate_with_null_notes_clears_them(client, db, video):
    job = finished_job(db, video)
    job.context_notes = "Old"
    db.commit()
    response = client.post(f"/api/jobs/{job.id}/regenerate", json={"context_notes": None})
    assert response.json()["context_notes"] is None


def test_a_job_shows_the_video_description(client, db, video):
    job = make_job(db, video.model_copy(update={"description": "About it."}))
    assert client.get(f"/api/jobs/{job.id}").json()["video"]["description"] == "About it."


def test_job_out_and_summaries_carry_edited_and_isolated(client, db, video):
    job = finished_job(db, video)
    client.patch(f"/api/jobs/{job.id}/cues/1", json={"track": "llm-es", "text": "Buenas"})

    one = client.get(f"/api/jobs/{job.id}").json()
    assert one["edited"] is True and one["isolated"] is False
    assert client.get("/api/jobs").json()["items"][0]["edited"] is True


# Media


def test_media_is_served_with_range_support(client, db, video):
    from app.config import settings
    from app.services.youtube import audio_cache_path

    job = finished_job(db, video)
    audio_cache_path(settings.audio_dir, video.video_id, None).write_bytes(bytes(range(100)))

    r = client.get(f"/api/jobs/{job.id}/media/audio", headers={"Range": "bytes=0-9"})
    assert r.status_code == 206
    assert r.content == bytes(range(10))
    assert r.headers["content-type"] == "audio/mp4"


def test_video_is_served_with_its_own_type(client, db, video):
    from app.config import settings

    job = finished_job(db, video)
    (settings.video_dir / f"{video.video_id}.480p.webm").write_bytes(b"v")

    assert client.get(f"/api/jobs/{job.id}/media/video").headers["content-type"] == "video/webm"


def test_missing_media_is_a_404(client, db, video):
    job = finished_job(db, video)
    r = client.get(f"/api/jobs/{job.id}/media/video")
    assert r.status_code == 404
    assert r.json()["message"] == "No video file for this job."


def test_fetch_media_returns_the_job_with_its_media(client, db, video, monkeypatch):
    from app.config import settings
    from app.services import media
    from app.services.youtube import audio_cache_path

    def fake_audio(url, dest, stream_id=None):
        path = audio_cache_path(settings.audio_dir, video.video_id, stream_id)
        path.write_bytes(b"a")
        return path

    monkeypatch.setattr(media.youtube, "download_audio", fake_audio)
    job = finished_job(db, video)

    body = client.post(f"/api/jobs/{job.id}/media").json()
    assert body["id"] == job.id
    assert body["media"] == {"audio": True, "video": False, "cleaned": "none"}


def test_fetch_media_reports_a_failed_download(client, db, video, monkeypatch):
    from app.services import media
    from app.services.youtube import DownloadFailedError

    def fail(url, dest, stream_id=None):
        raise DownloadFailedError("HTTP 403")

    monkeypatch.setattr(media.youtube, "download_audio", fail)
    job = finished_job(db, video)

    r = client.post(f"/api/jobs/{job.id}/media")
    assert r.status_code == 502 and r.json()["error"] == "download_failed"


def test_deleting_the_last_job_for_a_video_removes_its_video(client, db, video):
    from app.config import settings

    doomed = finished_job(db, video, audio_stream_id="en-orig")
    keeper = finished_job(db, video, audio_stream_id="es-dub")
    clip = settings.video_dir / f"{video.video_id}.720p.mp4"
    clip.write_bytes(b"v")

    client.delete(f"/api/jobs/{doomed.id}")
    assert clip.exists()
    client.delete(f"/api/jobs/{keeper.id}")
    assert not clip.exists()


def test_settings_without_media_get_the_defaults(client, db):
    from app.db.models import AppSettings

    db.add(AppSettings(id=1, data={"transcription": {"model": "medium"}}))
    db.commit()

    assert client.get("/api/settings").json()["media"] == {"download_video": False, "max_height": 720}


def test_put_settings_accepts_every_openrouter_effort(client):
    for effort in ("minimal", "xhigh"):
        response = client.put("/api/settings", json={"translation": {"reasoning_effort": effort}})
        assert response.status_code == 200
        assert client.get("/api/settings").json()["translation"]["reasoning_effort"] == effort
