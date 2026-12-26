# MahaTender AI backend restructuring handoff

This file is the implementation brief for continuing the `restructure` branch in Claude Code. Read it together with the live repository and `backend/AGENTS.md`. Continue from the code already present in the working tree. The first package migration still pending is **checklists and technical evaluation**.

> **Status, 26 December 2026: sections 5A to 5F are implemented in the working tree.** Section 8 says what was done, what was checked and what is left. Sections 2 to 5 describe the state before that and are kept as the reason for the design; paths in them may be old.

## 1. What we are building

MahaTender AI supports the Mahatenders e-procurement workflow, beginning with the PWD Electrical pilot. Officers can create or upload a tender, prepare and confirm technical criteria, register bidders, inspect bid documents, record technical decisions, request missing documents, analyze prices, and generate reports. The system also supports tender drafting from approved division templates. It has private bidder precheck capabilities, although the current pilot frontend is officer-only.

The normal workflow is:

1. Create, upload, or generate a tender. Associate its Notice Inviting Tender (NIT), detailed tender papers (DTP), and bill of quantities (BOQ).
2. Add bids and upload their files. A file may contain several documents. Workers inspect it, identify page ranges, extract facts, and record evidence and progress.
3. Prepare a checklist, confirm the applicable version, verify each bid, and review evidence and signatures. The system separates its findings from the officer's decisions.
4. Request a shortfall response when documents are missing. The officer may deliver the letter by hand or use email. Additional evidence can require re-verification.
5. Once technical decisions are current, upload priced BOQs for qualified bidders, calculate and persist ranks, and generate the comparative XLSX. A technical PDF reports the technical outcome and remains a draft when a decision needs review.

English and Marathi are supported. The code uses `Decimal` for money. AI and OCR help read and interpret documents. Officers approve substantive decisions, and evidence and audit history explain how those decisions were reached.

## 2. Scope and starting state

- **Backend only.** The frontend is being redesigned separately. Do not edit `frontend/`, adjust its routes, or discard its existing changes unless the user explicitly authorizes frontend work. This preference is recorded in `backend/AGENTS.md`.
- The handoff was written with branch `restructure` checked out. The observed `HEAD` was `2b9ef2f`, the Windows development setup commit. The architecture implementation after that commit was present as modified, deleted, and untracked files. Recheck `git status --short --branch` and `git log -6 --oneline` when you start.
- **The new modules must travel with the handoff.** If Claude opens the same working directory, they are already available. A fresh checkout of the observed commit will lack the uncommitted implementation. In a separate checkout, transfer the reviewed working tree or a reviewed commit that contains the new files before continuing. Deleted old paths and untracked new paths are part of the same file moves.
- Earlier work moved some pricing and report files under `frontend/src/features/` before the backend-only instruction. Those changes are already in the working tree. Leave them intact. Two other work-in-progress docs, `docs/backend-function-index.md` and `docs/working-on-mahatender.md`, were left alone and may reference historical paths.
- Keep workspace changes, existing local settings, data volumes, secrets, and OCR/font assets. Do not reset, clean, or migrate a live database as part of a code move. Review any pending commits with the user before pushing or deploying.

## 3. Architecture we are implementing

Use a **feature-based modular monolith**. FastAPI and Celery execute the same Python application code against one PostgreSQL database. Redis transports jobs, and S3-compatible object storage holds files. Keep the current FastAPI, Pydantic, SQLAlchemy, Alembic, Celery, Redis, S3, and OCR stack.

```text
backend/
  app/
    main.py                 FastAPI application setup and router registration
    core/                   Configuration, database sessions, middleware, errors, health
    modules/
      identity/             Login, users, access dependencies
      tenders/              Intake, tender lifecycle and metadata
      bids/                 Bid registration and lifecycle
      documents/            Uploads, parts, evidence, processing jobs and cache use
      jobs/                 Job records, publishing interface and status endpoint
      checklists/           Criteria, tender requirements and confirmed versions
      evaluation/           Verification, decisions and finalization
      pricing/              Priced BOQs, saved ranks and comparative XLSX
      reports/              Technical PDFs and reporting reads
      drafting/             Division templates, versions, previews and approvals
      signatures/           Signature detection results and officer review
      shortfalls/            Missing documents, letters, replies and resend operations
      prechecks/             Private bidder-side checks
      dashboard/             Paginated, access-scoped read models
    infrastructure/
      storage/               S3 adapter and readiness probe
      queue/                 Celery app, publisher, task entry point and worker signals
      ocr/                   OCR runtime and model-facing adapters
      ai/                    Model-provider adapters and shared client configuration
    workers/                 Runner, job context, registry and runtime coordination
    pipelines/               Shared document or AI workflows when several features need them
    models/                  Shared SQLAlchemy mappings while ownership is migrated
    schemas/                 Existing shared contracts while ownership is migrated
  migrations/                Existing Alembic history
  tests/                     Unit, API, database and workflow tests
domain/                      Criteria configuration, document types and approved templates
samples/                     Synthetic fixtures, expected verdicts and AI evaluation baselines
tools/                       Existing developer and evaluation tools
```

