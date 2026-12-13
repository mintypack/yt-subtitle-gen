from pathlib import Path

import pytest

from app.services import youtube


def fmt(**over):
    base = dict(format_id="140", acodec="mp4a.40.2", vcodec="none", language="en",
                language_preference=-1, format_note="medium", abr=129.5, ext="m4a")
    base.update(over)
    return base


def caption(url="https://youtube.com/api/timedtext?v=x", ext="json3", name="English"):
    return {"ext": ext, "name": name, "url": url}


# Audio streams


def test_parse_audio_streams_ignores_video_formats():
    info = {"language": "en", "formats": [fmt(), fmt(format_id="137", acodec="none", vcodec="avc1")]}

    streams = youtube._parse_audio_streams(info)

    assert len(streams) == 1
    assert streams[0].lang == "en"


def test_parse_audio_streams_keeps_one_entry_per_language():
    info = {"language": "en", "formats": [fmt(format_id="139"), fmt(format_id="140"), fmt(format_id="251")]}

    streams = youtube._parse_audio_streams(info)

    assert [s.lang for s in streams] == ["en"]


def test_parse_audio_streams_flags_the_original_track():
    info = {
        "language": "en",
        "formats": [
            fmt(language="es", format_note="Spanish - dubbed"),
            fmt(language="en", language_preference=10, format_note="English original (default)"),
        ],
    }

    streams = youtube._parse_audio_streams(info)
    by_lang = {s.lang: s for s in streams}

    assert by_lang["en"].original is True
    assert by_lang["en"].id == "en-orig"
    assert by_lang["es"].original is False
    assert by_lang["es"].id == "es-dub"


def test_parse_audio_streams_falls_back_to_the_video_language():
    # Single-language videos carry no original marker at all.
    info = {"language": "en", "formats": [fmt(language_preference=-1, format_note="medium")]}

    streams = youtube._parse_audio_streams(info)

    assert streams[0].original is True
    assert streams[0].id == "en-orig"


def test_parse_audio_streams_marks_the_first_track_when_the_language_is_unknown():
    info = {"language": None, "formats": [fmt(language=None)]}

    streams = youtube._parse_audio_streams(info)

    assert streams[0].original is True


def test_parse_audio_streams_handles_a_video_with_no_audio_formats():
    assert youtube._parse_audio_streams({"language": "en", "formats": []}) == []


# Caption tracks


def test_parse_caption_tracks_labels_manual_and_auto():
    info = {
        "subtitles": {"en": [caption()]},
        "automatic_captions": {"fr": [caption(url="https://x/timedtext?v=1")]},
    }

    tracks = youtube._parse_caption_tracks(info)

    assert {(t.lang, t.kind) for t in tracks} == {("en", "manual"), ("fr", "auto")}


def test_parse_caption_tracks_drops_auto_translated_entries():
    # YouTube advertises every language as an auto translation of the real ASR
    # track. Those carry tlang in the url and are not worth listing.
    info = {
        "subtitles": {},
        "automatic_captions": {
            "en": [caption(url="https://x/timedtext?v=1")],
            "de": [caption(url="https://x/timedtext?v=1&tlang=de")],
            "ja": [caption(url="https://x/timedtext?v=1&tlang=ja")],
        },
    }

    tracks = youtube._parse_caption_tracks(info)

    assert [t.lang for t in tracks] == ["en"]


def test_parse_caption_tracks_skips_live_chat():
    info = {"subtitles": {"live_chat": [caption(ext="json")], "en": [caption()]}, "automatic_captions": {}}

    tracks = youtube._parse_caption_tracks(info)

    assert [t.lang for t in tracks] == ["en"]


def test_parse_caption_tracks_normalises_the_orig_suffix():
    info = {"subtitles": {}, "automatic_captions": {"en-orig": [caption()], "en": [caption()]}}

    tracks = youtube._parse_caption_tracks(info)

    assert [t.lang for t in tracks] == ["en"]


