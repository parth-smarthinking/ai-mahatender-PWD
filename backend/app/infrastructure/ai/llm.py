"""The AI wrapper: the only place that talks to a language-model provider.

Everything else calls `LLMClient.complete_json(...)`: "here are instructions, some text and
page images, and the exact JSON shape I want back". OpenAI (`OpenAIClient`) and Anthropic's
Claude (`AnthropicClient`) are here, picked by AI_PROVIDER. Another vendor or a model on
government servers means writing one more class here, nothing else.

Every call is logged with its token usage, so the cost of each document is visible.
"""

import base64
import io
import json
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

import anthropic
from openai import APIConnectionError, AsyncOpenAI, InternalServerError, RateLimitError
from openai.types.chat import ChatCompletionContentPartParam, ChatCompletionMessageParam
from openai.types.shared_params import ResponseFormatJSONSchema
from PIL import Image as PILImage

from app.core.config import get_settings

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Text:
    text: str
    # Everything up to and including this text is the same in the calls that follow (a long
    # shared start): worth caching. OpenAI caches a shared start by itself; Claude is told.
    cache: bool = False


@dataclass(frozen=True)
class Image:
    png: bytes


Content = Text | Image


@dataclass
class LLMResult:
    data: dict[str, Any]
    model: str
    input_tokens: int = 0  # everything sent, the cached part included
    output_tokens: int = 0  # everything written, reasoning included
    cached_tokens: int = 0  # part of the input the provider had cached (charged much less)
    reasoning_tokens: int = 0  # part of the output spent thinking (charged as output)
    service_tier: str = "default"  # "flex": served at about half the price


@dataclass
class Transcript:
    text: str
    model: str


class LLMError(RuntimeError):
    """The model refused, or answered something we can't use."""


class LLMClient(Protocol):
    async def complete_json(
        self,
        *,
        system: str,
        content: list[Content],
        schema_name: str,
        schema: dict[str, Any],
        model: str | None = None,
    ) -> LLMResult: ...

    async def transcribe(
        self, *, audio: bytes, filename: str, prompt: str | None = None
    ) -> Transcript: ...


