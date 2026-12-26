# MahaTender AI backend deep dive and troubleshooting guide

Use this guide to read the code, follow an operation, and diagnose a failure. It reflects the `restructure` working tree inspected at commit `11eb416` with additional local changes. The current code and `/openapi.json` are the source of truth for paths and behavior. [Architecture handoff](architecture-handoff.md) records the migration history. Some links in the older function index predate the module moves.

## 1. Build a mental model of the backend

MahaTender helps officers assemble tenders, inspect bidder evidence, apply technical criteria, record decisions, handle shortfalls, and rank qualified bids. It is a **modular monolith**. Features are separate Python modules in one application. FastAPI and Celery run as separate processes and share the same backend code and database.

```mermaid
flowchart LR
    User[Officer or bidder] --> API[FastAPI router]
    API --> Service[Feature service]
    Service --> PG[(PostgreSQL)]
    Service --> S3[(SeaweedFS file storage)]
    Service --> Redis[(Redis job messages)]
    Redis --> Worker[Celery runner and registry]
    Worker --> PG
    Worker --> S3
    Worker --> AI[OCR and AI adapters]
```

The API and worker run directly on Windows. Docker Desktop supplies PostgreSQL, Redis, SeaweedFS and Mailpit. **PostgreSQL is the record of what happened.** Redis carries a message containing a job ID. SeaweedFS holds file bytes. A PDF can exist in storage while extraction is still queued, and a live API can serve requests while the worker is stopped.

| Layer | Where to look | What it answers |
|---|---|---|
| App wiring | [`main.py`](../backend/app/main.py) | Which routers are registered, the API prefix, middleware, and the background dispatcher started with the API. |
| HTTP | `app/modules/<feature>/router.py` | Method, path, dependencies, response shape, and file headers. Identity and documents have more than one router. |
| Feature operation | `service.py`, `queries.py`, or the module-specific helper | What validation, state transition, transaction, audit entry, or background job the operation performs. |
| Input and output | Feature `schemas.py` | What the caller may send and what leaves the API. FastAPI can reject an invalid request before the service runs. |
| Data | [`models/`](../backend/app/models), [`migrations/`](../backend/migrations) | Which tables, constraints, fields, and changes are persisted. Migrations describe the database the code expects. |
| Shared rules and integrations | [`criteria/`](../backend/app/criteria), [`pipelines/`](../backend/app/pipelines), [`infrastructure/`](../backend/app/infrastructure) | How a rule is calculated, how documents are read, and how the code calls S3, Redis, AI or SMTP. |
| Queued work | [`workers/registry.py`](../backend/app/workers/registry.py), [`workers/runner.py`](../backend/app/workers/runner.py) | Which function runs a stored job kind, how the worker claims it, and how failure is reflected in the feature. |

### The records that move together

| Data | Location | What to inspect |
|---|---|---|
| Tender, bid, document | `tenders`, `bids`, `documents` | Tender department and status, bid company and official ID, document ownership and storage key. The UUID used in a URL is distinct from the tender reference or official Bid ID shown on screen. |
| Original PDF and parts | One S3 object, with document rows for the original and any parts | `part_of`, `page_from`, and `page_to` connect a part to its original file. Page references use the original PDF's numbering in saved results. |
| Technical criteria | `tender_checklists`, `criteria`, `criterion_results` | Confirmed checklist version, effective criterion parameters, system result, officer result, decision note, and page evidence. Draft criteria have no `checklist_id`. |
| Price sheet and rank | `tenders.details["price"]`, plus `bids.quoted_amount` | Uploaded BOQ rates and totals, saved rank order, and the technical revision used when ranking. |
| Document reading | `documents.quality`, `extracted`, `reviewed_facts`, `page_notes`, plus `page_words` and `saved_readings` | File readiness, model-produced facts and their confidence, human corrections, page notes and highlight positions. |
| Background job and history | `jobs`, `audit_log` | Status, kind, related IDs, progress, error, dispatch timing, and who performed a business action. Request audit entries can include the HTTP request ID. |

