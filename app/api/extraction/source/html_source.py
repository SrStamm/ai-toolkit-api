"""HTML source extraction."""

from app.api.extraction.source.http_source import HTTPSource


class HTMLSource(HTTPSource):
    """Fetch HTML content from a URL."""
