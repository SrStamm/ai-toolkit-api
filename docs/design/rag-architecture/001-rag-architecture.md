# RAG pipeline architecture

This document describes the custom retrieval-augmented generation (RAG) pipeline used by the API. It exists to record how documents become searchable chunks in Qdrant, how retrieval and reranking produce traceable context, how generation uses that context in both JSON and streaming paths, and where citation wiring currently stops at the HTTP contract boundary.

## Quick path

| Stage | What happens | Entry points (current code) |
| --- | --- | --- |
| Retrieve | Embed the query (`HybridEmbeddingService`), search Qdrant with dense and sparse candidates fused by RRF, apply domain/topic filters. Candidate pool is fixed before final selection. | `app/api/retrieval_engine/query_service.py` (`QueryService.retrieve`, `CANDIDATE_LIMIT=20`); `app/infrastructure/storage/qdrant_client.py` (`QdrantStore.query`) |
| Rerank | Score retrieved pairs with the cross-encoder reranker, apply threshold, sort, filter by threshold, deduplicate repeated text, then cap results for the caller. | `app/api/retrieval_engine/query_service.py` (`QueryService.ask` calls `reranker.rerank(..., limit=ASK_CONTEXT_LIMIT=5)`; `QueryService.chat_stream` same limit; `QueryService.get_context` reranks with `limit=CANDIDATE_LIMIT` then slices to `top_k`); `app/api/retrieval_engine/reranker.py` (`Reranker.rerank`); `app/infrastructure/storage/qdrant_client.py` (`QdrantStore.rerank`) |
| Build traceable context | Number reranked hits into `_TraceableChunk` (`[n]`, source, optional section, text, chunk_index, chunk_id), serialize blocks for prompts, collect deduplicated source names for internal citation objects. | `app/api/retrieval_engine/query_service.py` (`_build_traceable_chunks`, `_build_context`, `_build_source_names`, `_build_citation_objects`) |
| Generate | `ask()` builds a JSON-instructed prompt and parses `LLMAnswer` when possible; `chat_stream()` streams content chunks, then emits citations, metadata, and a done marker over SSE. | `app/api/retrieval_engine/query_service.py` (`ask`, `chat_stream`); `app/api/retrieval_engine/prompt.py` (`PROMPT_TEMPLATE_CHAT` / `PROMPT_RAG_JSON`, `PROMPT_TEMPLATE` / `PROMPT_RAG_STREAM`) |
| Cite | Internal API returns `Citation` objects (`source`, `chunk_index`, `text`) in `QueryResponse`. The public search route returns only deduplicated source strings in `citations: string[]` (see Traceability). | `app/api/retrieval_engine/schemas/response.py` (`Citation`, `SearchResponse`); `app/api/retrieval_engine/schemas/query.py` (`QueryResponse`); `app/api/retrieval_engine/query_service.py` (`get_context`, `ask`) |

## Details by stage

### Ingestion

| Area | Current behavior (verified) |
| --- | --- |
| Entry service | `app/api/retrieval_engine/ingestion_service.py` (`IngestionService`) orchestrates PDF and URL ingestion, progress callbacks, optional source replacement, batch embedding, and vector upsert. |
| Sources | PDF uses `SourceFactory.get_pdf_cleaner()` (`extract`, then clean/chunk). URL uses `SourceFactory.get_extractor_and_cleaner(url)`, canonicalizes source via `canonicalize_source_for_lookup` for URL flows, and ingests through `ingest_document` / `ingest_document_stream`. |
| Chunking and extraction | Raw extraction is delegated to source/extractor factories; content is cleaned, empty content raises `EmptySourceContentError`, and empty chunk lists raise `ChunkingError("No chunks generated")`. |
| Embeddings | Embeddings are produced by `HybridEmbeddingService` (`self.embed_service.batch_embed(...)`) with dense and sparse vectors stored in Qdrant points. |
| Re-ingest and cleanup | Before new batch inserts, existing matching chunks are located by deterministic IDs; when present, old data for that source is cleaned by `delete_old_data` with timestamp cutoff logic in the store; optional replacement can delete by filter when replacing a different source. |

### Chunking and extraction details

| Area | Current behavior (verified) |
| --- | --- |
| Deterministic IDs | `_generate_deterministic_ids` hashes `chunk.text + source` and maps to UUIDs via `uuid5(NAMESPACE_DNS, ...)`. |
| Batch embedding | New chunks are processed in batches of 20; embedding runs in a thread with a timeout (`max(120, BATCH_SIZE * 3 * 2)` seconds in the current implementation). |
| Stored payload fields | On upsert, payload includes `text`, `section`, `source`, `display_name`, `domain`, `topic`, `chunk_index`, `ingested_at` (timestamp). Existing points may keep prior vector data while refreshed fields such as `display_name` and `ingested_at` are updated during re-ingest paths that touch existing records. |