## 2. Start here when something breaks

1. **Capture the failing request.** Record the time, role, tender/bid/document UUIDs, HTTP method and path, status, and the response's `detail`. Keep `X-Request-ID` if present. Redact tokens, passwords, PAN, personal details, and file contents when sharing a report. If you start in the browser, the Request URL may be a Next.js proxy or server action. Find its downstream FastAPI call before deciding where the error originated.
2. **Find the first broken boundary.** Is the API unreachable, is a route refusing the operation, is a job waiting, or is a result wrong? Check the API terminal for the request ID. If a job was created, follow its **job UUID** in the job endpoint and worker logs. A new background process may have its own log context.
3. **Find the code that chose the outcome.** Search the exact `detail` text, then read the enclosing service and its caller. For background failures, search the job kind in the registry and read its handler and failure callback. Inspect the bits of stored state used by that branch before changing anything.
4. **Reproduce with the smallest synthetic case.** Use the same role, checklist version, and kind of document. Find a test that exercises the same branch. A real failure needs a change to the bad condition. An expected conflict usually needs the missing workflow step, such as confirming the checklist or reviewing an unclear criterion.
5. **Prove the correction at the level where it broke.** A pure rule needs a focused test. Request validation and permissions need an API test. A lost queue message requires a worker or dispatcher test. If a test needs infrastructure you cannot reach, record that verification gap.

Search the code from the repo root in PowerShell:

```powershell
rg -n --fixed-strings 'The tender documents changed' backend/app backend/tests
rg -n --fixed-strings 'document.extract' backend/app backend/tests
rg -n 'async def (prepare_checklist|confirm_version|verify_remaining|rank_bids)' backend/app
```

### Interpret signals before changing code

| Signal | First inspection | Typical resolution |
|---|---|---|
| API unreachable or browser request never reaches it | `backend.cmd api`, API terminal, browser Network tab, expected port `8000`, `/health`. | Start the API or fix the caller's local base URL/proxy setting. Check `[lang]` frontend routes separately from `/api/v1`. |
| `/health` works and `/health/ready` is `503` | Read `components` in the readiness response. Compare PostgreSQL, Redis and storage settings with Compose. | Restore the failing dependency or correct local configuration. Readiness probes these dependencies and a completed synthetic job verifies worker execution. |
| `401`, `403`, or `404` on a record visible to another user | Auth token and active user in `identity/dependencies.py`, role dependency on the route, and `services/access.py`. | Log in again, use the appropriate role, or confirm the record and correct department. A cross-department tender deliberately returns `404`. |
| `409` | Read the domain conflict message before investigating infrastructure. | Resolve the state guard. Examples include missing document type, stale checklist, a bid already finalized, or a price sheet locked by ranking. |
| `413`, `415`, or `422` | Upload limit/type rules, request schema, and response `detail`. | Use the supported file or body format. `422` can also be a feature validation error, such as a missing tender estimate or invalid BOQ rows. |
| `429` from `/auth/login` | The login audit and `_wait_before_retry()` in `identity/auth_router.py`. | Observe the `Retry-After` response and confirm the correct account. Production login protections should remain in place. |
| `502` or `503` during AI or file work | The provider/adapter and service logs. The failed background job may contain its own error even when the original request returned `201` or `202`. | Verify availability, configuration and approval. Retry the affected operation once the dependency is healthy and the workflow allows it. |
| `500` with a traceback | The first project frame and the original error in the API or worker log. | Reproduce the faulty input or state and add a test at that boundary. Check the migration when the error names a missing table or column. |

The HTTP mapping is in [`core/errors.py`](../backend/app/core/errors.py) and [`core/problems.py`](../backend/app/core/problems.py). [`core/middleware.py`](../backend/app/core/middleware.py) handles the request ID. In the case of a crash before headers are sent, use the request timestamp, path, log traceback, and related record IDs to correlate it.