The tree describes ownership. Add a package when it has work to own. Keep audit, department/company models, and genuinely shared helpers in their existing locations until a move has a concrete benefit.

### Dependency and transaction rules

- A router handles authentication dependencies, HTTP input/output, and error translation. A feature service owns business operations, transaction boundaries, audit entries, and job scheduling. The pricing router and service are the first working example.
- Use plain functions and direct SQLAlchemy queries where they are sufficient. Extract query code when it is reused or complex. Use small, stable interfaces at external boundaries such as `JobQueue`.
- One feature should own each decision. Evaluation owns validity of technical decisions. Pricing consumes that decision and owns rank, ties, and money. Reports consume authoritative decisions and rankings.
- Preserve the order of locks, flushes, commits, and job publication during structural moves. Document uploads and draft generation interact with external storage, so cleanup and retries need their own verification.
- Preserve `/api/v1` paths, roles, request and response shapes, operation IDs, and download headers during moves. Use additive endpoints for new read models. Preserve UUID-based paths and existing records.
- Use one shared Alembic history. Avoid schema changes in package-move patches. When schema changes are needed, add a revision, migrate and verify existing data, and preserve a rollback or forward-fix path.

## 4. What has already been implemented

| Area | Current implementation and paths |
|---|---|
| Windows setup | `backend.cmd` launches the FastAPI API and Celery worker directly on Windows. `docker-compose.yml` launches PostgreSQL, Redis, SeaweedFS, a bucket initializer, and Mailpit. |
| Evaluation validity | `backend/app/services/evaluation.py::final_decisions_needing_review` checks finalized bids against the active checklist, source files, `verification_dirty`, and current mandatory decisions. The legacy path without a versioned checklist preserves its existing rules. Pricing blocks stale bids, flags stale rankings, and rejects stale comparative downloads. Technical reports mark these bids pending and use a `DRAFT-` filename. Regressions were added in `backend/tests/test_officer_flow.py`. |
| Pricing | `backend/app/modules/pricing/` owns the router, schemas, BOQ parsing, pricing sheet calculations, and comparative XLSX. `service.py` handles upload, deletion, state, ranking, reopening and export. The router translates HTTP and formats downloads. Ranking state currently lives in `Tender.details["price"]`, and ranking updates bid `quoted_amount`. |
| Reports | `backend/app/modules/reports/` contains the technical evaluation PDF, its read model and API. Shortfall letter generation and the common font helper are still in `backend/app/reports/`. |
| Identity | `backend/app/modules/identity/` owns the auth and user routers, identity schemas, role dependencies, password hashing, and token handling. Backend consumers and tests import the new paths. Existing token settings and access rules were carried through the move. |
| Tender, bid and document routes | The old `backend/app/api/routes/tenders.py` was split into `modules/tenders/router.py`, `modules/bids/router.py`, and `modules/documents/tender_router.py`. Standalone document read, download, preview and evidence routes are in `modules/documents/router.py`. The split kept the original handler definitions and route registration order. These routers still contain business logic to extract in a later pass. |
| Document processing | `backend/app/modules/documents/` contains upload, validation, page ranges, highlights, page words, amount correction, and saved-reading reuse. Its `jobs/` contains inspection, extraction, part discovery, page reading, and signature discovery. The model and prompt code in `backend/app/ai/` is still in place. |
| Jobs and workers | `backend/app/modules/jobs/service.py` holds the publishing protocol and job-record queries. `modules/jobs/router.py` holds `/api/v1/jobs/{job_id}`. `backend/app/workers/` contains the job runner, context and registry. Handler modules for checklists, bid checks and shortfall email are temporarily under `workers/handlers/`, ready to move with their features. |
| Infrastructure | `backend/app/infrastructure/storage/s3.py` contains storage and the S3 readiness probe. `infrastructure/ocr/page_reader.py` contains OCR integration. `infrastructure/queue/` contains Celery config, message publishing and task entry points. The legacy `app.worker.celery_app` and `app.worker.tasks` files are compatibility imports. `app/jobs/speed_test.py` and `app/jobs/timing_report.py` are existing diagnostic CLI entry points. |

