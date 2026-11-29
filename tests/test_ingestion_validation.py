"""Tests for the shared ingestion clean/chunk validation guard."""

from unittest.mock import MagicMock

import pytest

from app.api.extraction.exceptions import EmptySourceContentError
from app.api.retrieval_engine.exceptions import ChunkingError
from app.api.retrieval_engine.ingestion_service import _clean_and_chunk

from tests.ingestion_fixtures import URL, cleaner


def test_clean_and_chunk_returns_cleaner_chunks(cleaner: MagicMock) -> None:
    chunks = _clean_and_chunk("<html>raw</html>", cleaner, "edited.pdf")

    cleaner.clean.assert_called_once_with("<html>raw</html>")
    cleaner.chunk.assert_called_once_with("clean content")
    assert chunks == cleaner.chunk.return_value


@pytest.mark.parametrize("label", ["edited.pdf", URL])
@pytest.mark.parametrize("cleaned", ["", "   \n"])
def test_clean_and_chunk_rejects_blank_content(
    cleaner: MagicMock, label: str, cleaned: str
) -> None:
    cleaner.clean.return_value = cleaned

    with pytest.raises(EmptySourceContentError) as exc:
        _clean_and_chunk("raw", cleaner, label)

    assert str(exc.value) == f"Empty content for URL: {label}"
    cleaner.chunk.assert_not_called()


def test_clean_and_chunk_rejects_empty_chunks(cleaner: MagicMock) -> None:
    cleaner.chunk.return_value = []

    with pytest.raises(ChunkingError, match="Chunking error: No chunks generated"):
        _clean_and_chunk("raw", cleaner, "edited.pdf")

    cleaner.chunk.assert_called_once_with("clean content")
