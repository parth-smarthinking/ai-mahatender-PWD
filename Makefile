PY := backend/.venv/bin
COMPOSE := docker compose --env-file .env $(if $(wildcard .env.local),--env-file .env.local)

.PHONY: setup run worker up down logs migrate migration seed db-shell ai-eval ai-eval-pipeline ai-usage ai-timing speed-test test lint format typecheck check samples

setup:            ## create backend venv and install everything
	python3.12 -m venv backend/.venv
	$(PY)/pip install -q -r backend/requirements.txt -e "backend[dev]"
	test -f .env || cp .env.example .env

run:              ## run the API on your machine (needs `make up` for the databases)
	cd backend && .venv/bin/uvicorn app.main:app --reload --port 8000

worker:           ## run the background worker on your machine (needs `make up` for Redis)
	cd backend && .venv/bin/celery -A app.worker.celery_app worker --loglevel=INFO

up:               ## start only PostgreSQL, Redis, storage and Mailpit
	$(COMPOSE) up -d

down:
	$(COMPOSE) down

logs:
	$(COMPOSE) logs -f

migrate:          ## apply all pending database migrations
	cd backend && .venv/bin/alembic upgrade head

migration:        ## create a migration from model changes: make migration m="add x to y"
	cd backend && .venv/bin/alembic revision --autogenerate -m "$(m)"

seed:             ## add starter data (pilot department, admin user); safe to re-run
	cd backend && .venv/bin/python -m app.seed

db-shell:         ## open psql inside the database container
	$(COMPOSE) exec postgres psql -U mahatender -d mahatender

ai-eval:          ## run the real AI on the synthetic bidders vs golden answers: make ai-eval B="B2 B4"
	cd backend && .venv/bin/python -m app.diagnostics.evaluate_samples $(B)

ai-eval-pipeline: ## end-to-end AI quality test + gate (3 runs): make ai-eval-pipeline B="B1" SAVE=baseline COMPARE=baseline REPEAT=1
	cd backend && .venv/bin/python -m app.diagnostics.evaluate_pipeline $(B) $(if $(SAVE),--save $(SAVE)) $(if $(COMPARE),--compare $(COMPARE)) $(if $(REPEAT),--repeat $(REPEAT))

ai-usage: ## AI tokens and estimated cost recorded by background jobs: make ai-usage DAYS=7
	cd backend && .venv/bin/python -m app.diagnostics.usage_report $(if $(DAYS),--days $(DAYS))

ai-timing: ## where the time goes after an upload (queue waits, labelling, reading): make ai-timing DAYS=1
	cd backend && .venv/bin/python -m app.diagnostics.timing_report $(if $(DAYS),--days $(DAYS))

speed-test: ## time a large test bid through the running worker: make speed-test FILE=B1-100-scanned
	cd backend && .venv/bin/python -m app.diagnostics.speed_test $(FILE)

test:
	cd backend && .venv/bin/pytest -q

lint:
	cd backend && .venv/bin/ruff check . && .venv/bin/ruff format --check .

format:
	cd backend && .venv/bin/ruff check --fix . && .venv/bin/ruff format .

typecheck:
	cd backend && .venv/bin/mypy app

check: lint typecheck test

samples:          ## regenerate the synthetic test tender (step 0)
	$(PY)/python tools/generate_samples.py