### Existing contracts to preserve

- **Rankings.** `GET /api/v1/tenders/{tender_id}/price` returns `ranking` as `null` before ranking or after reopen. A saved ranking includes `at`, `by`, `stale`, and `order`. Each entry exposes `bid_id`, `company`, `rank`, `tie`, `label`, and exact decimal `total`. `ranking.order` is the source for the separate frontend redesign. A mocked API test in `backend/tests/test_price.py` covers persisted order, ties, reopening, and export.
- **Job wire format.** The task name is `jobs.run`, the default queue is `celery`, and the message carries one string UUID argument. PostgreSQL is the job status source. Keep job kind strings and payload keys stable, since existing database records and messages use them. The registry currently has `document.inspect`, `document.extract`, `document.find_parts`, `document.page_words`, `document.signatures`, `bid.check`, `tender.criteria_from_nit`, `tender.checklist_values`, `tender.requirements`, and `shortfall.email`.
- **Saved readings.** `modules/documents/reuse.py` hashes named AI source files and configuration to build cache keys. Reading and comparison keys matched before and after the document move. Even a comment or line-ending change in a hashed source can invalidate the cache. Compare fingerprints in the same checkout and settings before moving AI files. Preserve old keys for equivalent readings. Invalidate intentionally when inputs or behavior really change.
- **Identities and evidence.** Preserve department and company isolation, access to draft versus approved documents, the relationship between an original PDF and its parts, reviewed facts, decision history, and object keys. A draft-owned file can be referenced by a generated tender and must survive deletion of that tender reference.

## 5. Remaining implementation in order

### A. Move checklists and technical evaluation next

1. Start with `backend/app/api/routes/criteria.py`. Move its routes to `modules/checklists/router.py`. Move checklist versioning, preparation, and requirement-reading helpers from `app/services/checklists.py`, `checklist_ahead.py`, `checklist_starter.py`, `paper_values.py`, and `requirements.py` where their responsibilities belong. Follow imports before splitting helpers used by drafting or evaluation.
2. Move the checklist handlers `workers/handlers/criteria_from_nit.py`, `read_checklist_values.py`, and `read_requirements.py` with their feature. Rewire `workers/registry.py` and keep the persisted kind strings and payloads. Keep `domain/` YAML and existing schema classes compatible during the move.
3. Move `app/api/routes/evaluation.py`, `app/services/evaluation.py`, `bid_check.py`, `progress.py`, and `workers/handlers/check_bid.py` under `modules/evaluation/` as appropriate. Separate rule calculations from workflow operations and queries. Inspect `app/criteria/` before moving its rules, since bidder prechecks and template validation also use them.
4. Give evaluation a clear public validity function. Rewire pricing and technical reports to it without changing their contracts. Preserve the single-bid flow and legacy tender-wide start/rerun flow, confirmed checklist versions, officer overrides, audit, statuses, and page evidence. Batch reads only in a separately tested change.
5. Add a focused follow-up for ranking provenance. Today, after re-verification and re-finalization, a ranking with the same qualified bidder IDs can appear current again because it has no saved technical revision. Add a regression for that case. Persist or derive a stable revision covering the effective input and decision set used at ranking time. A saved ranking should become stale when that revision changes, even if the same bids qualify. Define how existing rankings without provenance are handled and preserve their audit history.

**Verification:** Use `test_officer_flow.py`, `test_single_bid_verification.py`, `test_evaluation.py`, `test_bid_check.py`, `test_live_checklist.py`, `test_tender_requirements.py`, and the pricing and report tests. Check that superseding a checklist or changing bid evidence blocks financial ranking until the required review is complete. Check that decisions for older checklist versions remain available.

### B. Finish the existing module boundaries

The tender, bid, document and identity routers were moved. Their business transactions still need focused extraction where the request handlers are large.

