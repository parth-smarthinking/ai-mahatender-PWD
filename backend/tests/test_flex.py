"""Background jobs use OpenAI's flex tier, with the normal tier as fallback (plan step 1.4).

OpenAI is never called here: the SDK's create() is replaced by a recorder."""

from typing import Any

import httpx2 as httpx  # what this OpenAI SDK builds its requests with
import pytest
from openai import (
    APIConnectionError,
    APITimeoutError,
    BadRequestError,
    InternalServerError,
    RateLimitError,
)
from openai.types.chat import ChatCompletion
from pydantic import SecretStr

from app.core.config import get_settings
from app.infrastructure.ai.llm import OpenAIClient, Text, get_background_llm, get_llm
from app.infrastructure.ai.usage import UsageMeter, estimate, price

REQUEST = httpx.Request("POST", "https://api.openai.com/v1/chat/completions")


def completion(tier: str) -> ChatCompletion:
    return ChatCompletion.model_validate(
        {
            "id": "c1",
            "object": "chat.completion",
            "created": 0,
            "model": "gpt-5-mini-2025-08-07",
            "service_tier": tier,
            "choices": [
                {
                    "index": 0,
                    "finish_reason": "stop",
                    "message": {"role": "assistant", "content": '{"ok": true}'},
                }
            ],
            "usage": {"prompt_tokens": 1000, "completion_tokens": 100, "total_tokens": 1100},
        }
    )


class Create:
    """Stands in for chat.completions.create: answers, or raises, and records the call."""

    def __init__(self, answer: ChatCompletion | Exception) -> None:
        self.answer = answer
        self.calls: list[dict[str, Any]] = []

    async def __call__(self, **kwargs: Any) -> ChatCompletion:
        self.calls.append(kwargs)
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


@pytest.fixture(autouse=True)
def key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "openai_api_key", SecretStr("sk-test"))


def client(flex: bool, on_flex: ChatCompletion | Exception | None = None) -> OpenAIClient:
    llm = OpenAIClient(flex=flex)
    llm._client.chat.completions.create = Create(completion("default"))  # type: ignore[assignment]
    if flex:
        assert llm._flex is not None
        llm._flex.chat.completions.create = Create(on_flex or completion("flex"))  # type: ignore[assignment]
    return llm


async def ask(llm: OpenAIClient) -> Any:
    return await llm.complete_json(system="s", content=[Text("x")], schema_name="t", schema={})


def calls(llm: OpenAIClient, tier: str) -> list[dict[str, Any]]:
    target = llm._flex if tier == "flex" else llm._client
    assert target is not None
    create = target.chat.completions.create
    assert isinstance(create, Create)
    return create.calls


async def test_flex_is_asked_for_and_recorded() -> None:
    llm = client(flex=True)
    result = await ask(llm)
    assert result.service_tier == "flex" and result.data == {"ok": True}
    assert calls(llm, "flex")[0]["service_tier"] == "flex"
    assert calls(llm, "default") == []


@pytest.mark.parametrize(
    "busy",
    [
        RateLimitError("busy", response=httpx.Response(429, request=REQUEST), body=None),
        APITimeoutError(request=REQUEST),
        # Seen with 8 jobs at once: a dropped connection used to fail the whole document.
        APIConnectionError(request=REQUEST),
        InternalServerError("down", response=httpx.Response(503, request=REQUEST), body=None),
    ],
)
async def test_busy_or_slow_flex_falls_back_to_the_normal_tier(busy: Exception) -> None:
    llm = client(flex=True, on_flex=busy)
    result = await ask(llm)
    assert result.service_tier == "default" and result.data == {"ok": True}
    assert len(calls(llm, "flex")) == 1
    (normal,) = calls(llm, "default")
    assert "service_tier" not in normal  # the same request, on the normal tier


async def test_a_bad_request_is_not_hidden_by_the_fallback() -> None:
    bad = BadRequestError("bad schema", response=httpx.Response(400, request=REQUEST), body=None)
    llm = client(flex=True, on_flex=bad)
    with pytest.raises(BadRequestError):
        await ask(llm)
    assert calls(llm, "default") == []  # the same request would fail there too


async def test_without_flex_the_tier_is_never_sent() -> None:
    llm = client(flex=False)
    assert llm._flex is None
    result = await ask(llm)
    assert result.service_tier == "default"
    assert "service_tier" not in calls(llm, "default")[0]


def test_only_background_jobs_use_flex(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "ai_provider", "openai")
    background = get_background_llm()
    assert isinstance(background, OpenAIClient) and background._flex is not None
    officer = get_llm()  # requests an officer waits for
    assert isinstance(officer, OpenAIClient) and officer._flex is None

    monkeypatch.setattr(settings, "ai_flex", False)
    off = get_background_llm()
    assert isinstance(off, OpenAIClient) and off._flex is None

    monkeypatch.setattr(settings, "ai_provider", "disabled")
    assert get_background_llm() is None


async def test_flex_calls_are_priced_at_half() -> None:
    assert price("gpt-5-mini (flex)", 1_000_000, 0, 1_000_000) == pytest.approx(
        price("gpt-5-mini", 1_000_000, 0, 1_000_000) / 2  # type: ignore[operator]
    )
    meter = UsageMeter(client(flex=True))
    await meter.complete_json(system="s", content=[Text("x")], schema_name="t", schema={})
    summary = meter.summary()
    assert list(summary["models"]) == ["gpt-5-mini-2025-08-07 (flex)"]
    full = price("gpt-5-mini", 1000, 0, 100)
    assert full is not None and estimate(summary) == pytest.approx(full / 2)