class OpenAIClient:
    def __init__(self, *, flex: bool = False) -> None:
        """`flex`: ask for OpenAI's flex tier (about half the price, slower), for work nobody
        waits for. If flex is busy or too slow, the call is repeated on the normal tier."""
        s = get_settings()
        if s.openai_api_key is None:
            raise LLMError("OPENAI_API_KEY is not set")
        self._client = AsyncOpenAI(
            api_key=s.openai_api_key.get_secret_value(),
            timeout=s.ai_timeout_seconds,
            max_retries=6,  # rate limits; a short internet dropout (about 25 s)
        )
        # No retries on flex: "busy" goes straight to the normal tier instead of waiting.
        self._flex = (
            self._client.with_options(timeout=s.ai_flex_timeout_seconds, max_retries=0)
            if flex
            else None
        )
        self._default_model = s.ai_model
        self._reasoning_effort = s.ai_reasoning_effort

    async def complete_json(
        self,
        *,
        system: str,
        content: list[Content],
        schema_name: str,
        schema: dict[str, Any],
        model: str | None = None,
    ) -> LLMResult:
        model = model or self._default_model
        parts: list[ChatCompletionContentPartParam] = []
        for item in content:
            if isinstance(item, Text):
                parts.append({"type": "text", "text": item.text})
            else:
                url = "data:image/png;base64," + base64.b64encode(item.png).decode()
                parts.append({"type": "image_url", "image_url": {"url": url, "detail": "high"}})

        extra: dict[str, Any] = {}
        if self._reasoning_effort and model.startswith(("gpt-5", "gpt-6", "o")):
            extra["reasoning_effort"] = self._reasoning_effort

        messages: list[ChatCompletionMessageParam] = [
            {"role": "system", "content": system},
            {"role": "user", "content": parts},
        ]
        # Structured outputs: the model must answer with JSON matching this schema.
        response_format: ResponseFormatJSONSchema = {
            "type": "json_schema",
            "json_schema": {"name": schema_name, "schema": schema, "strict": True},
        }
        started = time.perf_counter()
        response = None
        if self._flex is not None:
            try:
                response = await self._flex.chat.completions.create(
                    model=model,
                    messages=messages,
                    response_format=response_format,
                    service_tier="flex",
                    **extra,
                )
            # Busy, slow (a timeout is a connection error), a dropped connection or a server
            # error: the normal tier, which retries. (Flex itself never retries.)
            except (RateLimitError, APIConnectionError, InternalServerError) as exc:
                log.warning("flex tier unavailable for %s (%s): normal tier", schema_name, exc)
        if response is None:
            response = await self._client.chat.completions.create(
                model=model, messages=messages, response_format=response_format, **extra
            )
        message = response.choices[0].message
        if getattr(message, "refusal", None):
            raise LLMError(f"model refused: {message.refusal}")
        if not message.content:
            raise LLMError("empty answer")
        try:
            data = json.loads(message.content)
        except json.JSONDecodeError as exc:
            raise LLMError("answer was not valid JSON") from exc

        usage = response.usage
        prompt_details = getattr(usage, "prompt_tokens_details", None)
        completion_details = getattr(usage, "completion_tokens_details", None)
        result = LLMResult(
            data=data,
            model=response.model,
            input_tokens=usage.prompt_tokens if usage else 0,
            output_tokens=usage.completion_tokens if usage else 0,
            cached_tokens=getattr(prompt_details, "cached_tokens", None) or 0,
            reasoning_tokens=getattr(completion_details, "reasoning_tokens", None) or 0,
            service_tier=response.service_tier or "default",
        )
        log.info(
            "llm call %s model=%s tier=%s in=%d (cached %d) out=%d (reasoning %d) %.1fs",
            schema_name,
            result.model,
            result.service_tier,
            result.input_tokens,
            result.cached_tokens,
            result.output_tokens,
            result.reasoning_tokens,
            time.perf_counter() - started,
        )
        return result

    async def transcribe(
        self, *, audio: bytes, filename: str, prompt: str | None = None
    ) -> Transcript:
        """Speech to text. `prompt` lists words to expect (e.g. "EMD, B-1, lakh"), which helps
        the model spell tender terms right. The recording itself is not kept anywhere."""
        model = get_settings().ai_transcribe_model
        started = time.perf_counter()
        response = await self._client.audio.transcriptions.create(
            model=model, file=(filename, audio), prompt=prompt or ""
        )
        log.info(
            "transcribe model=%s bytes=%d %.1fs", model, len(audio), time.perf_counter() - started
        )
        return Transcript(text=response.text.strip(), model=model)


# Claude refuses an image over 5 MB (as base64). Page pictures are far smaller (at most about
# 0.7 MB measured); a bigger one is sent as a JPEG instead of failing the whole call.
CLAUDE_IMAGE_LIMIT = 5 * 1024 * 1024
# Claude models that can hand a request they decline to another model (server-side fallback,
# routed by Anthropic by the kind of decline). Haiku has none.
CLAUDE_FALLBACK_MODELS = ("claude-opus-5", "claude-sonnet-5-5", "claude-fable-5")
CLAUDE_FALLBACK_BETA = "server-side-fallback-2026-07-01"
CLAUDE_MAX_TOKENS = 16_000  # thinking included; answers here are a few thousand at most
# Claude 5.6 can end a call without ever fitting the answer to the shape. The call succeeds
# and is charged, but what it wrote (nothing, half an answer, or one that looks whole) must
# not be used. Asked again it often fits; if not, the shape has no place for this answer.
CLAUDE_MISFIT = "schema_enforcement_failed"
CLAUDE_TRIES = 2


