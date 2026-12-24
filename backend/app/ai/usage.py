"""What the AI calls of one piece of work used: tokens per step, and an estimated price.

`UsageMeter` wraps the AI client: the code doing the work gets the meter where it would get
the client and notices nothing. The job runner keeps each job's totals in `jobs.result
["ai_usage"]` (also when the job fails: a failed job may have paid for calls), and
`python -m app.ai.usage_report` adds them up per job kind and per tender.

Only counts and labels are kept: never a prompt, an answer or a bidder's words.

Tokens, as the provider reports them:
- input_tokens        everything sent, cached part included
- cached_input_tokens the part of the input the provider had cached (charged about 10%)
- output_tokens       everything written, reasoning included
- reasoning_tokens    the hidden thinking part of the output (charged as output)
"""

import time
from dataclasses import dataclass, field
from typing import Any

from app.ai.llm import Content, LLMClient, LLMResult, Transcript

# The schema name of an AI call -> the step of the pipeline it belongs to.
STEPS = {
    "find_document_pages": "find_parts",
    "check_document_boundary": "find_parts",
    "look_closer": "find_parts",  # a hard-to-read page again, in halves
    "classify_document": "extract",
    "judge_similar_work": "similar_work",
    "tender_details": "tender_details",
    "match_requirements": "match",
    "match_again": "second_look",  # "not found" confirmed by the hard model
    "look_at_pages": "second_look",  # a doubt decided on the pages themselves
}

# USD per 1 million tokens: input, cached input, output. ESTIMATES for reports only, never
# stored: check them against the provider's price page and update them here.
PRICES_VERSION = "openai-list-2026-12-12"
PRICES: dict[str, tuple[float, float, float]] = {
    # shut down 2026-12-11; kept to price the usage recorded before
    "gpt-5": (1.25, 0.125, 10.00),
    "gpt-5-mini": (0.25, 0.025, 2.00),
    "gpt-5-nano": (0.05, 0.005, 0.40),
    "gpt-5.4-mini": (0.75, 0.075, 4.50),
    "gpt-5.4-nano": (0.20, 0.02, 1.25),
    "gpt-5.6-luna": (0.20, 0.02, 1.20),
    "gpt-5.6-terra": (2.00, 0.20, 12.00),
    "gpt-6-luna": (0.10, 0.01, 0.50),
    "gpt-6.1-terra": (1.00, 0.05, 5.00),
    "gpt-6.2-sol": (2.00, 0.10, 10.00),  # no flex tier
    # Claude: cached input = a cache read; writing to the cache (1.25x input) is not counted
    "claude-opus-5-5": (4.00, 0.20, 20.00),
    "claude-sonnet-5-5": (2.00, 0.10, 10.00),
    "claude-haiku-5-5": (0.10, 0.01, 0.50),  # prompts up to 100K tokens (all of ours)
    "claude-fable-5-2": (8.00, 0.20, 40.00),
}
# A call served on the flex tier is counted under "<model> (flex)", charged at this share.
FLEX = " (flex)"
FLEX_SHARE = 0.5


def step_of(schema_name: str) -> str:
    if schema_name.startswith("extract_"):
        return "extract"
    if schema_name.startswith("recheck_"):  # uncertain fields read again (app/ai/extract.py)
        return "recheck"
    return STEPS.get(schema_name, schema_name)


def price(model: str, tokens_in: int, cached: int, tokens_out: int) -> float | None:
    """Estimated USD for one model's tokens; None for a model without a price.
    Matches "gpt-5-mini-2025-08-07" to "gpt-5-mini" (the longest known name wins);
    "gpt-5-mini-2025-08-07 (flex)" is the same model on the flex tier, at half the price."""
    share = FLEX_SHARE if model.endswith(FLEX) else 1.0
    model = model.removesuffix(FLEX)
    known = sorted((m for m in PRICES if model.startswith(m)), key=len, reverse=True)
    if not known:
        return None
    rate_in, rate_cached, rate_out = PRICES[known[0]]
    cached = min(max(cached, 0), tokens_in)
    usd = (tokens_in - cached) * rate_in + cached * rate_cached + tokens_out * rate_out
    return usd * share / 1_000_000


