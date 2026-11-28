"""Gemini explanation layer.

The LLM only explains numbers computed by the core package. It is told not to
invent figures, and the reply must match a small JSON schema. If no API key is
set or the call fails, a deterministic template is used instead.
"""
from __future__ import annotations

import json
import os
from typing import Dict, Tuple
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

REQUIRED_KEYS = ("summary", "kid_note", "elder_note")

SYSTEM_RULES = (
    "You are AirNest, a calm assistant for households anywhere in the world. "
    "Use ONLY the numbers in the provided facts. Never invent statistics. "
    "Do not give medical diagnosis; for asthma/COPD tell users to follow their "
    "doctor's plan. Keep each field under 60 words, in simple language."
)


def build_prompt(facts: Dict[str, object], language: str = "English") -> str:
    return (
        f"{SYSTEM_RULES}\nWrite in {language}.\n"
        "Return JSON with keys: summary, kid_note, elder_note.\n"
        f"FACTS:\n{json.dumps(facts, default=str)}"
    )


def validate_reply(data: object) -> Dict[str, str]:
    """Accept only a dict containing the required string fields."""
    if not isinstance(data, dict):
        raise ValueError("Reply is not a JSON object")
    out = {}
    for key in REQUIRED_KEYS:
        val = data.get(key)
        if not isinstance(val, str) or not val.strip():
            raise ValueError(f"Missing field: {key}")
        out[key] = val.strip()
    return out


def fallback_explanation(facts: Dict[str, object]) -> Dict[str, str]:
    start = facts.get("cleanest_start", 13)
    band = facts.get("outdoor_band", "Poor")
    return {
        "summary": (f"Outdoor air today is rated {band}. Air your room around "
                    f"{start}:00 and keep windows shut at other times."),
        "kid_note": "Keep children away from the stove and do indoor play in the cleanest corner.",
        "elder_note": "Let elders sleep in the corner farthest from the kitchen and door gaps.",
    }


DEFAULT_MODELS = ("gemini-3.5-flash-lite", "gemini-3.8-flash")


def _setting(name: str, default: str = "") -> str:
    """Read local environment settings or Streamlit Cloud app secrets."""
    value = os.environ.get(name, "").strip()
    if value:
        return value
    try:
        import streamlit as st
        value = str(st.secrets.get(name, "")).strip()
    except Exception:
        # A missing local secrets file is normal; keep the built-in path working.
        value = ""
    return value or default


def candidate_models() -> Tuple[str, ...]:
    """Try a configured model first, then the supported defaults."""
    configured = _setting("GEMINI_MODEL")
    if configured:
        return (configured,) + tuple(m for m in DEFAULT_MODELS if m != configured)
    return DEFAULT_MODELS


def _call_gemini(model: str, key: str, prompt: str,
                 timeout: float) -> Dict[str, str]:
    url = ("https://generativelanguage.googleapis.com/v1beta/models/"
           f"{model}:generateContent")
    body = json.dumps({
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json",
                             "temperature": 0.3},
    }).encode("utf-8")
    req = Request(url, data=body, method="POST", headers={
        "Content-Type": "application/json", "x-goog-api-key": key})
    with urlopen(req, timeout=timeout) as resp:  # nosec B310
        raw = json.loads(resp.read().decode("utf-8"))
    text = raw["candidates"][0]["content"]["parts"][0]["text"]
    return validate_reply(json.loads(text))


def explain_with_source(facts: Dict[str, object], language: str = "English",
                        timeout: float = 12.0) -> Tuple[Dict[str, str], str]:
    """Return the explanation and a truthful label for its source."""
    key = _setting("GEMINI_API_KEY")
    if not key:
        return fallback_explanation(facts), "Built-in explanation (Gemini not configured)"

    prompt = build_prompt(facts, language)
    for model in candidate_models():
        try:
            return _call_gemini(model, key, prompt, timeout), f"Gemini ({model})"
        except HTTPError as exc:
            if exc.code in (400, 404):
                continue  # Try the next model if this model ID/request is unsupported.
            break  # Quota, permission, or server errors should use the fallback.
        except (KeyError, IndexError, ValueError):
            continue  # Try another model if the response isn't usable JSON.
        except (URLError, TimeoutError, OSError):
            break  # A network error won't be fixed by trying another model.
    return fallback_explanation(facts), "Built-in explanation (Gemini unavailable)"


def explain(facts: Dict[str, object], language: str = "English",
            timeout: float = 12.0) -> Dict[str, str]:
    """Compatibility wrapper returning only the explanation fields."""
    return explain_with_source(facts, language, timeout)[0]