### Embeddings

| Area | Current behavior (verified) |
| --- | --- |
| Service | `HybridEmbeddingService` is the embedding component used by ingestion and retrieval query embedding (`embed_service.embed(text, query=True)`). |
| Vector form | Qdrant stores dense vectors in the `dense` vector space and sparse vectors under the `sparse` configuration (see Qdrant schema below). |

### Qdrant schema and payload fields

| Area | Current behavior (verified) |
| --- | --- |
| Collection | Collection name is `documents` (`app/infrastructure/storage/qdrant_client.py`). |
| Dense vector config | `dense` uses size `384`, distance `COSINE`, `on_disk=True`. |
| Sparse vector config | `sparse` uses `SparseVectorParams` with `SparseIndexParams(on_disk=True)`. |
| Quantization | Scalar quantization is configured (INT8, quantile `0.99`, `always_ram=False`) on collection creation. |
| Retrieval query shape | `QdrantStore.query` runs prefetches for dense (with MMR settings in the current implementation) and sparse, fuses with RRF, returns scored points with payload. Filters are applied for `domain` and `topic` when provided (lowercased by callers in practice). |
| Payload fields used by the pipeline | `text`, `section` (optional), `source`, `display_name`, `domain`, `topic`, `chunk_index`, `ingested_at`. Rerank adds `rerank_score` to payload during scoring before sorting/filtering in the rerank step. |

### Retrieval

| Area | Current behavior (verified) |
| --- | --- |
| Candidate limit | `CANDIDATE_LIMIT = 20` in `app/api/retrieval_engine/query_service.py`. Retrieval fetches up to this candidate set from `vector_store.query(...)`. |
| Fusion | Qdrant query uses RRF fusion (`FusionQuery(fusion=models.Fusion.RRF)`) over dense and sparse prefetch results. |
| Public context path | `QueryService.get_context(query, top_k=5, domain=None, topic=None)` retrieves candidates, reranks with `limit=CANDIDATE_LIMIT`, then slices to `top_k`, builds traceable chunks, and returns `(context_string, deduplicated_source_names)`. |

### Reranking

| Area | Current behavior (verified) |
| --- | --- |
| Component | `app/api/retrieval_engine/reranker.py` wraps the vector store rerank call (`vector_store.rerank(query, results, limit)`). |
| Model and scoring | `QdrantStore.rerank` uses the configured rerank model, computes scores, applies sigmoid, stores `rerank_score` in payload, sorts descending. |
| Threshold | Results below `rerank_threshold` (default `0.6` in `QdrantStore`) are filtered out; if nothing passes and there is at least one result, the implementation falls back to keeping the top single result (with a warning). |
| Deduplication | After threshold filtering, duplicate `payload["text"]` content (stripped) is removed, keeping first occurrences. |
| Final cap | `top_context = unique_filtered[:limit]` is returned. |
| Ask/stream limits | `ask()` and `chat_stream()` rerank with `limit=ASK_CONTEXT_LIMIT` (`ASK_CONTEXT_LIMIT = 5`). |

### Context serialization

| Area | Current behavior (verified) |
| --- | --- |
| Traceable chunk model | `_TraceableChunk` (TypedDict) fields: `marker` (for example `[1]`), `source`, `section` (`str | None`), `text`, `chunk_index` (`int`), `chunk_id` (`str`). |
| Ordering | `_build_traceable_chunks` enumerates reranked hits starting at `1` to assign markers in order. |
| Context string | `_build_context` joins blocks separated by blank lines. Each block starts with `marker` and a JSON object containing all `_TraceableChunk` keys except `marker`, omitting `None` values (`ensure_ascii=False`). |
| Source names | `_build_source_names` returns deduplicated sources in first-seen order. |
| Internal citations | `_build_citation_objects` builds `Citation(source, chunk_index, text)` per traceable chunk (used by `ask()` and streamed `citations` events). |

### Generation

