"""Characterization tests for LLMRouter synchronous fallback semantics."""

import pytest

from app.domain.services.router import LLMRouter
from tests.router_stream_harness import (
    Event,
    SyncProvider,
    build_router,
    install_metrics,
)


def _record_logs(router: LLMRouter, logs: list[Event]) -> None:
    """Append logger calls to a shared ordered event list."""
    router.logger.info.side_effect = lambda event, **fields: logs.append(
        ("info", event, fields)
    )
    router.logger.warning.side_effect = lambda event, **fields: logs.append(
        ("warning", event, fields)
    )


def test_chat_failure_observes_primary_and_fallback_in_order(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Failure observes primary and fallback metrics in order.

    Args:
        monkeypatch: Installs recording metrics and a deterministic clock.
    Returns:
        None.
    """
    events: list[Event] = []
    logs: list[Event] = []
    install_metrics(monkeypatch, events)
    primary = SyncProvider("primary", "primary-model", "error", fail=True)
    fallback = SyncProvider("fallback", "fallback-model", "fb")
    router = build_router(primary, fallback, threshold=1)
    _record_logs(router, logs)

    result = router.chat("prompt")

    assert result == "fb"
    assert primary.calls == [("prompt",)]
    assert fallback.calls == [("prompt",)]
    assert events == [
        ("llm_circuit_state", 0),
        ("llm_request_duration_seconds", "primary", "primary-model", 1.0),
        ("llm_requests_total", "primary", "primary-model", "error"),
        ("llm_circuit_state", 2),
        ("circuit_state_changes_total", "OPEN"),
        ("llm_fallback_total", "primary", "fallback"),
        ("llm_request_duration_seconds", "fallback", "fallback-model", 1.0),
        ("llm_requests_total", "fallback", "fallback-model", "fallback"),
    ]
    assert logs == [
        ("warning", "circuit_opened", {"failure_count": 1, "timeout": 60}),
        ("info", "llm_fallback_used", {"state": "OPEN", "reason": "threshold reached"}),
    ]
    assert router.state == "OPEN"


def test_chat_open_guard_skips_primary_and_logs_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """OPEN guard uses fallback without calling the primary.

    Args:
        monkeypatch: Installs recording metrics and a deterministic clock.
    Returns:
        None.
    """
    events: list[Event] = []
    logs: list[Event] = []
    install_metrics(monkeypatch, events)
    primary = SyncProvider("primary", "primary-model", "primary-result")
    fallback = SyncProvider("fallback", "fallback-model", "fb")
    router = build_router(primary, fallback, state="OPEN")
    _record_logs(router, logs)

    result = router.chat("prompt")

    assert result == "fb"
    assert primary.calls == []
    assert fallback.calls == [("prompt",)]
    assert events == [
        ("llm_circuit_state", 0),
        ("llm_fallback_total", "primary", "fallback"),
        ("llm_requests_total", "fallback", "fallback-model", "fallback"),
    ]
    assert logs == [
        ("info", "llm_fallback_used", {"state": "OPEN", "reason": "OPEN"})
    ]


def test_chat_half_open_success_logs_closure_before_state_reset(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """HALF-OPEN success logs closure before resetting state.

    Args:
        monkeypatch: Installs recording metrics and a deterministic clock.
    Returns:
        None.
    """
    events: list[Event] = []
    logs: list[Event] = []
    install_metrics(monkeypatch, events)
    primary = SyncProvider("primary", "primary-model", "ok")
    fallback = SyncProvider("fallback", "fallback-model", "fb")
    router = build_router(primary, fallback, state="HALF-OPEN")
    _record_logs(router, logs)

    result = router.chat("prompt")

    assert result == "ok"
    assert events == [
        ("llm_circuit_state", 0),
        ("llm_request_duration_seconds", "primary", "primary-model", 1.0),
        ("llm_requests_total", "primary", "primary-model", "success"),
        ("llm_circuit_state", 0),
        ("circuit_state_changes_total", "CLOSED"),
    ]
    assert logs == [
        (
            "info",
            "circuit_closed",
            {"previous_state": "HALF-OPEN", "failure_count": 3},
        )
    ]
    assert router.state == "CLOSED"
    assert router.failure_count == 0


def test_chat_with_messages_open_guard_preserves_arguments(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """OPEN guard preserves chat-with-messages arguments.

    Args:
        monkeypatch: Installs recording metrics and a deterministic clock.
    Returns:
        None.
    """
    events: list[Event] = []
    logs: list[Event] = []
    install_metrics(monkeypatch, events)
    messages = [{"role": "user", "content": "hi"}]
    primary = SyncProvider("primary", "primary-model", "primary-result")
    fallback = SyncProvider("fallback", "fallback-model", "fb")
    router = build_router(primary, fallback, state="OPEN")
    _record_logs(router, logs)

    result = router.chat_with_messages(messages, "system")

    assert result == "fb"
    assert primary.calls == []
    assert fallback.calls == [(messages, "system")]
    assert events == [
        ("llm_circuit_state", 0),
        ("llm_fallback_total", "primary", "fallback"),
        ("llm_requests_total", "fallback", "fallback-model", "fallback"),
    ]
    assert logs == [
        ("info", "llm_fallback_used", {"state": "OPEN", "reason": "OPEN"})
    ]
