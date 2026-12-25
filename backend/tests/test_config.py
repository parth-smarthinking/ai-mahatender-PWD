from pydantic import SecretStr

from app.core.config import Settings


def test_database_url_is_built_from_parts() -> None:
    s = Settings(
        _env_file=None,  # type: ignore[call-arg]
        postgres_host="db",
        postgres_port=5433,
        postgres_db="x",
        postgres_user="u",
        postgres_password=SecretStr("p"),
    )
    assert s.database_url == "postgresql+asyncpg://u:p@db:5433/x"


def test_secrets_are_hidden_when_printed() -> None:
    s = Settings(_env_file=None, postgres_password=SecretStr("top-secret"))  # type: ignore[call-arg]
    assert "top-secret" not in repr(s)


def test_local_mailpit_defaults_and_explicit_smtp() -> None:
    local = Settings(_env_file=None, smtp_host="", smtp_user="")  # type: ignore[call-arg]
    assert (local.smtp_host, local.smtp_port, local.smtp_tls) == ("127.0.0.1", 1025, False)
    custom = Settings(_env_file=None, smtp_host="smtp.example.org")  # type: ignore[call-arg]
    assert (custom.smtp_host, custom.smtp_port, custom.smtp_tls) == ("smtp.example.org", 587, True)


def test_mailpit_is_local_only() -> None:
    dev = Settings(_env_file=None, environment="dev", smtp_host="")  # type: ignore[call-arg]
    assert dev.smtp_host == ""
