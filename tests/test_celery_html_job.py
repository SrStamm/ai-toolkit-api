"""Characterization tests for the HTML ingestion Celery task."""

import pytest

from app.api.retrieval_engine.jobs.schemas import JobStatus
from tests.celery_job_harness import (
    Events,
    install_metrics,
    install_observers,
    install_rag_service,
    require_events,
    require_info_log,
    require_metric,
)

JOB_ID = "job-1"
RAW_URL = "  https://Example.COM/docs?utm_source=x&b=2&a=1  "
CANONICAL_URL = "https://example.com/docs?a=1&b=2"


def test_success_records_full_lifecycle(monkeypatch: pytest.MonkeyPatch) -> None:
    """HTML success keeps status transitions, canonical URL and metric labels.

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

    require_events(
        events,
        ("status", JOB_ID, JobStatus.running),
        ("progress", JOB_ID, 10, "Starting document ingesting"),
        (
            "ingest_document",
            {
                "url": RAW_URL,
                "source": CANONICAL_URL,
                "domain": "python",
                "topic": "rag",
                "replaces_source": "https://old.example.com/docs",
            },
        ),
        ("progress", JOB_ID, 45, "processing"),
        ("progress", JOB_ID, 100, "completed"),
        ("status", JOB_ID, JobStatus.completed),
    )
    require_info_log(events, "ingest_job_started", job_id=JOB_ID, url=RAW_URL)
    require_info_log(
        events, "ingest_job_progress", job_id=JOB_ID, progress=45, step="processing"
    )
    require_info_log(events, "ingest_job_success", job_id=JOB_ID)
    require_metric(events, "celery_tasks_total", "ingest_html_job", "success")
    require_metric(events, "celery_task_duration_seconds", "ingest_html_job")
    assert events.index(("status", JOB_ID, JobStatus.running)) < events.index(
        ("status", JOB_ID, JobStatus.completed)
    )
    job_service.fail.assert_not_called()
    rag_service.ingest_document.assert_awaited_once()


def test_failure_reraises_after_fail(monkeypatch: pytest.MonkeyPatch) -> None:
    """HTML failure records error labels, fails the job and re-raises.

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

    require_events(
        events,
        ("status", JOB_ID, JobStatus.running),
        ("log_error", "ingest_job_failed", "boom", True),
        ("fail", JOB_ID, "boom"),
    )
    require_metric(events, "celery_tasks_total", "ingest_html_job", "error")
    require_metric(
        events, "documents_ingested_total", source_type="url", status="error"
    )
    require_metric(events, "celery_task_duration_seconds", "ingest_html_job")
    job_service.fail.assert_called_once_with(JOB_ID, "boom")
    assert ("status", JOB_ID, JobStatus.completed) not in events
