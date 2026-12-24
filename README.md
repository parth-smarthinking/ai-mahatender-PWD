# MahaTender AI

AI services for the Mahatenders e-procurement portal, starting with a pilot for
**PWD Electrical** tenders: evaluation assistant, pre-submission checks, eligibility
self-check, price analysis, reports, NIT drafting and a help desk.

## Repository layout

```
backend/            FastAPI application (Python 3.12)
  app/
    main.py         app factory, middleware, routers
    core/           config, logging, request IDs, database engine + sessions, health checks
    models/         database tables (SQLAlchemy)
    api/routes/     HTTP endpoints (health, auth, users)
    api/deps.py     "who is calling" and role checks
    schemas/        API request/response shapes
    services/       shared logic: audit log, storage, upload checks, access rules, job queue
    criteria/       criteria templates and the check catalogue (thresholds per tender)
    ai/             AI wrapper (Claude/OpenAI/fake), page reader, schemas from YAML, extraction,
                    speech-to-text, reading an officer's tender description
    tender_docs/    fill approved DTP / notice / BOQ templates and check the result
    jobs/           background job runner and job handlers (inspect, extract)
    worker/         Celery app and tasks (the background worker process)
    seed.py         starter data: pilot department + admin user
  migrations/       Alembic database migrations
  tests/            unit tests + database tests (use a separate <db>_test database)
domain/             document types, criteria template, open questions (step 0),
  tender_templates/ approved blank DTP, notice and BOQ per division + template.yaml
samples/            synthetic tender + golden answers; real public NITs go in samples/real
tools/              sample generator
docker-compose.yml  API + worker + PostgreSQL (pgvector) + Redis + S3 storage (SeaweedFS)
```

## Getting started

Needs Python 3.12 and Docker Desktop.

```bash
make setup     # backend/.venv, dependencies, .env from .env.example
make up        # start PostgreSQL, Redis, S3 storage and the API in Docker
make migrate   # create / update the database tables
make seed      # add the PWD Electrical department and an admin user
```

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

PostgreSQL from Docker is on **localhost:5433** (not 5432), so it doesn't clash with a
PostgreSQL installed directly on your machine.

Then open:

- API docs: http://localhost:8000/docs
- Liveness: http://localhost:8000/health
- Readiness (checks PostgreSQL, Redis, storage): http://localhost:8000/health/ready
- Storage file browser: http://localhost:8888 (S3 API on port 8333)

To run the API on your machine instead of in Docker, keep the stack up and run `make run`
(stop the Docker `api` service first, or both will want port 8000). The yellow marks on scanned
pages need Tesseract (English and Marathi); it is in the Docker image, and without it only pages
with their own text are marked.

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
| `make logs` | Follow the API and worker logs |
| `make worker` | Run the background worker on your machine instead of in Docker. `WORKER_CONCURRENCY` jobs run at once (default 8). |
| `make down` | Stop the stack (data is kept) |
| `make samples` | Regenerate the synthetic test tender |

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