def test_parse_caption_tracks_prefers_manual_over_auto_for_one_language():
    info = {"subtitles": {"en": [caption()]}, "automatic_captions": {"en": [caption()]}}

    tracks = youtube._parse_caption_tracks(info)

    assert [(t.lang, t.kind) for t in tracks] == [("en", "manual")]


# URL handling and errors


@pytest.mark.parametrize(
    "url",
    [
        "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        "https://youtu.be/dQw4w9WgXcQ",
        "https://www.youtube.com/shorts/dQw4w9WgXcQ",
        "https://m.youtube.com/watch?v=dQw4w9WgXcQ&t=10s",
    ],
)
def test_video_id_from_url_reads_the_supported_shapes(url):
    assert youtube.video_id_from_url(url) == "dQw4w9WgXcQ"


@pytest.mark.parametrize("url", ["not a url", "https://vimeo.com/12345", "https://youtube.com/", ""])
def test_video_id_from_url_returns_none_for_other_links(url):
    assert youtube.video_id_from_url(url) is None


def test_inspect_rejects_a_non_youtube_url_without_calling_the_network(monkeypatch):
    def boom(url):
        raise AssertionError("should not reach yt-dlp")

    monkeypatch.setattr(youtube, "_extract_info", boom)

    with pytest.raises(youtube.InvalidURLError):
        youtube.inspect("https://vimeo.com/12345")


@pytest.mark.parametrize(
    "message",
    [
        "ERROR: [youtube] abc: Private video. Sign in if you've been granted access",
        "ERROR: [youtube] abc: Video unavailable",
        "ERROR: [youtube] abc: This video has been removed by the uploader",
        "Sign in to confirm your age",
    ],
)
def test_unavailable_messages_map_to_video_unavailable(message):
    assert youtube._error_for(message) is youtube.VideoUnavailableError


@pytest.mark.parametrize(
    "message",
    ["ERROR: Unsupported URL: https://example.com/x", "is not a valid URL"],
)
def test_unsupported_messages_map_to_invalid_url(message):
    assert youtube._error_for(message) is youtube.InvalidURLError


@pytest.mark.parametrize(
    "message",
    [
        "ERROR: unable to download video data: HTTP Error 403: Forbidden",
        "ERROR: [youtube] abc: Requested format is not available",
        "something yt-dlp has never said before",
    ],
)
def test_unrecognised_messages_map_to_download_failed(message):
    """An unreadable video is not a private one, so it must not claim to be."""
    assert youtube._error_for(message) is youtube.DownloadFailedError


def test_inspect_builds_metadata_from_the_extractor(monkeypatch):
    monkeypatch.setattr(
        youtube,
        "_extract_info",
        lambda url: {
            "id": "dQw4w9WgXcQ",
            "title": "Never Gonna Give You Up",
            "channel": "Rick Astley",
            "channel_follower_count": 4_000_000,
            "view_count": 1_600_000_000,
            "upload_date": "20091025",
            "duration": 213,
            "thumbnail": "https://img/x.jpg",
            "language": "en",
            "description": "The official video.",
            "formats": [fmt()],
            "subtitles": {"en": [caption()]},
            "automatic_captions": {},
        },
    )

    meta = youtube.inspect("https://www.youtube.com/watch?v=dQw4w9WgXcQ")

    assert meta.description == "The official video."

    assert meta.video_id == "dQw4w9WgXcQ"
    assert meta.duration_ms == 213_000
    assert meta.uploaded_at.isoformat() == "2009-10-25"
    assert [s.id for s in meta.audio_streams] == ["en-orig"]
    assert [t.lang for t in meta.caption_tracks] == ["en"]
    assert meta.cached_job is None


def test_inspect_survives_a_video_with_no_duration(monkeypatch):
    monkeypatch.setattr(
        youtube,
        "_extract_info",
        lambda url: {"id": "x" * 11, "title": "Live now", "duration": None, "formats": []},
    )

    meta = youtube.inspect("https://www.youtube.com/watch?v=" + "x" * 11)

    assert meta.duration_ms is None