- **Tenders** — Extract create, publish, region changes, and paper intake workflows from `modules/tenders/router.py`. `services/tender_papers.py` and `services/regions.py` are relevant. Preserve create/upload validation, duplicate-reference behavior, department assignment, and the existing storage and transaction order.
- **Bids** — Extract create/register and identify operations from `modules/bids/router.py`. Preserve company reuse by PAN, uniqueness rules, tender access checks, and tender locking.
- **Documents** — Move document edit/delete and part update workflows out of `modules/documents/tender_router.py` into document services where practical. Keep the existing upload service and worker handlers. Preserve audit, preview offsets, reviewed values, shared original-file storage, and draft-owned storage keys.
- **Identity and reports** — Extract larger account-management and report-generation operations only where useful. Keep the role and permission model stable. Separate report querying and API delivery from rendering as needed.

**Verification:** Exercise department isolation, bearer authentication, duplicate official bid IDs, tender publication, merged PDFs, file association checks, evidence viewing, and the current rank and report downloads.

### C. Add durable recovery for committed jobs

The current application commits a job row and then publishes its UUID to Redis. Worker startup republishes recent unfinished jobs using a one-day look-back. Periodic dispatch and durable publish tracking have **not** been implemented. This means a successful database commit followed by a publish failure can leave a job queued until recovery runs.

1. Use PostgreSQL as the durable record for job creation and dispatch. Prefer extending the existing job records if that supports dispatch state cleanly, or use a small transactional outbox table. Write the pending dispatch record in the same transaction as the business operation and job row.
2. Add a periodic dispatcher/reconciler that retries failed publishes with bounded backoff and safe concurrent claiming. Keep the UUID message, task name and queue compatible with the worker. Use the existing runner locks and terminal-state checks to handle duplicate deliveries. Confirm what happens when publication succeeds immediately before the dispatcher crashes.
3. Preserve restart, retry and stale-running behavior. Define how job age and leases interact. An interrupted `shortfall.email` may already have sent mail, so preserve its existing uncertain-delivery behavior and manual resend path. Keep the dispatch path from silently sending it twice.
4. Add tests for a broker outage after commit, concurrent dispatch attempts, duplicate messages, worker restart, recovery of follow-up jobs, and uncertain email delivery. Verify with real Redis and PostgreSQL before calling this phase complete.

Keep the current worker image/process model. Introduce separate worker queues for resource-heavy work only if measured queue delays or resource contention justify it.

### D. Move drafting, signature review, shortfalls, and prechecks feature by feature

| Feature | Current files and migration guidance |
|---|---|
| Drafting | `api/routes/tender_drafts.py`, `services/tender_drafts.py`, `services/draft_tender.py`, and `app/tender_docs/`. Group these under `modules/drafting/` with feature services. Keep `domain/tender_templates/` and approved versions stable. Preserve watermarking, approval gates, generated-tender synchronization and storage ownership. |
| Signatures | `api/routes/signatures.py`, `services/signature_review.py`, `services/signatures.py`, and `modules/documents/jobs/find_signatures.py`. Group signature rules and review operations under `modules/signatures/`. Keep document processing's follow-up and job kind stable. Preserve which signatures can inherit a decision and the officer's review history. |
| Shortfalls | `api/routes/shortfall.py`, `services/shortfalls.py`, `services/shortfall_email.py`, `reports/shortfall_letter.py`, and `workers/handlers/send_shortfall_email.py`. Group business handling and letter rendering under `modules/shortfalls/`. Keep SMTP delivery behind infrastructure if separated. Retain manual delivery, DOCX/PDF, expiry and reply handling, and the email retry rules. Keep the shared font capability available to every renderer. |
| Prechecks | `api/routes/bidder.py`, `services/precheck.py`, `models/precheck.py` and shared company/criteria helpers. Group private prechecks under `modules/prechecks/` and use identity and evaluation interfaces. Preserve firm ownership and the current pilot rollout. Backend endpoints currently exist while bidder-facing frontend routes are disabled. Enabling bidder access is a separate product change. |

Preserve routes and behaviors first. Run `test_tender_drafts.py`, the division-template tests, `test_signatures.py`, `test_shortfall.py`, and `test_feature_b.py` for their respective slices. Verify that a user from one company or department cannot access another's private material.

### E. Finish isolating the AI pipeline and diagnostics

