"""Unit tests for the query service's context and citation contract."""

import asyncio
import json
from collections.abc import AsyncIterator
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest

from app.api.retrieval_engine.exceptions import VectorStoreError
from app.api.retrieval_engine.query_service import QueryService
from app.api.retrieval_engine.reranker import Reranker
from app.api.retrieval_engine.schemas.query import Citation, QueryResponse
from app.infrastructure.storage.qdrant_client import QdrantStore


def _chunk(
    text: str,
    source: str,
    chunk_index: int | None = None,
    section: str | None = None,
    chunk_id: str | None = None,
) -> SimpleNamespace:
    """Build a scored-point double with the payload shape used by Qdrant."""
    payload = {"text": text, "source": source}
    if section is not None:
        payload["section"] = section
    if chunk_index is not None:
        payload["chunk_index"] = chunk_index
    return SimpleNamespace(id=chunk_id or f"id-{text}", payload=payload)


def _context_blocks(context: str) -> list[tuple[str, dict[str, object]]]:
    """Parse serialized context into marker and payload pairs."""
    blocks: list[tuple[str, dict[str, object]]] = []
    for block in context.split("\n\n"):
        marker, serialized = block.split("\n", 1)
        blocks.append((marker, json.loads(serialized)))
    return blocks


def _prompt_context(prompt: str) -> str:
    """Extract the context section from a formatted RAG prompt."""
    return prompt.split("Context:\n", 1)[1].split("\n\nQuestion:", 1)[0]


def _llm_response() -> SimpleNamespace:
    """Build an LLM response double with explicit, valid usage values."""
    return SimpleNamespace(
        content='{"answer": "an answer"}',
        usage=SimpleNamespace(
            prompt_tokens=10, completion_tokens=5, total_tokens=15
        ),
        cost=SimpleNamespace(input_cost=0.001, output_cost=0.002, total_cost=0.003),
        model="test-model",
        provider="test",
    )


async def _stream_response(
    response: SimpleNamespace,
) -> AsyncIterator[tuple[str, SimpleNamespace | None]]:
    """Yield a content chunk followed by the final LLM response."""
    yield "an answer", None
    yield "", response


def _build_service(
    results: list[SimpleNamespace],
) -> tuple[QueryService, MagicMock, MagicMock, MagicMock, MagicMock]:
    """Create a query service with mock collaborators and fixed search results."""
    llm_client = MagicMock()
    vector_store = MagicMock()
    embed_service = MagicMock()
    reranker = MagicMock()
    metrics = MagicMock()
    vector_store.query.return_value = results
    reranker.rerank.return_value = results
    service = QueryService(
        llm_client, vector_store, embed_service, reranker, metrics
    )
    return service, vector_store, embed_service, reranker, metrics


def test_get_context_builds_numbered_context() -> None:
    chunks = [_chunk("first", "a.pdf"), _chunk("second", "b.pdf")]
    service, _, _, _, _ = _build_service(chunks)

    context, _ = service.get_context("question")

    assert _context_blocks(context) == [
        (
            "[1]",
            {
                "source": "a.pdf",
                "text": "first",
                "chunk_index": 0,
                "chunk_id": "id-first",
            },
        ),
        (
            "[2]",
            {
                "source": "b.pdf",
                "text": "second",
                "chunk_index": 0,
                "chunk_id": "id-second",
            },
        ),
    ]


def test_get_context_deduplicates_citations_in_first_seen_order() -> None:
    chunks = [
        _chunk("one", "a.pdf"),
        _chunk("two", "b.pdf"),
        _chunk("three", "a.pdf"),
        _chunk("four", "c.pdf"),
    ]
    service, _, _, _, _ = _build_service(chunks)

    _, citations = service.get_context("question")

    assert citations == ["a.pdf", "b.pdf", "c.pdf"]


def test_get_context_returns_empty_result_when_store_is_empty() -> None:
    service, _, _, _, _ = _build_service([])

    assert service.get_context("question") == ("", [])


