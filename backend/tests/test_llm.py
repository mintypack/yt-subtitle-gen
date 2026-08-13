import asyncio
import json

import httpx
import pytest

from app.services.llm import LLMClient, LLMError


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

    assert run(client_with(handler).chat("some/model", [{"role": "user", "content": "hi"}])) == "hola"


def test_chat_posts_to_the_chat_completions_path():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        return chat_reply("ok")

    run(client_with(handler).chat("m", [{"role": "user", "content": "hi"}]))

    assert seen["url"] == "https://api.test/v1/chat/completions"


def test_chat_sends_the_model_and_temperature():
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
