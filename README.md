# MahaTender AI

AI services for the Mahatenders e-procurement portal, starting with a pilot for
**PWD Electrical** tenders: evaluation assistant, pre-submission checks, eligibility
self-check, price analysis, reports, NIT drafting and a help desk.

## Repository layout

```
backend/            FastAPI application (Python 3.12)
  app/
    main.py         app factory, middleware, routers
    core/           config, logging, database sessions, health checks, problems.py (why a
                    feature refuses something) and errors.py (its HTTP answer)
    modules/        one package per feature: router.py (HTTP only), service.py (the work, its
                    transaction, audit and jobs), schemas.py, jobs/ (its background jobs)
      identity/ tenders/ bids/ documents/ jobs/ checklists/ evaluation/ pricing/ reports/
      drafting/ signatures/ shortfalls/ prechecks/ dashboard/
    pipelines/      reading documents with AI, shared by several features
    infrastructure/ ai/ (Claude, OpenAI, fake), queue/ (Celery), storage/ (S3), ocr/, mail/, pdf/
    workers/        job runner, the list of job kinds, dispatcher.py (lost messages)
    criteria/       document types, criteria templates, the check catalogue and its rules
    models/         database tables (SQLAlchemy)
    services/       access rules and the audit log, used by every feature
    diagnostics/    AI quality tests, usage, timing and speed reports (run by hand)
    worker/         old name of the Celery app, kept for existing start commands
    seed.py         starter data: pilot department + admin user
  migrations/       Alembic database migrations
  tests/            unit tests + database tests (use a separate <db>_test database)
domain/             document types, criteria template, open questions (step 0),
  tender_templates/ approved blank DTP, notice and BOQ per division + template.yaml
samples/            synthetic tender + golden answers; real public NITs go in samples/real
tools/              sample generator
backend.cmd         Windows commands for local development
docker-compose.yml  PostgreSQL (pgvector), Redis, S3 storage (SeaweedFS) and Mailpit
```

## Getting started

FastAPI and the Celery worker run directly on your machine with Python 3.12.
Docker Desktop runs the supporting services. The API listens at http://127.0.0.1:8000.
Start the Next.js frontend separately as described in [frontend/README.md](frontend/README.md).

### Windows (PowerShell)

From the repository root, use `uv` to set up the Python environment the first time.
The setup command preserves an existing `.env` and virtual environment.

```powershell
.\backend.cmd setup
.\backend.cmd infra
.\backend.cmd migrate
.\backend.cmd seed
```

For daily use, start Docker Desktop and run `.\backend.cmd infra`. Then run
`.\backend.cmd api` and `.\backend.cmd worker` in **separate terminals**.
The API reloads automatically. Restart the worker after changing job code.
Each terminal shows its own logs. Press Ctrl+C in each to stop the backend.
Use `docker compose stop` to stop the supporting services and keep the volumes.

### macOS and Linux

```bash
make setup
make up
make migrate
make seed
```

Run `make run` and `make worker` in separate terminals.

### Local settings

The backend reads `.env`, then optional `.env.local` in the repository root.
Environment variables take precedence. Use the commands above to load the same files
for Compose. Both files are ignored by Git. Keep credentials consistent with existing
volumes. Use `127.0.0.1` for the host endpoints in `.env.example`.
Mailpit catches local email at http://127.0.0.1:8025 unless a different SMTP host is configured.

On an existing installation, stop the old API and worker containers before starting
the native processes. Keep the database and storage volumes.

### Logging in

`make seed` creates `admin@mahatender.local` with the password in `SEED_ADMIN_PASSWORD`
(in your `.env`). In http://localhost:8000/docs click **Authorize**, enter that email and
password, and the docs page sends your token with every request. Admins create other users
with `POST /api/v1/users`.

### AI (document reading)

Set `AI_PROVIDER=anthropic` and `ANTHROPIC_API_KEY` in `.env` for Claude (or
`AI_PROVIDER=openai` and `OPENAI_API_KEY`; default `disabled`). Every upload is then inspected
and its facts extracted in the background into `document.extracted`. Claude's models default to
`claude-opus-5-5`; `AI_MODEL` / `AI_MODEL_HARD` choose others (e.g. `claude-haiku-5-5`).
Voice input (speech to text) always uses OpenAI: with Claude it works only if
`OPENAI_API_KEY` is set too. Without a key the AI is simply off (logged), the app still runs.
**Use only the synthetic samples** until the department approves sending documents to an
external AI service; outside local/dev the app refuses to start with `anthropic` or `openai`
unless `AI_EXTERNAL_PROVIDER_APPROVED=true`.

PostgreSQL is available on **127.0.0.1:5433**.

### Background jobs and recovery

A job is saved in the `jobs` table together with the change it belongs to; Redis only carries
a wake-up message. If Redis is down, or a process stops before the message is sent, nothing is
lost: the API looks every `JOB_DISPATCH_SECONDS` (15; 0 switches it off) for jobs that are due
and sends their message again, with growing pauses (up to an hour).

- A job that is still running is left alone. One whose worker was stopped is started again, at
  most twice.
- A shortfall email that was cut off is never sent again by itself: it is marked failed, and
  the officer decides with **Resend**.
- A job older than one day is not started any more. Upload the file or press the button again.
- If the worker must go on while the API is down, run `python -m app.workers.dispatcher` in
  `backend/` (`--once` for a single check).

Nothing is deleted on a schedule. The audit log can't be changed or deleted. AI readings of
deleted files stay in `saved_readings`, so the same file is not paid for twice.

