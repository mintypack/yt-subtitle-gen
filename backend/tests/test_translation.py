import asyncio
import json

import pytest

from app.services import translation


def run(coro):
    return asyncio.run(coro)


class FakeLLM:
    """Stands in for LLMClient. Replies by running reply(texts) on each batch."""

    def __init__(self, reply):
        self.reply = reply
        self.calls = []

    async def chat(self, model, messages, temperature=0.3):
        self.calls.append(messages)
        payload = json.loads(messages[-1]["content"].split("\n\n", 1)[-1])
        return self.reply(payload)


def echo_upper(payload):
    return json.dumps({item["i"]: item["t"].upper() for item in payload})


# Batching


def test_batches_split_on_the_batch_size():
    assert translation._batches(["a", "b", "c", "d", "e"], 2) == [
        [(0, "a"), (1, "b")],
        [(2, "c"), (3, "d")],
        [(4, "e")],
    ]


def test_batches_of_an_empty_list_is_empty():
    assert translation._batches([], 10) == []


def test_batch_size_below_one_is_treated_as_one():
    assert translation._batches(["a", "b"], 0) == [[(0, "a")], [(1, "b")]]


# Response parsing


def test_parse_reply_reads_a_plain_json_object():
    assert translation._parse_reply('{"0": "hola", "1": "adios"}', [0, 1]) == {0: "hola", 1: "adios"}


def test_parse_reply_strips_a_markdown_code_fence():
    raw = '```json\n{"0": "hola"}\n```'
    assert translation._parse_reply(raw, [0]) == {0: "hola"}


def test_parse_reply_ignores_indices_that_were_not_asked_for():
    assert translation._parse_reply('{"0": "hola", "9": "extra"}', [0]) == {0: "hola"}


def test_parse_reply_returns_nothing_for_malformed_json():
    assert translation._parse_reply("sorry, I cannot do that", [0]) == {}


def test_parse_reply_coerces_non_string_values():
    assert translation._parse_reply('{"0": 42}', [0]) == {0: "42"}


# Translation


def test_translate_returns_one_line_per_input():
    llm = FakeLLM(echo_upper)

    out = run(translation.translate(llm, "m", ["one", "two", "three"], target_lang="es"))

    assert out == ["ONE", "TWO", "THREE"]


def test_translate_keeps_the_source_line_when_the_model_skips_it():
    llm = FakeLLM(lambda payload: json.dumps({payload[0]["i"]: "hola"}))

    out = run(translation.translate(llm, "m", ["one", "two"], target_lang="es", batch_size=2))

    assert out == ["hola", "two"]


def test_translate_keeps_the_source_line_when_the_reply_is_unusable():
    llm = FakeLLM(lambda payload: "the model refused")

    out = run(translation.translate(llm, "m", ["one", "two"], target_lang="es"))

    assert out == ["one", "two"]


def test_translate_sends_one_request_per_batch():
    llm = FakeLLM(echo_upper)

    run(translation.translate(llm, "m", list("abcde"), target_lang="es", batch_size=2))

    assert len(llm.calls) == 3


def test_translate_reports_progress_as_batches_finish():
    llm = FakeLLM(echo_upper)
    seen = []

    run(translation.translate(llm, "m", list("abcde"), target_lang="es", batch_size=2,
                              on_progress=lambda done, total: seen.append((done, total))))

    assert seen == [(2, 5), (4, 5), (5, 5)]


def test_translate_names_the_target_language_in_the_prompt():
    llm = FakeLLM(echo_upper)

    run(translation.translate(llm, "m", ["one"], target_lang="ja"))

    assert "ja" in llm.calls[0][0]["content"]


def test_translate_of_nothing_calls_no_model():
    llm = FakeLLM(echo_upper)

    assert run(translation.translate(llm, "m", [], target_lang="es")) == []
    assert llm.calls == []


# Proofread and review passes


def test_proofread_returns_one_line_per_input():
    llm = FakeLLM(echo_upper)

    out = run(translation.proofread(llm, "m", ["helo wrld"], language="en"))

    assert out == ["HELO WRLD"]


def test_review_pairs_each_draft_with_its_source():
    seen = {}

    def reply(payload):
        seen["payload"] = payload
        return json.dumps({item["i"]: "mejor" for item in payload})

    out = run(translation.review(llm := FakeLLM(reply), "m", ["hello"], ["hola"], target_lang="es"))

    assert out == ["mejor"]
    assert seen["payload"][0]["s"] == "hello"
    assert seen["payload"][0]["t"] == "hola"
    assert llm.calls


def test_review_requires_matching_list_lengths():
    with pytest.raises(ValueError):
        run(translation.review(FakeLLM(echo_upper), "m", ["a", "b"], ["x"], target_lang="es"))
