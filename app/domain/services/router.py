# Retry Orchestra and circuit breaker

import time
import structlog
import threading
from collections.abc import AsyncIterator

from app.core.settings import get_fallback_config, get_primary_config
from app.domain.models import LLMResponse
from app.domain.providers.base import BaseLLMProvider, Message
from app.domain.providers.factory_provider import LLMFactory
from app.domain.services.router_fallback import _execute_with_fallback
from app.infrastructure.metrics import circuit_state_changes_total, llm_circuit_state


class LLMRouter:
    def __init__(
        self,
        primary: BaseLLMProvider,
        fallback: BaseLLMProvider,
        failure_threshold: int = 3,
        open_timeout: int = (60),
    ):
        self.primary = primary
        self.fallback = fallback

        self.failure_threshold = failure_threshold
        self.open_timeout = open_timeout

        self.failure_count = 0
        self.state = "CLOSED"
        self.opened_at = None

        self._lock = threading.Lock()

        self.logger = structlog.get_logger()

        # Initialize gauge to CLOSED (0)
        llm_circuit_state.set(0)

    def _update_circuit_gauge(self, state: str):
        """Update the circuit breaker gauge: 0=CLOSED, 1=HALF-OPEN, 2=OPEN"""
        state_map = {"CLOSED": 0, "HALF-OPEN": 1, "OPEN": 2}
        llm_circuit_state.set(state_map.get(state, 0))

    def _on_failure(self):
        with self._lock:
            self.failure_count += 1

        if self.failure_count >= self.failure_threshold:
            self.state = "OPEN"
            self.opened_at = time.time()
            self._update_circuit_gauge("OPEN")
            circuit_state_changes_total.labels("OPEN").inc()
            self.logger.warning(
                "circuit_opened",
                failure_count=self.failure_count,
                timeout=self.open_timeout,
            )

    def chat(self, prompt: str) -> LLMResponse:
        return _execute_with_fallback(
            self,
            lambda provider: provider.chat(prompt),
            guard=True,
            log=True,
            stream=False,
        )

    def chat_with_messages(
        self,
        messages: list[Message],
        system_prompt: str | None = None,
    ) -> LLMResponse:
        """
        Chat with message history and optional system prompt.
        Uses primary provider with fallback on error.
        """
        return _execute_with_fallback(
            self,
            lambda provider: provider.chat_with_messages(messages, system_prompt),
            guard=True,
            log=True,
            stream=False,
        )

    def chat_stream(self, prompt: str) -> AsyncIterator[tuple[str, LLMResponse | None]]:
        return _execute_with_fallback(
            self,
            lambda provider: provider.chat_stream(prompt),
            guard=False,
            log=False,
            stream=True,
        )

    def chat_with_messages_stream(
        self,
        messages: list[Message],
        system_prompt: str | None = None,
    ) -> AsyncIterator[tuple[str, LLMResponse | None]]:
        """
        Stream chat with message history and optional system prompt.
        """
        return _execute_with_fallback(
            self,
            lambda provider: provider.chat_with_messages_stream(
                messages, system_prompt
            ),
            guard=False,
            log=False,
            stream=True,
        )


def get_llm_router(
    provider_override: str | None = None,
    model_override: str | None = None,
) -> LLMRouter:
    config_primary = get_primary_config()
    config_fallback = get_fallback_config()

    primary = LLMFactory.create_provider(
        config_primary,
        provider_override=provider_override,
        model_override=model_override,
    )
    fallback = LLMFactory.create_provider(config_fallback)

    return LLMRouter(primary=primary, fallback=fallback)
