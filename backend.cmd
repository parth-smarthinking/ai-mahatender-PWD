@echo off
setlocal
cd /d "%~dp0"
if /i "%~1"=="setup" goto setup
if /i "%~1"=="infra" goto infra
if /i "%~1"=="api" goto api
if /i "%~1"=="worker" goto worker
if /i "%~1"=="migrate" goto migrate
if /i "%~1"=="seed" goto seed
echo Usage: backend.cmd setup ^| infra ^| migrate ^| seed ^| api ^| worker
exit /b 1

:setup
if not exist .env copy .env.example .env >nul
if not exist backend\.venv\Scripts\python.exe (
    uv venv --python 3.12 backend\.venv || exit /b 1
)
uv pip install --python backend\.venv\Scripts\python.exe -r backend\requirements.txt -e "backend[dev]"
exit /b %errorlevel%

:infra
set "overrides="
if exist .env.local set "overrides=--env-file .env.local"
docker compose --env-file .env %overrides% up -d
exit /b %errorlevel%

:api
cd backend
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload --reload-dir app
exit /b %errorlevel%

:worker
cd backend
.venv\Scripts\python.exe -m celery -A app.worker.celery_app worker --pool=threads --loglevel=INFO
exit /b %errorlevel%

:migrate
cd backend
.venv\Scripts\python.exe -m alembic upgrade head
exit /b %errorlevel%

:seed
cd backend
.venv\Scripts\python.exe -m app.seed
exit /b %errorlevel%