## 3. Code walkthrough by feature

All HTTP paths below use the default `/api/v1` prefix except `/health`, `/health/ready`, and `/docs`. Start with the function named in each section and follow its imports. Use the matching tests as executable examples.

### Identity and users

- **Entry points.** `POST /auth/login`, `GET /auth/me`, and `/users` in [`identity/auth_router.py`](../backend/app/modules/identity/auth_router.py) and [`identity/users_router.py`](../backend/app/modules/identity/users_router.py).
- **What happens.** `login()` accepts form-encoded `username` and `password`, checks recent failures, verifies the password, audits the attempt, and issues a token on success. `get_current_user()` decodes the token and reloads the user so role or deactivation changes apply to later requests. `accounts.py` handles admin account creation and edits. `services/access.py` checks department ownership and verifies that nested IDs belong to the requested tender or bid.
- **When it breaks.** A valid login followed by failure on one tender usually calls for inspecting role or department and the exact record UUID. If everyone gets `401` after a configuration change, check the API process and the signing configuration locally, without printing secrets. Inspect `Retry-After` for a temporarily blocked login. Use `test_auth.py`, `test_input_limits.py`, and `test_seed.py`.

### Tender creation and intake

- **Entry points.** `/tenders`, `/tenders/read-papers`, `/tenders/upload`, and `/tenders/{id}/publish` in [`tenders/router.py`](../backend/app/modules/tenders/router.py).
- **What happens.** A manual create goes to `tenders/service.py`. The read/upload path goes to [`tenders/intake.py`](../backend/app/modules/tenders/intake.py). `papers.py` checks and classifies notice, DTP and BOQ inputs. Paper-reading helpers extract metadata and preserve source locations. The intake service combines the reading with officer-supplied values, checks tender reference uniqueness, creates the tender, and sends each attached file through the document upload path. `read-papers` is a preview of values. `upload` creates records. Publication is a tender status transition.
- **When it breaks.** `detail.code = no_cost` means the workflow still needs an estimated cost. Check the paper reading and the officer's submitted fields. `duplicate` calls for checking the existing tender reference and access scope before submitting again. Compare the preview and creation calls when a value changes between screens. Use `test_tenders.py`, `test_tender_papers.py`, and `test_real_tenders.py`.

### Bid registration and identifiers

- **Entry points.** `POST /tenders/{tender_id}/bids` and `PUT /tenders/{tender_id}/bids/{bid_id}/official-id` in [`bids/router.py`](../backend/app/modules/bids/router.py).
- **What happens.** [`bids/service.py`](../backend/app/modules/bids/service.py) locks the tender, checks for duplicate official Bid IDs, reuses a company by PAN when appropriate, creates the bid and audit row, and commits. An officer can add a bid before its official ID is known. Request validation lives in `bids/schemas.py`.
- **When it breaks.** Check whether the URL has the bid UUID or the official Bid ID. For a duplicate conflict, compare the official ID, company, and tender associations. A rejected format may come from the schema before duplicate checking runs. Use `test_tenders.py`, `test_live_checklist.py`, and `test_input_limits.py`.

### Document upload, processing, and evidence viewing