def test_get_context_skips_reranking_when_store_is_empty() -> None:
    service, _, _, reranker, _ = _build_service([])

    service.get_context("question")

    reranker.rerank.assert_not_called()


def test_retrieve_embeds_the_query_in_query_mode() -> None:
    service, _, embed_service, _, _ = _build_service([])

    service.get_context("question")

    embed_service.embed.assert_called_once_with("question", query=True)


def test_retrieve_queries_the_store_with_limit_20() -> None:
    service, vector_store, _, _, _ = _build_service([])

    service.get_context("question")

    assert vector_store.query.call_args.kwargs["limit"] == 20


def test_retrieve_lowercases_domain_and_topic_filters() -> None:
    service, vector_store, _, _, _ = _build_service([])

    service.get_context("question", domain="Python", topic="RAG")

    filter_context = vector_store.query.call_args.kwargs["filter_context"]
    assert (filter_context.domain, filter_context.topic) == ("python", "rag")


def test_retrieve_logs_vector_search_metrics() -> None:
    chunks = [_chunk("one", "a.pdf"), _chunk("two", "b.pdf")]
    service, _, _, _, metrics = _build_service(chunks)

    service.get_context("question")

    assert metrics.log_vector_search.call_args.kwargs["chunks_found"] == 2


def test_get_context_truncates_results_to_top_k() -> None:
    chunks = [_chunk("one", "a.pdf"), _chunk("two", "b.pdf"), _chunk("three", "c.pdf")]
    service, _, _, _, _ = _build_service(chunks)

    context, citations = service.get_context("question", top_k=2)

    assert [marker for marker, _ in _context_blocks(context)] == ["[1]", "[2]"]
    assert citations == ["a.pdf", "b.pdf"]


def test_get_context_propagates_store_errors() -> None:
    service, vector_store, _, _, _ = _build_service([])
    vector_store.query.side_effect = VectorStoreError("store unavailable")

    with pytest.raises(VectorStoreError, match="store unavailable"):
        service.get_context("question")


def test_ask_returns_query_response() -> None:
    service, _, _, _, _ = _build_service([_chunk("first", "a.pdf")])
    service.llm_client.generate_content.return_value = _llm_response()

    response = service.ask(uuid4(), "question")

    assert isinstance(response, QueryResponse)


def test_ask_builds_citation_objects_from_chunk_payloads() -> None:
    chunks = [
        _chunk("first", "a.pdf", chunk_index=2),
        _chunk("second", "a.pdf"),
    ]
    service, _, _, _, _ = _build_service(chunks)
    service.llm_client.generate_content.return_value = _llm_response()

    response = service.ask(uuid4(), "question")

    assert response.citations == [
        Citation(source="a.pdf", chunk_index=2, text="first"),
        Citation(source="a.pdf", chunk_index=0, text="second"),
    ]


def test_ask_prompt_serializes_traceable_context_fields() -> None:
    chunks = [
        _chunk(
            "first", "a.pdf", chunk_index=2, section="Intro", chunk_id="id-1"
        ),
        _chunk("second", "b.pdf", chunk_id="id-2"),
    ]
    service, _, _, _, _ = _build_service(chunks)
    service.llm_client.generate_content.return_value = _llm_response()

    service.ask(uuid4(), "question")

    prompt = service.llm_client.generate_content.call_args.args[0]
    assert _context_blocks(_prompt_context(prompt)) == [
        (
            "[1]",
            {
                "source": "a.pdf",
                "section": "Intro",
                "text": "first",
                "chunk_index": 2,
                "chunk_id": "id-1",
            },
        ),
        (
            "[2]",
            {
                "source": "b.pdf",
                "text": "second",
                "chunk_index": 0,
                "chunk_id": "id-2",
            },
        ),
    ]


