# celery tasks - wrapper

import asyncio
import os
import time
from collections.abc import Awaitable, Callable

from fastapi import UploadFile
import structlog

from app.domain.source_identity import canonicalize_source_for_lookup

from app.api.retrieval_engine.jobs.job_lifecycle import JobMetrics, run_ingest_job
from app.api.retrieval_engine.jobs.job_service import JobService
from app.api.retrieval_engine.service import RAGService, get_rag_service
from app.core.celery_app import celery_app
from app.infrastructure.metrics import (
    celery_task_duration_seconds,
    celery_tasks_total,
    documents_ingested_total,
)

logger = structlog.get_logger()

ProgressReporter = Callable[[int, str], Awaitable[None]]


@celery_app.task(bind=True)
def ingest_html_job(self, job_id: str, ingest_data: dict) -> None:
    """Ingest a URL-backed document in a Celery job.

    Args:
        self: Bound Celery task instance.
        job_id: Job identifier.
        ingest_data: Serialized ingestion request.

    Returns:
        None.
    """
    job_service = JobService()
    rag_service: RAGService = get_rag_service()

    def run_ingest(tracker: ProgressReporter) -> None:
        source = canonicalize_source_for_lookup(ingest_data["url"])
        asyncio.run(
            rag_service.ingest_document(
                url=ingest_data["url"],
                source=source,
                domain=ingest_data["domain"],
                topic=ingest_data["topic"],
                progress_callback=tracker,
                replaces_source=ingest_data.get("replaces_source"),
            )
        )

    run_ingest_job(
        job_id=job_id,
        task_name="ingest_html_job",
        source_type="url",
        job_service=job_service,
        run_ingest=run_ingest,
        start_fields={"url": ingest_data.get("url")},
        metrics=JobMetrics(
            celery_tasks_total, documents_ingested_total, celery_task_duration_seconds
        ),
        logger=logger,
        clock=time,
        success_metric_before_status=False,
        failure_metric_before_log=True,
        reraise=True,
    )


@celery_app.task(bind=True)
def ingest_file_job(
    self,
    job_id: str,
    file_path: str,
    source: str,
    domain: str,
    topic: str,
    display_name: str | None = None,
    replaces_source: str | None = None,
) -> None:
    """Ingest an uploaded PDF in a Celery job.

    Args:
        self: Bound Celery task instance.
        job_id: Job identifier.
        file_path: Path of the uploaded file to ingest.
        source: Canonical source key of the PDF.
        domain: Target domain.
        topic: Target topic.
        display_name: Optional human-readable file name.
        replaces_source: Optional source key replaced by the ingestion.

    Returns:
        None.
    """
    job_service = JobService()
    rag_service: RAGService = get_rag_service()

    def cleanup() -> None:
        if os.path.exists(file_path):
            os.remove(file_path)

    def run_ingest(tracker: ProgressReporter) -> None:
        with open(file_path, "rb") as f:
            fake_upload_file = UploadFile(file=f, filename=os.path.basename(file_path))

            asyncio.run(
                rag_service.ingest_pdf_file(
                    file=fake_upload_file,
                    source=source,
                    domain=domain,
                    topic=topic,
                    progress_callback=tracker,
                    display_name=display_name,
                    replaces_source=replaces_source,
                )
            )

    run_ingest_job(
        job_id=job_id,
        task_name="ingest_file_job",
        source_type="pdf",
        job_service=job_service,
        run_ingest=run_ingest,
        start_fields={"file_path": file_path},
        cleanup=cleanup,
        metrics=JobMetrics(
            celery_tasks_total, documents_ingested_total, celery_task_duration_seconds
        ),
        logger=logger,
        clock=time,
        success_metric_before_status=True,
        failure_metric_before_log=False,
        reraise=False,
    )
