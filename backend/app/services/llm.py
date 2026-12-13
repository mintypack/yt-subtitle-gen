"""
Chat client for the configured LLM provider.

OpenRouter and Ollama both speak the OpenAI chat completions shape, so one
client covers them. The only difference is whether an API key is sent.
"""

from dataclasses import dataclass

import httpx

from app.schemas.settings import ConnectionTestResult, ModelInfo, SettingsIn

# OpenRouter app attribution.
# https://openrouter.ai/docs/app-attribution
APP_URL = "https://github.com/mintypack/yt-subtitle-gen"
APP_TITLE = "yt-subtitle-gen"
# Reasoning efforts OpenRouter accepts, lowest first.
OPENROUTER_EFFORTS = ("none", "minimal", "low", "medium", "high", "xhigh")


class LLMError(Exception):
    """The provider could not be reached or refused the request.

    retryable says whether the same request may succeed later: true for network
    failures, timeouts, rate limits and server errors, false when the provider
    rejected the request itself. retry_after is the wait in seconds the
    provider asked for, when it said.
    """

    def __init__(
        self, message: str, retryable: bool = False, retry_after: float | None = None
    ) -> None:
        super().__init__(message)
        self.retryable = retryable
        self.retry_after = retry_after


@dataclass
class ChatReply:
    text: str
    # "stop" when the model finished, "length" when the output limit cut it off.
    finish_reason: str | None


class LLMClient:
    """Talks to an OpenAI compatible chat endpoint."""

    def __init__(
        self,
        provider: str = "openrouter",
        base_url: str = "https://openrouter.ai/api/v1",
        api_key: str | None = None,
        timeout: float = 600.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.provider = provider
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.timeout = timeout
        # Injected in tests so requests never leave the process.
        self._transport = transport

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        if self.provider == "openrouter":
            headers["HTTP-Referer"] = APP_URL
            headers["X-OpenRouter-Title"] = APP_TITLE
        return headers

    def _open(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            # Long replies may take minutes; an unreachable host should not.
            timeout=httpx.Timeout(self.timeout, connect=10.0), headers=self._headers(), transport=self._transport
        )

    async def chat(
        self,
        model: str,
        messages: list[dict],
        *,
        temperature: float | None = None,
        reasoning_effort: str | None = None,
        max_tokens: int | None = None,
    ) -> ChatReply:
        """Send a chat completion and return the assistant's reply.

        Options left as None are not sent, so the provider's defaults apply.

        Args:
            model: Provider model id, e.g. "anthropic/claude-sonnet-4".
            messages: OpenAI style role/content dicts.
            temperature: Sampling temperature.
            reasoning_effort: OpenRouter reasoning effort, e.g. "low". Only sent
                to OpenRouter, which is then told to route only to providers
                that support it, so an unsupported effort fails instead of
                being ignored.
            max_tokens: Output limit, reasoning tokens included.

        Raises:
            LLMError: The request failed or the reply carried no choices.
        """
        body: dict = {"model": model, "messages": messages}
        if temperature is not None:
            body["temperature"] = temperature
        if max_tokens is not None:
            body["max_tokens"] = max_tokens
        if reasoning_effort is not None and self.provider == "openrouter":
            body["reasoning"] = {"effort": reasoning_effort}
            body["provider"] = {"require_parameters": True}

        data = await self._post("/chat/completions", body)
        # A failure after the headers were sent arrives as a 200 with an error.
        if isinstance(data.get("error"), dict):
            raise _body_error(data["error"])
        choices = data.get("choices") or []
        if not choices:
            raise LLMError("The provider returned no choices.", retryable=True)
        choice = choices[0]
        if choice.get("finish_reason") == "error":
            raise _body_error(choice.get("error") or {})
        return ChatReply(
            text=choice.get("message", {}).get("content") or "",
            finish_reason=choice.get("finish_reason"),
        )

    async def list_models(self) -> list[ModelInfo]:
        """List the models the provider offers.

        Raises:
            LLMError: The request failed.
        """
        data = await self._get("/models")
        items = data.get("data") or []
        # An endpoint that describes no model's reasoning gets OpenRouter's levels for all.
        fallback = None if any("reasoning" in item for item in items) else list(OPENROUTER_EFFORTS)
        return [
            ModelInfo(
                id=item["id"],
                name=item.get("name"),
                efforts=(item.get("reasoning") or {}).get("supported_efforts", fallback),
                effort_required=bool((item.get("reasoning") or {}).get("mandatory")),
                default_effort=(item.get("reasoning") or {}).get("default_effort"),
                max_output=(item.get("top_provider") or {}).get("max_completion_tokens"),
                context_length=item.get("context_length"),
            )
            for item in items
            if item.get("id")
        ]

    async def test_connection(self) -> ConnectionTestResult:
        """Check the endpoint and credentials without raising."""
        try:
            await self.list_models()
        except LLMError as exc:
            return ConnectionTestResult(ok=False, message=str(exc))
        return ConnectionTestResult(ok=True)

    async def _get(self, path: str) -> dict:
        async with self._open() as http:
            try:
                response = await http.get(f"{self.base_url}{path}")
            except httpx.HTTPError as exc:
                raise LLMError(f"Could not reach {self.base_url}: {exc}", retryable=True) from exc
        return _payload(response)

    async def _post(self, path: str, body: dict) -> dict:
        async with self._open() as http:
            try:
                response = await http.post(f"{self.base_url}{path}", json=body)
            except httpx.HTTPError as exc:
                raise LLMError(f"Could not reach {self.base_url}: {exc}", retryable=True) from exc
        return _payload(response)


def _retryable_status(status: int) -> bool:
    return status in (408, 429) or status >= 500


def _body_error(error: dict) -> LLMError:
    """Turn an error object found inside a response body into an LLMError."""
    code = error.get("code")
    status = code if isinstance(code, int) else 500
    message = error.get("message") or "The provider reported an error."
    return LLMError(f"{status}: {message}", retryable=_retryable_status(status))


def _payload(response: httpx.Response) -> dict:
    """Return the decoded body, raising LLMError for error responses."""
    if response.status_code >= 400:
        raise LLMError(
            _error_message(response),
            retryable=_retryable_status(response.status_code),
            retry_after=_retry_after(response),
        )
    try:
        return response.json()
    except ValueError as exc:
        raise LLMError("The provider returned a body that is not JSON.") from exc


def _retry_after(response: httpx.Response) -> float | None:
    """The Retry-After header in seconds; None when absent or given as a date."""
    try:
        return float(response.headers["Retry-After"])
    except (KeyError, ValueError):
        return None


def _error_message(response: httpx.Response) -> str:
    """Pull the provider's error text out of a failed response."""
    try:
        body = response.json()
    except ValueError:
        body = None
    if isinstance(body, dict):
        error = body.get("error")
        if isinstance(error, dict) and error.get("message"):
            return f"{response.status_code}: {error['message']}"
        if isinstance(error, str):
            return f"{response.status_code}: {error}"
    return f"{response.status_code}: {response.text[:200] or response.reason_phrase}"


def client_from_settings(stored: SettingsIn) -> LLMClient:
    """Build a client from the saved settings document."""
    return LLMClient(
        provider=stored.llm.provider,
        base_url=stored.llm.base_url,
        api_key=stored.llm.api_key,
    )