@pytest.mark.asyncio
async def test_chat_stream_emits_serialized_citation_objects() -> None:
    chunks = [
        _chunk("first", "a.pdf", chunk_index=4),
        _chunk("second", "b.pdf", chunk_index=7),
    ]
    service, _, _, _, _ = _build_service(chunks)
    service.llm_client.generate_content_stream.return_value = _stream_response(
        _llm_response()
    )

    events = [
        json.loads(line.removeprefix("data: "))
        async for line in service.chat_stream(uuid4(), "question")
    ]

    assert [event for event in events if event["type"] == "citations"][0][
        "citations"
    ] == [
        {"source": "a.pdf", "chunk_index": 4, "text": "first"},
        {"source": "b.pdf", "chunk_index": 7, "text": "second"},
    ]


@pytest.mark.asyncio
async def test_chat_stream_prompt_serializes_traceable_context_fields() -> None:
    chunks = [
        _chunk(
            "first", "a.pdf", chunk_index=4, section="Details", chunk_id="id-1"
        ),
        _chunk("second", "b.pdf", chunk_id="id-2"),
    ]
    service, _, _, _, _ = _build_service(chunks)
    service.llm_client.generate_content_stream.return_value = _stream_response(
        _llm_response()
    )

    [
        json.loads(line.removeprefix("data: "))
        async for line in service.chat_stream(uuid4(), "question")
    ]

    prompt = service.llm_client.generate_content_stream.call_args.args[0]
    assert _context_blocks(_prompt_context(prompt)) == [
        (
            "[1]",
            {
                "source": "a.pdf",
                "section": "Details",
                "text": "first",
                "chunk_index": 4,
                "chunk_id": "id-1",
            },
        ),
        (
            "[2]",
            {
                "source": "b.pdf",
                "text": "second",
                "chunk_index": 0,
                "chunk_id": "id-2",
            },
        ),
    ]


def test_get_context_applies_top_k_after_reranking() -> None:
    chunks = [_chunk(f"chunk-{i}", f"{i}.pdf") for i in range(12)]
    service, _, _, reranker, _ = _build_service(chunks)
    reranked = list(reversed(chunks))
    reranker.rerank.side_effect = lambda query, results, limit: reranked[:limit]

    _, citations = service.get_context("question", top_k=10)

    assert citations == [f"{i}.pdf" for i in range(11, 1, -1)]


def test_get_context_reranks_all_candidates_with_explicit_limit() -> None:
    chunks = [_chunk(f"chunk-{i}", f"{i}.pdf") for i in range(12)]
    service, _, _, reranker, _ = _build_service(chunks)

    service.get_context("question", top_k=10)

    assert reranker.rerank.call_args.kwargs["limit"] == 20
    assert len(reranker.rerank.call_args.args[1]) == 12


def test_reranker_forwards_explicit_limit_to_store() -> None:
    chunks = [_chunk(f"chunk-{i}", "a.pdf") for i in range(12)]
    vector_store = MagicMock()
    vector_store.rerank.side_effect = lambda query, results, limit: results[:limit]
    reranker = Reranker(vector_store)

    result = reranker.rerank("question", chunks, limit=3)

    assert result == chunks[:3]
    vector_store.rerank.assert_called_once_with("question", chunks, 3)


def test_qdrant_store_rerank_honors_explicit_limit() -> None:
    hits = [_chunk(f"chunk-{i}", "a.pdf") for i in range(12)]
    fake_self = SimpleNamespace(
        rerank_model=MagicMock(predict=MagicMock(return_value=[0.9] * 12)),
        rerank_threshold=0.0,
    )

    result = QdrantStore.rerank(fake_self, "question", hits, limit=10)

    assert len(result) == 10


def test_ask_uses_at_most_five_reranked_chunks() -> None:
    chunks = [_chunk(f"chunk-{i}", f"{i}.pdf") for i in range(12)]
    service, _, _, reranker, _ = _build_service(chunks)
    reranker.rerank.side_effect = lambda query, results, limit: results[:limit]
    service.llm_client.generate_content.return_value = _llm_response()

    response = service.ask(uuid4(), "question")

    assert [citation.source for citation in response.citations] == [
        "0.pdf",
        "1.pdf",
        "2.pdf",
        "3.pdf",
        "4.pdf",
    ]
    assert reranker.rerank.call_args.kwargs["limit"] == 5


