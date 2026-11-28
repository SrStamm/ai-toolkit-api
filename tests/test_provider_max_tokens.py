"""Tests for max_tokens propagation in LLM provider request payloads."""

from unittest.mock import MagicMock, patch

from app.core.settings import LLMConfig
from app.domain.providers.groq import GroqProvider
from app.domain.providers.mistral import MistralProvider


def _config() -> LLMConfig:
    """Build a provider config with an explicit response token budget."""
    return LLMConfig(
        api_key="key",
        provider="groq",
        model="llama-3.3-70b-versatile",
        max_tokens=4096,
        max_retries=1,
    )


def _client() -> MagicMock:
    """Build an httpx client double that records requests."""
    response = MagicMock()
    response.raise_for_status.return_value = None
    response.json.return_value = {
        "choices": [{"message": {"content": "ok"}}],
        "usage": {"prompt_tokens": 1, "completion_tokens": 1},
    }
    client = MagicMock()
    client.__enter__.return_value.post.return_value = response
    stream = client.__enter__.return_value.stream.return_value.__enter__.return_value
    stream.iter_lines.return_value = []
    return client


def test_groq_sync_payload_includes_max_tokens() -> None:
    client = _client()
    with patch("app.domain.providers.groq.httpx.Client", return_value=client):
        GroqProvider(_config()).chat("question")

    data = client.__enter__.return_value.post.call_args.kwargs["json"]
    assert data["max_tokens"] == 4096


def test_groq_stream_payload_includes_max_tokens() -> None:
    client = _client()
    with patch("app.domain.providers.groq.httpx.Client", return_value=client):
        list(
            GroqProvider(_config())._execute_chat_stream(
                "question", lambda chunk: None
            )
        )

    data = client.__enter__.return_value.stream.call_args.kwargs["json"]
    assert data["max_tokens"] == 4096


def test_mistral_sync_payload_includes_max_tokens() -> None:
    client = _client()
    with patch("app.domain.providers.mistral.httpx.Client", return_value=client):
        MistralProvider(_config()).chat("question")

    data = client.__enter__.return_value.post.call_args.kwargs["json"]
    assert data["max_tokens"] == 4096


def test_mistral_stream_payload_includes_max_tokens() -> None:
    client = _client()
    with patch("app.domain.providers.mistral.httpx.Client", return_value=client):
        list(
            MistralProvider(_config())._execute_chat_stream(
                "question", lambda chunk: None
            )
        )

    data = client.__enter__.return_value.stream.call_args.kwargs["json"]
    assert data["max_tokens"] == 4096
