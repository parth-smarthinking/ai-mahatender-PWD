"""Claude as the AI provider (AI_PROVIDER=anthropic).

Anthropic is never called here: the SDK's create() is replaced by a recorder."""

import base64
import io
from types import SimpleNamespace
from typing import Any

import pytest
from PIL import Image as PILImage
from pydantic import SecretStr

from app.core.config import Settings, get_settings
from app.infrastructure.ai.llm import (
    CLAUDE_FALLBACK_BETA,
    CLAUDE_IMAGE_LIMIT,
    AnthropicClient,
    Image,
    LLMError,
    Text,
    get_background_llm,
    get_llm,
    make_client,
)
from app.infrastructure.ai.usage import price

SCHEMA = {
    "type": "object",
    "properties": {"ok": {"type": "boolean"}},
    "required": ["ok"],
    "additionalProperties": False,
}


def message(
    *blocks: Any, model: str = "claude-opus-5-5", stop: str = "end_turn", **usage: int
) -> SimpleNamespace:
    return SimpleNamespace(
        model=model,
        stop_reason=stop,
        stop_details=SimpleNamespace(category="cyber") if stop == "refusal" else None,
        content=list(blocks) or [SimpleNamespace(type="text", text='{"ok": true}')],
        usage=SimpleNamespace(
            input_tokens=usage.get("input", 100),
            output_tokens=usage.get("output", 20),
            cache_read_input_tokens=usage.get("cache_read", 0),
            cache_creation_input_tokens=usage.get("cache_write", 0),
            output_tokens_details=SimpleNamespace(thinking_tokens=usage.get("thinking", 0)),
        ),
    )


def text(value: str) -> SimpleNamespace:
    return SimpleNamespace(type="text", text=value)


@pytest.fixture
def claude(monkeypatch: pytest.MonkeyPatch) -> Any:
    settings = get_settings()
    monkeypatch.setattr(settings, "ai_provider", "anthropic")
    monkeypatch.setattr(settings, "anthropic_api_key", SecretStr("sk-ant-test"))
    monkeypatch.setattr(settings, "ai_model", "claude-opus-5-5")
    monkeypatch.setattr(settings, "ai_reasoning_effort", "low")
    return settings


