# ODD Task: RAG contracts follow-up (four branches)

## Status

IN PROGRESS — B1 MERGED to `main` as `a4e7c15` via PR #135; its CI fix PR #136
is also MERGED, advancing `main` to `048f152`. B2 is MERGED to `main` as
`3bca925` via PR #137 after `validate-contracts` passed. B3 is MERGED to `main`
as `a032f08` via PR #138. B4 is implemented on `test/frontend-vitest-harness`
(`104e395`, `8c59639`, `1cf9233`, `71c744e` plus this documentation commit).
Written 2026-11-28 from a read-only audit of `0117cb5`. The user explicitly
authorized B1 implementation, push and PR, the CI fixes, the ruleset update,
both merges, B2 implementation, its final documentation commit, push/PR and the
B2 merge, B3 implementation, its work-unit commits, push and PR #138, and B4
implementation, its work-unit commits, this documentation commit, push and PR
#139. B4 has not been merged.

## Objective

Close the gaps left by the five-branch RAG contracts roadmap: wire the contract
drift guard into CI, finish the Python public-contract details, fix the agent
adapter and tool-error defects, and add frontend test coverage. Keep each concern
reviewable on its own branch.

## Quick path for a continuing session

1. `mem_context` → `mem_search` for `odd/rag-contracts-followup/tasks` →
   `mem_get_observation` → read this file; reconcile before editing.
2. RDD is off in this clone (local decision) and TDD is not configured; use
   ordinary functional checks.
3. Work the branches in order B1 → B2 → B3 → B4, one feature branch at a time.
4. Verify with the checks listed per branch; commit work units only on the
   feature branch. Push and PR remain separate user decisions.

## Why four branches

