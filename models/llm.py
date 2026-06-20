from __future__ import annotations

import asyncio
import ssl

import certifi
import httpx

from config import settings


def _ssl_context() -> ssl.SSLContext:
    """Return an SSL context that uses certifi's CA bundle."""
    ctx = ssl.create_default_context(cafile=certifi.where())
    return ctx


class LLMError(Exception):
    pass


class RateLimitError(LLMError):
    pass


def _groq_headers() -> dict[str, str]:
    if not settings.GROQ_API_KEY:
        raise LLMError("GROQ_API_KEY is not set. Add it to your .env file.")
    return {
        "Authorization": f"Bearer {settings.GROQ_API_KEY}",
        "Content-Type": "application/json",
    }


async def _call_groq(messages: list[dict], temperature: float = 0.2) -> str:
    payload = {
        "model": settings.GROQ_MODEL,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": 4096,
    }
    try:
        async with httpx.AsyncClient(timeout=120, verify=_ssl_context()) as client:
            resp = await client.post(
                f"{settings.GROQ_BASE_URL}/chat/completions",
                headers=_groq_headers(),
                json=payload,
            )
    except httpx.ConnectError as exc:
        raise LLMError(
            f"Cannot reach Groq API ({settings.GROQ_BASE_URL}).\n"
            "Check your internet connection or set LLM_PROVIDER=ollama in .env"
        ) from exc
    except httpx.TimeoutException as exc:
        raise LLMError("Groq API request timed out.") from exc

    if resp.status_code == 429:
        raise RateLimitError("Groq rate limit hit.")
    if resp.status_code == 401:
        raise LLMError("Invalid GROQ_API_KEY. Check your .env file.")
    if resp.status_code != 200:
        raise LLMError(f"Groq API error {resp.status_code}: {resp.text}")
    data = resp.json()
    return data["choices"][0]["message"]["content"]


async def _call_ollama(messages: list[dict], temperature: float = 0.2) -> str:
    payload = {
        "model": settings.OLLAMA_MODEL,
        "messages": messages,
        "stream": False,
        "options": {"temperature": temperature},
    }
    try:
        async with httpx.AsyncClient(timeout=300, verify=_ssl_context()) as client:
            resp = await client.post(
                f"{settings.OLLAMA_BASE_URL}/api/chat",
                json=payload,
            )
    except httpx.ConnectError as exc:
        raise LLMError(
            f"Cannot reach Ollama at {settings.OLLAMA_BASE_URL}.\n"
            "Make sure Ollama is running: `ollama serve`\n"
            "And the model is pulled: `ollama pull qwen2.5-coder`"
        ) from exc
    except httpx.TimeoutException as exc:
        raise LLMError("Ollama request timed out. The model may still be loading.") from exc

    if resp.status_code != 200:
        raise LLMError(f"Ollama error {resp.status_code}: {resp.text}")
    return resp.json()["message"]["content"]


async def chat(
    messages: list[dict],
    temperature: float = 0.2,
    provider: str | None = None,
) -> str:
    provider = provider or settings.LLM_PROVIDER
    last_exc: Exception = LLMError("No providers available.")

    for attempt in range(1, settings.MAX_RETRIES + 1):
        try:
            if provider == "groq":
                return await _call_groq(messages, temperature)
            else:
                return await _call_ollama(messages, temperature)
        except RateLimitError as exc:
            last_exc = exc
            wait = settings.RETRY_DELAY * (2 ** (attempt - 1))
            print(f"  [rate-limit] waiting {wait:.1f}s before retry {attempt}/{settings.MAX_RETRIES}...")
            await asyncio.sleep(wait)
        except LLMError:
            # Surface config/connection errors immediately — don't retry
            raise

    raise last_exc
