from pathlib import Path

from app.config import settings
from app.db import crud
from app.schemas.job import JobCreate, MediaOut
from app.schemas.settings import MediaSettings, SettingsIn
from app.services import media, separate, youtube


def make_job(db, video, **over):
    body = dict(url=video.url, target_lang="es")
    body.update(over)
    return crud.create_job(db, video, JobCreate(**body))


def audio_of(job) -> Path:
    return youtube.audio_cache_path(settings.audio_dir, job.video_id, job.audio_stream_id)


def test_media_state_reports_each_file(db, video):
    job = make_job(db, video)
    assert media.media_state(job) == MediaOut(audio=False, video=False, cleaned="none")

    audio_of(job).write_bytes(b"a")
    assert media.media_state(job) == MediaOut(audio=True, video=False, cleaned="none")

    (settings.video_dir / f"{job.video_id}.720p.mp4").write_bytes(b"v")
    assert media.media_state(job).video is True


def test_cleaned_is_missing_when_an_isolated_job_lost_its_file(db, video):
    job = make_job(db, video)
    job.isolated = True
    assert media.media_state(job).cleaned == "missing"

    separate.cleaned_cache_path(settings.audio_dir, job.video_id, None).write_bytes(b"c")
    assert media.media_state(job).cleaned == "ready"


def test_file_for_returns_only_files_that_exist(db, video):
    job = make_job(db, video)
    assert media.file_for(job, "audio") is None
    audio_of(job).write_bytes(b"a")
    assert media.file_for(job, "audio") == audio_of(job)
    assert media.file_for(job, "cleaned") is None


def test_fetch_media_skips_video_when_the_setting_is_off(db, video, monkeypatch):
    calls = {"audio": [], "video": []}

    def fake_audio(url, dest, stream_id=None):
        calls["audio"].append((url, stream_id))
        return audio_of(job)

    monkeypatch.setattr(media.youtube, "download_audio", fake_audio)
    monkeypatch.setattr(media.youtube, "download_video",
                        lambda url, dest, h: calls["video"].append(h))
    job = make_job(db, video, audio_stream_id="en-orig")

    media.fetch_media(job, SettingsIn())
    assert calls == {"audio": [(job.url, "en-orig")], "video": []}

    media.fetch_media(job, SettingsIn(media=MediaSettings(download_video=True, max_height=480)))
    assert calls["video"] == [480]
