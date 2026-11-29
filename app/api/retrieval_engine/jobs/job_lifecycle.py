"""Shared lifecycle for Celery ingestion jobs."""

import traceback
from collections.abc import Awaitable, Callable
from types import ModuleType

import structlog
from prometheus_client import Counter, Histogram

from app.api.retrieval_engine.jobs.job_service import JobService
from app.api.retrieval_engine.jobs.schemas import JobStatus

ProgressReporter = Callable[[int, str], Awaitable[None]]
CleanupCallback = Callable[[], None]
IngestRunner = Callable[[ProgressReporter], None]


class JobMetrics:
    """Prometheus metrics used by an ingestion job lifecycle."""

    def __init__(
        self, tasks_total: Counter, documents_total: Counter, duration: Histogram
    ) -> None:
        """Store the counters and histogram for one task invocation.

        Args:
            tasks_total: Counter labeled by task name and outcome.
            documents_total: Counter labeled by source type and outcome.
            duration: Histogram labeled by task name.
        """
        self.tasks_total = tasks_total
        self.documents_total = documents_total
        self.duration = duration


def _record_failure_metrics(metrics: JobMetrics, task_name: str, source_type: str) -> None:
    """Record task and source failure counters."""
    metrics.tasks_total.labels(task_name, "error").inc()
    metrics.documents_total.labels(source_type=source_type, status="error").inc()


def run_ingest_job(
    *,
    job_id: str,
    task_name: str,
    source_type: str,
    job_service: JobService,
    run_ingest: IngestRunner,
    start_fields: dict[str, object],
    metrics: JobMetrics,
    logger: structlog.stdlib.BoundLogger,
    clock: ModuleType,
    success_metric_before_status: bool,
    failure_metric_before_log: bool,
    cleanup: CleanupCallback | None = None,
    reraise: bool = False,
) -> None:
    """Run the shared lifecycle of an ingestion task.

    Args:
        job_id: Job identifier.
        task_name: Metric label for the task.
        source_type: Metric label for the source.
        job_service: Status, progress and failure service.
        run_ingest: Ingestion callback with progress reporting.
        start_fields: Extra fields for the start log event.
        metrics: Counters and histogram for this task.
        logger: Structured logger used for lifecycle events.
        clock: Clock providing ``perf_counter``.
        success_metric_before_status: Counter before completion updates.
        failure_metric_before_log: Counters before the error log.
        cleanup: Optional cleanup callback.
        reraise: Whether to re-raise after failing.

    Returns:
        None.
    """
    task_start = clock.perf_counter()
    logger.info("ingest_job_started", job_id=job_id, **start_fields)

    try:
        job_service.update_status(job_id, JobStatus.running)
        job_service.update_progress(job_id, 10, "Starting document ingesting")

        async def tracker(percent: int, message: str) -> None:
            logger.info(
                "ingest_job_progress", job_id=job_id, progress=percent, step=message
            )
            job_service.update_progress(job_id, percent, message)

        run_ingest(tracker)
        logger.info("ingest_job_success", job_id=job_id)

        if success_metric_before_status:
            metrics.tasks_total.labels(task_name, "success").inc()
        job_service.update_progress(job_id, 100, "completed")
        job_service.update_status(job_id, JobStatus.completed)
        if not success_metric_before_status:
            metrics.tasks_total.labels(task_name, "success").inc()
    except Exception as e:
        if failure_metric_before_log:
            _record_failure_metrics(metrics, task_name, source_type)
        tb_str = "".join(traceback.format_exception(type(e), e, e.__traceback__))
        logger.error("ingest_job_failed", job_id=job_id, error=str(e), traceback=tb_str)
        job_service.fail(job_id, str(e))
        if not failure_metric_before_log:
            _record_failure_metrics(metrics, task_name, source_type)
        if reraise:
            raise
    finally:
        if cleanup is not None:
            cleanup()
        task_end = clock.perf_counter() - task_start
        metrics.duration.labels(task_name).observe(task_end)