@pytest.mark.asyncio
async def test_chat_stream_uses_at_most_five_reranked_chunks() -> None:
    chunks = [_chunk(f"chunk-{i}", f"{i}.pdf") for i in range(12)]
    service, _, _, reranker, _ = _build_service(chunks)
    reranker.rerank.side_effect = lambda query, results, limit: results[:limit]
    service.llm_client.generate_content_stream.return_value = _stream_response(
        _llm_response()
    )

    events = [
        json.loads(line.removeprefix("data: "))
        async for line in service.chat_stream(uuid4(), "question")
    ]

    assert len([event for event in events if event["type"] == "citations"][0][
        "citations"
    ]) == 5
    assert reranker.rerank.call_args.kwargs["limit"] == 5


@pytest.mark.asyncio
async def test_chat_stream_offloads_blocking_retrieval_and_reranking() -> None:
    chunks = [_chunk("first", "a.pdf")]
    service, _, _, reranker, _ = _build_service(chunks)
    service.llm_client.generate_content_stream.return_value = _stream_response(
        _llm_response()
    )
    real_to_thread = asyncio.to_thread
    dispatched: list = []

    async def spy(func, /, *args, **kwargs):
        dispatched.append(func)
        return await real_to_thread(func, *args, **kwargs)

    with patch(
        "app.api.retrieval_engine.query_service.asyncio.to_thread",
        side_effect=spy,
    ):
        events = [
            json.loads(line.removeprefix("data: "))
            async for line in service.chat_stream(uuid4(), "question")
        ]

    assert dispatched == [service.retrieve, reranker.rerank]
    assert [event["type"] for event in events] == [
        "content",
        "citations",
        "metadata",
        "done",
    ]


def test_context_marker_resolves_to_reranked_hit_and_citation() -> None:
    first = _chunk(
        "first", "a.pdf", chunk_index=2, section="Intro", chunk_id="id-1"
    )
    second = _chunk("second", "b.pdf", chunk_index=7, chunk_id="id-2")
    service, _, _, reranker, _ = _build_service([second, first])
    reranked = [first, second]
    reranker.rerank.return_value = reranked
    service.llm_client.generate_content.return_value = _llm_response()

    context, source_names = service.get_context("question")
    response = service.ask(uuid4(), "question")

    marker, payload = _context_blocks(context)[0]
    hit = reranked[0]
    assert marker == "[1]"
    assert payload == {
        "source": hit.payload["source"],
        "section": hit.payload["section"],
        "text": hit.payload["text"],
        "chunk_index": hit.payload["chunk_index"],
        "chunk_id": str(hit.id),
    }
    citation = response.citations[0]
    assert (citation.source, citation.chunk_index, citation.text) == (
        hit.payload["source"],
        hit.payload["chunk_index"],
        hit.payload["text"],
    )
    assert source_names[0] == citation.source


@pytest.mark.asyncio
async def test_stream_citations_follow_context_marker_order() -> None:
    first = _chunk("first", "a.pdf", chunk_index=2, chunk_id="id-1")
    second = _chunk("second", "b.pdf", chunk_index=7, chunk_id="id-2")
    service, _, _, reranker, _ = _build_service([second, first])
    reranked = [first, second]
    reranker.rerank.return_value = reranked
    service.llm_client.generate_content_stream.return_value = _stream_response(
        _llm_response()
    )

    context, source_names = service.get_context("question")
    events = [
        json.loads(line.removeprefix("data: "))
        async for line in service.chat_stream(uuid4(), "question")
    ]
    citations = [event for event in events if event["type"] == "citations"][0][
        "citations"
    ]

    for marker_index, (marker, payload) in enumerate(_context_blocks(context)):
        hit = reranked[marker_index]
        assert marker == f"[{marker_index + 1}]"
        assert payload["chunk_id"] == str(hit.id)
        assert payload["source"] == hit.payload["source"]
        assert citations[marker_index] == {
            "source": hit.payload["source"],
            "chunk_index": hit.payload["chunk_index"],
            "text": hit.payload["text"],
        }
    assert source_names == [hit.payload["source"] for hit in reranked]
