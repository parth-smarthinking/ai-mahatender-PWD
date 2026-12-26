# Working on MahaTender AI

Start with a screen, an API request, or a rule you want to change. Follow that path through the code and use an existing test to see which behavior callers rely on. The [backend function index](backend-function-index.md) lets you look up a function or FastAPI path by name.

## Follow one request

```text
Click in the browser
  → Next.js page, Server Action, or /api handler
  → FastAPI route under /api/v1
  → Request schema, permissions, and business rules
  → PostgreSQL writes and audit records, or a response from existing data
  → Redis and Celery for work that runs in the background
```

Open the browser's Network tab and repeat the action. A browser request to Next.js may hide a second request from the Next.js server to FastAPI. Find the form action or handler in `frontend/src`, then look for its `apiFetch()` or `apiRaw()` call. The client adds `/api/v1`. FastAPI combines the router prefix with the path in the handler's decorator. For instance, `prefix="/tenders"` plus `@router.get("/{tender_id}")` becomes `GET /api/v1/tenders/{tender_id}`. Swagger lists the exposed paths and request bodies at [localhost:8000/docs](http://127.0.0.1:8000/docs).

| Where you are | What to read there |
| --- | --- |
| [Next.js API client](../frontend/src/lib/api.ts) and `frontend/src/lib/*-actions.ts` | Where the frontend sends the request, what data it sends, and how it handles errors. |
| [FastAPI routes](../backend/app/api/routes) | The HTTP method, dependencies, request and response types, and often some business logic and transaction handling. |
| [Pydantic schemas](../backend/app/schemas) | Which inputs are required, which values validation accepts, and which fields leave the API. Look for schemas defined directly in the route file too. |
| [Services](../backend/app/services) and [criteria](../backend/app/criteria) | Reused operations and checks. Read the callers to see which workflows share a function. |
| [SQLAlchemy models](../backend/app/models) and [Alembic migrations](../backend/migrations) | What is persisted, which fields are nullable, and which constraints apply to existing and new records. |
| [Job registry](../backend/app/jobs/runner.py#L58) | Which Python function runs each string job kind. Search for the job kind as well as the handler name to find where the work starts. |

## Core paths to know

| Workflow | Functions in order | Behavior to preserve during a move |
| --- | --- | --- |
| Add a bidder | [`createBid()`](../frontend/src/lib/tender-actions.ts#L71) → [`create_bid()`](../backend/app/api/routes/tenders.py#L505) | Creating a bid accepts an optional official ID. The handler checks for duplicates within the tender and can reuse a company by PAN. |
| Upload a technical file | [`upload_bid_document()`](../backend/app/api/routes/tenders.py#L673) → [`store_upload()`](../backend/app/services/document_upload.py#L69) → [`run_job()`](../backend/app/jobs/runner.py#L80) → [`inspect_document()`](../backend/app/jobs/inspect_document.py#L80) | SeaweedFS holds the bytes. PostgreSQL holds the document, job, and audit records. Commit the job before publishing its ID to Redis. A bidder-file change can require re-verification. |
| Verify and finalize a bid | [`confirm_and_verify()`](../backend/app/api/routes/evaluation.py#L458) → [`confirm_version()`](../backend/app/services/checklists.py#L144) → [`_verify_bid()`](../backend/app/api/routes/evaluation.py#L398) → [`evaluate_bid()`](../backend/app/services/evaluation.py#L205) → [`verify()`](../backend/app/criteria/verification.py#L623). [`decide()`](../backend/app/api/routes/evaluation.py#L528) and [`finalize()`](../backend/app/api/routes/evaluation.py#L615) are separate requests. | The confirmed checklist belongs to the tender. The result keeps the system's answer, evidence, and officer's decision. Where allowed, a `bid.check` job can add AI evidence and rerun the evaluation. |
| Rank prices and produce reports | [`upload_boq()`](../backend/app/api/routes/price.py#L192) → [`take_boq()`](../backend/app/price/sheet.py#L87). [`rank_bids()`](../backend/app/api/routes/price.py#L277) calls [`rank()`](../backend/app/price/sheet.py#L135). [`report_bids()`](../backend/app/reports/technical.py#L110) supplies the technical PDF. | Keep exact decimal amounts and the tie rule. The current working tree contains a re-verification check shared by pricing and technical reports. Review [`final_decisions_needing_review()`](../backend/app/services/evaluation.py#L43) before touching either consumer. |
| Generate a tender draft | [`generate_documents()`](../backend/app/api/routes/tender_drafts.py#L441) → [`make_version()`](../backend/app/services/tender_drafts.py#L167) → [`link_tender()`](../backend/app/services/draft_tender.py#L158). Approval uses [`approve_version()`](../backend/app/services/tender_drafts.py#L236). | Draft revisions, watermarked previews, approved files, and the linked tender serve different purposes. Check storage ownership before changing file cleanup. |

## Worked example for a small change

Suppose official Bid IDs should accept a slash, such as `PWD/2026-17`. The identifier is a string stored on the bid. The UUID in the URL still identifies the bid record.

1. Search for `official_bid_id`. There are two input paths. [`BidCreate` and `BidIdentification`](../backend/app/schemas/tender.py#L86) both validate the format. [`create_bid()`](../backend/app/api/routes/tenders.py#L505) handles entering it during creation, and [`identify_bid()`](../backend/app/api/routes/tenders.py#L586) handles entering it later.
2. Update both validators, using one shared format if you want to prevent the paths from drifting. Keep the 100-character limit and tender-level uniqueness. Allowing one extra character inside the existing text field requires no database migration. [Bid model](../backend/app/models/tender.py#L163)
3. Check both forms and actions for any frontend format restriction or validation message. These inputs currently enforce length, and the server actions send the value as JSON. [Add bidder form](../frontend/src/components/add-bid-form.tsx) · [Save official ID action](../frontend/src/lib/evaluation-actions.ts#L223)
4. Extend the existing test to cover a slash in both requests, an invalid input, and a duplicate. Preserve the ability to add a bidder before the official ID is known. [Existing workflow test](../backend/tests/test_live_checklist.py#L177)

Find the same paths from the repository root in PowerShell.

```powershell
rg -n --fixed-strings 'official_bid_id' backend/app frontend/src backend/tests
rg -n --fixed-strings 'identifyBid' frontend/src
```

For a first structural refactor, you could extract the body of `identify_bid()` into a bid service while keeping the route, request schema, and response schema in place. Preserve the tender lock, duplicate check, and audit write in the same operation. Use the existing API test to confirm that callers still reach the operation through the normal URL. Treat allowing slashes as its own behavior change.

## Make changes in small slices

1. **Write the before and after in one sentence each.** Include who can perform the action and what should happen to existing tenders. If a new setting changes the meaning of an old outcome, decide what the old outcome should display.
2. **Run a focused test on the current code.** Pick a test that calls the same endpoint as the UI. A rule test is useful when the change is confined to a calculation, such as the BOQ tie rule.
3. **Change one operation at a time.** For a refactor, move Python code while preserving the route paths, payloads, commits, role checks, audit entries, and job kinds. Make a requested behavior change in a separate diff so a regression is easier to trace.
4. **Check the consumers.** If an API field changes, search for its JSON key in frontend types, forms, and views. If a stored field changes, check the model, existing rows, and whether an Alembic migration is needed. If a background operation changes, read where the job is queued, how the worker handles failure, and how the screen reads progress.
5. **Verify the feature at the same level where you changed it.** Run the unit or API test, then walk through the affected UI with a synthetic tender when you change a screen. Check both locales when you edit text.

### Useful tests to start with

Run from the repository root. The BOQ tests below use local sample files. The officer workflow test uses PostgreSQL and SeaweedFS through the project's [test fixtures](../backend/tests/conftest.py). Its database name ends in `_test` and the fixture rebuilds it on each run.

```powershell
Push-Location backend
.\.venv\Scripts\python.exe -m pytest -q tests/test_price.py
.\.venv\Scripts\python.exe -m pytest -q tests/test_officer_flow.py::test_upload_confirm_results
Pop-Location
```

The [officer workflow test](../backend/tests/test_officer_flow.py#L82) is a good first read. It shows the request sequence, expected results, evidence, and what changes when a checklist is superseded. Start with the path you want to change and use the function index when you reach an unfamiliar call.