- **Entry points.** Upload and editing in [`documents/tender_router.py`](../backend/app/modules/documents/tender_router.py). Downloads, page previews, highlights, and search in [`documents/router.py`](../backend/app/modules/documents/router.py).
- **Write path.** `documents/service.py::upload_bid_document()` checks tender/bid ownership and calls `upload.py::store_upload()`. `validation.py` checks file bytes, size and fingerprint. Storage gets the original file. PostgreSQL gets the document, audit entry and `document.inspect` row. The service commits, then publishes the job ID. A bid upload sets `verification_dirty`.
- **Worker path.** `jobs/inspect_document.py` verifies the stored bytes and checks readability. For a readable, unlabelled bidder PDF with AI enabled, `jobs/find_parts.py` calls `pipelines/find_parts.py` to identify document ranges. A labelled readable file can go straight to `document.extract`. `jobs/extract_document.py` calls `pipelines/extract.py` to read typed facts, evidence and confidence. Approved corrections are stored in `reviewed_facts`, and the original AI output stays in `extracted`. `jobs/read_page_words.py` and `highlights.py` use embedded text, Tesseract and RapidOCR for evidence coordinates. Page reading can schedule `document.signatures`. `viewing.py` serves evidence and previews.
- **When it breaks.** Check the parent document and any parts, then `quality`, `extracted`, and the relevant job. A blank highlight can occur even when extraction succeeded. Check the fact's evidence page, the part offset, `page_words`, and OCR configuration. If an extraction job failed but the original file passed inspection, manual review may still be available. Use `test_jobs.py`, `test_document_parts.py`, `test_page_words.py`, `test_highlights.py`, `test_one_reading.py`, and `test_reuse.py`.

### Checklist and tender requirements

- **Entry points.** `/tenders/{id}/criteria/prepare`, `/criteria/confirm` and `/tenders/{id}/requirements/read` in [`checklists/router.py`](../backend/app/modules/checklists/router.py). The criteria endpoints also support adding and editing checks.
- **What happens.** `service.py::prepare_checklist()` pulls together the tender record, tender papers and applicable template. `starter.py` builds initial criteria. `paper_values.py` reads values from source text. `jobs/read_requirements.py` can read tender papers with AI and `requirements.py` handles suggestions and conflicts. `versions.py::confirm_version()` validates parameters and records the confirmed version and its source manifest. A new version supersedes the active one and preserves history.
- **When it breaks.** Check the tender's own paper types and readability, then the requirements job or notice reading, then the draft criteria. A missing fee or exemption flag can block confirmation by design. An amended source PDF can make the confirmed manifest stale. Prepare or review the draft and confirm the current version before re-running affected evaluations. Use `test_criteria.py`, `test_auto_checklist.py`, `test_paper_values.py`, and `test_tender_requirements.py`.

### Technical evaluation and officer decisions

- **Entry points.** `/tenders/{tender_id}/bids/{bid_id}/evaluation/confirm`, `/run`, `PUT /{criterion_id}`, `/accept-all`, and `/finalize` in [`evaluation/router.py`](../backend/app/modules/evaluation/router.py). Older tender-wide start/rerun routes remain for legacy flows.
- **What happens.** `service.py::_lock_bid()` checks readiness. `_verify_bid()` loads the active checklist and runs evaluation. `facts.py` combines extracted and officer-reviewed facts. `results.py::evaluate_bid()` invokes checks from `criteria/rules.py` and `criteria/verification.py` and saves a `CriterionResult` with reasons and evidence. When enabled, `jobs/check_bid.py` compares the bidder's files with the checklist and reruns evaluation with those findings. `service.py::decide()` writes the officer's decision separately. `summarise()` checks mandatory criteria and `finalize()` writes the resulting bid status and audit entry.
- **When it breaks.** Check whether a document is pending or untyped, the confirmed checklist is current, `verification_dirty` is set, or `bid.check` is still running. Compare `system_status`, `officer_status`, `system_changed_since_decision`, and the evidence for each mandatory row. A mandatory `NOT_MET` takes precedence over `UNCLEAR` in the suggested outcome. The officer still has to resolve outstanding mandatory decisions. Use `test_officer_flow.py`, `test_single_bid_verification.py`, `test_verification_rules.py`, `test_bid_check.py`, and `test_evaluation.py`.

### Signatures

