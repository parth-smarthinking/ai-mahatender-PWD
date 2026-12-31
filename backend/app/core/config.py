"""Application settings, read from environment variables and the repo-root .env file."""

import sys
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]
LOCAL_ASSETS = Path(sys.prefix) / "share" / "mahatender"
MARATHI_MODEL = "devanagari_PP-OCRv5_rec_mobile.onnx"

# Providers that send what they read to an outside service.
EXTERNAL_PROVIDERS = ("openai", "anthropic")
# Each provider's models when AI_MODEL / AI_MODEL_HARD are not set: (everyday, second try).
DEFAULT_MODELS = {
    "openai": ("gpt-5.4-mini", "gpt-5.4-mini"),  # gpt-5-mini / gpt-5 shut down 2026-12-11
    "anthropic": ("claude-opus-5-5", "claude-opus-5-5"),
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env", REPO_ROOT / ".env.local"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # App
    app_name: str = "MahaTender AI"
    environment: Literal["local", "dev", "staging", "production"] = "local"
    log_level: str = "INFO"
    log_json: bool = False
    api_v1_prefix: str = "/api/v1"
    cors_origins: list[str] = ["http://localhost:3000"]

    # PostgreSQL (+ pgvector)
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "mahatender"
    postgres_user: str = "mahatender"
    postgres_password: SecretStr = SecretStr("")

    # Redis (job queue, cache)
    redis_url: str = "redis://localhost:6379/0"
    worker_concurrency: int = 8
    # How often the API looks for jobs whose message was lost; 0: never
    job_dispatch_seconds: float = 15

    # Object storage (any S3-compatible server: SeaweedFS locally, govt cloud in production)
    s3_endpoint_url: str = "http://localhost:8333"
    s3_access_key: str = "mahatender"
    s3_secret_key: SecretStr = SecretStr("")
    s3_bucket: str = "mahatender-documents"
    s3_region: str = "us-east-1"  # required by the S3 protocol; ignored by SeaweedFS

    # Uploads (step 4)
    max_bidder_upload_mb: int = 100  # one PDF with all of a bidder's scans
    max_upload_mb: int = 25  # bidder PDFs are usually a few MB; scans can be larger

    # Email (shortfall letters to bidders). Locally SMTP_HOST is Mailpit (docker-compose):
    # every email is caught at http://localhost:8025 and none leaves. Point these at a real
    # mail server and the same emails go to the addresses the officers type.
    smtp_host: str = ""  # local defaults to Mailpit, other environments leave email off
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: SecretStr = SecretStr("")
    smtp_tls: bool = True  # STARTTLS; false for Mailpit
    smtp_ssl: bool = False  # SSL from the start (port 465)
    smtp_timeout_seconds: float = 30
    mail_from: str = "MahaTender <no-reply@mahatender.local>"

    # Health checks
    health_check_timeout_seconds: float = 2.0

    # Auth (step 3). The JWT secret signs login tokens: anyone who has it can forge one.
    jwt_secret_key: SecretStr = SecretStr("change-me-local-jwt-secret")
    jwt_algorithm: str = "HS256"
    # The access token is short; the refresh token renews it unnoticed until the sign-in ends,
    # counted from the login.
    access_token_minutes: int = 15
    refresh_token_hours: int = 12
    refresh_token_remember_days: int = 7  # with "Keep me signed in on this office computer"
    # Password given to the seeded admin user on first `make seed` (local/dev convenience).
    seed_admin_password: SecretStr | None = None

    # AI (step 5). "disabled": extraction jobs are skipped; "fake": canned answers (tests).
    ai_provider: Literal["disabled", "fake", "openai", "anthropic"] = "disabled"
    openai_api_key: SecretStr | None = None
    # Claude. Unset: the SDK's own sign-in (`ant auth login`) is used, e.g. on a laptop.
    anthropic_api_key: SecretStr | None = None
    # Only for a key that is not tied to one workspace: the workspace to use ("wrkspc_...").
    anthropic_workspace_id: str = ""
    # Empty: the provider's default (DEFAULT_MODELS below).
    ai_model: str = ""  # everyday documents
    ai_model_hard: str = ""  # hard reading: the tender notice's requirements
    # A bidder's unsure fields read again on their pages; empty = ai_model_hard. Claude Haiku
    # 5.5 here kept every verdict of the quality test at 45% less cost per bidder.
    ai_model_second_reading: str = ""
    ai_read_twice: bool = True  # unsure fields read again by the hard model, on their pages
    # What the quick comparison did not find, or doubts, is looked at again by ai_model_hard (on
    # the pages themselves) before the officer is told. Costs about as much as all the rest.
    ai_second_look: bool = True
    ai_reasoning_effort: Literal["minimal", "low", "medium", "high"] | None = "low"
    ai_timeout_seconds: float = 120
    # Background jobs use OpenAI's flex tier: the same model and answers at about half the
    # price, but slower. Busy or too slow -> the call is repeated on the normal tier at once.
    # Requests an officer waits for always use the normal tier. (Claude has no flex tier.)
    ai_flex: bool = True
    # How long a flex call may take before it is sent to the normal tier instead. Calls take
    # 3-19 s (measured on 100- and 300-page bids), so 90 s cuts none of them short, but a busy
    # flex tier costs an officer at most 90 s, not 10 minutes.
    ai_flex_timeout_seconds: float = 90
    ai_max_pages: int = 8  # pages read per document (cost control)
    ai_low_confidence: float = 0.6  # below this a value is flagged and later becomes UNCLEAR
    ai_transcribe_model: str = "gpt-4o-transcribe"  # speech to text (English, Marathi, Hindi)
    ai_max_audio_mb: int = 20  # the provider's limit is 25 MB per recording
    # Sending bidder documents to an external AI service needs the department's approval.
    # Outside local/dev this must be set explicitly, or the app refuses to start.
    ai_external_provider_approved: bool = False
    # Separate switch: with it off, nothing a bidder uploads is sent to the AI, even when the
    # AI is on for tender documents (which are public).
    ai_bidder_documents: bool = False
    # Pages read of one file. Real files are long (a 299-page tender, a 324-page bid): a page
    # that is not read is a paper the officer is told is missing.
    ai_tender_max_pages: int = 600  # a tender file, when making the checklist
    ai_bidder_max_pages: int = 1000  # a bidder's file

    # Domain configuration (document types, criteria templates)
    domain_dir: Path = REPO_ROOT / "domain"
    # Allow the native Python environment to carry its own OCR and PDF assets.
    ocr_marathi_model: Path = (
        LOCAL_ASSETS / MARATHI_MODEL
        if (LOCAL_ASSETS / MARATHI_MODEL).is_file()
        else Path("/opt") / MARATHI_MODEL
    )
    devanagari_font: Path = (
        LOCAL_ASSETS / "Lohit-Devanagari.ttf"
        if (LOCAL_ASSETS / "Lohit-Devanagari.ttf").is_file()
        else Path("/usr/share/fonts/truetype/lohit-devanagari/Lohit-Devanagari.ttf")
    )
    tesseract_cmd: str = (
        str(LOCAL_ASSETS / "tesseract/tesseract.exe")
        if (LOCAL_ASSETS / "tesseract/tesseract.exe").is_file()
        else "tesseract"
    )

    # Word -> PDF. Empty: `soffice` from the PATH, or LibreOffice's usual place on Windows.
    soffice_path: str = ""
    pdf_convert_timeout: float = 120  # seconds for one document

    # The Word editor in the app (Collabora). Empty: documents are made without the editing step.
    office_url: str = ""  # as this server reaches it, e.g. http://office:9980
    office_public_url: str = ""  # as the officers' browsers reach it; empty: the same
    office_callback_url: str = ""  # as the editor reaches this API, e.g. http://api:8000

    @model_validator(mode="after")
    def _local_mailpit(self) -> "Settings":
        # Match the former Compose defaults for local .env files without an SMTP host.
        if self.environment == "local" and not self.smtp_host and not self.smtp_user:
            self.smtp_host = "127.0.0.1"
            self.smtp_port = 1025
            self.smtp_tls = self.smtp_ssl = False
        return self

    @model_validator(mode="after")
    def _provider_models(self) -> "Settings":
        everyday, hard = DEFAULT_MODELS.get(self.ai_provider, DEFAULT_MODELS["openai"])
        self.ai_model = self.ai_model or everyday
        self.ai_model_hard = self.ai_model_hard or hard
        self.ai_model_second_reading = self.ai_model_second_reading or self.ai_model_hard
        return self

    @model_validator(mode="after")
    def _refuse_weak_secrets_outside_local(self) -> "Settings":
        if self.environment in ("staging", "production"):
            secret = self.jwt_secret_key.get_secret_value()
            if len(secret) < 32 or "change-me" in secret:
                raise ValueError(
                    "JWT_SECRET_KEY must be a random value of at least 32 characters "
                    f"in {self.environment}"
                )
            if self.ai_provider in EXTERNAL_PROVIDERS and not self.ai_external_provider_approved:
                raise ValueError(
                    f"AI_PROVIDER={self.ai_provider} sends documents outside our servers: set "
                    "AI_EXTERNAL_PROVIDER_APPROVED=true only once that is approved "
                    f"({self.environment})"
                )
        return self

    @property
    def database_url(self) -> str:
        return (
            f"postgresql+asyncpg://{self.postgres_user}:"
            f"{self.postgres_password.get_secret_value()}@"
            f"{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
