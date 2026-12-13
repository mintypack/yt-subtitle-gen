from app.db import crud
from app.schemas.job import JobCreate
from app.schemas.settings import LLMSettingsIn, SettingsIn


def params(**over):
    base = dict(url="https://www.youtube.com/watch?v=dQw4w9WgXcQ", target_lang="es")
    base.update(over)
    return JobCreate(**base)


def test_create_job_copies_video_metadata(db, video):
    job = crud.create_job(db, video, params(target_lang="ja"))

    assert job.id
    assert job.video_id == "dQw4w9WgXcQ"
    assert job.title == "Never Gonna Give You Up"
    assert job.channel == "Rick Astley"
    assert job.duration_ms == 213_000
    assert job.target_lang == "ja"
    assert job.status == "queued"


def test_get_job_returns_none_for_unknown_id(db):
    assert crud.get_job(db, "nope") is None


def test_list_jobs_filters_by_status(db, video):
    done = crud.create_job(db, video, params())
    crud.set_status(db, done, "done")
    crud.create_job(db, video, params())

    items, total = crud.list_jobs(db, status="done")

    assert total == 1
    assert [j.id for j in items] == [done.id]


def test_list_jobs_matches_lang_on_either_side(db, video):
    to_spanish = crud.create_job(db, video, params(source_lang="en", target_lang="es"))
    from_spanish = crud.create_job(db, video, params(source_lang="es", target_lang="en"))
    crud.create_job(db, video, params(source_lang="ja", target_lang="ko"))

    items, total = crud.list_jobs(db, lang="es")

    assert total == 2
    assert {j.id for j in items} == {to_spanish.id, from_spanish.id}


def test_list_jobs_searches_title_and_channel(db, video):
    match = crud.create_job(db, video, params())
    video.title = "Some other clip"
    video.channel = "Another channel"
    crud.create_job(db, video, params())

    by_title, _ = crud.list_jobs(db, q="never gonna")
    by_channel, _ = crud.list_jobs(db, q="astley")

    assert [j.id for j in by_title] == [match.id]
    assert [j.id for j in by_channel] == [match.id]


def test_list_jobs_paginates_newest_first(db, video):
    ids = [crud.create_job(db, video, params()).id for _ in range(3)]

    page1, total = crud.list_jobs(db, page=1, page_size=2)
    page2, _ = crud.list_jobs(db, page=2, page_size=2)

    assert total == 3
    assert len(page1) == 2
    assert len(page2) == 1
    assert [j.id for j in page1 + page2] == list(reversed(ids))


def test_latest_job_for_video_returns_most_recent(db, video):
    crud.create_job(db, video, params())
    newest = crud.create_job(db, video, params(target_lang="ja"))

    assert crud.latest_job_for_video(db, "dQw4w9WgXcQ").id == newest.id


def test_latest_job_for_video_ignores_other_videos(db, video):
    crud.create_job(db, video, params())

    assert crud.latest_job_for_video(db, "someone-else") is None


def test_replace_result_overwrites_previous_tracks_and_cues(db, video):
    job = crud.create_job(db, video, params())
    crud.replace_result(
        db,
        job,
        tracks=[dict(id="wh-en", label="Whisper", lang="en", kind="generated", source="whisper")],
        cues=[dict(index=1, start_ms=0, end_ms=1000, text={"wh-en": "old"})],
    )

    crud.replace_result(
        db,
        job,
        tracks=[dict(id="llm-es", label="LLM", lang="es", kind="generated", source="llm")],
        cues=[dict(index=1, start_ms=0, end_ms=1000, text={"llm-es": "nuevo"})],
    )

    fresh = crud.get_job(db, job.id)
    assert [t.track_id for t in fresh.tracks] == ["llm-es"]
    assert len(fresh.cues) == 1
    assert fresh.cues[0].text == {"llm-es": "nuevo"}


def test_edit_cue_changes_one_track_and_leaves_the_rest(db, video):
    job = crud.create_job(db, video, params())
    crud.replace_result(
        db,
        job,
        tracks=[],
        cues=[dict(index=1, start_ms=0, end_ms=1000, text={"wh-en": "hello", "llm-es": "hola"})],
    )

    cue = crud.edit_cue(db, job.id, 1, track="llm-es", text="buenas")

    assert cue.text == {"wh-en": "hello", "llm-es": "buenas"}
    assert crud.get_job(db, job.id).cues[0].text["llm-es"] == "buenas"


def test_edit_cue_returns_none_for_unknown_index(db, video):
    job = crud.create_job(db, video, params())

    assert crud.edit_cue(db, job.id, 99, track="wh-en", text="x") is None


def test_delete_job_removes_its_cues(db, video):
    job = crud.create_job(db, video, params())
    crud.replace_result(
        db, job, tracks=[], cues=[dict(index=1, start_ms=0, end_ms=1, text={"a": "b"})]
    )

    assert crud.delete_job(db, job.id) is True
    assert crud.get_job(db, job.id) is None
    assert crud.count_cues(db, job.id) == 0