1. Move provider implementations from `app/ai/` into `app/infrastructure/ai/` where it gives a clear boundary. Keep the existing client abstraction, provider settings, fake client and token/cost tracking. Keep prompt and schema behavior together with the owning workflow or a shared pipeline where reuse justifies it.
2. Inventory the files in `modules/documents/reuse.py::READING_CODE` and `CHECKING_CODE` before changing locations. Record the baseline keys, keep stable logical names and equivalent content, and prove the moved pipeline can still use existing cached results. For a deliberate change in semantics, version the relevant reading so invalidation has a clear cause.
3. Separate evaluation tools and operational diagnostics from runtime code where useful. Preserve commands such as `make ai-eval`, `make ai-eval-pipeline`, `make ai-usage`, `make ai-timing`, and `make speed-test`, or replace an entry point with a compatible wrapper.
4. Use `samples/expected/PWDE-2026-001.expected.yaml`, `samples/synthetic/`, and `samples/eval-runs/` to verify behavior. Follow the existing AI privacy approvals for external processing. Regular tests use fake or disabled AI. Any live provider quality run uses synthetic samples, requires suitable approval and configuration, and must be reported separately from unit tests.

### F. Add backend summaries, then finish cleanup and release checks

- **Read models.** Add bounded, paginated, department-scoped endpoints for dashboard totals and attention items, tender overviews, bid workspace data, financial rankings, and reports as needed by the redesign. Choose endpoints based on actual screen needs. Keep existing endpoints while consumers migrate. Preserve the difference between an empty result and an unavailable service. Avoid loading all tender/decision rows to compute one dashboard page. Use authoritative backend evaluation and ranking data.
- **Data migrations.** Keep ordinary layout moves schema-preserving. If ranking revisions, dispatcher records or query/history needs require schema changes, use new Alembic revisions and verify an upgrade from existing pilot data. Pricing currently uses `Tender.details["price"]` and bids store `quoted_amount`. Normalizing prices or creating evaluation revision tables belongs in targeted migrations with a tested backfill and compatibility plan. Keep older audit history and template versions readable. The migration head observed here was `7a4d2c9b1e63`.
- **Tests and CI.** Add automated checks for lint, types, database upgrades, access-scoped API contracts and workflows. Keep the AI quality gate separate from fast CI when it relies on an approved provider. Add module import rules once the boundaries settle and document how to reproduce checks on Windows.
- **Operations and docs.** Update the root README's backend inventory, which still names historical paths. Keep startup commands usable, report queue wait and AI usage through existing diagnostics, and document recovery and data retention. Remove legacy shims only after proving launch commands and existing consumers no longer rely on them. Avoid unrelated framework, deployment or frontend changes.

## 6. Running and verifying the backend

### Local Windows setup

From the repo root, run setup if needed. Start Docker Desktop for infrastructure. The API and Celery are separate host processes.

```powershell
.\backend.cmd setup
.\backend.cmd infra
.\backend.cmd migrate
.\backend.cmd seed
```

Run `.\backend.cmd api` and `.\backend.cmd worker` in separate terminals. Use `/health`, `/health/ready` and `/docs` on `http://127.0.0.1:8000`. `health/ready` checks PostgreSQL, Redis and storage. A document job reaching completion verifies the worker path. The usual local ports are PostgreSQL `5433`, Redis `6379`, and S3 `8333`. The current Windows worker uses threads. Keep the Linux/prefork defaults intact.

Read `README.md` for local OCR and Devanagari font requirements. Tesseract needs English and Marathi language data for full scanned-page support. The optional RapidOCR model and Marathi report font are local assets outside the source moves. The root environment files contain configuration. Keep credentials out of logs, docs and test data.

### Verification commands

```powershell
Set-Location backend
.\.venv\Scripts\python.exe -m ruff check app tests
.\.venv\Scripts\python.exe -m mypy app
.\.venv\Scripts\python.exe -m pytest -q
git -c core.whitespace=cr-at-eol diff --check
```

For a focused patch, target the changed packages and the relevant tests first. The database test fixture recreates a separate database whose name ends in `_test` and uses a separate test bucket. Point it only at development or test infrastructure. For API moves, compare `app.main.app.openapi()` before and after. Keep the same active configuration and check path order for dynamic route precedence. The document stage changed only the source-file reference in the highlights endpoint description. If a whole-schema comparison differs, inspect the actual diff instead of assuming a contract changed.

### Verification already performed

| Stage | Result |
|---|---|
| Initial pricing and report moves | The original OpenAPI schema matched. 24 pricing/PDF unit tests passed. The earlier frontend portion passed ESLint, TypeScript, and a Webpack production build. The default Turbopack build failed in its CSS worker. This is historical context for the separate frontend team. |
| Pricing service | 25 tests passed, including the mocked price API flow. Ruff and mypy passed. The OpenAPI schema matched the pre-move version. |
| Identity and route split | 48 selected tests passed. Six moved protected routes returned `401` without credentials. Ruff, mypy, OpenAPI schema and path registration order matched the expected results. |
| Documents, jobs and infrastructure | 101 selected tests passed. Ruff and mypy passed. A Celery in-memory broker check delivered the existing `jobs.run` message and UUID. Cache fingerprints, all 10 persisted job kinds, route order, and the API contract were verified. |