- **Entry point.** `/tenders/{tender_id}/bids/{bid_id}/signatures` in [`signatures/router.py`](../backend/app/modules/signatures/router.py).
- **What happens.** `documents/jobs/follow_ups.py` can request `document.signatures` after page words are read. [`signatures/jobs/find_signatures.py`](../backend/app/modules/signatures/jobs/find_signatures.py) uses page images and text locations to find candidates. `detection.py` provides image detection and similarity helpers. `service.py` exposes results, signature crops and officer decisions. `review.py` determines which similar candidates may inherit an officer decision.
- **When it breaks.** Check the original file, its page-word job, then its signature job and `bid_signatures` rows. A highlighted candidate represents visual evidence for review. Check the decision and signer-side rules before changing similarity thresholds. Use `test_signatures.py`.

### Shortfall letters and replies

- **Entry point.** `/tenders/{tender_id}/bids/{bid_id}/shortfall` and its `/items`, `/letter`, `/resend`, `/documents`, and `/verify` routes in [`shortfalls/router.py`](../backend/app/modules/shortfalls/router.py).
- **What happens.** `items.py` builds suggested requirements from current evaluation results. `service.py` creates the request, records how it will be delivered, and marks the bid as waiting for the shortfall. `letter.py` renders downloads. An email delivery queues `shortfall.email`, whose handler sends through `infrastructure/mail/smtp.py`. Incoming files go through the document service, and the officer verifies the remaining requirements.
- **When it breaks.** Read the **shortfall's** `email_status` and `email_error` alongside the **job's** status. An SMTP refusal can produce a completed job with `sent: false`. Check Mailpit locally, confirm whether the letter was designated for hand delivery, and use the explicit resend flow after resolving a failure. If delivery was interrupted, check whether an email already went out before authorizing a resend. Use `test_shortfall.py`.

### Pricing, comparative statements, and technical reports

- **Entry points.** `/tenders/{id}/price`, `/price/bids/{bid_id}/boq`, `/price/rank`, `/price/reopen`, `/price/comparative`, and `/tenders/{id}/evaluation/report`. See [`pricing/router.py`](../backend/app/modules/pricing/router.py) and [`reports/router.py`](../backend/app/modules/reports/router.py).
- **What happens.** `pricing/boq_sheet.py` parses the uploaded Excel. `pricing/sheet.py` computes exact decimal totals, checks item compatibility and ranks equal amounts together. `pricing/service.py` checks eligible bids and current technical decisions, calculates and persists ranking, and exports XLSX. It stores the `technical_revision` used for ranking. `evaluation/validity.py` owns re-verification and revision checks. `reports/technical.py` assembles effective technical results and `technical_pdf.py` renders the PDF.
- **When it breaks.** Inspect `can_rank`, `rank_blocker`, `ranking.stale`, and `ranking.order` in the price response. If a bid's status says qualified and `rank_blocker` still asks for re-verification, inspect the active checklist, `verification_dirty`, and unresolved decisions. A stale saved ranking stays visible as stale history. Comparative export requires a current ranking. Confirm the technical decisions, then use reopen and rerank where appropriate. A `DRAFT-` technical PDF can be the expected result when review is pending. Use `test_price.py`, `test_report_pdf.py`, and `test_officer_flow.py`.

### Drafting and generated tender documents

- **Entry point.** `/tender-drafts` and its `/fields`, `/generate`, `/versions/{number}/preview/{doc}`, `/approve`, and `/download/{doc}` routes in [`drafting/router.py`](../backend/app/modules/drafting/router.py).
- **What happens.** `drafting/service.py` accepts fields and optional brief text or speech. `intake.py` processes AI suggestions. `drafts.py::make_version()` calls the template generators in `drafting/documents/`. The version records the inputs and generated files. Approval checks that the version still represents the current draft. `tender_link.py` creates or updates the related tender and links generated documents, which enter the regular inspection pipeline. Approved templates are defined under [`domain/tender_templates/`](../domain/tender_templates).
- **When it breaks.** For generation or approval, inspect the selected template, field errors, AI conflicts, current draft revision and target version. If generation succeeds but the linked tender or one of its documents is missing, inspect `tender_link.py`, storage ownership, and follow-up jobs. A preview and an approved file use different access paths. For a Marathi PDF issue, check the configured Devanagari font through `infrastructure/pdf/fonts.py`. Use `test_tender_drafts.py`, `test_tender_divisions.py`, and `test_tender_dhule.py`.

