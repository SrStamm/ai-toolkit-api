"""Guards for removed legacy ingestion and embedding paths."""

import importlib.util

from app.api.retrieval_engine.jobs import celery_tasks  # noqa: F401
from app.core.celery_app import celery_app


def test_orphan_reindex_task_is_not_registered() -> None:
    assert not any(
        name.endswith(".reindex_document_task") for name in celery_app.tasks
    )


def test_ingestion_tasks_are_still_registered() -> None:
    names = tuple(celery_app.tasks)
    assert any(name.endswith(".ingest_file_job") for name in names)
    assert any(name.endswith(".ingest_html_job") for name in names)


def test_legacy_csv_source_module_is_gone() -> None:
    assert importlib.util.find_spec("app.api.extraction.source.csv_source") is None


def test_legacy_local_embedding_module_is_gone() -> None:
    assert importlib.util.find_spec("app.infrastructure.storage.local_ai") is None
