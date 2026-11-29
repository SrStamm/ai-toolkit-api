"""Shared fixtures and helpers for ingestion validation tests."""

from collections.abc import AsyncIterator
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.api.extraction.schema import ChunkWithMetadata
from app.api.retrieval_engine.ingestion_service import IngestionService

URL = "https://example.com/docs"
PATH_LABELS = [
    ("pdf_sync", "edited.pdf"), ("pdf_stream", "edited.pdf"),
    ("url_sync", URL), ("url_stream", URL),
]
PATHS = [path for path, _ in PATH_LABELS]

@pytest.fixture
def service() -> IngestionService:
    """Return an ingestion service backed by mocks."""
    return IngestionService(vector_store=MagicMock(), embed_service=MagicMock())


@pytest.fixture
def cleaner() -> MagicMock:
    """Return a cleaner double with usable output."""
    cleaner = MagicMock()
    cleaner.clean.return_value = "clean content"
    cleaner.chunk.return_value = [ChunkWithMetadata(text="clean content")]
    return cleaner


@pytest.fixture
def upload() -> MagicMock:
    """Return an upload double with a stable filename."""
    file = MagicMock()
    file.filename = "edited.pdf"
    return file


def _patch_source_factory(
    monkeypatch: pytest.MonkeyPatch,
    cleaner: MagicMock,
    *,
    is_pdf: bool,
    raw_data: str = "raw",
    failure: Exception | None = None,
) -> None:
    """Patch the source factory with a configured extractor double.

    Args:
        monkeypatch: Pytest fixture used to replace the factory method.
        cleaner: Cleaner double returned by the patched factory.
        is_pdf: Whether to patch the PDF factory instead of the URL factory.
        raw_data: Text returned by the extractor double.
        failure: Exception raised by the extractor double instead of text.

    Returns:
        None.
    """
    extractor = MagicMock()
    extractor.extract = AsyncMock(return_value=raw_data, side_effect=failure)
    module = "app.api.retrieval_engine.ingestion_service.SourceFactory."
    if is_pdf:
        monkeypatch.setattr(
            module + "get_pdf_cleaner", lambda: (extractor, cleaner)
        )
    else:
        monkeypatch.setattr(
            module + "get_extractor_and_cleaner", lambda _url: (extractor, cleaner)
        )


async def _last_event(stream: AsyncIterator[dict]) -> dict:
    """Consume a streaming ingestion generator and return its final event."""
    events = [event async for event in stream]
    return events[-1]


async def _invoke(service: IngestionService, path: str, upload: MagicMock) -> dict:
    is_pdf, stream = path.startswith("pdf"), path.endswith("_stream")
    if is_pdf:
        call = service.ingest_pdf_file_stream if stream else service.ingest_pdf_file
        result = call(file=upload, source="pdf:new", domain="python", topic="rag")
    else:
        call = service.ingest_document_stream if stream else service.ingest_document
        result = call(url=URL, source=URL, domain="python", topic="rag")
    return await _last_event(result) if stream else await result