# Existing caption parsing


def test_parse_json3_turns_events_into_segments():
    payload = {
        "events": [
            {"tStartMs": 1000, "dDurationMs": 2000, "segs": [{"utf8": "Hello "}, {"utf8": "there"}]},
            {"tStartMs": 4000, "dDurationMs": 1000, "segs": [{"utf8": "friend"}]},
        ]
    }

    segs = youtube._parse_json3(payload)

    assert [(s.start, s.end, s.text) for s in segs] == [
        (1.0, 3.0, "Hello there"),
        (4.0, 5.0, "friend"),
    ]


def test_parse_json3_skips_empty_and_newline_only_events():
    payload = {
        "events": [
            {"tStartMs": 0, "dDurationMs": 1000, "segs": [{"utf8": "\n"}]},
            {"tStartMs": 1000, "dDurationMs": 1000},
            {"tStartMs": 2000, "dDurationMs": 1000, "segs": [{"utf8": "real"}]},
        ]
    }

    segs = youtube._parse_json3(payload)

    assert [s.text for s in segs] == ["real"]


def test_audio_format_selector_targets_the_chosen_language():
    assert youtube._audio_format_selector("es-dub").startswith("bestaudio[language^=es]")


def test_audio_format_selector_falls_back_when_no_stream_is_chosen():
    assert youtube._audio_format_selector(None) == "bestaudio/best"


# Reading the language back out of a stream id


@pytest.mark.parametrize("stream_id, lang", [("ja-orig", "ja"), ("pt-BR-dub", "pt-BR")])
def test_lang_from_stream_id_reads_the_language(stream_id, lang):
    assert youtube.lang_from_stream_id(stream_id) == lang


@pytest.mark.parametrize("stream_id", [None, "", "und-orig", "orig"])
def test_lang_from_stream_id_returns_none_when_the_language_is_unknown(stream_id):
    assert youtube.lang_from_stream_id(stream_id) is None


# Audio cache


def test_audio_cache_path_keys_on_the_stream(tmp_path):
    en = youtube.audio_cache_path(tmp_path, "mT86JXY6oEw", "en-US-orig")
    ja = youtube.audio_cache_path(tmp_path, "mT86JXY6oEw", "ja-dub")

    assert en != ja
    assert en.name == "mT86JXY6oEw.en-US-orig.m4a"
    assert ja.name == "mT86JXY6oEw.ja-dub.m4a"


def test_audio_cache_path_names_the_default_stream_best(tmp_path):
    path = youtube.audio_cache_path(tmp_path, "mT86JXY6oEw", None)

    assert path.name == "mT86JXY6oEw.best.m4a"


def test_audio_cache_path_keeps_the_stream_id_inside_one_filename(tmp_path):
    path = youtube.audio_cache_path(tmp_path, "mT86JXY6oEw", "../../etc/passwd")

    assert path.parent == tmp_path
    assert "/" not in path.name


def test_download_audio_reuses_a_cached_file(tmp_path, monkeypatch):
    import yt_dlp

    def explode(*args, **kwargs):
        raise AssertionError("yt-dlp must not run on a cache hit")

    monkeypatch.setattr(yt_dlp, "YoutubeDL", explode)
    cached = youtube.audio_cache_path(tmp_path, "dQw4w9WgXcQ", "en-orig")
    cached.write_bytes(b"audio")

    got = youtube.download_audio(
        "https://www.youtube.com/watch?v=dQw4w9WgXcQ", tmp_path, "en-orig"
    )

    assert got == cached


def test_download_audio_redownloads_an_empty_cached_file(tmp_path, monkeypatch):
    import yt_dlp

    class Sentinel(Exception):
        pass

    def explode(*args, **kwargs):
        raise Sentinel

    monkeypatch.setattr(yt_dlp, "YoutubeDL", explode)
    youtube.audio_cache_path(tmp_path, "dQw4w9WgXcQ", "en-orig").write_bytes(b"")

    with pytest.raises(Sentinel):
        youtube.download_audio(
            "https://www.youtube.com/watch?v=dQw4w9WgXcQ", tmp_path, "en-orig"
        )