### Bidder prechecks

- **Entry point.** `/bidder/company`, `/bidder/tenders`, and `/bidder/prechecks/...` in [`prechecks/router.py`](../backend/app/modules/prechecks/router.py).
- **What happens.** `prechecks/service.py` checks that a tender is published and a precheck belongs to the caller's company. It reuses document uploads but keeps the evidence private to the precheck. `check.py::requirements_of()` selects the active confirmed checklist, the draft if it has no confirmed version, or the template fallback. `run_precheck()` returns `STILL_READING`, `FIX_NEEDED`, `CHECK_NEEDED`, or `READY`. The precheck shares technical rules for supported criteria. Judgments requiring the official review or full bid comparison can remain uncertain.
- **When it breaks.** Check company membership, whether the tender is published, the selected checklist version, and whether inspection or reading is pending for a precheck file. A `READY` precheck is feedback and the officer workflow records the official decision separately. Use `test_feature_b.py` and, where present in this working tree, `test_precheck_checklist.py`.

### Dashboard and operational tools

- **Entry point.** `/dashboard/summary`, `/dashboard/attention`, `/dashboard/tenders`, `/dashboard/tenders/{tender_id}/bids`, and for the officer's home `/dashboard/pipeline`, `/dashboard/dates`, and `/dashboard/activity` in [`dashboard/router.py`](../backend/app/modules/dashboard/router.py).
- **What happens.** [`dashboard/queries.py`](../backend/app/modules/dashboard/queries.py) builds department-scoped aggregates and paginated read models from PostgreSQL. It uses evaluation validity and saved pricing to report what stands now. [`dashboard/home.py`](../backend/app/modules/dashboard/home.py) reads the stage of every tender, the coming dates in tender papers and shortfall letters, and the latest steps in the audit log. An out-of-date qualification can count as attention needed even when the persisted bid status is qualified.
- **When it breaks.** Compare requests with the same role, department, filters and pagination. Inspect the query and its definition of active, awaiting decision, or needing re-verification before assuming the source record is wrong. Use `test_dashboard.py`. Operational modules in [`diagnostics/`](../backend/app/diagnostics) cover job timing, AI usage, sample evaluation and the speed test. `Makefile` defines the supported entry points. Run paid AI diagnostics only with an approved provider and synthetic data.

## 4. Worked failure by layer

### Case A — A bidder PDF uploads but stays queued

1. The upload returns `201` and a `job_id`. Fetch `GET /api/v1/jobs/{job_id}` as an authorized staff user. If the job exists, the upload write path reached PostgreSQL.
2. If it remains `queued`, look for that job kind in the worker terminal. Confirm the worker is running and connected to the same Redis URL as the API. Check `/health/ready` and the API log for `saved but its message was not sent yet`.
3. The API starts `dispatch_forever()` from `main.py` when `JOB_DISPATCH_SECONDS` is positive. `modules/jobs/dispatch.py::claim_due()` checks `next_dispatch_at`, status, age, and whether a running job's lock is held. A healthy running job is left to finish. A due queued job can be republished. A due interrupted job can be republished within the recovery window. The dispatcher uses row locks with `SKIP LOCKED` to avoid two dispatchers claiming the same row at once.
4. If it became `failed`, read the job `error` and the worker traceback. `workers/registry.py` identifies the feature's failure handler. Depending on the failed step, a readable file can still be viewed even when AI extraction fails. Inspect file and job status separately.
5. Fix the first failed dependency or condition, then confirm the original job progresses or use the supported retry action. Repeated uploads create new state or hit deduplication. Direct edits to status fields bypass the job and audit design. `test_job_dispatch.py` covers recovery behavior and `test_celery_queue.py` covers the message contract.

