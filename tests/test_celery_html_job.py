"""Characterization tests for the HTML ingestion Celery task."""

import pytest

from app.api.retrieval_engine.jobs.schemas import JobStatus
from tests.celery_job_harness import (
    Events,
    install_metrics,
    install_observers,
    install_rag_service,
)

JOB_ID = "job-1"
RAW_URL = "  https://Example.COM/docs?utm_source=x&b=2&a=1  "
CANONICAL_URL = "https://example.com/docs?a=1&b=2"


def test_success_records_full_lifecycle(monkeypatch: pytest.MonkeyPatch) -> None:
    """HTML success keeps status, metric and log ordering intact.

    Args:
        monkeypatch: Pytest fixture used to replace task collaborators.

    Returns:
        None.
    """
    events: Events = []
    install_metrics(monkeypatch, events)
    job_service = install_observers(monkeypatch, events)
    rag_service = install_rag_service(monkeypatch, events, method="ingest_document")

    from app.api.retrieval_engine.jobs import celery_tasks as tasks

    tasks.ingest_html_job.run(
        JOB_ID,
        {
            "url": RAW_URL,
            "domain": "python",
            "topic": "rag",
            "replaces_source": "https://old.example.com/docs",
        },
    )

    assert events == [
        ("log_info", "ingest_job_started", {"job_id": JOB_ID, "url": RAW_URL}),
        ("status", JOB_ID, JobStatus.running),
        ("progress", JOB_ID, 10, "Starting document ingesting"),
        ("ingest_document", {
            "url": RAW_URL,
            "source": CANONICAL_URL,
            "domain": "python",
            "topic": "rag",
            "replaces_source": "https://old.example.com/docs",
        }),
        ("log_info", "ingest_job_progress", {
            "job_id": JOB_ID, "progress": 45, "step": "processing",
        }),
        ("progress", JOB_ID, 45, "processing"),
        ("log_info", "ingest_job_success", {"job_id": JOB_ID}),
        ("progress", JOB_ID, 100, "completed"),
        ("status", JOB_ID, JobStatus.completed),
        ("celery_tasks_total", ("ingest_html_job", "success"), {}, (), {}),
        ("celery_task_duration_seconds", ("ingest_html_job",), {}, (2.5,), {}),
    ]
    job_service.fail.assert_not_called()
    rag_service.ingest_document.assert_awaited_once()


def test_failure_reraises_after_fail(monkeypatch: pytest.MonkeyPatch) -> None:
    """HTML failure records metrics first, fails the job and re-raises.

    Args:
        monkeypatch: Pytest fixture used to replace task collaborators.

    Returns:
        None.
    """
    events: Events = []
    install_metrics(monkeypatch, events)
    job_service = install_observers(monkeypatch, events)
    install_rag_service(
        monkeypatch,
        events,
        method="ingest_document",
        failure=RuntimeError("boom"),
    )

    from app.api.retrieval_engine.jobs import celery_tasks as tasks

    with pytest.raises(RuntimeError, match="boom"):
        tasks.ingest_html_job.run(
            JOB_ID, {"url": RAW_URL, "domain": "d", "topic": "t"}
        )

    assert events[-5:] == [
        ("celery_tasks_total", ("ingest_html_job", "error"), {}, (), {}),
        ("documents_ingested_total", (), {"source_type": "url", "status": "error"}, (), {}),
        ("log_error", "ingest_job_failed", "boom", True),
        ("fail", JOB_ID, "boom"),
        ("celery_task_duration_seconds", ("ingest_html_job",), {}, (2.5,), {}),
    ]
    job_service.fail.assert_called_once_with(JOB_ID, "boom")
    assert ("status", JOB_ID, JobStatus.completed) not in events
