import httpx
import pytest

from app import __version__
from app.core import health
from app.core.health import ComponentHealth


def _fake(status: str):  # type: ignore[no-untyped-def]
    async def check() -> ComponentHealth:
        return ComponentHealth(status=status, latency_ms=1.0)  # type: ignore[arg-type]

    return check


async def test_liveness(client: httpx.AsyncClient) -> None:
    resp = await client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["version"] == __version__


async def test_request_id_is_returned(client: httpx.AsyncClient) -> None:
    resp = await client.get("/health")
    assert len(resp.headers["X-Request-ID"]) == 32

    resp = await client.get("/health", headers={"X-Request-ID": "abc-123"})
    assert resp.headers["X-Request-ID"] == "abc-123"


async def test_readiness_all_ok(client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(health, "CHECKS", {"postgres": _fake("ok"), "redis": _fake("ok")})
    resp = await client.get("/health/ready")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


async def test_readiness_one_down_returns_503(
    client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(health, "CHECKS", {"postgres": _fake("ok"), "redis": _fake("error")})
    resp = await client.get("/health/ready")
    assert resp.status_code == 503
    body = resp.json()
    assert body["status"] == "degraded"
    assert body["components"]["redis"]["status"] == "error"


async def test_failing_check_is_reported_not_raised() -> None:
    async def boom() -> None:
        raise ConnectionError("refused")

    result = await health._timed(boom)
    assert result.status == "error"
    assert "ConnectionError" in (result.detail or "")


async def test_docs_available(client: httpx.AsyncClient) -> None:
    resp = await client.get("/openapi.json")
    assert resp.status_code == 200
    assert "/health" in resp.json()["paths"]