### Case B — An officer sees `409` when ranking a qualified bid

1. Read the `rank_blocker` from `GET /api/v1/tenders/{id}/price`. The blocker can refer to **any bid on the tender**, since ranking requires current technical decisions and BOQs for all qualified bids.
2. If the blocker says to re-verify, open the technical evaluation for the affected bids. A new file may set `verification_dirty`, a changed source document may invalidate the active checklist, or a mandatory result may lack a current officer decision. `evaluation/validity.py::needing_review()` is the shared validity query.
3. Confirm the current checklist when papers changed, rerun verification on affected bids, and resolve outstanding decisions. After officers finalize, reopen a stale ranking with a reason and rank again. The new ranking records the technical revision it used.
4. Confirm the price response, XLSX export and audit entries. If the guard fires with valid state, reproduce that exact condition in `test_officer_flow.py` or a focused pricing API test and investigate `validity.py` before changing the pricing guard.

### Case C — A checklist result appears to disagree with a PDF

Start from one criterion code. Compare its **confirmed** parameters with the bidder's extracted fact and its evidence page. If the extracted value is wrong, inspect document type, selected pages and the confidence before changing the rule. If the value is right and the rule's result is wrong, reproduce the numeric or date calculation in `test_verification_rules.py`. If the system result is right and the displayed final decision differs, check the officer's recorded decision and audit history. Those are different branches with different fixes.

## 5. Local commands and database inspection

From the repo root in PowerShell, inspect the stack and API:

```powershell
docker compose ps
Invoke-RestMethod 'http://127.0.0.1:8000/health'
Invoke-RestMethod 'http://127.0.0.1:8000/health/ready'
```

Use the API and worker terminals for the request and job logs. `docker compose logs --tail 80 postgres redis storage` shows the infrastructure logs. If the API reports a missing column such as `next_dispatch_at`, compare the dev database's current Alembic revision with the code's head before changing application code:

```powershell
Push-Location backend
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m alembic heads
Pop-Location
```

For a local development database behind the code, use `.\backend.cmd migrate`. The observed head is `4e8b1d6c3f70`, which adds job dispatch fields. Recheck it on newer checkouts. Keep external SMTP and external AI disabled or use approved settings when exercising synthetic workflows. Mailpit's local inbox is on port `8025`.

### Read-only SQL for one synthetic incident

Prefer the API first because it applies role and ownership checks. Use these in a **local development** `psql` session when you need to compare rows. Replace the example UUIDs. The queries omit file contents, raw evidence, email addresses, and audit payloads.

```sql
\set bid_id '00000000-0000-0000-0000-000000000001'
\set job_id '00000000-0000-0000-0000-000000000002'

BEGIN READ ONLY;

SELECT b.id, b.tender_id, b.status, b.verification_dirty,
       c.id AS active_checklist_id, c.version AS active_version
FROM bids b
LEFT JOIN tender_checklists c
  ON c.tender_id = b.tender_id AND c.superseded_at IS NULL
WHERE b.id = :'bid_id'::uuid;

SELECT d.id, d.part_of, d.page_from, d.page_to, d.doc_type, d.status,
       d.quality->>'ai_status' AS ai_status, d.quality->>'parts_status' AS parts_status
FROM documents d
WHERE d.bid_id = :'bid_id'::uuid
ORDER BY d.created_at;

SELECT j.id, j.kind, j.status, j.progress, j.started_at, j.finished_at,
       j.dispatch_attempts, j.next_dispatch_at
FROM jobs j WHERE j.id = :'job_id'::uuid;

SELECT c.code, c.mandatory, r.system_status, r.officer_status,
       r.system_changed_since_decision, r.decided_at
FROM bids b
JOIN tender_checklists t ON t.tender_id = b.tender_id AND t.superseded_at IS NULL
JOIN criteria c ON c.checklist_id = t.id
LEFT JOIN criterion_results r ON r.criterion_id = c.id AND r.bid_id = b.id
WHERE b.id = :'bid_id'::uuid
ORDER BY c.sort_order, c.code;

ROLLBACK;
```