| Area | Current behavior (verified) |
| --- | --- |
| `ask()` JSON path | Builds context from reranked traceable chunks (limit `ASK_CONTEXT_LIMIT`), formats `PROMPT_TEMPLATE_CHAT` (`PROMPT_RAG_JSON`), calls `llm_client.generate_content(prompt)`, parses JSON via `LLMAnswer` when valid (otherwise uses raw content), logs metrics, returns `QueryResponse(answer, citations=[Citation...], metadata=Metadata(...))`. If retrieval returns no results, returns a fixed “not enough information” answer with empty citations. |
| `chat_stream()` SSE path | Runs retrieval and reranking off the event loop (`asyncio.to_thread`), streams LLM chunks as `{"type":"content","content":...}` events, then sends `{"type":"citations","citations":[...model_dump...]}`, optional `{"type":"metadata",...}` with `estimated: True` when final usage is available, and `{"type":"done"}`. On no results yields an error event and returns. |
| Prompts | `app/api/retrieval_engine/prompt.py` instructs the model to answer using only context, cite context blocks by their `[n]` markers in the answer text, and follow JSON vs plain-text output rules per template. |

### Citations

| Area | Current behavior (verified) |
| --- | --- |
| Internal objects | `Citation` is defined in `app/api/retrieval_engine/schemas/response.py` with `source: str`, `chunk_index: int (>=0)`, `text: str`. `QueryResponse.citations` is `list[Citation]`. |
| Wire shape for public search | `SearchResponse` (`app/api/retrieval_engine/schemas/response.py`) exposes `context: str` and `citations: list[str]`. `QueryService.get_context` returns `(context, _build_source_names(traceable_chunks))`, so citations are deduplicated source strings in first-seen order (not `Citation` objects). |
| Marker mapping in practice | Prompts ask the model to reference `[n]` markers present in the serialized context blocks; the API does not parse model output to rewrite or validate marker usage beyond prompt instructions. |

## Traceability

- **Internal mapping from `[n]` to source/chunk.** Each traceable chunk carries `marker` (`[1]`, `[2]`, ...), `source`, `section` when present, `text`, `chunk_index`, and `chunk_id` (the Qdrant point id as a string). The context string is built by `_build_context` from those same objects in order, so the model sees the JSON fields alongside the marker. Internal responses (`QueryResponse`) include `Citation` entries derived from the same `_TraceableChunk` list (`_build_citation_objects`), preserving `source`, `chunk_index`, and `text` per cited chunk object in that path.
- **Explicit residual gap (intentional, wire contract frozen).** `POST /rag/search` (public search path) returns `SearchResponse` with `citations: list[str]` containing only deduplicated source names from `_build_source_names`. External clients cannot resolve a `[n]` marker to a specific `chunk_id`, `chunk_index`, or the exact chunk text through that wire contract; the numbered context is available only inside `context` text. This is intentional because the wire contract is frozen for this surface.
- **Generation-side note.** `ask()` and `chat_stream()` emit internal `Citation` objects (or their serialized form) built from the same traceable chunks used to build context, but those are not the same shape as the public `SearchResponse.citations` string list.

## Retired alternate indexing path

This document mentions only the retired alternate indexing path. It is not part of the current custom pipeline described above: retrieval, reranking, context serialization, and generation in the active code paths use `QueryService`, `HybridEmbeddingService`, and `QdrantStore` as documented. Provider integrations that use the Ollama stack remain supported; this note does not imply that Ollama support is removed or discouraged.

## Indexes

| Topic | Accurate state (verified) |
| --- | --- |
| Current Qdrant payload indexes | No Qdrant payload indexes are created in the current codebase (collection creation in `QdrantStore.create_collection` sets vector and quantization configuration but does not create payload indexes). |
| Planned work | Payload indexes for `domain`, `topic`, and `source` are planned for a later reliability-focused change. This document does not claim those indexes exist today. |

## Checklist

- [ ] Confirm ingestion entrypoints match `app/api/retrieval_engine/ingestion_service.py` for your deployment path (PDF vs URL).
- [ ] Confirm runtime `CANDIDATE_LIMIT` and `ASK_CONTEXT_LIMIT` values in `app/api/retrieval_engine/query_service.py` before tuning behavior.
- [ ] Confirm rerank threshold and fallback behavior in `app/infrastructure/storage/qdrant_client.py` (`rerank_threshold`, empty-pass fallback).
- [ ] Confirm prompt templates in `app/api/retrieval_engine/prompt.py` when changing citation instructions.
- [ ] Confirm wire vs internal citation shapes using `app/api/retrieval_engine/schemas/response.py` and `app/api/retrieval_engine/schemas/query.py`.

## Next step

- Read the endpoint and contract evidence in [001-endpoint-audit.md](../rag-contracts/001-endpoint-audit.md).
- Follow the regeneration and compatibility workflow in [002-contract-workflow.md](../rag-contracts/002-contract-workflow.md).