**Still unverified:** Database-backed workflow tests and a complete live upload-to-worker run. Local PostgreSQL and object storage were unavailable to the previous session. No paid live AI evaluation was run as part of the restructuring. Some in-process async tests needed a local loopback connection that the previous Windows sandbox blocked. With permitted local execution, those selected tests ran successfully. Do not report an unavailable test as passed.

## 7. What completion looks like

- The remaining backend workflows live in their owning modules, and new business logic no longer accumulates in the old central route and service directories.
- Existing tender, bidder, document, draft, report, job and pricing URLs stay compatible for the frontend redesign. Canonical evaluation validity and saved ranks are reusable backend outputs.
- Current and older records remain readable. Audit entries, checklist and template versions, document references, queue messages, and equivalent cached readings survive the migration.
- Committed jobs recover after broker failure, and delivery retries do not duplicate uncertain email side effects.
- The complete backend suite and a synthetic end-to-end workflow pass on a clean dev stack. Document any remaining infrastructure limitations or decisions that still need the user.

### Instructions for Claude Code

Start by reviewing the working tree and preserving the current implementation. Implement **Section 5A** in small slices, then continue through the remaining sections. Keep structural moves, behavior fixes, and database migrations reviewable as separate changes. Run the relevant verification after each slice, carry forward any verified blockers, and continue with independent work when a live dependency is unavailable. Stay backend-only throughout this handoff.

## 8. What was done after this handoff (26 December 2026)

| Section | Result |
|---|---|
| 5A | Checklists and evaluation are modules with thin routers. The runner no longer knows features: each registers its handler and its failure handler in `workers/registry.py`. A ranking keeps a `technical_revision` of the checklist, results, finalisations, decisions and files it was made from, and is stale when that changes. A ranking saved before that is stale if the audit log has a finalisation after it. |
| 5B | Tenders, bids, documents, user accounts and reports have services. Services raise `core/problems.py`; `core/errors.py` answers as before. |
| 5C | `jobs.next_dispatch_at` and `dispatch_attempts` (migration `4e8b1d6c3f70`). `modules/jobs/dispatch.py` claims due jobs with `SKIP LOCKED` and sends their message again; it runs in the API process or alone. The API publishes from its own thread, so a silent Redis holds nobody up. |
| 5D | `drafting`, `signatures`, `shortfalls`, `prechecks`; SMTP and PDF fonts are infrastructure. |
| 5E | Providers in `infrastructure/ai`, shared reading in `pipelines`, tools in `diagnostics`. Cache keys follow what the code says, not where it is (`pipelines/code_version.py`); every key made before the move is still valid. |
| 5F | `GET /api/v1/dashboard/summary`, `/attention`, `/tenders`, `/tenders/{id}/bids`. One SQL rule for validity (`evaluation/validity.py`) serves evaluation, pricing, reports and these. CI, contract and architecture tests. |

**Checked.** The complete suite with PostgreSQL and storage. The API compared with the one before the refactor: nothing gone or changed, four endpoints added. The migration up, down and up on a copy of the development database. A live run on throwaway infrastructure with the real API, worker and Redis: upload to ranking, reports, Redis stopped and started, the worker killed, one shortfall email.

**Left, or not checked.**

- The development database is not migrated. Run `.\backend.cmd migrate` before starting this version.
- No paid AI run. `make ai-eval-pipeline COMPARE=baseline` needs an approved provider.
- The GitHub workflow and the Linux image have not been run.
- Two pairs of features still use each other: checklists and documents, documents and tenders (`KNOWN_PAIRS` in `test_architecture.py`).
- Prices are still in `Tender.details["price"]`. Own tables need a migration with a backfill.
- A bidder's pre-check has no AI comparison of the whole file. A requirement in the tender's own words, or an EMD exemption, stays CHECK_NEEDED there: only the officer settles it.

Fixed after this list was written: the pre-check showed the criteria of every checklist version together (now only the version in force); it had no rule for `tender_fee`, `earnest_money`, `verified_experience` and `required_documents`, so nobody could be READY (now the officer's `criteria/verification.py::verify`, with a test that both get the same answer); and the Claude client used an answer that Claude 5.6 had marked `schema_enforcement_failed` (now asked once more, then refused).
