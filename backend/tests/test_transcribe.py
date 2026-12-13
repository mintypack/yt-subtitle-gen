import pytest

from app.services.transcription import resegment


def word(text, start, end, speaker=None):
    w = {"word": text, "start": start, "end": end}
    if speaker is not None:
        w["speaker"] = speaker
    return w


def seg(words, text="", start=0.0, end=0.0):
    return {"words": words, "text": text, "start": start, "end": end}


def test_splits_on_silence_gap():
    words = [word("Hello", 0.0, 0.4), word("there", 0.4, 0.8), word("friend", 2.0, 2.4)]
    cues = resegment([seg(words)], "en", max_gap=0.7)
    assert [c.text for c in cues] == ["Hello there", "friend"]
    assert (cues[0].start, cues[0].end) == (0.0, 0.8)
    assert (cues[1].start, cues[1].end) == (2.0, 2.4)


def test_splits_after_sentence_punctuation():
    words = [word("Hello.", 0.0, 0.4), word("World", 0.5, 0.9)]
    cues = resegment([seg(words)], "en")
    assert [c.text for c in cues] == ["Hello.", "World"]


def test_splits_after_cjk_sentence_punctuation_before_closing_quote():
    words = [word("そうです。」", 0.0, 0.4), word("次です", 0.5, 0.9)]
    cues = resegment([seg(words)], "ja")
    assert [c.text for c in cues] == ["そうです。」", "次です"]


def test_splits_after_chinese_sentence_punctuation_before_closing_quote():
    words = [word("真的吗？”", 0.0, 0.4), word("下一个", 0.5, 0.9)]
    cues = resegment([seg(words)], "zh")
    assert [c.text for c in cues] == ["真的吗？”", "下一个"]


def test_spaceless_language_joins_without_spaces():
    words = [word("よし", 0.0, 0.3), word("始める", 0.3, 0.7)]
    cues = resegment([seg(words)], "ja")
    assert [c.text for c in cues] == ["よし始める"]


def test_character_cap_forces_break():
    words = [word("あ", i * 0.1, i * 0.1 + 0.05) for i in range(8)]
    cues = resegment([seg(words)], "ja", max_chars=5)
    assert len(cues) == 2
    assert len(cues[0].text) == 5
    assert len(cues[1].text) == 3


def test_speaker_change_forces_break():
    words = [
        word("Hi", 0.0, 0.3, "SPEAKER_00"),
        word("there", 0.3, 0.6, "SPEAKER_00"),
        word("Hello", 0.6, 0.9, "SPEAKER_01"),
    ]
    cues = resegment([seg(words)], "en")
    assert [(c.text, c.speaker) for c in cues] == [
        ("Hi there", "SPEAKER_00"),
        ("Hello", "SPEAKER_01"),
    ]


def test_segment_without_words_passes_through_whole():
    segments = [
        seg([word("split", 0.0, 0.3), word("me.", 0.3, 0.6)]),
        {"text": "no word timing here", "start": 1.0, "end": 2.0},
    ]
    cues = resegment(segments, "en")
    assert cues[-1].text == "no word timing here"
    assert (cues[-1].start, cues[-1].end) == (1.0, 2.0)


# Step reporting


def _stub_whisperx(monkeypatch, calls, boom):
    """Stand in for whisperx so transcribe stops at the first audio load."""
    import sys
    import types

    module = types.ModuleType("whisperx")

    def load_audio(path):
        calls.append("load_audio")
        raise boom

    module.load_audio = load_audio
    monkeypatch.setitem(sys.modules, "whisperx", module)


def test_transcribe_reports_the_isolate_step_before_running_demucs(tmp_path, monkeypatch):
    from app.services import separate, transcription

    class Boom(Exception):
        pass

    calls = []
    _stub_whisperx(monkeypatch, calls, Boom)

    def fake_demucs(path, device="cuda"):
        calls.append("demucs")
        out = tmp_path / "vocals.wav"
        out.write_bytes(b"")
        return out

    monkeypatch.setattr(separate, "isolate_vocals", fake_demucs)
    audio = tmp_path / "in.m4a"
    audio.write_bytes(b"")

    with pytest.raises(Boom):
        transcription.transcribe(
            audio,
            device="cpu",
            isolate_vocals=True,
            on_step=lambda name: calls.append("step:" + name),
        )

    assert calls == ["step:isolate", "demucs", "load_audio"]


