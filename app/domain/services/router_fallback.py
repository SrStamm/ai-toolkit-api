"""Shared circuit-breaker guard and fallback flow for LLMRouter."""

import time
from collections.abc import AsyncIterator, Callable
from typing import TYPE_CHECKING, TypeVar, cast

from app.domain.providers.base import BaseLLMProvider
from app.infrastructure.metrics import (
    circuit_state_changes_total,
    llm_fallback_total,
    llm_request_duration_seconds,
    llm_requests_total,
)

if TYPE_CHECKING:
    from app.domain.services.router import LLMRouter

T = TypeVar("T")


def _execute_with_fallback(
    router: "LLMRouter",
    invoke: Callable[[BaseLLMProvider], T],
    *,
    guard: bool,
    log: bool,
    stream: bool,
) -> T:
    """Run a provider call with the router's guard and fallback semantics.

    Sync calls keep the OPEN/HALF-OPEN guard, duration observation, fallback
    accounting and log events. Streaming calls keep their asymmetric path: no
    guard, no duration observation on failure, no fallback metrics and no logs.

    Args:
        router: Router whose lock, state, logger and metrics are shared.
        invoke: Performs the request on the provider passed to it.
        guard: Apply the OPEN/HALF-OPEN guard before calling the primary.
        log: Emit the sync-only fallback and circuit-closed log events.
        stream: Consume an async iterator instead of a direct response.

    Returns:
        The provider response, or the async iterator for streaming calls.
    """
    now = time.time() if guard else 0.0
    primary = router.primary
    fallback = router.fallback

    if not stream:
        provider_name = primary.name
        model_name = primary.model

    if guard and router.state == "OPEN":
        if now - router.opened_at >= router.open_timeout:
            router.state = "HALF-OPEN"
            router._update_circuit_gauge("HALF-OPEN")
            circuit_state_changes_total.labels("HALF-OPEN").inc()
            if log:
                router.logger.info("circuit_half_open")
        else:
            llm_fallback_total.labels(provider_name, fallback.name).inc()
            llm_requests_total.labels(
                fallback.name, fallback.model, "fallback"
            ).inc()
            if log:
                router.logger.info(
                    "llm_fallback_used", state=router.state, reason="OPEN"
                )
            return invoke(fallback)

    if not stream:
        start = time.perf_counter()
        try:
            response = invoke(primary)
            duration = time.perf_counter() - start
            llm_request_duration_seconds.labels(provider_name, model_name).observe(
                duration
            )
            llm_requests_total.labels(provider_name, model_name, "success").inc()
            with router._lock:
                if router.state == "HALF-OPEN":
                    if log:
                        router.logger.info(
                            "circuit_closed",
                            previous_state="HALF-OPEN",
                            failure_count=router.failure_count,
                        )
                    router.state = "CLOSED"
                    router.failure_count = 0
                    router._update_circuit_gauge("CLOSED")
                    circuit_state_changes_total.labels("CLOSED").inc()
            return response

        except Exception:
            duration = time.perf_counter() - start
            llm_request_duration_seconds.labels(provider_name, model_name).observe(
                duration
            )
            llm_requests_total.labels(provider_name, model_name, "error").inc()
            router._on_failure()
            if log:
                router.logger.info(
                    "llm_fallback_used",
                    state=router.state,
                    reason="threshold reached",
                )
            llm_fallback_total.labels(provider_name, fallback.name).inc()

            start_fb = time.perf_counter()
            response = invoke(fallback)
            duration_fb = time.perf_counter() - start_fb
            llm_request_duration_seconds.labels(
                fallback.name, fallback.model
            ).observe(duration_fb)
            llm_requests_total.labels(
                fallback.name, fallback.model, "fallback"
            ).inc()

            return response

    async def stream_call() -> AsyncIterator[T]:
        """Yield primary chunks, then fallback chunks if the primary fails.

        Args:
            router: Router whose lock, state, logger and metrics are captured.
            invoke: Performs the streaming request on the provider passed to it.
            primary: Primary provider used for the first stream.
            fallback: Fallback provider used after a primary failure.
            provider_name: Name label captured for primary metrics.
            model_name: Model label captured for primary metrics.

        Returns:
            Async iterator of chunks from the primary or fallback provider.
        """
        provider_name = primary.name
        model_name = primary.model
        start = time.perf_counter()
        try:
            async for chunk in cast(AsyncIterator[T], invoke(primary)):
                yield chunk

            duration = time.perf_counter() - start
            llm_request_duration_seconds.labels(provider_name, model_name).observe(
                duration
            )
            llm_requests_total.labels(provider_name, model_name, "success").inc()

            with router._lock:
                if router.state == "HALF-OPEN":
                    router.state = "CLOSED"
                    router.failure_count = 0
                    router._update_circuit_gauge("CLOSED")
                    circuit_state_changes_total.labels("CLOSED").inc()

        except Exception:
            router._on_failure()
            llm_requests_total.labels(provider_name, model_name, "error").inc()
            llm_fallback_total.labels(provider_name, fallback.name).inc()

            async for chunk in cast(AsyncIterator[T], invoke(fallback)):
                yield chunk

    return cast(T, stream_call())