@dataclass
class Tokens:
    calls: int = 0
    input_tokens: int = 0
    cached_input_tokens: int = 0
    output_tokens: int = 0
    reasoning_tokens: int = 0
    # The calls' durations added up. Calls run side by side, so this is more than the time
    # an officer waits; it shows which step the AI time goes to.
    seconds: float = 0.0

    def add(self, result: LLMResult, seconds: float = 0.0) -> None:
        self.calls += 1
        self.input_tokens += result.input_tokens
        self.cached_input_tokens += result.cached_tokens
        self.output_tokens += result.output_tokens
        self.reasoning_tokens += result.reasoning_tokens
        self.seconds += seconds

    def as_json(self) -> dict[str, Any]:
        return {
            "calls": self.calls,
            "input_tokens": self.input_tokens,
            "cached_input_tokens": self.cached_input_tokens,
            "output_tokens": self.output_tokens,
            "reasoning_tokens": self.reasoning_tokens,
            "seconds": round(self.seconds, 1),
        }


@dataclass
class UsageMeter:
    """An LLMClient that passes every call on and counts it, per step and per model."""

    inner: LLMClient
    steps: dict[str, Tokens] = field(default_factory=dict)
    models: dict[str, Tokens] = field(default_factory=dict)
    step_models: dict[str, dict[str, Tokens]] = field(default_factory=dict)
    transcriptions: int = 0

    async def complete_json(
        self,
        *,
        system: str,
        content: list[Content],
        schema_name: str,
        schema: dict[str, Any],
        model: str | None = None,
    ) -> LLMResult:
        started = time.perf_counter()
        result = await self.inner.complete_json(
            system=system, content=content, schema_name=schema_name, schema=schema, model=model
        )
        seconds = time.perf_counter() - started
        step = step_of(schema_name)
        self.steps.setdefault(step, Tokens()).add(result, seconds)
        model = result.model + (FLEX if result.service_tier == "flex" else "")
        self.models.setdefault(model, Tokens()).add(result, seconds)
        self.step_models.setdefault(step, {}).setdefault(model, Tokens()).add(result, seconds)
        return result

    async def transcribe(
        self, *, audio: bytes, filename: str, prompt: str | None = None
    ) -> Transcript:
        self.transcriptions += 1  # priced per minute of audio, not per token
        return await self.inner.transcribe(audio=audio, filename=filename, prompt=prompt)

    @property
    def calls(self) -> int:
        return sum(t.calls for t in self.steps.values()) + self.transcriptions

    def summary(self) -> dict[str, Any]:
        """The totals as kept in `jobs.result["ai_usage"]`."""
        total = Tokens()
        for tokens in self.steps.values():
            for name, value in tokens.as_json().items():
                setattr(total, name, getattr(total, name) + value)
        summary: dict[str, Any] = {
            **total.as_json(),
            "steps": {
                name: {
                    **t.as_json(),
                    "models": {m: mt.as_json() for m, mt in sorted(self.step_models[name].items())},
                }
                for name, t in sorted(self.steps.items())
            },
            "models": {name: t.as_json() for name, t in sorted(self.models.items())},
        }
        if self.transcriptions:
            summary["transcriptions"] = self.transcriptions
        return summary


FIELDS = ("calls", "input_tokens", "cached_input_tokens", "output_tokens", "reasoning_tokens")


def add_usage(into: dict[str, Any], usage: dict[str, Any]) -> None:
    """Add one usage summary (or step) to another, per-model tokens included."""
    _add(into, usage)
    models = into.setdefault("models", {})
    for model, tokens in (usage.get("models") or {}).items():
        _add(models.setdefault(model, {}), tokens)


def _add(into: dict[str, Any], usage: dict[str, Any]) -> None:
    for name in FIELDS:
        into[name] = into.get(name, 0) + int(usage.get(name, 0))
    if "seconds" in usage:  # not in usage recorded before calls were timed
        into["seconds"] = into.get("seconds", 0.0) + float(usage["seconds"])


def estimate(usage: dict[str, Any]) -> float | None:
    """Estimated USD of an `ai_usage` summary or one of its steps, from the per-model tokens;
    None if a model has no price (or there is no per-model part)."""
    models = usage.get("models") or {}
    if not models:
        return None
    total = 0.0
    for model, t in models.items():
        cost = price(
            model, t.get("input_tokens", 0), t.get("cached_input_tokens", 0), t["output_tokens"]
        )
        if cost is None:
            return None
        total += cost
    return total