def test_transcribe_skips_the_isolate_step_when_demucs_is_off(tmp_path, monkeypatch):
    from app.services import transcription

    class Boom(Exception):
        pass

    calls = []
    _stub_whisperx(monkeypatch, calls, Boom)
    audio = tmp_path / "in.m4a"
    audio.write_bytes(b"")

    with pytest.raises(Boom):
        transcription.transcribe(
            audio,
            device="cpu",
            isolate_vocals=False,
            on_step=lambda name: calls.append("step:" + name),
        )

    assert calls == ["load_audio"]


# Stretched words and cue limits

import numpy as np

from app.services.transcription import tighten_words

RATE = 16000


def audio_with_burst(total_s, burst_start, burst_end):
    audio = np.zeros(int(total_s * RATE), dtype=np.float32)
    t = np.arange(int((burst_end - burst_start) * RATE)) / RATE
    audio[int(burst_start * RATE):int(burst_start * RATE) + len(t)] = 0.5 * np.sin(2 * np.pi * 300 * t)
    return audio


def only_word(segments):
    return segments[0]["words"][0]


def test_a_stretched_word_moves_to_its_sound_at_the_start_of_its_span():
    audio = audio_with_burst(30, 10.2, 10.8)
    out = only_word(tighten_words([seg([word("帰", 10.0, 25.0)])], audio, max_word_s=1.0))
    assert 10.0 <= out["start"] <= 10.2
    assert 10.8 <= out["end"] <= 11.0


def test_a_stretched_word_moves_to_its_sound_at_the_end_of_its_span():
    audio = audio_with_burst(30, 24.0, 24.6)
    out = only_word(tighten_words([seg([word("帰", 10.0, 25.0)])], audio, max_word_s=1.0))
    assert 23.6 <= out["start"] <= 24.0
    assert 24.6 <= out["end"] <= 25.0


def test_words_within_the_cap_are_unchanged():
    audio = audio_with_burst(5, 1.0, 1.5)
    segments = [seg([word("a", 1.0, 1.5)])]
    assert tighten_words(segments, audio, max_word_s=1.0) == segments


def test_words_without_timing_are_unchanged():
    audio = audio_with_burst(5, 1.0, 1.5)
    segments = [seg([{"word": "a"}])]
    assert tighten_words(segments, audio, max_word_s=1.0) == segments


def test_tighten_words_does_not_mutate_its_input():
    audio = audio_with_burst(30, 10.2, 10.8)
    segments = [seg([word("帰", 10.0, 25.0)])]
    tighten_words(segments, audio, max_word_s=1.0)
    assert segments[0]["words"][0]["end"] == 25.0


def test_a_word_at_the_start_of_the_audio_is_capped():
    audio = audio_with_burst(20, 0.1, 0.5)
    out = only_word(tighten_words([seg([word("a", 0.0, 20.0)])], audio, max_word_s=1.0))
    assert out["start"] >= 0.0
    assert out["end"] <= 1.1


def test_a_word_running_past_the_audio_is_capped():
    audio = audio_with_burst(10, 9.5, 9.9)
    out = only_word(tighten_words([seg([word("a", 5.0, 12.0)])], audio, max_word_s=1.0))
    assert out["end"] - out["start"] <= 1.0 + 1e-6
    assert out["start"] >= 8.9


def test_max_dur_counts_the_next_word():
    words = [word("a", 0.0, 2.0), word("b", 2.0, 4.0), word("c", 4.0, 5.9), word("d", 5.9, 6.4)]
    cues = resegment([seg(words)], "en", max_dur=6.0)
    assert len(cues) == 2
    assert all(c.end - c.start <= 6.0 for c in cues)


def test_cues_do_not_overlap():
    words = [word("a.", 0.0, 2.0), word("b", 1.5, 3.0)]
    cues = resegment([seg(words)], "en")
    assert len(cues) == 2
    assert cues[0].end <= cues[1].start
