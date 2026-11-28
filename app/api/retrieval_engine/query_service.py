"""
Servicio para queries y respuestas del pipeline RAG.
"""

import asyncio
import json
import time
from collections.abc import AsyncIterator
from typing import TypedDict
from uuid import UUID

import structlog
from pydantic import ValidationError

from app.api.retrieval_engine.schemas.query import (
    LLMAnswer,
    Metadata,
    QueryResponse,
)
from app.api.retrieval_engine.schemas.response import Citation
from app.api.retrieval_engine.prompt import PROMPT_TEMPLATE, PROMPT_TEMPLATE_CHAT
from app.api.retrieval_engine.reranker import Reranker
from app.api.retrieval_engine.metrics_collector import MetricsCollector
from app.infrastructure.storage.interfaces import FilterContext, VectorStoreInterface
from app.infrastructure.storage.hybrid_ai import HybridEmbeddingService
from app.application.llm.client import LLMClient

# Candidate retrieval is independent of the number of chunks a caller receives.
CANDIDATE_LIMIT = 20
# ask() and chat_stream() keep their own prompt budget, regardless of public top_k.
ASK_CONTEXT_LIMIT = 5


class _TraceableChunk(TypedDict):
    """One reranked hit serialized for both the prompt and internal citations."""

    marker: str
    source: str
    section: str | None
    text: str
    chunk_index: int
    chunk_id: str


