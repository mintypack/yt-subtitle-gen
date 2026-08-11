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