Then open:

- API docs: http://localhost:8000/docs
- Liveness: http://localhost:8000/health
- Readiness (checks PostgreSQL, Redis, storage): http://localhost:8000/health/ready
- Storage file browser: http://localhost:8888 (S3 API on port 8333)

### Local OCR and Marathi reports

For full scan highlighting install Tesseract with `eng` and `mar` language data.
Set `TESSERACT_CMD` if the executable is outside PATH. Set `OCR_MARATHI_MODEL` to
the Devanagari RapidOCR model listed in `backend/Dockerfile` and `DEVANAGARI_FONT` to
`Lohit-Devanagari.ttf` for Marathi PDF output. Use absolute paths.

The backend also detects the following optional files in `backend/.venv/share/mahatender/`.

```text
tesseract/tesseract.exe     # Windows, with DLLs and tessdata/ alongside it
devanagari_PP-OCRv5_rec_mobile.onnx
Lohit-Devanagari.ttf
```

These assets are local to the machine. Preserve them before recreating the virtual
environment. Python dependency installation alone does not install these files.

### Create tender with AI

`/api/v1/tender-drafts`: an officer types or speaks the tender's details; the AI reads them
into fields (each with the words it came from) and asks for anything missing or unclear. From
the confirmed values, code fills the division's approved blanks in
`domain/tender_templates/<format>_v<version>/` (first: South Mumbai B-1, 2-page notice,
BoQ_Ver4.0 percentage). Previews are watermarked; the final files can be downloaded only after
the officer approves a version. Every version and change is kept. A new format, or a change
to one, is a new template folder, never an edit of a released one.

## Everyday commands

| Command | What it does |
|---|---|
| `make test` | Run the tests (needs `make up`: database tests use PostgreSQL) |
| `make migrate` | Apply pending database migrations |
| `make migration m="..."` | Generate a migration after changing models (always read it before applying) |
| `make seed` | Add starter data (safe to re-run) |
| `make ai-eval` | Run the real AI on the synthetic bidders and score it against the golden answers (`B="B2 B4"` for some) |
| `make ai-eval-pipeline` | End-to-end AI quality test: each synthetic bidder's files merged into one PDF, run through the whole pipeline (split, read, match, verdicts) and scored against the golden verdicts, with cost per stage and a quality gate. It runs 3 times and takes each verdict by majority, so one random AI slip decides nothing; a false MET or NOT_MET in any run still fails it (`REPEAT=1` for one quick run). `SAVE=baseline` keeps the run, `COMPARE=baseline` compares with it. **Run it before and after every AI change.** |
| `make ai-usage` | AI tokens (cached and reasoning included) and estimated cost recorded by background jobs, per job kind, step and tender. `DAYS=7` for the last week (default 30). |
| `make ai-timing` | Where the time goes after an upload, from the job records: per kind of job the queue wait and run time; per bidder file upload → documents ready, split into inspect, labelling and reading; the AI calls' seconds per step. `DAYS=1` for the last day (default 7). |
| `make speed-test FILE=B1-100-scanned` | Times one large test bid through the running worker (upload → documents ready), checks every document was found at its page, and shows the AI cost; removes its test data afterwards. Make the test bids once with `python tools/generate_samples.py --large 100 --scan` (or `--large 300 --scan`, or without `--scan` for typed). Needs the worker running with the AI on; costs a few US cents. |
| `make db-shell` | Open `psql` in the database container |
| `make lint` / `make format` | Check / fix code style (ruff) |
| `make typecheck` | Type-check with mypy |
| `make check` | All three |
| `make logs` | Follow the infrastructure logs |
| `make worker` | Run Celery locally. `WORKER_CONCURRENCY` jobs run at once (default 8). |
| `make down` | Stop the stack (data is kept) |
| `make samples` | Regenerate the synthetic test tender |

### Checks on Windows

Start Docker Desktop and run `.\backend.cmd infra` first; the tests use their own database.

```powershell
Set-Location backend
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
.\.venv\Scripts\python.exe -m mypy app
.\.venv\Scripts\python.exe -m pytest -q
```

The same checks run on GitHub (`.github/workflows/backend.yml`). Three tests guard the
structure; each says in its own text what to do when it fails:

| Test | Fails when |
|---|---|
| `test_architecture.py` | a part of the app uses one that it must not know |
| `test_contracts.py` | an existing endpoint, field, job kind or message changes |
| `test_code_version.py` | the AI reading code changes, so saved readings are read (and paid for) again |

## Build plan

| Step | Scope | Status |
|---|---|---|
| 0 | Domain material and synthetic test data | Done |
| 1 | Project setup | Done |
| 2 | Database and core models | Done |
| 3 | Auth, roles, audit log | Done |
| 4 | Tenders, file upload, background jobs | Done |
| 5 | Document pipeline: OCR and extraction | Done |
| 6 | Tender criteria from template (non-AI; NIT reading by AI later) | Done |
| 7 | Evaluation assistant: rule checks, officer decisions, finalize (non-AI rules) | Done |
| A | AI: similar-work judgement (C4) and criteria read from the NIT | Done |
| B | AI: bidder pre-submission check | Done |
| C | AI: clarification letters in English and Marathi | Later |
| D | AI: create tender (speak/type details -> DTP, notice, BOQ; preview, approve) | Done |
| 8 | Clarification letters and reports | |
| 9–14 | Pre-check, eligibility, price analysis, help desk, NIT drafting, hardening | |