# Claude compiles an answer shape with at most this many fields that are "X or null" (OpenAI
# has no such limit). Document types with many fields (value, page and quote each) go over it.
CLAUDE_MAX_UNIONS = 16
NO_VALUE = (
    "\n\nWhere the answer shape allows only text and there is nothing to give, write an empty"
    " string; where it allows only a page number and there is no page, write 0."
)
Path = tuple[str, ...]  # keys into the answer; "*" = every item of a list


def _unions(node: Any) -> int:
    if isinstance(node, dict):
        own = isinstance(node.get("type"), list) or "anyOf" in node
        return int(own) + sum(_unions(v) for v in node.values())
    if isinstance(node, list):
        return sum(_unions(v) for v in node)
    return 0


def _fewer_nulls(
    schema: dict[str, Any], *, only_enums: bool = False
) -> tuple[dict[str, Any], list[tuple[Path, Any]]]:
    """The shape with "text or null" made plain text ("" = nothing) and "page or null" made a
    plain page number (0 = no page: pages count from 1), and where those were, with the
    stand-in: _nulls_back() turns it back into null.

    only_enums: change only "one of these words, or null". Claude refuses that shape
    ("Enum value ... does not match declared type ['string', 'null']"), so it is always
    changed for Claude; the null in the list of words becomes ""."""
    changed: list[tuple[Path, Any]] = []

    def walk(node: Any, path: Path, key: str = "") -> Any:
        if not isinstance(node, dict):
            return node
        kinds = sorted(node.get("type") or []) if isinstance(node.get("type"), list) else []
        if kinds == ["null", "string"] and (not only_enums or "enum" in node):
            changed.append((path, ""))
            out = {**node, "type": "string"}
            if "enum" in node:
                words = [v for v in node["enum"] if v is not None]
                out["enum"] = words if "" in words else [*words, ""]
            return out
        if kinds == ["integer", "null"] and key == "page" and not only_enums:
            changed.append((path, 0))
            return {**node, "type": "integer"}
        out = dict(node)
        if "properties" in node:
            out["properties"] = {k: walk(v, (*path, k), k) for k, v in node["properties"].items()}
        if "items" in node:
            out["items"] = walk(node["items"], (*path, "*"))
        return out

    return walk(schema, ()), changed


def _nulls_back(data: Any, path: Path, stand_in: Any) -> None:
    if not path:
        return
    head, rest = path[0], path[1:]
    targets: list[tuple[Any, Any]] = []
    if head == "*" and isinstance(data, list):
        targets = [(data, i) for i in range(len(data))]
    elif isinstance(data, dict) and head in data:
        targets = [(data, head)]
    for parent, key in targets:
        if rest:
            _nulls_back(parent[key], rest, stand_in)
        elif parent[key] == stand_in and type(parent[key]) is type(stand_in):
            parent[key] = None


def _claude_image(png: bytes) -> dict[str, Any]:
    data, media_type = png, "image/png"
    if len(base64.b64encode(data)) > CLAUDE_IMAGE_LIMIT:
        buffer = io.BytesIO()
        PILImage.open(io.BytesIO(png)).convert("RGB").save(buffer, format="JPEG", quality=90)
        data, media_type = buffer.getvalue(), "image/jpeg"
    return {
        "type": "image",
        "source": {
            "type": "base64",
            "media_type": media_type,
            "data": base64.b64encode(data).decode(),
        },
    }