def recorded(
    llm: AnthropicClient, answer: Any
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Replace both create() calls; returns (plain calls, beta calls). A list of answers is
    given one after the other."""
    answers = iter(answer) if isinstance(answer, list) else None
    plain: list[dict[str, Any]] = []
    beta: list[dict[str, Any]] = []

    def recorder(into: list[dict[str, Any]]) -> Any:
        async def create(**kwargs: Any) -> Any:
            into.append(kwargs)
            return answer if answers is None else next(answers)

        return create

    llm._client.messages.create = recorder(plain)  # type: ignore[method-assign]
    llm._client.beta.messages.create = recorder(beta)  # type: ignore[method-assign]
    return plain, beta


async def ask(llm: AnthropicClient, model: str | None = None, content: Any = None) -> Any:
    return await llm.complete_json(
        system="Read the page.",
        content=content or [Text("hello")],
        schema_name="test",
        schema=SCHEMA,
        model=model,
    )


async def test_the_request_asks_for_json_caches_the_instructions_and_sets_effort(
    claude: Any,
) -> None:
    llm = AnthropicClient()
    plain, beta = recorded(llm, message())
    png = b"\x89PNG fake"
    result = await ask(llm, model="claude-haiku-5-5", content=[Text("page 1"), Image(png)])

    assert result.data == {"ok": True} and not beta
    sent = plain[0]
    assert sent["model"] == "claude-haiku-5-5"
    assert sent["output_config"] == {
        "format": {"type": "json_schema", "schema": SCHEMA},
        "effort": "low",
    }
    assert sent["system"] == [
        {"type": "text", "text": "Read the page.", "cache_control": {"type": "ephemeral"}}
    ]
    parts = sent["messages"][0]["content"]
    assert parts[0] == {"type": "text", "text": "page 1"}
    assert parts[1]["source"] == {
        "type": "base64",
        "media_type": "image/png",
        "data": base64.b64encode(png).decode(),
    }


async def test_a_shared_start_is_cached_up_to_its_last_marked_text(claude: Any) -> None:
    llm = AnthropicClient()
    plain, _ = recorded(llm, message())
    shared = [Text("rules", cache=True), Text("notes of every page", cache=True)]
    haiku = "claude-haiku-5-5"  # no fallback: the plain create()
    await ask(llm, haiku, [*shared, Text("requirements 1-6"), Image(b"\x89PNG fake")])
    parts = plain[0]["messages"][0]["content"]
    marked = [i for i, part in enumerate(parts) if "cache_control" in part]
    assert marked == [1]  # one marker, at the end of the shared start (Claude allows 4)
    assert parts[1] == {
        "type": "text",
        "text": "notes of every page",
        "cache_control": {"type": "ephemeral"},
    }
    await ask(llm, haiku, [Text("nothing shared")])
    assert all("cache_control" not in part for part in plain[1]["messages"][0]["content"])


def test_a_workspace_id_is_sent_only_when_set(claude: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    assert "anthropic-workspace-id" not in AnthropicClient()._client.default_headers
    monkeypatch.setattr(claude, "anthropic_workspace_id", "wrkspc_test")
    headers = AnthropicClient()._client.default_headers
    assert headers["anthropic-workspace-id"] == "wrkspc_test"


async def test_opus_asks_for_the_server_side_fallback(claude: Any) -> None:
    llm = AnthropicClient()
    plain, beta = recorded(llm, message())
    await ask(llm)  # the default model, claude-opus-5-5
    assert not plain
    assert beta[0]["betas"] == [CLAUDE_FALLBACK_BETA] and beta[0]["fallbacks"] == "default"


async def test_after_a_fallback_only_the_finishing_models_answer_counts(claude: Any) -> None:
    llm = AnthropicClient()
    fallback = SimpleNamespace(type="fallback")
    recorded(llm, message(text('{"ok": fa'), fallback, text('{"ok": true}'), model="claude-opus-5"))
    result = await ask(llm)
    assert result.data == {"ok": True} and result.model == "claude-opus-5"


async def test_minimal_effort_becomes_low_and_none_sends_no_effort(
    claude: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(claude, "ai_reasoning_effort", "minimal")
    llm = AnthropicClient()
    _, beta = recorded(llm, message())
    await ask(llm)
    assert beta[0]["output_config"]["effort"] == "low"

    monkeypatch.setattr(claude, "ai_reasoning_effort", None)
    llm = AnthropicClient()
    _, beta = recorded(llm, message())
    await ask(llm)
    assert "effort" not in beta[0]["output_config"]


async def test_usage_counts_cached_and_newly_cached_input_as_input(claude: Any) -> None:
    llm = AnthropicClient()
    recorded(llm, message(input=100, cache_read=900, cache_write=50, output=30, thinking=12))
    result = await ask(llm)
    assert (result.input_tokens, result.cached_tokens) == (1050, 900)
    assert (result.output_tokens, result.reasoning_tokens) == (30, 12)
    assert result.service_tier == "default"


@pytest.mark.parametrize(
    ("answer", "error"),
    [
        (message(stop="refusal"), "model refused \\(cyber\\)"),
        (message(stop="max_tokens"), "cut off"),
        (message(text("")), "empty answer"),
        (message(text("not json")), "not valid JSON"),
    ],
)
async def test_unusable_answers_raise_llm_error(claude: Any, answer: Any, error: str) -> None:
    llm = AnthropicClient()
    recorded(llm, answer)
    with pytest.raises(LLMError, match=error):
        await ask(llm)


# Claude 5.6: the call succeeds and is charged, but the answer never fitted the shape. What is
# there may look like a whole answer.
MISFIT = "schema_enforcement_failed"


async def test_an_answer_that_did_not_fit_the_shape_is_asked_for_once_more(claude: Any) -> None:
    llm = AnthropicClient()
    misfit = message(
        text('{"ok": false}'), stop=MISFIT, input=100, output=30, cache_write=50, thinking=5
    )
    fits = message(input=10, output=20, cache_read=140, thinking=2)
    plain, beta = recorded(llm, [misfit, fits])
    result = await ask(llm, model="claude-opus-5-6")
    assert result.data == {"ok": True}  # never the answer that was thrown away
    assert not plain and len(beta) == 2 and beta[0] == beta[1]
    # both calls were charged, so both are counted
    assert (result.input_tokens, result.cached_tokens) == (100 + 50 + 10 + 140, 140)
    assert (result.output_tokens, result.reasoning_tokens) == (50, 7)


@pytest.mark.parametrize("left", [text('{"ok": true}'), text('{"ok": tr'), text("")])
async def test_two_answers_that_do_not_fit_are_an_error(claude: Any, left: Any) -> None:
    llm = AnthropicClient()
    plain, _ = recorded(llm, message(left, stop=MISFIT))
    with pytest.raises(LLMError, match="did not fit"):
        await ask(llm, model="claude-haiku-5-5")
    assert len(plain) == 2  # asked once more, not for ever


async def test_a_cut_off_or_refused_answer_is_not_asked_for_again(claude: Any) -> None:
    for stop in ("max_tokens", "refusal"):
        llm = AnthropicClient()
        plain, _ = recorded(llm, message(stop=stop))
        with pytest.raises(LLMError):
            await ask(llm, model="claude-haiku-5-5")
        assert len(plain) == 1


def test_a_page_picture_over_claudes_limit_is_sent_as_jpeg() -> None:
    from app.infrastructure.ai.llm import _claude_image

    small = _claude_image(b"\x89PNG small")
    assert small["source"]["media_type"] == "image/png"

    noise = PILImage.effect_noise((1800, 1800), 100).convert("RGB")  # PNG can't shrink noise
    buffer = io.BytesIO()
    noise.save(buffer, format="PNG")
    assert len(base64.b64encode(buffer.getvalue())) > CLAUDE_IMAGE_LIMIT
    big = _claude_image(buffer.getvalue())
    assert big["source"]["media_type"] == "image/jpeg"
    assert len(big["source"]["data"]) <= CLAUDE_IMAGE_LIMIT


@pytest.mark.parametrize("config_dir", ["empty", "missing"])
def test_no_key_and_no_sign_in_is_a_clear_error(
    claude: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: Any, config_dir: str
) -> None:
    """No key and no sign-in, or a sign-in setting that points nowhere: the same clear error."""
    monkeypatch.setattr(claude, "anthropic_api_key", None)
    for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_PROFILE"):
        monkeypatch.delenv(name, raising=False)
    where = tmp_path if config_dir == "empty" else tmp_path / "missing"
    monkeypatch.setenv("ANTHROPIC_CONFIG_DIR", str(where))
    with pytest.raises(LLMError, match="ANTHROPIC_API_KEY is not set"):
        AnthropicClient()


def test_a_missing_key_turns_the_ai_off_instead_of_failing_pages(
    claude: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: Any
) -> None:
    monkeypatch.setattr(claude, "anthropic_api_key", None)
    for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_PROFILE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("ANTHROPIC_CONFIG_DIR", str(tmp_path))
    assert get_llm() is None and get_background_llm() is None

    monkeypatch.setattr(claude, "ai_provider", "openai")
    monkeypatch.setattr(claude, "openai_api_key", None)
    assert get_llm() is None and get_background_llm() is None


async def test_voice_input_needs_an_openai_key(
    claude: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(claude, "openai_api_key", None)
    with pytest.raises(LLMError, match="Voice input needs OPENAI_API_KEY"):
        await AnthropicClient().transcribe(audio=b"x", filename="a.webm")


def test_the_provider_setting_picks_claude_everywhere(claude: Any) -> None:
    assert isinstance(get_llm(), AnthropicClient)
    assert isinstance(get_background_llm(), AnthropicClient)  # no flex tier for Claude
    assert isinstance(make_client(flex=True), AnthropicClient)


def test_claude_models_by_default_and_overridable() -> None:
    claude = Settings(_env_file=None, ai_provider="anthropic")
    assert (claude.ai_model, claude.ai_model_hard) == ("claude-opus-5-5", "claude-opus-5-5")
    haiku = Settings(_env_file=None, ai_provider="anthropic", ai_model="claude-haiku-5-5")
    assert haiku.ai_model == "claude-haiku-5-5"
    openai = Settings(_env_file=None, ai_provider="openai")
    # gpt-5-mini and gpt-5 were shut down on 2026-12-11
    assert (openai.ai_model, openai.ai_model_hard) == ("gpt-5.4-mini", "gpt-5.4-mini")


def test_the_second_reading_has_its_own_model_or_the_hard_one() -> None:
    hard = "claude-sonnet-5-5"
    same = Settings(_env_file=None, ai_provider="anthropic", ai_model_hard=hard)
    assert same.ai_model_second_reading == hard  # not set: as before
    cheap = Settings(
        _env_file=None,
        ai_provider="anthropic",
        ai_model_hard=hard,
        ai_model_second_reading="claude-haiku-5-5",
    )
    assert cheap.ai_model_hard == hard  # the tender notice is still read by the hard model
    assert cheap.ai_model_second_reading == "claude-haiku-5-5"


def test_production_needs_approval_for_claude_too() -> None:
    with pytest.raises(ValueError, match="AI_PROVIDER=anthropic sends documents outside"):
        Settings(
            _env_file=None,
            environment="production",
            jwt_secret_key=SecretStr("x" * 40),
            ai_provider="anthropic",
        )


def test_claude_prices() -> None:
    # 1M input of which 0.5M cached, 0.1M output, on Opus 5.5: 0.5*4 + 0.5*0.2 + 0.1*20
    assert price("claude-opus-5-5", 1_000_000, 500_000, 100_000) == pytest.approx(4.1)
    assert price("claude-haiku-5-5", 1_000_000, 0, 1_000_000) == pytest.approx(0.6)


def _many_nullable_fields(n: int) -> dict[str, Any]:
    field = {
        "type": "object",
        "properties": {
            "value": {"type": ["number", "null"]},
            "page": {"type": ["integer", "null"]},
            "quote": {"type": ["string", "null"]},
        },
        "required": ["value", "page", "quote"],
        "additionalProperties": False,
    }
    return {
        "type": "object",
        "properties": {
            "fields": {
                "type": "object",
                "properties": {f"f{i}": field for i in range(n)},
                "required": [f"f{i}" for i in range(n)],
                "additionalProperties": False,
            },
            "rows": {"type": "array", "items": {"type": ["string", "null"]}},
        },
        "required": ["fields", "rows"],
        "additionalProperties": False,
    }


async def test_a_shape_over_claudes_null_limit_uses_stand_ins_and_gets_nulls_back(
    claude: Any,
) -> None:
    """Claude takes at most 16 "X or null" fields: over that, text and pages are sent without
    null ("" and 0 stand in), and the answer comes back with null in those places."""
    schema = _many_nullable_fields(7)  # 7 x 3 + 1 = 22 nullable
    answer = (
        '{"fields": {'
        + ", ".join(
            f'"f{i}": {{"value": {"null" if i == 0 else 5}, "page": {0 if i == 0 else 2},'
            f' "quote": "{"" if i == 0 else "Rs. 5"}"}}'
            for i in range(7)
        )
        + '}, "rows": ["a", ""]}'
    )
    llm = AnthropicClient()
    _, beta = recorded(llm, message(text(answer)))
    result = await llm.complete_json(
        system="Read.", content=[Text("x")], schema_name="test", schema=schema
    )

    sent = beta[0]["output_config"]["format"]["schema"]
    field = sent["properties"]["fields"]["properties"]["f0"]["properties"]
    assert field["quote"] == {"type": "string"} and field["page"] == {"type": "integer"}
    assert field["value"] == {"type": ["number", "null"]}  # figures keep their null
    assert sent["properties"]["rows"]["items"] == {"type": "string"}
    assert "write an empty string" in beta[0]["system"][0]["text"]
    assert schema["properties"]["rows"]["items"] == {"type": ["string", "null"]}  # not changed

    fields = result.data["fields"]
    assert fields["f0"] == {"value": None, "page": None, "quote": None}
    assert fields["f1"] == {"value": 5, "page": 2, "quote": "Rs. 5"}
    assert result.data["rows"] == ["a", None]


async def test_a_shape_within_the_limit_is_sent_as_it_is(claude: Any) -> None:
    schema = _many_nullable_fields(5)  # 5 x 3 + 1 = 16 nullable: the limit itself
    llm = AnthropicClient()
    _, beta = recorded(llm, message(text('{"fields": {}, "rows": [""]}')))
    result = await llm.complete_json(
        system="Read.", content=[Text("x")], schema_name="test", schema=schema
    )
    assert beta[0]["output_config"]["format"]["schema"] == schema
    assert beta[0]["system"][0]["text"] == "Read."
    assert result.data["rows"] == [""]  # nothing turned into null


def test_every_answer_shape_of_the_app_fits_claude() -> None:
    from app.criteria.doc_types import extraction_schema, load_document_types
    from app.criteria.template import load_template
    from app.infrastructure.ai.llm import CLAUDE_MAX_UNIONS, _fewer_nulls, _unions
    from app.modules.drafting.documents.division import list_divisions, list_work_types
    from app.modules.drafting.documents.template import compose, list_tender_templates
    from app.modules.drafting.intake import intake_schema
    from app.modules.evaluation import match
    from app.pipelines import find_parts, tender_requirements
    from app.pipelines.nit_criteria import nit_schema

    types = load_document_types()
    shapes = [extraction_schema(t) for t in (types.values() if isinstance(types, dict) else types)]
    shapes += [find_parts._schema(["a", "b"]), match._schema([f"k{i}" for i in range(12)])]
    shapes.append(tender_requirements._requirement_schema())
    template = load_template("pwd_electrical")
    assert template is not None
    shapes.append(nit_schema(template))
    tenders = [*list_tender_templates()]
    assert tenders
    for division in list_divisions():  # the longest form there can be: every kind of work
        works = [w.key for w in list_work_types(division.id)]
        for office in division.offices:
            composed = compose(division.id, office.format, office.key, works)
            assert composed is not None
            tenders.append(composed)
    for tender in tenders:
        shapes.append(intake_schema(tender))
    for shape in shapes:
        sent = _fewer_nulls(shape)[0] if _unions(shape) > CLAUDE_MAX_UNIONS else shape
        assert _unions(sent) <= CLAUDE_MAX_UNIONS