The last query is for the versioned checklist flow. Older legacy results use criteria without a `checklist_id`. Get the job error from its authorized status endpoint or the local worker log when needed. Avoid copying raw evidence to an issue report.

## 6. Turn a diagnosis into a fix

1. **Write down the expected rule.** For example, “Ranking must stay stale after a bidder is re-finalized with the same qualified status.” State the affected inputs, owner and result.
2. **Encode the reproduction.** Use a pure fixture for a date or rounding problem, an API fixture for role/state validation, or a development job test for queue behavior. Existing tests normally replace the AI client and job publisher where appropriate. Database tests create and rebuild the separate `_test` database and use test storage. Check the environment before running them.
3. **Fix the owner.** Fix source reading in documents or checklist intake, result validity in `evaluation/validity.py`, price and ranking in `pricing/`, retry behavior in `modules/jobs/dispatch.py`, and wrong UI labels in the frontend's own workstream. Avoid duplicating the rule in a consumer just to hide a symptom.
4. **Preserve contracts and state.** Keep the job task name, kind strings, and payload keys stable. Keep API paths and protected state transitions compatible. Commit business changes before publishing their job. Use the tender lock where the operation mutates tender state. When moving AI code, check the cached-reading fingerprints in `pipelines/code_version.py` instead of clearing all saved readings.
5. **Run focused tests, then related checks.** For example, a change in evaluation validity affects pricing, reports and dashboard queries even if the change touches one file.

```powershell
Push-Location backend
.\.venv\Scripts\python.exe -m pytest -q tests/test_price.py tests/test_report_pdf.py tests/test_dashboard.py
.\.venv\Scripts\python.exe -m pytest -q tests/test_architecture.py tests/test_contracts.py tests/test_code_version.py
.\.venv\Scripts\python.exe -m ruff check app tests
.\.venv\Scripts\python.exe -m mypy app
Pop-Location
```

`test_contracts.py` uses `backend/tests/contracts/api.json` as an API baseline. `test_architecture.py` checks boundaries. `test_code_version.py` protects AI reading compatibility. A rule whose assumptions change needs a regression example and, where appropriate, a separate AI quality run. Existing synthetic papers and expected outputs are in `samples/`. Use a test tender in Swagger or the documented local sample loader to learn the objects and expected states.

### What to tell the next person

```text
Operation and role:
Environment and build or commit:
Exact API method and path:
Expected behavior:
Actual status and redacted detail:
Request ID, tender/bid/document/job UUIDs:
Last successful step and first failing step:
Code file and condition that explains the failure:
Minimal synthetic reproduction:
Proposed fix and regression test:
Checks passed and checks still pending:
```

## 7. Suggested reading order

1. **Take one bid from document upload to a final decision.** Read `test_officer_flow.py::test_upload_confirm_results` alongside the document, checklist and evaluation modules. Record the IDs and compare them with the data map above.
2. **Follow one worker job.** Start at `document.inspect`, trace the follow-ups through `workers/registry.py`, and compare a clean run with a rejected PDF or a missing type. Inspect the request, stored job, worker log and document status in order.
3. **Follow one stale result.** Start at pricing's `rank_blocker`, read `evaluation/validity.py`, and trace a file or checklist change to re-verification and reranking. Then check the report and dashboard outputs for the same tender.
4. **Read the secondary workflows.** Use the existing drafting, shortfall, signature and precheck tests to see how they reuse the main system and where they have their own state and access rules.

After each exercise, explain the flow in one sentence using this template: “This request reaches this handler, which writes these records or queues this job. This observable state tells me whether that step succeeded.” That is the shortest way to turn a screen symptom into a code-level diagnosis.