class AnthropicClient:
    """Claude, with the same answers-as-JSON contract as OpenAIClient.

    - The instructions (`system`) are marked for prompt caching: calls with the same
      instructions (every labelling batch, every document of a type) pay about a tenth for them.
    - Claude has no flex tier: background jobs run at the normal price.
    - Claude has no speech-to-text: transcribe() uses OpenAI if OPENAI_API_KEY is set."""

    def __init__(self) -> None:
        s = get_settings()
        key = s.anthropic_api_key.get_secret_value() if s.anthropic_api_key else ""
        missing = "ANTHROPIC_API_KEY is not set (and no `ant auth login` on this machine)"
        try:
            # No key: the SDK finds its own sign-in (`ant auth login`), e.g. on a laptop.
            self._client = anthropic.AsyncAnthropic(
                api_key=key or None,
                timeout=s.ai_timeout_seconds,
                max_retries=6,  # rate limits, overload; a short internet dropout (about 25 s)
                default_headers=(
                    {"anthropic-workspace-id": s.anthropic_workspace_id}
                    if s.anthropic_workspace_id
                    else None
                ),
            )
        except anthropic.AnthropicError as exc:  # a sign-in that is set up but broken
            raise LLMError(f"{missing}: {exc}") from exc
        client = self._client
        if client.api_key is None and client.auth_token is None and client.credentials is None:
            raise LLMError(missing)
        self._default_model = s.ai_model
        # Claude's lowest effort is "low"; OpenAI's "minimal" maps to it.
        effort = s.ai_reasoning_effort
        self._effort = "low" if effort == "minimal" else effort

    async def complete_json(
        self,
        *,
        system: str,
        content: list[Content],
        schema_name: str,
        schema: dict[str, Any],
        model: str | None = None,
    ) -> LLMResult:
        model = model or self._default_model
        parts: list[dict[str, Any]] = [
            {"type": "text", "text": item.text}
            if isinstance(item, Text)
            else _claude_image(item.png)
            for item in content
        ]
        # Cached at the last marked text: repeat calls pay a tenth for everything before it.
        shared = [i for i, item in enumerate(content) if isinstance(item, Text) and item.cache]
        if shared:
            parts[shared[-1]]["cache_control"] = {"type": "ephemeral"}
        changed: list[tuple[Path, Any]] = []
        if _unions(schema) > CLAUDE_MAX_UNIONS:
            schema, changed = _fewer_nulls(schema)
            system += NO_VALUE
        else:
            schema, changed = _fewer_nulls(schema, only_enums=True)
        output_config: dict[str, Any] = {"format": {"type": "json_schema", "schema": schema}}
        if self._effort:
            output_config["effort"] = self._effort
        request: dict[str, Any] = {
            "model": model,
            "max_tokens": CLAUDE_MAX_TOKENS,
            "system": [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            "messages": [{"role": "user", "content": parts}],
            "output_config": output_config,
        }
        started = time.perf_counter()
        responses: list[Any] = []  # every one is charged, also those thrown away
        while not responses or responses[-1].stop_reason == CLAUDE_MISFIT:
            if len(responses) == CLAUDE_TRIES:
                raise LLMError(f"the answer did not fit the shape of {schema_name}")
            if responses:
                log.warning("llm call %s: the answer did not fit its shape, again", schema_name)
            if model.startswith(CLAUDE_FALLBACK_MODELS):
                response = await self._client.beta.messages.create(
                    **request, betas=[CLAUDE_FALLBACK_BETA], fallbacks="default"
                )
            else:
                response = await self._client.messages.create(**request)
            responses.append(response)
        response = responses[-1]

        if response.stop_reason == "refusal":
            details = getattr(response, "stop_details", None)
            raise LLMError(f"model refused ({getattr(details, 'category', None) or 'no reason'})")
        if response.stop_reason == "max_tokens":
            raise LLMError("answer cut off (max_tokens)")
        blocks = list(response.content)
        # After a fallback, only what the model that finished wrote counts.
        last_fallback = max((i for i, b in enumerate(blocks) if b.type == "fallback"), default=-1)
        text = "".join(b.text for b in blocks[last_fallback + 1 :] if b.type == "text")
        if not text:
            raise LLMError("empty answer")
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise LLMError("answer was not valid JSON") from exc
        for path, stand_in in changed:
            _nulls_back(data, path, stand_in)

        usages = [r.usage for r in responses]
        cache_read = sum(u.cache_read_input_tokens or 0 for u in usages)
        cache_write = sum(u.cache_creation_input_tokens or 0 for u in usages)
        thinking = [getattr(u, "output_tokens_details", None) for u in usages]
        result = LLMResult(
            data=data,
            model=response.model,
            # Claude counts cached and newly cached input apart; here "input" is all of it,
            # as with OpenAI. (Writing to the cache costs 1.25x: not in the estimates.)
            input_tokens=sum(u.input_tokens for u in usages) + cache_read + cache_write,
            output_tokens=sum(u.output_tokens for u in usages),
            cached_tokens=cache_read,
            reasoning_tokens=sum(getattr(t, "thinking_tokens", None) or 0 for t in thinking),
        )
        log.info(
            "llm call %s model=%s in=%d (cached %d, cache write %d) out=%d (thinking %d) %.1fs",
            schema_name,
            result.model,
            result.input_tokens,
            cache_read,
            cache_write,
            result.output_tokens,
            result.reasoning_tokens,
            time.perf_counter() - started,
        )
        return result

    async def transcribe(
        self, *, audio: bytes, filename: str, prompt: str | None = None
    ) -> Transcript:
        if get_settings().openai_api_key is None:
            raise LLMError("Voice input needs OPENAI_API_KEY: Claude has no speech-to-text")
        return await OpenAIClient().transcribe(audio=audio, filename=filename, prompt=prompt)


@dataclass
class FakeLLM:
    """Canned answers for tests: `answers[schema_name]` is returned for that call.
    Every call is recorded so tests can check what was sent."""

    answers: dict[str, dict[str, Any]] = field(default_factory=dict)
    calls: list[dict[str, Any]] = field(default_factory=list)

    async def complete_json(
        self,
        *,
        system: str,
        content: list[Content],
        schema_name: str,
        schema: dict[str, Any],
        model: str | None = None,
    ) -> LLMResult:
        self.calls.append(
            {"schema_name": schema_name, "schema": schema, "content": content, "model": model}
        )
        if schema_name not in self.answers:
            raise LLMError(f"FakeLLM has no answer for {schema_name}")
        return LLMResult(data=self.answers[schema_name], model=model or "fake")

    async def transcribe(
        self, *, audio: bytes, filename: str, prompt: str | None = None
    ) -> Transcript:
        self.calls.append({"schema_name": "transcribe", "filename": filename, "size": len(audio)})
        if "transcribe" not in self.answers:
            raise LLMError("FakeLLM has no answer for transcribe")
        return Transcript(text=str(self.answers["transcribe"]["text"]), model="fake")


def get_llm() -> LLMClient | None:
    """The configured client, or None when AI is disabled (or its key is missing)."""
    provider = get_settings().ai_provider
    if provider == "openai":
        return _or_none(OpenAIClient)
    if provider == "anthropic":
        return _or_none(AnthropicClient)
    if provider == "fake":
        return FakeLLM()
    return None


def _or_none(make: Callable[[], LLMClient]) -> LLMClient | None:
    """A missing key turns the AI off (logged) instead of failing every page that asks for it."""
    try:
        return make()
    except LLMError as exc:
        log.error("AI is off: %s", exc)
        return None


def bidder_ai_allowed() -> bool:
    return get_settings().ai_bidder_documents


def get_background_llm() -> LLMClient | None:
    """The client for background jobs: like get_llm(), on the cheaper flex tier if allowed
    (OpenAI only). (Not a FastAPI dependency: requests an officer waits for use get_llm().)"""
    s = get_settings()
    if s.ai_provider == "openai":
        return _or_none(lambda: OpenAIClient(flex=s.ai_flex))
    return get_llm()


def make_client(*, flex: bool = False) -> LLMClient:
    """A client for the configured outside provider, for the quality tests (flex: OpenAI only)."""
    provider = get_settings().ai_provider
    if provider == "openai":
        return OpenAIClient(flex=flex)
    if provider == "anthropic":
        return AnthropicClient()
    raise LLMError(f"AI_PROVIDER={provider}: set it to openai or anthropic")


def get_bidder_llm() -> LLMClient | None:
    """The client for anything that comes from a bidder; None unless that is switched on too."""
    return get_llm() if bidder_ai_allowed() else None
