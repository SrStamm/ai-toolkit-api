"""Tests for ingestion paths using the shared clean/chunk guard."""

from unittest.mock import MagicMock

import pytest

from app.api.extraction.exceptions import EmptySourceContentError, SourceException
from app.api.extraction.schema import ChunkWithMetadata
from app.api.retrieval_engine.exceptions import ChunkingError
from app.api.retrieval_engine.ingestion_service import IngestionService

from tests.ingestion_fixtures import (
    PATH_LABELS,
    PATHS,
    _invoke,
    _patch_source_factory,
    cleaner,
    service,
    upload,
)


@pytest.mark.parametrize(("path", "label"), PATH_LABELS)
@pytest.mark.parametrize(
    ("cleaned", "chunks", "expected"),
    [("   ", None, EmptySourceContentError), ("clean content", [], ChunkingError)],
)
@pytest.mark.asyncio
async def test_call_paths_enforce_guard(
    path: str,
    label: str,
    cleaned: str,
    chunks: list[ChunkWithMetadata] | None,
    expected: type[Exception],
    service: IngestionService,
    cleaner: MagicMock,
    upload: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify the shared guard across all four ingestion paths.

    Args:
        path: Ingestion path under test.
        label: Source label expected in the empty-content error.
        cleaned: Value returned by the cleaner double.
        chunks: Value returned by the chunker double.
        expected: Exception type raised by the guard.
        service: Ingestion service under test.
        cleaner: Cleaner double configured by the test.
        upload: Upload double used by PDF paths.
        monkeypatch: Pytest patching fixture.

    Returns:
        None.
    """
    cleaner.clean.return_value = cleaned
    cleaner.chunk.return_value = chunks
    _patch_source_factory(monkeypatch, cleaner, is_pdf=path.startswith("pdf"))

    with pytest.raises(expected) as exc:
        await _invoke(service, path, upload)

    if expected is EmptySourceContentError:
        assert str(exc.value) == f"Empty content for URL: {label}"
        cleaner.chunk.assert_not_called()
    else:
        assert str(exc.value) == "Chunking error: No chunks generated"
        cleaner.chunk.assert_called_once_with("clean content")


@pytest.mark.parametrize("path", PATHS)
@pytest.mark.asyncio
async def test_call_paths_forward_chunks_to_pipeline(
    path: str,
    service: IngestionService,
    cleaner: MagicMock,
    upload: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify that each ingestion path forwards chunks to the pipeline.

    Args:
        path: Ingestion path under test.
        service: Ingestion service under test.
        cleaner: Cleaner double configured by the test.
        upload: Upload double used by PDF paths.
        monkeypatch: Pytest patching fixture.

    Returns:
        None.
    """
    captured: dict[str, object] = {}

    async def capture(**kwargs: object) -> dict[str, int]:
        """Capture the arguments passed to the ingestion pipeline."""
        captured.update(kwargs)
        return {"chunks_processed": 1, "new": 1, "updated": 0}

    monkeypatch.setattr(service, "_process_ingestion", capture)
    _patch_source_factory(monkeypatch, cleaner, is_pdf=path.startswith("pdf"))

    await _invoke(service, path, upload)

    assert captured["chunks"] == cleaner.chunk.return_value


@pytest.mark.parametrize(
    ("path", "level", "event"),
    [
        ("pdf_sync", None, None),
        ("pdf_stream", "error", "PDF extraction failed"),
        ("url_sync", "warning", "Source extraction failed"),
        ("url_stream", "warning", "Source extraction failed"),
    ],
)
@pytest.mark.asyncio
async def test_extraction_failure_logging_is_unchanged(
    path: str,
    level: str | None,
    event: str | None,
    service: IngestionService,
    cleaner: MagicMock,
    upload: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify extraction-failure logging levels for PDF and URL paths.

    Args:
        path: Ingestion path under test.
        level: Expected logger method name, or None when no log is expected.
        event: Expected log event name, or None when no log is expected.
        service: Ingestion service under test.
        cleaner: Cleaner double configured by the test.
        upload: Upload double used by PDF paths.
        monkeypatch: Pytest patching fixture.

    Returns:
        None.
    """
    logger = MagicMock()
    service.logger = logger
    _patch_source_factory(monkeypatch, cleaner, is_pdf=path.startswith("pdf"),
                          failure=SourceException())

    with pytest.raises(SourceException):
        await _invoke(service, path, upload)

    if level is None:
        assert logger.mock_calls == []
    else:
        log_call = getattr(logger, level)
        log_call.assert_called_once()
        assert log_call.call_args.args[0] == event
