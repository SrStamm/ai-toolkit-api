"""Tests for HTTP-based extraction sources."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.api.extraction.source.html_source import HTMLSource
from app.api.extraction.source.readme_source import READMESource


@pytest.mark.asyncio
async def test_html_and_readme_sources_extract_same_content() -> None:
    response = MagicMock()
    response.text = "  # README\n\nContent with symbols: <&>  "
    response.raise_for_status.return_value = None

    client = AsyncMock()
    client.get.return_value = response
    client_context = MagicMock()
    client_context.__aenter__ = AsyncMock(return_value=client)
    client_context.__aexit__ = AsyncMock(return_value=None)

    with patch(
        "app.api.extraction.source.http_source.httpx.AsyncClient",
        return_value=client_context,
    ) as async_client_cls:
        html_result = await HTMLSource().extract("https://example.com/page")
        readme_result = await READMESource().extract("https://example.com/page")

    assert html_result == readme_result == response.text
    assert async_client_cls.call_count == 2