def test_delete_job_returns_false_for_unknown_id(db):
    assert crud.delete_job(db, "nope") is False


def test_set_error_marks_the_job_failed(db, video):
    job = crud.create_job(db, video, params())

    crud.set_error(db, job, code="transcribe", message="CUDA ran out", step="transcribe")

    fresh = crud.get_job(db, job.id)
    assert fresh.status == "failed"
    assert fresh.error_code == "transcribe"
    assert fresh.error_message == "CUDA ran out"
    assert fresh.error_step == "transcribe"


def test_set_progress_records_counts(db, video):
    job = crud.create_job(db, video, params())

    crud.set_progress(db, job, done=12, total=40, eta_ms=9000)

    fresh = crud.get_job(db, job.id)
    assert (fresh.progress_done, fresh.progress_total, fresh.eta_ms) == (12, 40, 9000)


def test_get_settings_returns_defaults_when_nothing_saved(db):
    stored = crud.get_settings(db)

    assert stored.llm.provider == "openrouter"
    assert stored.llm.api_key is None
    assert stored.translation.reasoning_effort == "default"


def test_save_settings_keeps_the_existing_api_key_when_omitted(db):
    crud.save_settings(db, SettingsIn(llm=LLMSettingsIn(api_key="secret")))

    crud.save_settings(db, SettingsIn(llm=LLMSettingsIn(base_url="http://localhost:11434/v1")))

    stored = crud.get_settings(db)
    assert stored.llm.api_key == "secret"
    assert stored.llm.base_url == "http://localhost:11434/v1"


def test_save_settings_replaces_the_api_key_when_given(db):
    crud.save_settings(db, SettingsIn(llm=LLMSettingsIn(api_key="old")))

    crud.save_settings(db, SettingsIn(llm=LLMSettingsIn(api_key="new")))

    assert crud.get_settings(db).llm.api_key == "new"


def test_fail_interrupted_marks_live_jobs_failed(db, video):
    queued = crud.create_job(db, video, params())
    running = crud.create_job(db, video, params())
    crud.set_status(db, running, "running", step="transcribe")
    finished = crud.create_job(db, video, params())
    crud.set_status(db, finished, "done", step="build")

    assert crud.fail_interrupted(db) == 2

    for job in (queued, running):
        db.refresh(job)
        assert job.status == "failed"
        assert job.error_code == "interrupted"
    db.refresh(finished)
    assert finished.status == "done"


def test_a_cue_edit_does_not_touch_a_transcript_from_another_whisper_run(db, video):
    job = crud.create_job(db, video, params())
    crud.replace_result(
        db, job,
        [{"id": "wh-ja", "label": "Whisper", "lang": "ja", "kind": "generated", "source": "whisper"}],
        [{"index": 1, "start_ms": 0, "end_ms": 1000, "text": {"wh-ja": "old"}}],
    )
    # A later run with other settings cached a differently segmented transcript.
    job.transcript = {"key": {}, "lang": "ja", "segments": [[0.0, 2.5, "new", None]]}
    db.commit()

    crud.edit_cue(db, job.id, 1, "wh-ja", "fixed")

    db.refresh(job)
    assert job.transcript["segments"][0][2] == "new"


def test_a_cue_edit_updates_the_matching_transcript_line(db, video):
    job = crud.create_job(db, video, params())
    crud.replace_result(
        db, job,
        [{"id": "wh-ja", "label": "Whisper", "lang": "ja", "kind": "generated", "source": "whisper"}],
        [{"index": 1, "start_ms": 500, "end_ms": 1500, "text": {"wh-ja": "old"}}],
    )
    job.transcript = {"key": {}, "lang": "ja", "segments": [[0.5, 1.5, "old", None]]}
    db.commit()

    crud.edit_cue(db, job.id, 1, "wh-ja", "fixed")

    db.refresh(job)
    assert job.transcript["segments"][0][2] == "fixed"


def _job_with_one_cue(db, video):
    job = crud.create_job(db, video, params())
    crud.replace_result(
        db, job, tracks=[], cues=[dict(index=1, start_ms=0, end_ms=1000, text={"llm-en": "hi"})]
    )
    return job


def test_an_edit_marks_the_job_edited(db, video):
    job = _job_with_one_cue(db, video)
    assert job.edited is False
    crud.edit_cue(db, job.id, 1, track="llm-en", text="Hello")
    assert crud.get_job(db, job.id).edited is True


def test_an_edit_of_an_unknown_cue_leaves_edited_alone(db, video):
    job = _job_with_one_cue(db, video)
    crud.edit_cue(db, job.id, 9, track="llm-en", text="Hello")
    assert crud.get_job(db, job.id).edited is False


def test_a_new_result_clears_edited(db, video):
    job = _job_with_one_cue(db, video)
    crud.edit_cue(db, job.id, 1, track="llm-en", text="Hello")
    crud.replace_result(db, job, tracks=[], cues=[])
    assert crud.get_job(db, job.id).edited is False
