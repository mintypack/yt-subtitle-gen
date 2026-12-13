import asyncio
import json

import httpx
import pytest

from app.services.llm import OPENROUTER_EFFORTS, LLMClient, LLMError


def client_with(handler, provider="openrouter", api_key="k", base_url="https://api.test/v1"):
    """Build a client whose requests are answered by handler instead of the network."""
    transport = httpx.MockTransport(handler)
    return LLMClient(provider=provider, base_url=base_url, api_key=api_key, transport=transport)


def chat_reply(content):
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})


def run(coro):
    return asyncio.run(coro)


def test_chat_returns_the_assistant_message():
    def handler(request):
        return chat_reply("hola")

    reply = run(client_with(handler).chat("some/model", [{"role": "user", "content": "hi"}]))
    assert reply.text == "hola"


def test_chat_posts_to_the_chat_completions_path():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        return chat_reply("ok")

    run(client_with(handler).chat("m", [{"role": "user", "content": "hi"}]))

    assert seen["url"] == "https://api.test/v1/chat/completions"


def test_chat_sends_the_model_and_a_given_temperature():
    seen = {}

    def handler(request):
        seen["body"] = json.loads(request.content)
        return chat_reply("ok")

    run(client_with(handler).chat("anthropic/claude-sonnet-4", [{"role": "user", "content": "hi"}],
                                  temperature=0.7))

    assert seen["body"]["model"] == "anthropic/claude-sonnet-4"
    assert seen["body"]["temperature"] == 0.7


def test_chat_authorises_with_the_api_key():
    seen = {}

    def handler(request):
        seen["auth"] = request.headers.get("authorization")
        return chat_reply("ok")

    run(client_with(handler).chat("m", [{"role": "user", "content": "hi"}]))

    assert seen["auth"] == "Bearer k"


def test_chat_sends_no_auth_header_for_a_local_provider():
    seen = {}

    def handler(request):
        seen["auth"] = request.headers.get("authorization")
        return chat_reply("ok")

    run(client_with(handler, provider="ollama", api_key=None).chat("m", [{"role": "user", "content": "hi"}]))

    assert seen["auth"] is None


def test_chat_sends_the_openrouter_app_attribution():
    seen = {}

    def handler(request):
        seen["referer"] = request.headers.get("http-referer")
        seen["title"] = request.headers.get("x-openrouter-title")
        return chat_reply("ok")

    run(client_with(handler).chat("m", [{"role": "user", "content": "hi"}]))

    assert seen["referer"] == "https://github.com/mintypack/yt-subtitle-gen"
    assert seen["title"] == "yt-subtitle-gen"


def test_list_models_sends_the_openrouter_app_attribution():
    seen = {}

    def handler(request):
        seen["referer"] = request.headers.get("http-referer")
        return httpx.Response(200, json={"data": [{"id": "a/b"}]})

    run(client_with(handler).list_models())

    assert seen["referer"] == "https://github.com/mintypack/yt-subtitle-gen"


def test_chat_sends_no_attribution_for_a_local_provider():
    seen = {}

    def handler(request):
        seen["referer"] = request.headers.get("http-referer")
        seen["title"] = request.headers.get("x-openrouter-title")
        return chat_reply("ok")

    run(client_with(handler, provider="ollama", api_key=None).chat("m", [{"role": "user", "content": "hi"}]))

    assert seen["referer"] is None
    assert seen["title"] is None


def test_chat_raises_on_an_error_status():
    def handler(request):
        return httpx.Response(401, json={"error": {"message": "No auth credentials found"}})

    with pytest.raises(LLMError) as exc:
        run(client_with(handler).chat("m", [{"role": "user", "content": "hi"}]))

    assert "No auth credentials found" in str(exc.value)


def test_chat_raises_when_the_reply_has_no_choices():
    def handler(request):
        return httpx.Response(200, json={"choices": []})

    with pytest.raises(LLMError):
        run(client_with(handler).chat("m", [{"role": "user", "content": "hi"}]))


def test_chat_raises_when_the_provider_is_unreachable():
    def handler(request):
        raise httpx.ConnectError("nope", request=request)

    with pytest.raises(LLMError):
        run(client_with(handler).chat("m", [{"role": "user", "content": "hi"}]))


def test_list_models_maps_the_provider_catalogue():
    def handler(request):
        assert str(request.url) == "https://api.test/v1/models"
        return httpx.Response(200, json={"data": [{"id": "a/b", "name": "A B"}, {"id": "c/d"}]})

    models = run(client_with(handler).list_models())

    assert [(m.id, m.name) for m in models] == [("a/b", "A B"), ("c/d", None)]


def test_test_connection_reports_success():
    def handler(request):
        return httpx.Response(200, json={"data": [{"id": "a/b"}]})

    result = run(client_with(handler).test_connection())

    assert result.ok is True


def test_test_connection_reports_the_failure_message():
    def handler(request):
        return httpx.Response(401, json={"error": {"message": "bad key"}})

    result = run(client_with(handler).test_connection())

    assert result.ok is False
    assert "bad key" in result.message


