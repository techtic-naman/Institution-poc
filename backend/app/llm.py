"""The only place that calls the AI provider. Returns validated data or raises LLMError with a short code."""

import time
from dataclasses import dataclass
from typing import Generic, TypeVar

import openai
from pydantic import BaseModel, ValidationError

from app.config import settings

T = TypeVar("T", bound=BaseModel)

PROVIDER = "openai"


class LLMError(RuntimeError):
    """`code` is safe to log and show. The message never includes enquiry or case text."""

    MESSAGES = {
        "not_configured": "The AI service is not set up. Add OPENAI_API_KEY to .env.",
        "timeout": "The AI service took too long to answer. Try again.",
        "unavailable": "The AI service is unavailable. Try again.",
        "invalid_output": "The AI answer was not usable. Try again.",
    }

    def __init__(self, code: str):
        super().__init__(self.MESSAGES[code])
        self.code = code


@dataclass(frozen=True)
class LLMResult(Generic[T]):
    output: T
    input_tokens: int
    output_tokens: int
    latency_ms: int


def _client() -> openai.OpenAI:
    if not settings.openai_api_key:
        raise LLMError("not_configured")
    # The SDK retries connection errors, timeouts and 5xx itself, up to max_retries.
    return openai.OpenAI(
        api_key=settings.openai_api_key,
        timeout=settings.llm_timeout_seconds,
        max_retries=settings.llm_max_retries,
    )


def extract(prompt: str, schema: type[T], system: str) -> LLMResult[T]:
    """Return the reply validated as `schema`."""
    started = time.monotonic()
    try:
        response = _client().responses.parse(
            model=settings.llm_model,
            instructions=system,
            input=prompt,
            text_format=schema,
            reasoning={"effort": settings.llm_reasoning_effort},
            store=False,
        )
    except openai.APITimeoutError as exc:
        raise LLMError("timeout") from exc
    except openai.OpenAIError as exc:
        raise LLMError("unavailable") from exc
    except ValidationError as exc:
        raise LLMError("invalid_output") from exc
    if response.status != "completed" or response.output_parsed is None:
        raise LLMError("invalid_output")
    usage = response.usage
    return LLMResult(
        output=response.output_parsed,
        input_tokens=usage.input_tokens if usage else 0,
        output_tokens=usage.output_tokens if usage else 0,
        latency_ms=round((time.monotonic() - started) * 1000),
    )