# Downloads land whole, one at a time


class FakeYDL:
    """A yt-dlp stand-in that writes the file its outtmpl names, slowly."""

    calls = 0
    seen_opts: list[dict] = []
    check = None

    def __init__(self, opts):
        self.opts = opts
        FakeYDL.seen_opts.append(opts)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def extract_info(self, url, download=True):
        import time
        from pathlib import Path

        FakeYDL.calls += 1
        if FakeYDL.check:
            FakeYDL.check()
        time.sleep(0.1)
        ext = "m4a" if "postprocessors" in self.opts else "mp4"
        out = Path(self.opts["outtmpl"].replace("%(id)s", "dQw4w9WgXcQ").replace("%(ext)s", ext))
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(b"media")
        return {"id": "dQw4w9WgXcQ"}


@pytest.fixture
def fake_ydl(monkeypatch):
    import yt_dlp

    FakeYDL.calls = 0
    FakeYDL.seen_opts = []
    FakeYDL.check = None
    monkeypatch.setattr(yt_dlp, "YoutubeDL", FakeYDL)
    return FakeYDL


URL = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"


def test_concurrent_audio_downloads_run_yt_dlp_once(tmp_path, fake_ydl):
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(2) as pool:
        got = list(pool.map(lambda _: youtube.download_audio(URL, tmp_path, None), range(2)))

    assert fake_ydl.calls == 1
    assert got[0] == got[1] == youtube.audio_cache_path(tmp_path, "dQw4w9WgXcQ", None)
    assert got[0].read_bytes() == b"media"


def test_a_download_in_progress_is_not_in_the_cache(tmp_path, fake_ydl):
    final = youtube.audio_cache_path(tmp_path, "dQw4w9WgXcQ", None)
    seen = []
    fake_ydl.check = lambda: seen.append(final.exists())

    youtube.download_audio(URL, tmp_path, None)

    assert seen == [False]
    # yt-dlp converts in place, so it must write somewhere other than the cache.
    assert Path(fake_ydl.seen_opts[0]["outtmpl"]).parent != tmp_path
    assert final.exists()
    assert [p.name for p in tmp_path.iterdir()] == [final.name]


def test_download_video_asks_for_a_browser_safe_codec_under_the_height(tmp_path, fake_ydl):
    got = youtube.download_video(URL, tmp_path, 480)

    opts = fake_ydl.seen_opts[0]
    assert opts["format"] == (
        "bestvideo[height<=480][vcodec^=avc1]/bestvideo[height<=480][vcodec^=vp09]"
        "/bestvideo[height<=480][vcodec^=vp9]"
    )
    assert opts["outtmpl"].endswith("%(id)s.480p.%(ext)s")
    assert got == tmp_path / "dQw4w9WgXcQ.480p.mp4"
    assert [p.name for p in tmp_path.iterdir()] == [got.name]


def test_download_video_reuses_a_file_on_disk(tmp_path, fake_ydl):
    (tmp_path / "dQw4w9WgXcQ.720p.mp4").write_bytes(b"x")

    assert youtube.download_video(URL, tmp_path, 480) == tmp_path / "dQw4w9WgXcQ.720p.mp4"
    assert fake_ydl.calls == 0


def test_video_cache_path_ignores_partial_and_empty_files(tmp_path):
    (tmp_path / "abc.720p.mp4.part").write_bytes(b"x")
    (tmp_path / "abc.480p.mp4").write_bytes(b"")
    assert youtube.video_cache_path(tmp_path, "abc") is None


def test_video_cache_path_prefers_the_highest_resolution(tmp_path):
    (tmp_path / "abc.480p.mp4").write_bytes(b"x")
    (tmp_path / "abc.1080p.webm").write_bytes(b"x")
    assert youtube.video_cache_path(tmp_path, "abc") == tmp_path / "abc.1080p.webm"
