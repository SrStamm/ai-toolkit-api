"""Characterization tests for the file ingestion Celery task."""

from pathlib import Path

import pytest

from app.api.retrieval_engine.jobs.schemas import JobStatus
from tests.celery_job_harness import (
    Events,
    install_cleanup,
    install_metrics,
    install_observers,
    install_rag_service,
    require_events,
    require_info_log,
    require_metric,
)

JOB_ID = "job-1"


def test_success_records_full_lifecycle_and_cleans_up(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """File success keeps status transitions, PDF payload and cleanup.

    Args:
        monkeypatch: Pytest fixture used to replace task collaborators.
        tmp_path: Pytest fixture providing the upload's temporary directory.

    Returns:
        None.
    """
    events: Events = []
    install_metrics(monkeypatch, events)
    job_service = install_observers(monkeypatch, events)
    rag_service = install_rag_service(monkeypatch, events, method="ingest_pdf_file")
    install_cleanup(monkeypatch, events)
    file_path = tmp_path / "doc.pdf"
    file_path.write_bytes(b"pdf-bytes")

    from app.api.retrieval_engine.jobs import celery_tasks as tasks

    tasks.ingest_file_job.run(
        JOB_ID,
        str(file_path),
        "pdf:abc",
        "python",
        "rag",
        display_name="report.pdf",
        replaces_source="pdf:old",
    )

    require_events(
        events,
        ("status", JOB_ID, JobStatus.running),
        ("progress", JOB_ID, 10, "Starting document ingesting"),
        (
            "ingest_pdf_file",
            {
                "source": "pdf:abc",
                "domain": "python",
                "topic": "rag",
                "display_name": "report.pdf",
                "replaces_source": "pdf:old",
                "filename": "doc.pdf",
                "content": b"pdf-bytes",
            },
        ),
        ("progress", JOB_ID, 60, "processing"),
        ("progress", JOB_ID, 100, "completed"),
        ("status", JOB_ID, JobStatus.completed),
        ("cleanup", str(file_path)),
    )
    require_info_log(
        events, "ingest_job_started", job_id=JOB_ID, file_path=str(file_path)
    )
    require_info_log(
        events, "ingest_job_progress", job_id=JOB_ID, progress=60, step="processing"
    )
    require_info_log(events, "ingest_job_success", job_id=JOB_ID)
    require_metric(events, "celery_tasks_total", "ingest_file_job", "success")
    require_metric(events, "celery_task_duration_seconds", "ingest_file_job")
    assert events.index(("status", JOB_ID, JobStatus.running)) < events.index(
        ("status", JOB_ID, JobStatus.completed)
    )
    job_service.fail.assert_not_called()
    rag_service.ingest_pdf_file.assert_awaited_once()
    assert not file_path.exists()


def test_failure_swallows_and_cleans_up(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """File failure logs, fails the job, cleans up and swallows the exception.

    Args:
        monkeypatch: Pytest fixture used to replace task collaborators.
        tmp_path: Pytest fixture providing the upload's temporary directory.

    Returns:
        None.
    """
    events: Events = []
    install_metrics(monkeypatch, events)
    job_service = install_observers(monkeypatch, events)
    install_rag_service(
        monkeypatch,
        events,
        method="ingest_pdf_file",
        failure=RuntimeError("boom"),
    )
    install_cleanup(monkeypatch, events)
    file_path = tmp_path / "doc.pdf"
    file_path.write_bytes(b"pdf-bytes")

    from app.api.retrieval_engine.jobs import celery_tasks as tasks

    result = tasks.ingest_file_job.run(JOB_ID, str(file_path), "pdf:abc", "d", "t")

    require_events(
        events,
        ("status", JOB_ID, JobStatus.running),
        ("log_error", "ingest_job_failed", "boom", True),
        ("fail", JOB_ID, "boom"),
        ("cleanup", str(file_path)),
    )
    require_metric(events, "celery_tasks_total", "ingest_file_job", "error")
    require_metric(
        events, "documents_ingested_total", source_type="pdf", status="error"
    )
    require_metric(events, "celery_task_duration_seconds", "ingest_file_job")
    assert result is None
    assert events.index(("fail", JOB_ID, "boom")) < events.index(
        ("cleanup", str(file_path))
    )
    job_service.fail.assert_called_once_with(JOB_ID, "boom")
    assert not file_path.exists()
