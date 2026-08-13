"""
Chat client for the configured LLM provider.

OpenRouter and Ollama both speak the OpenAI chat completions shape, so one
client covers them. The only difference is whether an API key is sent.
"""

import httpx

from app.schemas.settings import ConnectionTestResult, ModelInfo, SettingsIn

# OpenRouter app attribution.
# https://openrouter.ai/docs/app-attribution
APP_URL = "https://github.com/mintypack/yt-subtitle-gen"
APP_TITLE = "yt-subtitle-gen"


class LLMError(Exception):
    """The provider could not be reached or refused the request."""


class LLMClient:
    """Talks to an OpenAI compatible chat endpoint."""

    def __init__(
        self,
        provider: str = "openrouter",
        base_url: str = "https://openrouter.ai/api/v1",
        api_key: str | None = None,
        timeout: float = 120.0,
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
            timeout=self.timeout, headers=self._headers(), transport=self._transport
        )

    async def chat(
        self, model: str, messages: list[dict], temperature: float = 0.3
    ) -> str:
        """Send a chat completion and return the assistant's text.

        Args:
            model: Provider model id, e.g. "anthropic/claude-sonnet-4".
            messages: OpenAI style role/content dicts.
            temperature: Sampling temperature.

        Returns:
            The content of the first choice.

        Raises:
            LLMError: The request failed or the reply carried no choices.
        """
        body = {"model": model, "messages": messages, "temperature": temperature}
        data = await self._post("/chat/completions", body)

        choices = data.get("choices") or []
        if not choices:
            raise LLMError("The provider returned no choices.")
        return choices[0].get("message", {}).get("content") or ""

    async def list_models(self) -> list[ModelInfo]:
        """List the models the provider offers.

        Raises:
            LLMError: The request failed.
        """
        data = await self._get("/models")
        return [
            ModelInfo(id=item["id"], name=item.get("name"))
            for item in data.get("data") or []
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
                raise LLMError(f"Could not reach {self.base_url}: {exc}") from exc
        return _payload(response)

    async def _post(self, path: str, body: dict) -> dict:
        async with self._open() as http:
            try:
                response = await http.post(f"{self.base_url}{path}", json=body)
            except httpx.HTTPError as exc:
                raise LLMError(f"Could not reach {self.base_url}: {exc}") from exc
        return _payload(response)


def _payload(response: httpx.Response) -> dict:
    """Return the decoded body, raising LLMError for error responses."""
    if response.status_code >= 400:
        raise LLMError(_error_message(response))
    try:
        return response.json()
    except ValueError as exc:
        raise LLMError("The provider returned a body that is not JSON.") from exc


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
