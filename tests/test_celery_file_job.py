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
)

JOB_ID = "job-1"


def test_success_records_full_lifecycle_and_cleans_up(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """File success keeps metric-before-status order and removes the upload.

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

    assert events == [
        ("log_info", "ingest_job_started", {
            "job_id": JOB_ID, "file_path": str(file_path),
        }),
        ("status", JOB_ID, JobStatus.running),
        ("progress", JOB_ID, 10, "Starting document ingesting"),
        ("ingest_pdf_file", {
            "source": "pdf:abc",
            "domain": "python",
            "topic": "rag",
            "display_name": "report.pdf",
            "replaces_source": "pdf:old",
            "filename": "doc.pdf",
            "content": b"pdf-bytes",
        }),
        ("log_info", "ingest_job_progress", {
            "job_id": JOB_ID, "progress": 60, "step": "processing",
        }),
        ("progress", JOB_ID, 60, "processing"),
        ("log_info", "ingest_job_success", {"job_id": JOB_ID}),
        ("celery_tasks_total", ("ingest_file_job", "success"), {}, (), {}),
        ("progress", JOB_ID, 100, "completed"),
        ("status", JOB_ID, JobStatus.completed),
        ("cleanup", str(file_path)),
        ("celery_task_duration_seconds", ("ingest_file_job",), {}, (2.5,), {}),
    ]
    job_service.fail.assert_not_called()
    rag_service.ingest_pdf_file.assert_awaited_once()
    assert not file_path.exists()


def test_failure_swallows_and_cleans_up(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """File failure logs and fails the job, then swallows the exception.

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

    assert result is None
    assert events[-6:] == [
        ("log_error", "ingest_job_failed", "boom", True),
        ("fail", JOB_ID, "boom"),
        ("celery_tasks_total", ("ingest_file_job", "error"), {}, (), {}),
        ("documents_ingested_total", (), {"source_type": "pdf", "status": "error"}, (), {}),
        ("cleanup", str(file_path)),
        ("celery_task_duration_seconds", ("ingest_file_job",), {}, (2.5,), {}),
    ]
    job_service.fail.assert_called_once_with(JOB_ID, "boom")
    assert not file_path.exists()