Branches 1–4 of the original roadmap are merged (#124, #125, #126, #131–#134),
as are B1 (#135, with its CI fix in #136) and B2 (#137) of this follow-up. B3
is implemented on its own branch, pending delivery. The remaining work spans
four unrelated areas and roughly 500–700 changed lines.
One PR would mix reviewers, checks and rollback boundaries. More importantly,
the CI guard (B1) should land before the fixes it is meant to watch.

The user chose: **four branches by concern**, in the order below.

| Order | Branch | Concern |
| ----- | ------ | ------- |
| B1 | `ci/contract-validation` | CI guard, contract documentation |
| B2 | `fix/rag-contract-gaps` | Python public contract details |
| B3 | `fix/agent-adapter-and-tool-errors` | Agent adapter and tool-error defects |
| B4 | `test/frontend-vitest-harness` | Frontend test coverage |

## Baseline verification (observed 2026-11-28)

| Check | Result |
| ----- | ------ |
| `pytest` on five RAG test files | 80 passed after B2 (77 before the three new schema tests) |
| `vitest run` in `ts-agent` | 133 passed, 13 files |
| `tsc --noEmit` in `rag-contracts` and `ts-agent` | clean |
| `pnpm build` in `front-ai-toolkit` | clean, pre-existing chunk-size warning |
| `node scripts/check-contract-boundary.mjs` | clean, zero generated-type leaks |
| Regenerated `openapi.json` and `api.ts` vs committed files | both in sync |

## B1 — `ci/contract-validation`

**Goal.** Any unsynchronized contract change fails CI automatically.

- [x] B1-1 Add a GitHub Actions workflow (`.github/workflows/`) running, on PRs:
      `pnpm check:contracts`, `pnpm check:contract-boundary`, `tsc --noEmit` for
      `rag-contracts`, `ts-agent` and `front-ai-toolkit`, RAG `pytest`,
      `ts-agent` Vitest, and the frontend build.
- [x] B1-2 Keep `openapi.json` and `packages/rag-contracts/src/generated/api.ts`
      as tracked generated artifacts; `git diff --exit-code` over both is the
      drift check. Root `package.json:6-7` already defines the scripts.
- [x] B1-3 Document the contract workflow: how to modify a contract, regenerate
      types, add an endpoint, and the compatibility/versioning rules. No such
      documentation exists in `README*.md` or `docs/` today.
- [x] B1-4 Verify the workflow definition parses and each referenced script
      actually exists and exits cleanly.

**Acceptance.** A schema edit without regeneration produces a non-zero CI diff;
all listed checks have explicit commands. No contract behavior changes here.

**Progress (2026-11-28).** Work unit `1cb4dcd` on `ci/contract-validation` added
`.github/workflows/contract-validation.yml` and
`docs/design/rag-contracts/002-contract-workflow.md` (179 insertions). RDD was
off in this clone (clone-local decision), TDD was not configured, so ordinary
functional checks were used. Observed: YAML parse OK (14 steps);
`pnpm check:contracts` exit 0 with both generated artifacts unchanged;
`pnpm check:contract-boundary` exit 0 (orchestrator spot-check reproduced it);
tsc --noEmit clean in all three packages (frontend app + node configs);
RAG pytest 77 passed on the five CI target files; ts-agent Vitest 133 passed in
13 files; frontend build exit 0 with the pre-existing chunk-size warning;
`pnpm install --frozen-lockfile` exit 0. The CI venv-creation step was not
executed locally to preserve the shared `app/.venv`. The document was force-added
because `docs/` is gitignored; it is now tracked. Pushed as `ci/contract-validation`,
merged through PR #135 (`type:chore`, no issue opened: this repo has no issue
forms and recent PRs do not link issues); merge commit on `main` is `a4e7c15`.
Post-merge run `46169904738` failed workflow validation because `${{ runner.temp }}`
was used in `jobs.<job_id>.env`, where the `runner` context is not allowed. Fix
commit `8a26de8` on `fix/ci-runner-temp-context` exports
`PROMETHEUS_MULTIPROC_DIR` from a step via `$GITHUB_ENV` using `$RUNNER_TEMP`.
The first rerun (`46171053938`) then failed because `pnpm/action-setup@v4`
rejects an explicit `version` when `package.json` declares `packageManager`;
commit `2ed8a8e` removes that input. The second rerun (`46171171063`) failed at
`Typecheck ts-agent`: `packages/rag-contracts/dist` is gitignored, so a fresh
checkout has no exported type declarations. Reproduced locally by moving `dist`
aside; commit `8bb5be2` adds a `pnpm --filter @ai-toolkit/rag-contracts build`
step after contract generation and before the typechecks. Final run
`46171883093` passed all 16 steps in 2m55s; PR #136 (`type:bug`) was merged,
and `main` now points at its merge commit `048f152`. The `main-protected`
ruleset requires `validate-contracts` with strict policy, requires a PR, and
has no bypass actors.

## B2 — `fix/rag-contract-gaps`

**Goal.** Finish the public contract details that branch 1 of the roadmap left
partial.

- [x] B2-1 Make `SearchRequest.top_k` optional with an explicit default while
      keeping `ge=1, le=20` (`app/api/retrieval_engine/schemas/request.py:22`).
      Confirmed default: 5. Commit `a0ddda2`. Observed: omission yields 5,
      `top_k=1` is accepted, `top_k=21` raises `ValidationError`.
- [x] B2-2 Move `Citation` out of `app/api/retrieval_engine/schemas/query.py`
      into the public response module; keep a re-export so the three real
      importers keep working: `query_service.py:14-19`,
      `llamaindex_adapter/orchestrator.py:12`, `tests/test_rag_schemas.py:7`.
      Commit `7298f8c`. Observed: legacy and canonical imports resolve to the
      same class and all 80 RAG tests pass; `/rag/search` still returns
      `string[]`.
- [x] B2-3 Refresh `docs/design/rag-contracts/001-endpoint-audit.md:77-94`: CI
      guard, URL canonicalization/PDF hash, `responses=` and RAG tests were all
      verified in current code before the edit. Done in this final documentation
      commit (force-added because `docs/` is gitignored).
- [x] B2-4 Add Python tests for `top_k` omission/default and bounds 1/21.
      Commit `a0ddda2`; observed 80 passed (77 baseline plus three tests).
- [x] B2-5 Regenerate `openapi.json` and `api.ts`, then confirm an empty diff.
      Commit `a0ddda2`; observed `top_k` removed from `required`, `"default": 5`
      added, `top_k?: number` generated, and `pnpm check:contracts` exit 0 with
      both artifacts unchanged after the commit.

**Acceptance.** New default covered by test; generated artifacts regenerated in
the same work unit; no consumer behavior change beyond the new default.

**Progress (2026-11-28).** Work unit `fbe84d0` removed the duplicated
`DEFAULT_TOP_K` from `ts-agent/src/adapters/rag-contracts.ts` and now omits
`top_k` from the wire body when `topK` is absent. The internal
`QueryService.get_context(top_k=5)` default is unchanged: it is a service-level
default used by tests, not an HTTP contract default. Observed: 133 ts-agent
tests in 13 files, contract boundary clean, all four typecheck targets clean,
and the frontend build succeeded with its pre-existing chunk-size warning.

## B3 — `fix/agent-adapter-and-tool-errors`

**Goal.** Fix the real defects found in the agent after the adapters shipped.

- [x] B3-1 `listSources` sends `domain` in a JSON body
      (`ts-agent/src/lib/rag-client.ts:184-189`) while the generated contract
      (`api.ts:320-329`) and router (`app/api/retrieval_engine/router.py:67-70`)
      expect a query parameter. The filter is silently dropped. Fix the call and
      the test that codifies the wrong behavior
      (`ts-agent/tests/lib/rag-client.test.ts:155`). Done in `7b4364a`: encoded
      query parameter on POST `/documents`, no body or Content-Type, signal
      preserved; both domain and no-domain cases covered.
- [x] B3-2 Timeout is cooperative: `timedOut` is only checked in the `catch`
      path (`ts-agent/src/runtime/runtime.ts:479-529`). A tool that ignores
      `AbortSignal` and resolves late is still accepted as success. Re-check the
      deadline after resolution. Done in `5d20cec`: the deadline is re-checked
      after resolution and routed through the timeout error path; abort event
      is used as the test barrier so the test is deterministic.
- [x] B3-3 Error-code casing is inconsistent in `ts-agent/src/types/tools.ts:49-64`
      (`http_error`, `bad_request` vs `NETWORK_ERROR`, `HTTP_4XX`). Pick one
      convention; codes reach both the LLM and the frontend. Done in `aee1fc3`:
      UPPER_SNAKE_CASE everywhere; the frontend reads only `error.message`.
- [x] B3-4 `ok:false` tool results are wrapped in a plain `Error`, losing their
      origin code (`ts-agent/src/runtime/runtime.ts:518-524`). Preserve it. Done
      in `aee1fc3`: optional `code` on the failure variant of `ToolResult`,
      passed through `toToolError`'s existing `forced` option.
- [x] B3-5 Add/adjust Vitest cases for each fix; run the boundary guard. Done
      across the three work units; boundary and contract drift guards clean.

**Acceptance.** `domain` reaches the backend filter; late resolution cannot be
reported as success; one code convention; origin code preserved.

**Progress (2026-11-28).** Three work units on
`fix/agent-adapter-and-tool-errors`: `7b4364a` (rag-client URL/test),
`5d20cec` (deadline re-check/runtime test), `aee1fc3` (code convention,
origin code, affected tests). RDD was off (clone-local decision) and TDD was
not configured, so ordinary functional checks were used. Observed: focused
Vitest 14 + 24 + 59 tests passed per unit, `tsc --noEmit` exit 0 after each
unit, full `pnpm test` 137 passed in 13 files (parent spot-check reproduced),
`node scripts/check-contract-boundary.mjs` clean and `pnpm check:contracts`
exit 0 with both generated artifacts unchanged. `git diff --check` clean.
Pushed as `fix/agent-adapter-and-tool-errors` and proposed as PR #138 with the
`type:bug` label; merge was not performed.

## B4 — `test/frontend-vitest-harness`

**Goal.** Give `front-ai-toolkit` real test coverage for its contract adapter.

- [x] B4-1 Add a Vitest harness (`front-ai-toolkit/package.json:6-10` has only
      dev/build/lint/preview) and a test script. Done in `104e395`: `test` and
      `test:watch` scripts, `vitest@^5.0.1`, a node-environment `vitest.config.ts`
      with the `@` alias, and the root lockfile updated via `pnpm install`.
- [x] B4-2 Test `src/adapters/rag-contracts.ts` conversions: `queued` → `pending`,
      `job_id`, delete and document responses. Done in `104e395` and `71c744e`,
      limited to the conversions that actually exist in the frontend adapter
      (`queued → pending`, `job_id → jobId`, defaults, `RAG_PATHS`,
      `toOriginBaseUrl` normalization). Delete/document/list converters exist
      only in `ts-agent/src/adapters/rag-contracts.ts:73-108` and were excluded
      by explicit user-approved scope; adding them would change frontend
      behavior rather than add coverage.
- [x] B4-3 Test `src/services/ragServices.ts`, including the missing-`await`
      failure mode already observed in `agentServices.ts`. Done in `8c59639`
      (all three services with mocked I/O) and `1cf9233` (deterministic SSE
      ordering regression). The production fix was already present at
      `agentServices.ts:151`, so no source change was made.

**Acceptance.** Frontend tests run in CI from B1 and pass locally.

**Progress (2026-11-28).** Four work units on
`test/frontend-vitest-harness`: `104e395` (harness + adapter tests), `8c59639`
(ragServices tests), `1cf9233` (agentServices regression + CI step), `71c744e`
(origin base URL coverage added from independent verification feedback). RDD
was off (clone-local decision) and TDD was not configured, so ordinary
functional checks were used. Observed: 13 frontend tests in 3 files, frozen
lockfile install exit 0, frontend build exit 0 with the pre-existing chunk-size
warning, `check-contract-boundary.mjs` clean, `pnpm check:contracts` exit 0
with both generated artifacts unchanged, and the workflow parsed with 17 steps
in order (`Test ts-agent` → `Test front-ai-toolkit` → `Build front-ai-toolkit`).
An independent verifier had no shell in its runtime, so the parent re-ran the
full gate; no source defect was found. Pushed as `test/frontend-vitest-harness`
and proposed as PR #139 with the `type:chore` label; merge was not performed.

## Explicitly deferred — not a bug

`Citation.text` is **not** implemented in TypeScript. Public `/rag/search`
citations are `string[]` (`api.ts:247-253`, `front-ai-toolkit/src/hooks/useChatStream.ts:21`);
quoted text exists only in `/ask-custom` (`app/api/llamaindex_adapter/router.py:59-63`).
Adding it to the public contract is a product decision about schema shape, not a
fix. It stays out of all four branches unless the user explicitly asks for it.

The `QueryRequest.text` vs `query` mismatch is likewise avoided rather than
resolved: no TypeScript consumer calls `/ask-custom`. Revisit only if that
endpoint becomes part of the public contract.

## Constraints and scope

- Keep the pre-existing uncommitted user changes untouched:
      `tests/test_circuit_breaker.py`, `tests/test_structured_output.py`.
- Technical artifacts in English.
- This ODD task document is tracked and is committed last, as explicitly
      authorized; other untracked `odd/tasks/*.md` files remain untouched.
- Work-unit commits on the feature branch only; no push or PR without explicit
      authorization.
- RDD is off in this clone (local decision) and TDD is not configured; use
      ordinary functional checks.

## Decisions log

| Date | Decision | Reason |
| ---- | -------- | ------ |
| 2026-11-28 | Four branches by concern, order B1–B4 | Mixed concerns would be ~500–700 lines in one hard-to-review PR; CI guard should precede the fixes it watches |
| 2026-11-28 | `Citation.text` deferred | Public search contract would need a schema/product decision, not a bug fix |
| 2026-11-28 | Contract workflow doc placed under `docs/design/rag-contracts/` and force-added | Matches the existing audit doc location; `docs/` is gitignored, so the new doc must be tracked explicitly |
| 2026-11-28 | CI uses Python 3.12, Node 24, pnpm 11.17.0, `PROMETHEUS_MULTIPROC_DIR` under `runner.temp` | Matches local environment and root `packageManager`; the collector needs an existing directory during import |
| 2026-11-28 | No issue opened for PR #135 | Repository has no issue forms or PR-link validation; PRs #131 and #134 set the precedent |
| 2026-11-28 | Fix CI env via `$GITHUB_ENV` from a step | GitHub forbids the `runner` context in `jobs.<job_id>.env`; `yaml.safe_load` cannot detect expression-context errors |
| 2026-11-28 | Drop explicit pnpm `version` from the setup step | `pnpm/action-setup@v4` errors when both the action input and `packageManager` declare a version |
| 2026-11-28 | CI enforcement is mandatory on `main` | Ruleset `main-protected` now has `required_status_checks` for `validate-contracts` (strict), `pull_request`, `deletion` and `non_fast_forward`; bypass actors removed |
| 2026-11-28 | Build `rag-contracts` in CI before typechecks | `dist/` is gitignored and `package.json` exports point at it; a fresh checkout cannot resolve `@ai-toolkit/rag-contracts` without a build |
| 2026-11-28 | `SearchRequest.top_k` defaults to 5 in the Python schema | User confirmed; Pydantic cannot mark a field both required and defaulted, and the backend becomes the single source of truth |
| 2026-11-28 | Remove `DEFAULT_TOP_K` from the ts-agent adapter | The backend default is authoritative; the adapter omits `top_k` via a conditional spread when `topK` is absent |
| 2026-11-28 | Keep `QueryService.get_context(top_k=5)` | Internal service default used by roughly ten tests, not an HTTP contract default |
| 2026-11-28 | Generate defaulted properties as optional with `--default-non-nullable=false` | openapi-typescript 7.13.0 otherwise emits `top_k: number` even though `top_k` is absent from OpenAPI `required`; regeneration must stay deterministic |
| 2026-11-28 | Commit this ODD document last | Explicitly authorized after all implementation work units |
| 2026-11-28 | Merge B2 PR #137 after green `validate-contracts` | User accepted the PR; merge commit `3bca925` |
| 2026-11-28 | Send `domain` as an encoded query parameter on POST `/documents` | The router and generated contract read it from the query string; the JSON body was silently ignored |
| 2026-11-28 | Standardize tool error codes to UPPER_SNAKE_CASE | Majority convention; codes reach the LLM prompt, while the frontend reads only `error.message` |
| 2026-11-28 | Add optional `code` to the `ok:false` variant of `ToolResult` | Preserves the origin code without breaking existing tool producers |
| 2026-11-28 | Reject tool results resolved after the deadline through the timeout path | A tool ignoring `AbortSignal` must never be reported as success |
| 2026-11-28 | Commit this ODD document last for B3 | Explicitly authorized with the B3 plan |
| 2026-11-28 | Push B3 and open PR #138 with `type:bug` | User explicitly authorized push and PR; merge and B4 start wait for the merge |
| 2026-11-28 | Merge PR #138 as `a032f08` | User confirmed the merge before B4 started |
| 2026-11-28 | Limit B4-2 to conversions that exist in the frontend adapter | Delete/document/list converters live in ts-agent; adding them would change behavior, not coverage |
| 2026-11-28 | Ship harness and first adapter tests in one commit | `vitest run` exits non-zero with no test files, so the harness needs at least one test |
| 2026-11-28 | Node-only Vitest environment without jsdom | Only adapters and services are tested; no component rendering is involved |
| 2026-11-28 | Add `toOriginBaseUrl` coverage in `71c744e` | Independent verification found the exported normalization untested |
| 2026-11-28 | Commit this ODD document last for B4 | Explicitly authorized with the B4 plan |
| 2026-11-28 | Push B4 and open PR #139 with `type:chore` | User explicitly authorized push and PR; merge is a separate decision |

## Next step

B1 is complete: PR #136 was merged and `main` advanced to `048f152`. B2 is
complete and MERGED via PR #137 as `3bca925` (`a0ddda2`, `7298f8c`, `fbe84d0`
and the documentation commit). B3 is complete on
`fix/agent-adapter-and-tool-errors` (`7b4364a`, `5d20cec`, `aee1fc3`, `98cd521`
and this documentation commit), with green focused and full checks. It was
pushed as PR #138 with the `type:bug` label and MERGED as `a032f08`. B4 is
complete on `test/frontend-vitest-harness` (`104e395`, `8c59639`, `1cf9233`,
`71c744e` and this documentation commit), with green focused and full checks.
It was pushed and proposed as PR #139 with the `type:chore` label; merge remains
a user decision. All four branches are implemented; only the B4 merge is pending.
