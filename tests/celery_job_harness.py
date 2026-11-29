"""Recording doubles for Celery ingestion job characterization tests."""

from collections.abc import Awaitable, Callable
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.api.retrieval_engine.jobs import celery_tasks as tasks
from app.api.retrieval_engine.jobs.schemas import JobStatus

ProgressCallback = Callable[[int, str], Awaitable[None]]
Events = list[tuple[object, ...]]


def install_metrics(monkeypatch: pytest.MonkeyPatch, events: Events) -> None:
    """Replace module metrics with recorders that preserve label and call order.

    Args:
        monkeypatch: Pytest fixture used to replace the module metrics.
        events: Shared list receiving every recorded metric call.

    Returns:
        None.
    """

    def metric(name: str) -> MagicMock:
        result = MagicMock()

        def labels(*label_args: object, **label_kwargs: object) -> MagicMock:
            child = MagicMock()

            def record(*call_args: object, **call_kwargs: object) -> None:
                events.append((name, label_args, label_kwargs, call_args, call_kwargs))

            child.inc.side_effect = record
            child.observe.side_effect = record
            return child

        result.labels.side_effect = labels
        return result

    for name in (
        "celery_tasks_total",
        "documents_ingested_total",
        "celery_task_duration_seconds",
    ):
        monkeypatch.setattr(tasks, name, metric(name))


def install_observers(
    monkeypatch: pytest.MonkeyPatch, events: Events
) -> MagicMock:
    """Replace logger, timer and job service with ordered recording doubles.

    Args:
        monkeypatch: Pytest fixture used to replace module collaborators.
        events: Shared list receiving every recorded call.

    Returns:
        The job-service double used by the task under test.
    """
    logger = MagicMock()

    def info(event: str, **fields: object) -> None:
        events.append(("log_info", event, dict(fields)))

    def error(event: str, **fields: object) -> None:
        traceback = str(fields["traceback"])
        events.append(("log_error", event, fields["error"], "boom" in traceback))

    logger.info.side_effect = info
    logger.error.side_effect = error
    monkeypatch.setattr(tasks, "logger", logger)

    ticks = iter((10.0, 12.5))
    monkeypatch.setattr(
        tasks, "time", SimpleNamespace(perf_counter=lambda: next(ticks))
    )

    job_service = MagicMock()

    def status(job_id: str, value: JobStatus) -> None:
        events.append(("status", job_id, value))

    def progress(job_id: str, percent: int, step: str) -> None:
        events.append(("progress", job_id, percent, step))

    def fail(job_id: str, error: str) -> None:
        events.append(("fail", job_id, error))

    job_service.update_status.side_effect = status
    job_service.update_progress.side_effect = progress
    job_service.fail.side_effect = fail
    monkeypatch.setattr(tasks, "JobService", lambda: job_service)
    return job_service


def install_rag_service(
    monkeypatch: pytest.MonkeyPatch,
    events: Events,
    *,
    method: str,
    failure: Exception | None = None,
) -> MagicMock:
    """Install a RAG double that reports progress and optionally fails.

    Args:
        monkeypatch: Pytest fixture used to replace the service factory.
        events: Shared list receiving ingestion and progress calls.
        method: Name of the ingestion method exercised by the task.
        failure: Exception raised by the ingestion method, if any.

    Returns:
        The RAG-service double used by the task under test.
    """
    service = MagicMock()

    async def ingest(**kwargs: object) -> dict[str, int]:
        callback: ProgressCallback = kwargs["progress_callback"]
        exposed = {
            key: value for key, value in kwargs.items() if key != "progress_callback"
        }
        if "file" in exposed:
            exposed["filename"] = exposed.pop("file").filename
            exposed["content"] = b"pdf-bytes"
        events.append((method, exposed))
        if failure is not None:
            raise failure
        await callback(45 if method == "ingest_document" else 60, "processing")
        return {"chunks_processed": 1}

    setattr(service, method, AsyncMock(side_effect=ingest))
    monkeypatch.setattr(tasks, "get_rag_service", lambda: service)
    return service


def install_cleanup(monkeypatch: pytest.MonkeyPatch, events: Events) -> None:
    """Wrap file removal so cleanup order is visible in the event stream.

    Args:
        monkeypatch: Pytest fixture used to replace the module's ``os`` binding.
        events: Shared list receiving cleanup calls.

    Returns:
        None.
    """
    original = tasks.os

    def remove(path: str | Path) -> None:
        original.remove(path)
        events.append(("cleanup", str(path)))

    monkeypatch.setattr(
        tasks, "os", SimpleNamespace(path=original.path, remove=remove)
    )


def require_events(events: Events, *expected: tuple[object, ...]) -> None:
    """Assert every expected event was recorded, ignoring order and extras."""
    missing = [event for event in expected if event not in events]
    assert not missing, f"missing {missing!r} in {events!r}"


def require_metric(
    events: Events, name: str, *labels: object, **label_kwargs: object
) -> None:
    """Assert a metric with these labels was recorded; ignore its value."""
    prefix = (name, labels, label_kwargs)
    assert any(event[:3] == prefix for event in events), (
        f"missing metric {prefix!r} in {events!r}"
    )


def require_info_log(events: Events, name: str, **fields: object) -> None:
    """Assert an info log carries the expected fields, ignoring extra fields."""
    assert any(
        event[0] == "log_info"
        and event[1] == name
        and isinstance(event[2], dict)
        and all(event[2].get(key) == value for key, value in fields.items())
        for event in events
    ), f"missing log {name!r} with {fields!r} in {events!r}"