HI = [{"role": "user", "content": "hi"}]


def capture(seen):
    def handler(request):
        seen["body"] = json.loads(request.content)
        return chat_reply("ok")

    return handler


def test_chat_leaves_out_options_that_were_not_given():
    seen = {}
    run(client_with(capture(seen)).chat("m", HI))
    assert not {"temperature", "reasoning", "max_tokens", "provider"} & set(seen["body"])


def test_chat_sends_reasoning_effort_and_requires_support_for_it():
    seen = {}
    run(client_with(capture(seen)).chat("m", HI, reasoning_effort="high", max_tokens=900))
    assert seen["body"]["reasoning"] == {"effort": "high"}
    assert seen["body"]["provider"] == {"require_parameters": True}
    assert seen["body"]["max_tokens"] == 900


def test_chat_sends_no_reasoning_to_a_local_provider():
    seen = {}
    run(client_with(capture(seen), provider="ollama", api_key=None).chat("m", HI, reasoning_effort="high"))
    assert "reasoning" not in seen["body"]
    assert "provider" not in seen["body"]


def test_chat_reports_the_finish_reason():
    def handler(request):
        return httpx.Response(
            200, json={"choices": [{"message": {"content": "x"}, "finish_reason": "length"}]}
        )

    assert run(client_with(handler).chat("m", HI)).finish_reason == "length"


@pytest.mark.parametrize("status, retryable", [(400, False), (401, False), (404, False),
                                               (408, True), (429, True), (500, True), (503, True)])
def test_chat_errors_say_whether_a_retry_can_help(status, retryable):
    def handler(request):
        return httpx.Response(status, json={"error": {"message": "nope"}})

    with pytest.raises(LLMError) as exc:
        run(client_with(handler).chat("m", HI))
    assert exc.value.retryable is retryable
    assert "nope" in str(exc.value)


@pytest.mark.parametrize("header, expected", [("20", 20.0), ("1.5", 1.5), (None, None),
                                              ("Wed, 21 Oct 2026 07:28:00 GMT", None)])
def test_a_rate_limit_carries_the_wait_the_provider_asks_for(header, expected):
    def handler(request):
        headers = {"Retry-After": header} if header else {}
        return httpx.Response(429, headers=headers, json={"error": {"message": "slow down"}})

    with pytest.raises(LLMError) as exc:
        run(client_with(handler).chat("m", HI))
    assert exc.value.retry_after == expected


def test_an_unreachable_provider_is_worth_a_retry():
    def handler(request):
        raise httpx.ConnectError("nope", request=request)

    with pytest.raises(LLMError) as exc:
        run(client_with(handler).chat("m", HI))
    assert exc.value.retryable is True


def test_list_models_reads_the_supported_reasoning_efforts():
    def handler(request):
        return httpx.Response(200, json={"data": [
            {"id": "a/b", "reasoning": {"supported_efforts": ["low", "high"], "mandatory": True}},
            {"id": "c/d"},
        ]})

    models = run(client_with(handler).list_models())

    assert (models[0].efforts, models[0].effort_required) == (["low", "high"], True)
    assert (models[1].efforts, models[1].effort_required) == (None, False)


def test_an_error_inside_a_successful_response_is_raised_with_its_message():
    def handler(request):
        return httpx.Response(200, json={"error": {"code": 502, "message": "upstream broke"}})

    with pytest.raises(LLMError) as exc:
        run(client_with(handler).chat("m", HI))
    assert "upstream broke" in str(exc.value)
    assert exc.value.retryable is True


def test_a_choice_that_finished_with_an_error_is_raised():
    def handler(request):
        return httpx.Response(200, json={"choices": [{
            "message": {"content": ""}, "finish_reason": "error",
            "error": {"code": 400, "message": "bad effort"},
        }]})

    with pytest.raises(LLMError) as exc:
        run(client_with(handler).chat("m", HI))
    assert "bad effort" in str(exc.value)
    assert exc.value.retryable is False


def test_list_models_reads_limits_and_the_default_effort():
    def handler(request):
        return httpx.Response(200, json={"data": [{
            "id": "a/b", "context_length": 128000,
            "top_provider": {"max_completion_tokens": 4096},
            "reasoning": {"supported_efforts": ["low"], "default_effort": "medium"},
        }]})

    model = run(client_with(handler).list_models())[0]
    assert (model.context_length, model.max_output, model.default_effort) == (128000, 4096, "medium")


def test_a_catalogue_without_reasoning_info_offers_the_openrouter_efforts():
    def handler(request):
        return httpx.Response(200, json={"data": [{"id": "claude-x"}, {"id": "gpt-y"}]})

    models = run(client_with(handler).list_models())

    assert [m.efforts for m in models] == [list(OPENROUTER_EFFORTS)] * 2
    assert OPENROUTER_EFFORTS == ("none", "minimal", "low", "medium", "high", "xhigh")
