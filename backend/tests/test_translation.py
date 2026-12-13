import asyncio
import json
import re

import pytest

from app.schemas.settings import ModelInfo
from app.services import translation
from app.services.llm import ChatReply, LLMError
from app.services.subtitles import Segment
from app.services.translation import (
    TranslateOptions,
    TranslationError,
    VideoContext,
    accept_correction,
    translate,
)


@pytest.fixture(autouse=True)
def no_retry_wait(monkeypatch):
    monkeypatch.setattr(translation, "RETRY_DELAY_S", 0)


def run(coro):
    return asyncio.run(coro)


def lines(n, text="line"):
    return [Segment(i * 2.0, i * 2.0 + 1.5, f"{text} {i + 1}") for i in range(n)]


def requested(messages):
    """Line numbers the last request asked for."""
    ask = messages[-1]["content"].rsplit("\n", 1)[-1]
    span = re.match(r"Translate lines (\d+) to (\d+)\.", ask)
    if span:
        return list(range(int(span[1]), int(span[2]) + 1))
    return [int(n) for n in re.findall(r"\d+", ask)]


def answer(numbers, extra=None):
    extra = extra or {}
    return json.dumps({str(n): {"tr": f"T{n}", **extra.get(n, {})} for n in numbers})


class FakeClient:
    """Answers each request with handler(messages, numbers, call_index)."""

    def __init__(self, handler=None):
        self.calls = []
        self.handler = handler or (lambda messages, numbers, i: ChatReply(answer(numbers), "stop"))

    async def chat(self, model, messages, **kw):
        numbers = requested(messages)
        self.calls.append({"messages": messages, "numbers": numbers, **kw})
        result = self.handler(messages, numbers, len(self.calls) - 1)
        if isinstance(result, Exception):
            raise result
        return result


CONTEXT = VideoContext(title="Going home", channel="Studio", description="About the trip.",
                       notes="The girl is called Furina.")


def options(**over):
    base = dict(model="m", instructions="Be natural.", temperature=None,
                reasoning_effort=None, fix_source=False)
    return TranslateOptions(**{**base, **over})


def do(client, segments, **kw):
    return run(translate(client, segments, "ja", "en", kw.pop("context", CONTEXT),
                         kw.pop("opts", options()), **kw))


# Prompt


def test_translates_every_line_in_one_request_for_a_short_video():
    client = FakeClient()
    result = do(client, lines(3))
    assert result.texts == ["T1", "T2", "T3"]
    assert result.sources == ["line 1", "line 2", "line 3"]
    assert len(client.calls) == 1


def test_the_prompt_carries_context_timestamps_and_the_rules_after_the_instructions():
    client = FakeClient()
    do(client, lines(40))
    system = client.calls[0]["messages"][0]["content"]
    user = client.calls[0]["messages"][1]["content"]
    assert system == "Be natural."
    assert "Going home" in user and "Studio" in user and "Furina" in user
    assert "31 [1:00] line 31" in user
    assert "from ja into en" in user
    assert user.index("Furina") < user.index("31 [1:00]") < user.index("override")


def test_timestamps_past_an_hour_show_hours():
    client = FakeClient()
    do(client, [Segment(3725.0, 3726.0, "late")])
    assert "1 [1:02:05] late" in client.calls[0]["messages"][1]["content"]


def test_a_long_description_is_cut():
    client = FakeClient()
    do(client, lines(2), context=VideoContext("t", None, "x" * 5000, None))
    assert "x" * 2000 in client.calls[0]["messages"][1]["content"]
    assert "x" * 2001 not in client.calls[0]["messages"][1]["content"]


def test_long_videos_go_in_chunks_that_see_the_previous_translations():
    client = FakeClient()
    result = do(client, lines(170))
    assert [c["numbers"][0] for c in client.calls] == [1, 81, 161]
    assert "T80" in client.calls[1]["messages"][1]["content"]
    assert result.texts[169] == "T170"


def test_options_are_passed_to_the_client():
    client = FakeClient()
    do(client, lines(2), opts=options(temperature=0.2, reasoning_effort="low"))
    assert client.calls[0]["temperature"] == 0.2
    assert client.calls[0]["reasoning_effort"] == "low"


# Output budget


def test_the_budget_leaves_room_for_reasoning():
    client = FakeClient()
    do(client, lines(80), opts=options(reasoning_effort="high"))
    assert client.calls[0]["max_tokens"] == 48000  # 9600 visible at 80 percent reasoning


def test_the_default_effort_uses_the_model_default():
    client = FakeClient()
    model = ModelInfo(id="m", efforts=["low"], default_effort="low")
    do(client, lines(80), model_info=model)
    assert client.calls[0]["max_tokens"] == 12000  # 9600 / 0.8


def test_the_budget_is_clamped_and_the_chunk_shrinks_to_fit():
    client = FakeClient()
    model = ModelInfo(id="m", max_output=4096)
    do(client, lines(80), opts=options(reasoning_effort="none"), model_info=model)
    assert all(c["max_tokens"] <= 4096 for c in client.calls)
    assert len(client.calls[0]["numbers"]) == 34


# Failures


def test_a_rejected_request_fails_at_once_with_the_provider_message():
    client = FakeClient(lambda m, n, i: LLMError("400: bad model", retryable=False))
    with pytest.raises(TranslationError, match="bad model"):
        do(client, lines(3))
    assert len(client.calls) == 1


def test_a_temporary_error_is_retried_once():
    client = FakeClient(lambda m, n, i: LLMError("503", retryable=True) if i == 0
                        else ChatReply(answer(n), "stop"))
    assert do(client, lines(2)).texts == ["T1", "T2"]


