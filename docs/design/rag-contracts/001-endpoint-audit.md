# RAG public contract audit

## Scope

This document records the current public contracts of the RAG router
(`app/api/retrieval_engine/router.py`) and the differences between what each
endpoint returns and what its consumers expect. It is the evidence base for the
schema refactor; it does not define the final contracts.

## Endpoints

| Method | Path | Request | Success response | Error responses |
| --- | --- | --- | --- | --- |
| POST | `/rag/search` | JSON `SearchRequest` | `{"context": str, "citations": list[str]}` | 422 validation |
| POST | `/rag/documents` | Query `domain: str | None` | `{"status": "success", "metadata": {"documents": [...], "count": int}, "output": str}` | Current code returns `{"status": "failed"}` with 200 on no results |
| DELETE | `/rag/documents/{source}` | Path `source: str` | `{"status": "deleted", "source": str}` | None declared |
| GET | `/rag/documents/metadata` | Query `source: str` | `{"status": "success", "metadata": SourceMetadata, "output": str}` | Current code returns `ErrorResponse` with 200 when no source; typo `document_metatadata_not_found` |
| POST | `/rag/ingest/job` | JSON `IngestRequest` | `{"status": "queued", "job_id": str}` | 422 validation |
| POST | `/rag/ingest-file/job` | Multipart `file`, `domain`, `topic` | `{"status": "queued", "job_id": str}` | Current code returns `{"status": "error", "message": "File must be a PDF"}` with 200 for non-PDF |
| GET | `/rag/job/{job_id}` | Path `job_id: str` | `JobStatusResponse` | Current code returns `({"error": ...}, 404)` tuple, which FastAPI serializes as a 200 body |

## Request models observed

- `IngestRequest`: `url: str`; `domain` defaults to `general`; `topic` defaults to
  `unknown`; both are lowercased/stripped. No URL canonicalization and no
  derivation of `source` from the URL.
- `SearchRequest`: `query` (5-1000 chars), optional `domain`/`topic`
  (max 50 chars, lowercased/stripped), `top_k` bounded 1-20.
- `/rag/ingest-file/job` accepts `file`, `domain`, `topic` as multipart form
  fields. A previously declared `source` field was removed from the request
  but is still passed to the Celery task as `file.filename`.

## Response models observed

The `schemas/` package now contains `request.py`, `response.py` and `query.py`.
`query.py` holds the query models (`QueryRequest`, `QueryResponse`,
`Citation`, `Metadata`, `LLMAnswer`) used by the custom RAG service and schema
tests. Public RAG responses are in
`response.py`: `SearchResponse`, `ListDocumentsResponse`,
`DocumentMetadataResponse`, `DeleteDocumentResponse`, `IngestJobResponse`,
`JobStatusResponse`, `SourceMetadata`, `ErrorResponse`.

Notes:

- `SearchResponse.citations` is `list[str]`. `QueryService.get_context` now
  returns unique `source` strings, matching the contract and `ts-agent`'s need
  to count citations. The concatenated chunk texts live in `context`.
- `ErrorResponse` has `code: str`, `message: str`, `retryable: bool = False`.
  Router error paths raise `ApiError`, which the handler registered in
  `app/main.py` renders as `ErrorResponse`; every route declares `responses=`.
- `JobStatusResponse.progress` is required (`int`) while `JobState.progress` is
  optional and `created_at`/`updated_at` are present. A stored job with
  `progress: null` would still fail `/rag/job/{id}` response validation.

## Consumer differences

- `ts-agent` declares `Citation` as `string` in `src/types/rag-api.ts` and
  converts the wire response through `src/adapters/rag-contracts.ts`, matching
  `/rag/search`.
- `front-ai-toolkit` derives `RagCitation` from `SearchResponse` in
  `src/adapters/rag-contracts.ts`; `MessageBubble` renders unique sources via
  `CitationsList`. The frontend does not call `/rag/search` directly.
- `ts-agent`'s ingest client expects `job_id` from `/ingest/job`; `url` was
  removed from `IngestJobResponse` and is no longer returned.
- `JobState` includes `created_at`/`updated_at` and optional `progress`;
  records with `progress: null` validate again.
- `/rag/ingest-file/job` declares `response_model=IngestJobResponse` and raises
  `ApiError` with HTTP 400 for non-PDF input, so the error path no longer fails
  response-model validation.

## Gaps against the stated criteria

1. **Auditing:** this document records the observed endpoints, and
   `.github/workflows/contract-validation.yml` now enforces contract drift in
   CI by regenerating both artifacts and failing on a diff.
2. **Input schemas:** `IngestRequest.source` is gone; URL canonicalization and
   content-based PDF source keys are implemented in `app/domain/source_identity.py`.
   URL sources are canonicalized for lookup in `jobs/celery_tasks.py` and the
   Qdrant store; uploaded PDFs derive `pdf:<sha256>` from their bytes and pass
   the original filename as `display_name`.
3. **Output schemas:** models exist; `QueryRequest`-family models live in
   `schemas/query.py`, while `Citation` lives in `schemas/response.py` and is
   re-exported from `query.py` for compatibility. `JobStatus` now lives only in
   `jobs/schemas.py`; `schemas/response.py` imports it for annotations and
   `jobs/celery_tasks.py` resolves it through that module, which works. A
   direct import from `jobs/schemas.py` would be clearer but is not required.
4. **`response_model`:** declared on all seven routes, including
   `/rag/ingest-file/job`; invalid input raises `ApiError`, which the handler
   registered in `app/main.py` renders as `ErrorResponse`. Every route declares
   `responses={...}` for documented errors.
5. **Tests:** RAG schema, normalization, identity, route and store-error tests
   exist in `tests/test_rag_schemas.py`, `tests/test_rag_routes.py`,
   `tests/test_rag_query_service.py`, `tests/test_rag_store_errors.py` and
   `tests/test_openapi_generation.py`.

## Remaining work

1. Keep further job-service or job-response work in a separate branch, as
   requested.
2. Reconcile `JobStatusResponse.progress` (required `int`) with
   `JobState.progress` (`int | None`) so stored jobs with `progress: null` do
   not fail `/rag/job/{id}` response validation.
