"""Minimal Gemini client: streaming, tool calls, retry and a fallback model."""
import asyncio
import json

import httpx

from .config import settings

BASE = "https://generativelanguage.googleapis.com/v1beta/models"


class LLMError(Exception):
    pass


async def stream(system: str, contents: list, tools: list):
    """Yield ("text", delta) as it arrives, then ("done", (parts, usage, model))."""
    body = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": contents,
        "tools": [{"functionDeclarations": tools}],
        "generationConfig": {"temperature": 0.2},
    }
    models = [settings.llm_model, settings.llm_model, settings.llm_fallback_model, settings.llm_fallback_model]
    problem = "no attempt made"
    async with httpx.AsyncClient(timeout=60) as http:
        for attempt, model in enumerate(models):
            parts, usage, sent_text = [], {}, False
            try:
                async with http.stream(
                    "POST", f"{BASE}/{model}:streamGenerateContent?alt=sse",
                    headers={"x-goog-api-key": settings.llm_api_key}, json=body,
                ) as response:
                    if response.status_code != 200:
                        await response.aread()
                        problem = f"{model} returned {response.status_code}"
                        if response.status_code not in (429, 500, 503):
                            raise LLMError(problem)
                        await asyncio.sleep(_retry_delay(response, attempt))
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
                if sent_text:
                    break
    raise LLMError(f"The language model is unavailable ({problem}). Please try again.")


def _retry_delay(response: httpx.Response, attempt: int) -> float:
    """Honour the server's suggested wait, capped so a chat never hangs for long."""
    try:
        for detail in response.json()["error"]["details"]:
            if "retryDelay" in detail:
                return min(float(detail["retryDelay"].rstrip("s")), 30)
    except (KeyError, ValueError, TypeError):
        pass
    return 2 * (attempt + 1)