@pytest.mark.parametrize("retry_after, expected", [(20.0, 20.0), (600.0, 60.0), (None, 5.0)])
def test_a_retry_waits_as_long_as_the_provider_asks(monkeypatch, retry_after, expected):
    monkeypatch.setattr(translation, "RETRY_DELAY_S", 5.0)
    waits = []

    async def fake_sleep(seconds):
        waits.append(seconds)

    monkeypatch.setattr(translation, "_sleep", fake_sleep)
    client = FakeClient(lambda m, n, i: LLMError("429", retryable=True, retry_after=retry_after)
                        if i == 0 else ChatReply(answer(n), "stop"))
    do(client, lines(2))
    assert waits == [expected]


def test_a_second_temporary_error_fails():
    client = FakeClient(lambda m, n, i: LLMError("503: busy", retryable=True))
    with pytest.raises(TranslationError, match="busy"):
        do(client, lines(2))
    assert len(client.calls) == 2


def test_an_unreadable_reply_is_asked_again():
    client = FakeClient(lambda m, n, i: ChatReply("sorry, no", "stop") if i == 0
                        else ChatReply(answer(n), "stop"))
    assert do(client, lines(2)).texts == ["T1", "T2"]


def test_a_reply_cut_off_with_text_splits_the_chunk():
    def handler(messages, numbers, i):
        if len(numbers) == 80:
            return ChatReply('{"1": {"tr": "T1"}, "2": {"tr', "length")
        return ChatReply(answer(numbers), "stop")

    client = FakeClient(handler)
    result = do(client, lines(80))
    assert [len(c["numbers"]) for c in client.calls] == [80, 40, 40]
    assert result.texts[79] == "T80"


def test_a_reply_cut_off_with_no_text_retries_with_a_bigger_budget_instead_of_splitting():
    client = FakeClient(lambda m, n, i: ChatReply("", "length") if i == 0
                        else ChatReply(answer(n), "stop"))
    do(client, lines(80))
    assert [len(c["numbers"]) for c in client.calls] == [80, 80]
    assert client.calls[1]["max_tokens"] == 2 * client.calls[0]["max_tokens"]


def test_missing_lines_are_asked_for_alone():
    def handler(messages, numbers, i):
        if i == 0:
            return ChatReply(answer([n for n in numbers if n != 2]), "stop")
        return ChatReply(answer(numbers), "stop")

    client = FakeClient(handler)
    assert do(client, lines(3)).texts == ["T1", "T2", "T3"]
    assert client.calls[1]["numbers"] == [2]


def test_lines_still_missing_after_asking_again_fail():
    client = FakeClient(lambda m, n, i: ChatReply(answer([x for x in n if x != 2]), "stop"))
    with pytest.raises(TranslationError, match="2"):
        do(client, lines(3))


def test_an_empty_translation_is_accepted():
    client = FakeClient(lambda m, n, i: ChatReply(json.dumps({"1": {"tr": ""}}), "stop"))
    assert do(client, lines(1)).texts == [""]


def test_cancel_is_checked_before_each_request():
    class Stop(Exception):
        pass

    calls = []

    def check():
        if len(calls) == 1:
            raise Stop
        calls.append(1)

    client = FakeClient()
    with pytest.raises(Stop):
        do(client, lines(170), check_cancel=check)
    assert len(client.calls) == 1


def test_progress_is_reported_per_chunk():
    seen = []
    do(FakeClient(), lines(170), on_progress=lambda done, total: seen.append((done, total)))
    assert seen == [(80, 170), (160, 170), (170, 170)]


# Corrections


def corrected(src_by_line, fix=True, text="機械がある"):
    client = FakeClient(lambda m, n, i: ChatReply(
        answer(n, {k: {"src": v} for k, v in src_by_line.items()}), "stop"))
    segments = [Segment(0, 1, text)]
    return do(client, segments, opts=options(fix_source=fix)).sources[0]


def test_a_plausible_correction_is_used():
    assert corrected({1: "機会がある"}) == "機会がある"


def test_corrections_are_ignored_when_fixing_is_off():
    assert corrected({1: "機会がある"}, fix=False) == "機械がある"


def test_the_rules_ask_for_corrections_only_when_fixing_is_on():
    on, off = FakeClient(), FakeClient()
    do(on, lines(1), opts=options(fix_source=True))
    do(off, lines(1))
    assert '"src"' in on.calls[0]["messages"][1]["content"]
    assert '"src"' not in off.calls[0]["messages"][1]["content"]


@pytest.mark.parametrize("original, src", [
    ("機械がある", "機会がある"),
    ("ホシマチさん", "星街さん"),
    ("so we went to the see", "so we went to the sea"),
    ("see you there", "sea you there"),
    ("機械がある\u3000そうだね", "機会がある\u3000そうだね"),
])
def test_accept_correction_takes_small_fixes(original, src):
    assert accept_correction(original, src)


@pytest.mark.parametrize("original, src", [
    ("機械がある", ""),
    ("機械がある", "機械がある"),
    ("今日は天気がいい", "今日は天気がいいので散歩に行きましょう"),
    ("so we went to the see", "so we went to the sea and then swam for a while"),
    ("I think we should go now", "I believe we ought to leave now"),
    ("機械がある", "there is a machine"),
    ("Minecraftやろう", "マイクラやろう"),
    ("そうです", "違います"),
    ("はい", "いいえ"),
    ("OK", "No"),
    ("thank you", "screw off"),
    ("そうですね\u3000わかりました", "違います\u3000帰ってください"),
])
def test_accept_correction_rejects_rewrites(original, src):
    assert not accept_correction(original, src)
