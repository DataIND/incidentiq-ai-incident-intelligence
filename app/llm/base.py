"""Provider-neutral LLM contract."""

import json
import re
from copy import deepcopy
from dataclasses import dataclass
from typing import Any, Protocol


class LLMError(Exception):
    """Base class for provider failures."""


class LLMTransientError(LLMError):
    """Worth retrying: timeouts, rate limits, server errors."""


class LLMPermanentError(LLMError):
    """Retrying the same request cannot help: bad key, unknown model, refusal."""


class LLMOutputError(LLMError):
    """The model answered, but not with usable output."""


class LLMBudgetExceededError(LLMPermanentError):
    """The configured daily spend limit has been reached."""


@dataclass(frozen=True)
class LLMRequest:
    task: str  # what the call is for; drives routing, metrics and cost reports
    system: str
    prompt: str
    max_output_tokens: int = 1024
    json_schema: dict[str, Any] | None = None


@dataclass(frozen=True)
class LLMResponse:
    text: str
    provider: str
    model: str
    input_tokens: int
    output_tokens: int


class LLMProvider(Protocol):
    name: str
    model: str

    async def generate(self, request: LLMRequest) -> LLMResponse: ...

    async def aclose(self) -> None: ...


def error_for_status(status: int, message: str) -> LLMError:
    if status in {408, 409, 429} or status >= 500:
        return LLMTransientError(message)
    return LLMPermanentError(message)


_SUPPORTED_KEYS = {
    "type",
    "properties",
    "items",
    "enum",
    "anyOf",
    "description",
    "required",
    "maxItems",
}


def strict_json_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Reduce a Pydantic schema to the subset that every provider can enforce.

    References are inlined, objects are closed and every property is required.
    Limits such as ``maxLength`` are dropped here and checked by Pydantic afterwards.
    ``maxItems`` is kept: it stops small local models from listing items until they run
    out of tokens. Hosted providers do not all accept it; they use ``without_limits``.
    """
    definitions = schema.get("$defs", {})

    def convert(node: dict[str, Any]) -> dict[str, Any]:
        if "$ref" in node:
            target = deepcopy(definitions[node["$ref"].rsplit("/", 1)[-1]])
            return convert({**target, **{k: v for k, v in node.items() if k != "$ref"}})
        result = {k: v for k, v in node.items() if k in _SUPPORTED_KEYS}
        if "properties" in node:
            result["properties"] = {k: convert(v) for k, v in node["properties"].items()}
            result["required"] = list(node["properties"])
            result["additionalProperties"] = False
        if "items" in node:
            result["items"] = convert(node["items"])
        if "anyOf" in node:
            result["anyOf"] = [convert(option) for option in node["anyOf"]]
        return result

    return convert(schema)


def without_limits(schema: Any) -> Any:
    if isinstance(schema, dict):
        return {k: without_limits(v) for k, v in schema.items() if k != "maxItems"}
    return [without_limits(item) for item in schema] if isinstance(schema, list) else schema


_THINK_BLOCK = re.compile(r"<think>.*?(?:</think>|\Z)", re.S)
_CODE_FENCE = re.compile(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", re.S)


def strip_reasoning(text: str) -> str:
    """Remove the reasoning block that models such as Qwen3 may emit inline."""
    return _THINK_BLOCK.sub("", text).strip()


def parse_json_object(text: str) -> dict[str, Any]:
    """Parse a JSON object, tolerating a code fence or prose around it."""
    text = strip_reasoning(text)
    if fenced := _CODE_FENCE.match(text):
        text = fenced.group(1)
    start = text.find("{")
    if start == -1:
        raise LLMOutputError("The response contains no JSON object")
    try:
        value, _ = json.JSONDecoder().raw_decode(text[start:])
    except json.JSONDecodeError as exc:
        raise LLMOutputError(f"The response is not valid JSON: {exc}") from exc
    return value