class QueryService:
    """
    Responsable de las queries al vector store y generación de respuestas.
    """

    def __init__(
        self,
        llm_client: LLMClient,
        vector_store: VectorStoreInterface,
        embed_service: HybridEmbeddingService,
        reranker: Reranker,
        metrics: MetricsCollector,
    ) -> None:
        self.llm_client = llm_client
        self.vector_store = vector_store
        self.embed_service = embed_service
        self.reranker = reranker
        self.metrics = metrics
        self.logger = structlog.get_logger()

    def retrieve(self, text: str, domain: str | None, topic: str | None) -> list:
        """Retrieve relevant chunks from vector store."""
        # Generate query embedding
        vector_query = self.embed_service.embed(text, query=True)

        # Build filter context
        context = FilterContext()
        if domain:
            context.domain = domain.lower()
        if topic:
            context.topic = topic.lower()

        # Search
        start_search = time.perf_counter()
        result = self.vector_store.query(
            vector_query, limit=CANDIDATE_LIMIT, filter_context=context
        )
        duration = time.perf_counter() - start_search

        # Log metrics
        self.metrics.log_vector_search(
            query=text,
            domain=domain,
            topic=topic,
            chunks_found=len(result),
            duration_seconds=duration,
        )

        return result

    def _build_traceable_chunks(self, hits: list) -> list[_TraceableChunk]:
        """Number reranked hits once for context blocks and citation objects."""
        return [
            _TraceableChunk(
                marker=f"[{index}]",
                source=hit.payload["source"],
                section=hit.payload.get("section"),
                text=hit.payload["text"],
                chunk_index=hit.payload.get("chunk_index", 0),
                chunk_id=str(hit.id),
            )
            for index, hit in enumerate(hits, start=1)
        ]

    def _build_context(self, chunks: list[_TraceableChunk]) -> str:
        """Format traceable chunks into numbered context blocks."""
        return "\n\n".join(
            f"{chunk['marker']}\n"
            + json.dumps(
                {
                    key: value
                    for key, value in chunk.items()
                    if key != "marker" and value is not None
                },
                ensure_ascii=False,
            )
            for chunk in chunks
        )

    def _build_source_names(self, chunks: list[_TraceableChunk]) -> list[str]:
        """Build deduplicated source names in first-seen order."""
        seen: set[str] = set()
        source_names: list[str] = []

        for chunk in chunks:
            source = chunk["source"]
            if source not in seen:
                seen.add(source)
                source_names.append(source)

        return source_names

    def _build_citation_objects(
        self, chunks: list[_TraceableChunk]
    ) -> list[Citation]:
        """Build one citation object per traceable chunk."""
        return [
            Citation(
                source=chunk["source"],
                chunk_index=chunk["chunk_index"],
                text=chunk["text"],
            )
            for chunk in chunks
        ]

    def get_context(
        self,
        query: str,
        top_k: int = 5,
        domain: str | None = None,
        topic: str | None = None,
    ) -> tuple[str, list[str]]:
        """
        Retrieve reranked context + citations without generating an answer.

        Exposed for external agent runtimes (ts-agent) that run their own
        LLM loop and only need the knowledge-base context.

        Args:
            query: User's query string.
            top_k: Maximum number of chunks to include in the context.
            domain: Optional domain filter.
            topic: Optional topic filter.

        Returns:
            Tuple of (formatted context string, list of citations).
        """
        query_result = self.retrieve(text=query, domain=domain, topic=topic)
        if not query_result:
            return "", []

        # Rerank every candidate first, then apply the public top_k.
        rerank_result = self.reranker.rerank(
            query, query_result, limit=CANDIDATE_LIMIT
        )[:top_k]
        traceable_chunks = self._build_traceable_chunks(rerank_result)
        return self._build_context(traceable_chunks), self._build_source_names(
            traceable_chunks
        )

    def _parse_answer(self, content: str) -> str:
        """Parse LLM answer from response."""
        try:
            parsed = LLMAnswer.model_validate_json(content)
            return parsed.answer
        except ValidationError:
            return content

    def ask(
        self,
        session_id: UUID,
        user_question: str,
        domain: str | None = None,
        topic: str | None = None,
    ) -> QueryResponse:
        """Synchronous RAG query."""
        start_pipeline = time.perf_counter()

        # Retrieve relevant chunks
        query_result = self.retrieve(user_question, domain, topic)
        self.logger.info("query_chunks_retrieved", quantity=len(query_result))

        if not query_result:
            self.logger.info(
                "no_rag_results",
                domain=domain,
                topic=topic,
                user_question=user_question,
            )
            return QueryResponse(
                answer="I don't have enough information to answer that question.",
                citations=[],
                metadata=Metadata(tokens=0, cost=0.0),
            )

        # Rerank
        rerank_result = self.reranker.rerank(
            user_question, query_result, limit=ASK_CONTEXT_LIMIT
        )
        self.logger.info("chunks_reranked", quantity=len(rerank_result))

        # Build context
        traceable_chunks = self._build_traceable_chunks(rerank_result)
        context = self._build_context(traceable_chunks)

        # Generate answer
        prompt = PROMPT_TEMPLATE_CHAT.format(context=context, question=user_question)
        response = self.llm_client.generate_content(prompt)

        # Log metrics
        self.metrics.log_llm_usage(response, stream=False)
        self.metrics.log_pipeline_duration(
            operation="ask",
            domain=domain,
            topic=topic,
            duration_seconds=time.perf_counter() - start_pipeline,
        )

        # Parse answer
        answer = self._parse_answer(response.content)

        # Build citations
        citations = self._build_citation_objects(traceable_chunks)

        # Track costs
        self.metrics.log_cost_tracking(
            session_id=session_id,
            total_tokens=response.usage.total_tokens,
            total_cost=response.cost.total_cost,
        )

        return QueryResponse(
            answer=answer,
            citations=citations,
            metadata=Metadata(
                tokens=response.usage.total_tokens,
                cost=response.cost.total_cost,
                model=response.model,
                provider=response.provider,
            ),
        )

    async def chat_stream(
        self,
        session_id: UUID,
        user_question: str,
        domain: str | None = None,
        topic: str | None = None,
    ) -> AsyncIterator[str]:
        """Streaming RAG query."""
        start_pipeline = time.perf_counter()

        # Embedding and Qdrant I/O are blocking; keep them off the event loop.
        query_result = await asyncio.to_thread(
            self.retrieve, user_question, domain, topic
        )
        self.logger.info("query_chunks_retrieved", quantity=len(query_result))

        if not query_result:
            yield f"data: {json.dumps({'type': 'error', 'content': 'No results found'})}\n\n"
            return

        # Reranking is also synchronous CPU-bound work.
        rerank_result = await asyncio.to_thread(
            self.reranker.rerank,
            user_question,
            query_result,
            limit=ASK_CONTEXT_LIMIT,
        )
        self.logger.info("chunks_reranked", quantity=len(rerank_result))

        # Build context
        traceable_chunks = self._build_traceable_chunks(rerank_result)
        context = self._build_context(traceable_chunks)

        # Generate answer (streaming)
        prompt = PROMPT_TEMPLATE.format(context=context, question=user_question)

        final_response = None
        async for chunk, response_data in self.llm_client.generate_content_stream(
            prompt
        ):
            if response_data:
                final_response = response_data
            else:
                yield f"data: {json.dumps({'type': 'content', 'content': chunk})}\n\n"
                await asyncio.sleep(0)  # Allow other tasks to run

        # Log metrics
        if final_response:
            self.metrics.log_llm_usage(final_response, stream=True)
            self.metrics.log_cost_tracking(
                session_id=session_id,
                total_tokens=final_response.usage.total_tokens,
                total_cost=final_response.cost.total_cost,
            )

        self.metrics.log_pipeline_duration(
            operation="ask_stream",
            domain=domain,
            topic=topic,
            duration_seconds=time.perf_counter() - start_pipeline,
        )

        # Send citations
        citations = self._build_citation_objects(traceable_chunks)
        yield f"data: {json.dumps({'type': 'citations', 'citations': [c.model_dump() for c in citations]})}\n\n"

        # Send metadata
        if final_response:
            metadata_dict = {
                "type": "metadata",
                "tokens": final_response.usage.total_tokens,
                "cost": final_response.cost.total_cost,
                "model": final_response.model,
                "estimated": True,
            }
            yield f"data: {json.dumps(metadata_dict)}\n\n"

        yield f"data: {json.dumps({'type': 'done'})}\n\n"
