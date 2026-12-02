"""Minimal Gemini client. The API key goes in a header, never in the URL,
because URLs end up in logs.
"""
import logging

import httpx

from app.config import settings

log = logging.getLogger("llm")


class LLMError(Exception):
    """The LLM could not be used; callers fall back to rule-based output."""


def llm_enabled() -> bool:
    return settings.LLM_PROVIDER == "gemini" and bool(settings.GEMINI_API_KEY)


def generate_json(system: str, prompt: str) -> str:
    if not llm_enabled():
        raise LLMError("LLM is not configured (set LLM_PROVIDER=gemini and GEMINI_API_KEY)")
    try:
        r = httpx.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{settings.GEMINI_MODEL}:generateContent",
            headers={"x-goog-api-key": settings.GEMINI_API_KEY},
            json={
                "systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json"},
            },
            timeout=settings.LLM_TIMEOUT,
        )
    except httpx.HTTPError as e:
        raise LLMError(f"could not reach Gemini: {type(e).__name__}") from e
    if r.status_code != 200:
        # Keep Gemini's own message (e.g. "model not found") so problems are easy to diagnose
        raise LLMError(f"Gemini HTTP {r.status_code}: {r.text[:300]}")
    try:
        return r.json()["candidates"][0]["content"]["parts"][0]["text"]
    except (KeyError, IndexError, ValueError) as e:
        raise LLMError(f"unexpected Gemini response: {r.text[:300]}") from e
