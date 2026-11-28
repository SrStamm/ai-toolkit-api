# ODD Task: RAG contracts follow-up (four branches)

## Status

IN PROGRESS — B1 MERGED to `main` as `a4e7c15` via PR #135; its CI fix is open in
PR #136 with a passing `validate-contracts` check; B2–B4 pending. Written
2026-11-28 from a read-only audit of `0117cb5`. The user explicitly authorized
B1 implementation, push and PR, the CI fixes, the ruleset update and the merge
of PR #135. This task document is tracked in PR #136.

## Objective

Close the gaps left by the five-branch RAG contracts roadmap: wire the contract
drift guard into CI, finish the Python public-contract details, fix the agent
adapter and tool-error defects, and add frontend test coverage. Keep each concern
reviewable on its own branch.

## Quick path for a continuing session

1. `mem_context` → `mem_search` for `odd/rag-contracts-followup/tasks` →
   `mem_get_observation` → read this file; reconcile before editing.
2. Resolve effective TDD mode and RDD status before the first source write.
3. Work the branches in order B1 → B2 → B3 → B4, one feature branch at a time.
4. Verify with the checks listed per branch; commit work units only on the
   feature branch. Push and PR remain separate user decisions.

## Why four branches

Branches 1–4 of the original roadmap are merged (#124, #125, #126, #131–#134),
as is B1 of this follow-up (#135).
The remaining work spans four unrelated areas and roughly 500–700 changed lines.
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
| `pytest` on five RAG test files | 86 passed (original audit); re-observed 77 passed with the five CI target files |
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
`46171883093` passed all 16 steps in 2m55s; PR #136 (`type:bug`) is open,
`CLEAN`, and not merged. The `main-protected` ruleset now requires
`validate-contracts` with strict policy, requires a PR, and has no bypass actors.

## B2 — `fix/rag-contract-gaps`

**Goal.** Finish the public contract details that branch 1 of the roadmap left
partial.

- [ ] B2-1 Make `SearchRequest.top_k` optional with an explicit default while
      keeping `ge=1, le=20` (`app/api/retrieval_engine/schemas/request.py:22`).
      **Default value is a product decision — ask the user before coding.**
- [ ] B2-2 Move `Citation` out of `app/api/retrieval_engine/schemas/query.py:16-19`
      into the public response module; keep a re-export so the three current
      importers (`query_service.py:14`, `rag_service.py:16`,
      `llamaindex_adapter/router.py:9`) keep working.
- [ ] B2-3 Refresh `docs/design/rag-contracts/001-endpoint-audit.md:77-94`: it
      still claims no URL canonicalization, no PDF hash, no `responses=` and no
      tests, all of which are now present in code.
- [ ] B2-4 Add a Python test for `top_k` omission/default.
- [ ] B2-5 Regenerate `openapi.json` and `api.ts`, then confirm an empty diff.

**Acceptance.** New default covered by test; generated artifacts regenerated in
the same work unit; no consumer behavior change beyond the new default.

## B3 — `fix/agent-adapter-and-tool-errors`

**Goal.** Fix the real defects found in the agent after the adapters shipped.

- [ ] B3-1 `listSources` sends `domain` in a JSON body
      (`ts-agent/src/lib/rag-client.ts:184-189`) while the generated contract
      (`api.ts:320-329`) and router (`app/api/retrieval_engine/router.py:67-70`)
      expect a query parameter. The filter is silently dropped. Fix the call and
      the test that codifies the wrong behavior
      (`ts-agent/tests/lib/rag-client.test.ts:155`).
- [ ] B3-2 Timeout is cooperative: `timedOut` is only checked in the `catch`
      path (`ts-agent/src/runtime/runtime.ts:479-529`). A tool that ignores
      `AbortSignal` and resolves late is still accepted as success. Re-check the
      deadline after resolution.
- [ ] B3-3 Error-code casing is inconsistent in `ts-agent/src/types/tools.ts:49-64`
      (`http_error`, `bad_request` vs `NETWORK_ERROR`, `HTTP_4XX`). Pick one
      convention; codes reach both the LLM and the frontend.
- [ ] B3-4 `ok:false` tool results are wrapped in a plain `Error`, losing their
      origin code (`ts-agent/src/runtime/runtime.ts:518-524`). Preserve it.
- [ ] B3-5 Add/adjust Vitest cases for each fix; run the boundary guard.

**Acceptance.** `domain` reaches the backend filter; late resolution cannot be
reported as success; one code convention; origin code preserved.

## B4 — `test/frontend-vitest-harness`

**Goal.** Give `front-ai-toolkit` real test coverage for its contract adapter.

- [ ] B4-1 Add a Vitest harness (`front-ai-toolkit/package.json:6-10` has only
      dev/build/lint/preview) and a test script.
- [ ] B4-2 Test `src/adapters/rag-contracts.ts` conversions: `queued` → `pending`,
      `job_id`, delete and document responses.
- [ ] B4-3 Test `src/services/ragServices.ts`, including the missing-`await`
      failure mode already observed in `agentServices.ts`.

**Acceptance.** Frontend tests run in CI from B1 and pass locally.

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

- Keep the pre-existing uncommitted user changes untouched: `.gitignore`,
      `tests/test_circuit_breaker.py`, `tests/test_structured_output.py`.
- Technical artifacts in English; conversation in Spanish.
- `odd/` is gitignored; this file and its Engram mirror are local planning
      artifacts, not part of any feature branch commit.
- Work-unit commits on the feature branch only; no push or PR without explicit
      authorization.
- Resolve RDD mode from `gentle-ai review mode status` when each branch starts;
      do not enable it on the user's behalf.
- Resolve effective TDD from project/session configuration; do not infer it
      from the presence of test frameworks.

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

## Next step

PR #136 is open with `8a26de8`, `2ed8a8e` and `8bb5be2`; `validate-contracts`
passes on run `46171883093` and the PR is `CLEAN`. Merge remains a user decision.
Once merged, the reviewed boundary becomes `8bb5be2`. B2 must then start from
that boundary and needs one product decision before coding: the explicit default
for `SearchRequest.top_k` (T2 equivalent, currently `ge=1, le=20`). Ask the user
before writing B2 code.
