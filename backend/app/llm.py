"""Minimal Gemini client: streaming, tool calls, model rotation on rate limits."""
import asyncio
import json
import time

import httpx

from .config import settings

BASE = "https://generativelanguage.googleapis.com/v1beta/models"


class LLMError(Exception):
    pass


_resting: dict[str, float] = {}  # model -> time before which it is skipped
ATTEMPTS = 6
MAX_WAIT = 5  # seconds; a chat must never sit on a long retry delay


def _models() -> list[str]:
    return [m.strip() for m in settings.llm_models.split(",") if m.strip()]


async def _pick() -> str:
    """The first model that is not resting. If all are, wait briefly for the soonest."""
    models = _models()
    now = time.monotonic()
    if ready := [m for m in models if _resting.get(m, 0) <= now]:
        return ready[0]
    model = min(models, key=_resting.get)
    if _resting[model] - now > MAX_WAIT:
        raise LLMError("The free language model quota is used up for now. Please try again later.")
    await asyncio.sleep(max(0, _resting[model] - now))
    return model


async def stream(system: str, contents: list, tools: list):
    """Yield ("text", delta) as it arrives, then ("done", (parts, usage, model))."""
    body = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": contents,
        "tools": [{"functionDeclarations": tools}],
        "generationConfig": {"temperature": 0.2},
    }
    problem = "no attempt made"
    async with httpx.AsyncClient(timeout=60) as http:
        for _ in range(ATTEMPTS):
            model = await _pick()
            parts, usage, sent_text = [], {}, False
            try:
                async with http.stream(
                    "POST", f"{BASE}/{model}:streamGenerateContent?alt=sse",
                    headers={"x-goog-api-key": settings.llm_api_key}, json=body,
                ) as response:
                    if response.status_code != 200:
                        await response.aread()
                        problem = f"{model} returned {response.status_code}"
                        if response.status_code not in (404, 429, 500, 503):
                            raise LLMError(problem)
                        _resting[model] = time.monotonic() + _rest_seconds(response)
                        continue
                    async for line in response.aiter_lines():
                        if not line.startswith("data:"):
                            continue
                        chunk = json.loads(line[5:])
                        usage = chunk.get("usageMetadata", usage)
                        for candidate in chunk.get("candidates", [])[:1]:
                            for part in candidate.get("content", {}).get("parts", []):
                                parts.append(part)  # kept whole: thought signatures must be returned
                                if part.get("text") and not part.get("thought"):
                                    sent_text = True
                                    yield "text", part["text"]
                yield "done", (parts, usage, model)
                return
            except httpx.HTTPError as error:
                problem = f"{model}: {type(error).__name__}"
                _resting[model] = time.monotonic() + 3
                if sent_text:
                    break
    raise LLMError(f"The language model is unavailable ({problem}). Please try again.")


def _rest_seconds(response: httpx.Response) -> float:
    """How long to skip a model: the server's hint if it gives one."""
    if response.status_code == 404:
        return 3600
    try:
        for detail in response.json()["error"]["details"]:
            if "retryDelay" in detail:
                return float(detail["retryDelay"].rstrip("s"))
    except (KeyError, ValueError, TypeError):
        pass
    return 30 if response.status_code == 429 else 3
