# RAG contract workflow

This workflow keeps the Python RAG API and its TypeScript consumers in sync. The
contract is defined by `app/api/retrieval_engine/router.py`; `openapi.json` and
`packages/rag-contracts/src/generated/api.ts` are generated, tracked artifacts.
CI fails when either artifact no longer matches the router.

## Quick path

1. Change the request or response models under `app/api/retrieval_engine/schemas/`
   or the routes in `app/api/retrieval_engine/router.py`.
2. Prepare the local environment and regenerate both artifacts (see below).
3. Update the consumer adapters only if the change affects them.
4. Run the local checks, then commit models, tests, adapters, and generated
   artifacts in the same work unit.

## Regenerate the artifacts

`pnpm check:contracts` regenerates both artifacts and fails if the result differs
from what is committed. It runs `scripts/generate-openapi.py`, the `generate`
script in `packages/rag-contracts/package.json`, and finally
`git diff --exit-code -- openapi.json packages/rag-contracts/src/generated/api.ts`.

```bash
mkdir -p /tmp/opencode/prom
export PROMETHEUS_MULTIPROC_DIR=/tmp/opencode/prom
pnpm check:contracts
```

`PROMETHEUS_MULTIPROC_DIR` must point to an existing directory:
`app/infrastructure/metrics.py` constructs a Prometheus `MultiProcessCollector`
while the router is imported. Without the directory, generation fails before
either artifact is written. CI uses a temporary directory for the same reason.

## Modify an existing contract

| Step | Action |
| --- | --- |
| 1 | Edit the matching model in `schemas/request.py`, `schemas/response.py`, `schemas/query.py`, or `jobs/schemas.py`. |
| 2 | Edit the route in `app/api/retrieval_engine/router.py` only when the HTTP surface changes. |
| 3 | Update contract tests in `tests/test_rag_schemas.py` and `tests/test_rag_routes.py`. |
| 4 | Run `pnpm check:contracts` and commit both regenerated artifacts. |
| 5 | Update `ts-agent/src/adapters/rag-contracts.ts` and `front-ai-toolkit/src/adapters/rag-contracts.ts` if consumers must map the change. |

Never edit `openapi.json` or `packages/rag-contracts/src/generated/api.ts` by
hand. Consumers import the generated package only through their adapter files;
`pnpm check:contract-boundary` enforces that rule.

## Add an endpoint

1. Define request and response models in `app/api/retrieval_engine/schemas/`,
   reusing existing models where they fit.
2. Add the route to `app/api/retrieval_engine/router.py`. The router already
   applies the `/rag` prefix and the `RAG` tag; declare `response_model` and
   document error responses with `documented_errors(...)`.
3. Add an HTTP contract test in `tests/test_rag_routes.py` and schema tests in
   `tests/test_rag_schemas.py` where relevant.
4. Run `pnpm check:contracts`; both generated artifacts must change in the same
   work unit.
5. Expose the new path in the adapter files if a TypeScript consumer uses it,
   then run the local checks below.

## Compatibility and versioning

| Change | Rule |
| --- | --- |
| Add an optional request field or an additive response field | Backward compatible; regenerate artifacts and cover the new behavior with tests. |
| Rename or remove fields, change types, tighten validation, change paths, methods, or status codes | Breaking; update both adapters and consumers in the same change and call out the impact in review. |
| Generated artifacts | Always generated and committed with the Python source change; `git diff --exit-code` is the drift guard. |
| Version field | `openapi.json` keeps the FastAPI default `info.version: 0.1.0`; there is no per-endpoint versioning. The generated diff and change history are the compatibility record. |
| Import boundary | Only `*/src/adapters/rag-contracts.ts` may import `@ai-toolkit/rag-contracts`. |

## What CI checks

`.github/workflows/contract-validation.yml` runs on pull requests and pushes to
`main`. It installs Python 3.12 dependencies from `app/requirements.txt` into
`app/.venv`, installs the pnpm version pinned in the root `package.json`
(`11.17.0`) with Node 24, and installs the workspace with
`pnpm install --frozen-lockfile`. Then it runs, with explicit commands:

| Check | Command |
| --- | --- |
| Generated contract drift | `pnpm check:contracts` |
| Import boundary | `pnpm check:contract-boundary` |
| Contract types | `pnpm --filter @ai-toolkit/rag-contracts exec tsc --noEmit -p tsconfig.json` |
| Agent types | `pnpm --filter @ai-toolkit/ts-agent exec tsc --noEmit -p tsconfig.json` |
| Frontend types | `pnpm --filter front-ai-toolkit exec tsc --noEmit -p tsconfig.app.json` and `pnpm --filter front-ai-toolkit exec tsc --noEmit -p tsconfig.node.json` |
| RAG contract tests | `app/.venv/bin/python -m pytest` over `tests/test_openapi_generation.py`, `tests/test_rag_query_service.py`, `tests/test_rag_routes.py`, `tests/test_rag_schemas.py`, and `tests/test_rag_store_errors.py` |
| Agent tests | `pnpm --filter @ai-toolkit/ts-agent test` |
| Frontend build | `pnpm --filter front-ai-toolkit build` |

A schema edit without regenerated artifacts produces a non-zero
`git diff --exit-code`, so CI fails before the drift reaches consumers.

## Checklist

- [ ] Models, routes, tests, adapters, and generated artifacts are in one work unit.
- [ ] `pnpm check:contracts` exits zero with no hand-edited generated files.
- [ ] `pnpm check:contract-boundary` reports no generated-type leaks.
- [ ] Breaking changes are called out in review.

## Next step

For the currently observed endpoint and response details, read
[001-endpoint-audit.md](001-endpoint-audit.md).
