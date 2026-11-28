"""
Abstracción para el reranking de resultados de búsqueda.
"""

from typing import Protocol

from app.infrastructure.storage.interfaces import VectorStoreInterface


class RerankerInterface(Protocol):
    """Protocol for reranker implementations."""

    def rerank(self, query: str, results: list, limit: int) -> list:
        """Rerank search results and return at most ``limit`` of them."""
        ...


class Reranker:
    """
    Reranker que usa el modelo de cross-encoder para reordenar resultados.
    """

    def __init__(self, vector_store: VectorStoreInterface) -> None:
        self.vector_store = vector_store

    def rerank(self, query: str, results: list, limit: int) -> list:
        """Rerank results using the configured model, capped at ``limit``."""
        if not results:
            return []

        return self.vector_store.rerank(query, results, limit)
