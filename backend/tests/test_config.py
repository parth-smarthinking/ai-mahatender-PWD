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
