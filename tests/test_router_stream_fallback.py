"""Characterization tests for LLMRouter streaming fallback semantics."""

import pytest

from tests.router_stream_harness import (
    Event,
    StreamProvider,
    build_router,
    install_metrics,
    metric_recorded,
    require_events,
    require_log_call,
)


@pytest.mark.asyncio
async def test_chat_stream_failure_keeps_partial_tokens_and_skips_sync_metrics(monkeypatch: pytest.MonkeyPatch) -> None:
    """Failure keeps partial tokens and skips sync-only metrics.

    Args:
        monkeypatch: Installs recording metrics and a deterministic clock.
    Returns:
        None.
    """
    events: list[Event] = []
    install_metrics(monkeypatch, events)
    primary = StreamProvider("primary", "primary-model", ("p1", "p2"), fail=True)
    fallback = StreamProvider("fallback", "fallback-model", ("f1", "f2"))
    router = build_router(primary, fallback)

    chunks = [chunk async for chunk, _ in router.chat_stream("prompt")]

    assert chunks == ["p1", "p2", "f1", "f2"]
    assert primary.calls == [("prompt",)]
    assert fallback.calls == [("prompt",)]
    require_events(
        events,
        ("llm_requests_total", "primary", "primary-model", "error"),
        ("llm_fallback_total", "primary", "fallback"),
    )
    assert not metric_recorded(events, "llm_request_duration_seconds")
    assert not metric_recorded(events, "llm_requests_total", "fallback")
    assert router.failure_count == 1
    assert router.state == "CLOSED"
    router.logger.info.assert_not_called()
    router.logger.warning.assert_not_called()

@pytest.mark.asyncio
async def test_chat_stream_failure_records_open_transition_before_error_metric(monkeypatch: pytest.MonkeyPatch) -> None:
    """Failure records the OPEN transition and the error metric.

    Args:
        monkeypatch: Installs recording metrics and a deterministic clock.
    Returns:
        None.
    """
    events: list[Event] = []
    install_metrics(monkeypatch, events)
    primary = StreamProvider("primary", "primary-model", ("p1",), fail=True)
    fallback = StreamProvider("fallback", "fallback-model", ("f1",))
    router = build_router(primary, fallback, threshold=1)

    chunks = [chunk async for chunk, _ in router.chat_stream("prompt")]

    assert chunks == ["p1", "f1"]
    require_events(
        events,
        ("llm_circuit_state", 2),
        ("circuit_state_changes_total", "OPEN"),
        ("llm_requests_total", "primary", "primary-model", "error"),
        ("llm_fallback_total", "primary", "fallback"),
    )
    assert not metric_recorded(events, "llm_request_duration_seconds")
    assert router.state == "OPEN"
    require_log_call(router.logger.warning, "circuit_opened", failure_count=1, timeout=60)
    router.logger.info.assert_not_called()


@pytest.mark.asyncio
async def test_chat_stream_ignores_open_guard(monkeypatch: pytest.MonkeyPatch) -> None:
    """OPEN state does not trigger the sync guard for streaming.

    Args:
        monkeypatch: Installs recording metrics and a deterministic clock.
    Returns:
        None.
    """
    events: list[Event] = []
    install_metrics(monkeypatch, events)
    primary = StreamProvider("primary", "primary-model", ("p1", "p2"))
    fallback = StreamProvider("fallback", "fallback-model", ("f1",))
    router = build_router(primary, fallback, state="OPEN")

    chunks = [chunk async for chunk, _ in router.chat_stream("prompt")]

    assert chunks == ["p1", "p2"]
    assert primary.calls == [("prompt",)]
    assert fallback.calls == []
    require_events(events, ("llm_requests_total", "primary", "primary-model", "success"))
    assert metric_recorded(events, "llm_request_duration_seconds", "primary", "primary-model")
    assert not metric_recorded(events, "llm_fallback_total")
    assert router.state == "OPEN"


@pytest.mark.asyncio
async def test_chat_stream_success_closes_half_open_without_logging(monkeypatch: pytest.MonkeyPatch) -> None:
    """HALF-OPEN success resets the circuit without logging.

    Args:
        monkeypatch: Installs recording metrics and a deterministic clock.
    Returns:
        None.
    """
    events: list[Event] = []
    install_metrics(monkeypatch, events)
    primary = StreamProvider("primary", "primary-model", ("p1",))
    fallback = StreamProvider("fallback", "fallback-model", ("f1",))
    router = build_router(primary, fallback, state="HALF-OPEN")

    chunks = [chunk async for chunk, _ in router.chat_stream("prompt")]

    assert chunks == ["p1"]
    require_events(
        events,
        ("llm_requests_total", "primary", "primary-model", "success"),
        ("circuit_state_changes_total", "CLOSED"),
    )
    assert metric_recorded(events, "llm_request_duration_seconds", "primary", "primary-model")
    assert not metric_recorded(events, "llm_fallback_total")
    assert router.state == "CLOSED"
    assert router.failure_count == 0
    router.logger.info.assert_not_called()
    router.logger.warning.assert_not_called()


@pytest.mark.asyncio
async def test_chat_with_messages_stream_failure_keeps_arguments_and_partial_tokens(monkeypatch: pytest.MonkeyPatch) -> None:
    """Failure keeps message arguments and partial tokens.

    Args:
        monkeypatch: Installs recording metrics and a deterministic clock.
    Returns:
        None.
    """
    events: list[Event] = []
    install_metrics(monkeypatch, events)
    messages = [{"role": "user", "content": "hi"}]
    primary = StreamProvider("primary", "primary-model", ("p1",), fail=True)
    fallback = StreamProvider("fallback", "fallback-model", ("f1",))
    router = build_router(primary, fallback)

    chunks = [
        chunk async for chunk, _ in router.chat_with_messages_stream(messages, "system")
    ]

    assert chunks == ["p1", "f1"]
    assert primary.calls == [(messages, "system")]
    assert fallback.calls == [(messages, "system")]
    require_events(
        events,
        ("llm_requests_total", "primary", "primary-model", "error"),
        ("llm_fallback_total", "primary", "fallback"),
    )
    assert not metric_recorded(events, "llm_request_duration_seconds")
    router.logger.info.assert_not_called()
    router.logger.warning.assert_not_called()


@pytest.mark.asyncio
async def test_chat_with_messages_stream_success_closes_half_open_without_logging(monkeypatch: pytest.MonkeyPatch) -> None:
    """HALF-OPEN success for messages resets the circuit without logging.

    Args:
        monkeypatch: Installs recording metrics and a deterministic clock.
    Returns:
        None.
    """
    events: list[Event] = []
    install_metrics(monkeypatch, events)
    messages = [{"role": "user", "content": "hi"}]
    primary = StreamProvider("primary", "primary-model", ("p1",))
    fallback = StreamProvider("fallback", "fallback-model", ("f1",))
    router = build_router(primary, fallback, state="HALF-OPEN")

    chunks = [
        chunk
        async for chunk, _ in router.chat_with_messages_stream(messages, "system")
    ]

    assert chunks == ["p1"]
    assert primary.calls == [(messages, "system")]
    assert fallback.calls == []
    require_events(
        events,
        ("llm_requests_total", "primary", "primary-model", "success"),
        ("circuit_state_changes_total", "CLOSED"),
    )
    assert metric_recorded(events, "llm_request_duration_seconds", "primary", "primary-model")
    assert router.state == "CLOSED"
    router.logger.info.assert_not_called()
