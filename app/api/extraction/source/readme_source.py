"""README source extraction."""

from app.api.extraction.source.http_source import HTTPSource


class READMESource(HTTPSource):
    """Fetch README content from a URL."""
