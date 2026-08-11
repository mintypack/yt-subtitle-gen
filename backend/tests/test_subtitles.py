import pytest

from app.services.subtitles import (
    Segment,
    format_timestamp,
    render,
    to_srt,
    to_txt,
    to_vtt,
)


def test_format_timestamp():
    assert format_timestamp(0) == "00:00:00,000"
    assert format_timestamp(1.5) == "00:00:01,500"
    assert format_timestamp(3661.234) == "01:01:01,234"
    assert format_timestamp(-2) == "00:00:00,000"


def test_to_srt_renders_indexed_blocks_with_blank_line_separator():
    segments = [Segment(0.0, 1.5, " Hello"), Segment(1.5, 3.0, "World ")]
    expected = (
        "1\n00:00:00,000 --> 00:00:01,500\nHello\n"
        "\n"
        "2\n00:00:01,500 --> 00:00:03,000\nWorld\n"
    )
    assert to_srt(segments) == expected


def test_to_srt_empty():
    assert to_srt([]) == ""


def test_to_vtt_starts_with_the_webvtt_header():
    out = to_vtt([Segment(0.0, 1.0, "Hello")])
    assert out.startswith("WEBVTT\n\n")


def test_to_vtt_uses_a_dot_before_the_milliseconds():
    out = to_vtt([Segment(1.0, 4.5, "Hello")])
    assert "00:00:01.000 --> 00:00:04.500" in out


def test_to_vtt_prefixes_the_speaker():
    out = to_vtt([Segment(0.0, 1.0, "Hi", speaker="SPEAKER_00")])
    assert "[Speaker 1] Hi" in out


def test_to_txt_drops_timings_and_keeps_one_line_per_cue():
    out = to_txt([Segment(0.0, 1.0, "Hello"), Segment(1.0, 2.0, "there")])
    assert out == "Hello\nthere\n"


def test_to_txt_prefixes_the_speaker():
    out = to_txt([Segment(0.0, 1.0, "Hi", speaker="SPEAKER_01")])
    assert out == "[Speaker 2] Hi\n"


def test_render_picks_the_format_by_name():
    segs = [Segment(0.0, 1.0, "Hello")]
    assert render(segs, "srt") == to_srt(segs)
    assert render(segs, "vtt") == to_vtt(segs)
    assert render(segs, "txt") == to_txt(segs)


def test_render_rejects_an_unknown_format():
    with pytest.raises(ValueError):
        render([Segment(0.0, 1.0, "Hello")], "ass")
