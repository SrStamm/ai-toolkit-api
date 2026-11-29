"""Recording doubles for LLMRouter streaming fallback characterization tests."""

from collections.abc import AsyncIterator
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

import app.domain.services.router as router_module
from app.domain.services import router_fallback
from app.domain.services.router import LLMRouter
from app.infrastructure import metrics

Event = tuple[object, ...]


class StreamProvider:
    """Async provider double that records calls and can fail after tokens."""

    def __init__(
        self,
        name: str,
        model: str,
        chunks: tuple[str, ...],
        fail: bool = False,
    ) -> None:
        self.name = name
        self.model = model
        self.chunks = chunks
        self.fail = fail
        self.calls: list[tuple[object, ...]] = []

    async def _stream(self, *args: object) -> AsyncIterator[tuple[str, None]]:
        """Yield configured chunks and optionally fail at the end."""
        self.calls.append(args)
        for chunk in self.chunks:
            yield chunk, None
        if self.fail:
            raise RuntimeError("stream failed")

    def chat_stream(self, prompt: str) -> AsyncIterator[tuple[str, None]]:
        """Stream a prompt."""
        return self._stream(prompt)

    def chat_with_messages_stream(
        self, messages: list[object], system_prompt: str | None = None
    ) -> AsyncIterator[tuple[str, None]]:
        """Stream a message history."""
        return self._stream(messages, system_prompt)


class SyncProvider:
    """Sync provider double that records calls and can fail on demand."""

    def __init__(self, name: str, model: str, response: object, fail: bool = False):
        self.name = name
        self.model = model
        self.response = response
        self.fail = fail
        self.calls: list[tuple[object, ...]] = []

    def _respond(self, *args: object) -> object:
        """Record the call and return the response or raise the configured error."""
        self.calls.append(args)
        if self.fail:
            raise RuntimeError("sync failed")
        return self.response

    def chat(self, prompt: str) -> object:
        """Respond to a prompt."""
        return self._respond(prompt)

    def chat_with_messages(
        self, messages: list[object], system_prompt: str | None = None
    ) -> object:
        """Respond to a message history."""
        return self._respond(messages, system_prompt)


ProviderDouble = StreamProvider | SyncProvider


def _metric(name: str, events: list[Event]) -> MagicMock:
    """Build a metric double that records labels and calls in order.

    Args:
        name: Metric name used as the first field of each recorded event.
        events: Shared list receiving every metric call.

    Returns:
        A metric double with a recording ``labels`` factory.
    """
    metric = MagicMock()

    def labels(*label_args: object) -> MagicMock:
        child = MagicMock()

        def record(*call_args: object) -> None:
            events.append((name, *label_args, *call_args))

        child.inc.side_effect = record
        child.observe.side_effect = record
        return child

    metric.labels.side_effect = labels
    return metric


def install_metrics(monkeypatch: pytest.MonkeyPatch, events: list[Event]) -> None:
    """Replace router metrics and clock with ordered recording doubles.

    Args:
        monkeypatch: Pytest fixture used to replace module collaborators.
        events: Shared list receiving every metric call.

    Returns:
        None.
    """
    for name in (
        "llm_requests_total",
        "llm_request_duration_seconds",
        "llm_fallback_total",
        "circuit_state_changes_total",
    ):
        metric = _metric(name, events)
        monkeypatch.setattr(getattr(metrics, name), "labels", metric.labels)
    monkeypatch.setattr(
        metrics.llm_circuit_state,
        "set",
        lambda value: events.append(("llm_circuit_state", value)),
    )
    ticks = iter((1.0, 2.0, 3.0, 4.0, 5.0))
    clock = SimpleNamespace(time=lambda: 100.0, perf_counter=lambda: next(ticks))
    monkeypatch.setattr(router_module, "time", clock)
    monkeypatch.setattr(router_fallback, "time", clock)


def build_router(
    primary: ProviderDouble,
    fallback: ProviderDouble,
    *,
    threshold: int = 3,
    state: str = "CLOSED",
) -> LLMRouter:
    """Build a router with a recording logger and an explicit circuit state.

    Args:
        primary: Primary provider double.
        fallback: Fallback provider double.
        threshold: Failure threshold controlling circuit opening.
        state: Circuit state assigned after construction.

    Returns:
        The configured router double.
    """
    router = LLMRouter(
        primary=primary, fallback=fallback, failure_threshold=threshold
    )
    router.logger = MagicMock()
    router.state = state
    router.failure_count = 0 if state == "CLOSED" else 3
    if state == "OPEN":
        router.opened_at = 100.0
    return router


def require_events(events: list[Event], *expected: Event) -> None:
    """Assert every expected event was recorded, ignoring order and extras."""
    missing = [event for event in expected if event not in events]
    assert not missing, f"missing {missing!r} in {events!r}"


def metric_recorded(events: list[Event], *prefix: object) -> bool:
    """Return whether a metric event starts with the given fields."""
    return any(event[: len(prefix)] == prefix for event in events)


def require_log_call(mock: MagicMock, name: str, **fields: object) -> None:
    """Assert a logger mock was called with the expected fields."""
    args, kwargs = mock.call_args
    assert args == (name,) and all(
        kwargs.get(key) == value for key, value in fields.items()
    )


def require_log_fields(
    logs: list[Event], level: str, name: str, **fields: object
) -> None:
    """Assert a log event carries the expected fields.
    Args:
        logs: Recorded logs. level: Expected level. name: Event name. fields: Expected fields.
    Returns:
        None."""
    assert any(
        event[0] == level
        and event[1] == name
        and isinstance(event[2], dict)
        and all(event[2].get(key) == value for key, value in fields.items())
        for event in logs
    ), f"missing {name!r} log with {fields!r} in {logs!r}"
