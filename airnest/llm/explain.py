"""Gemini explanation layer.

The LLM only explains numbers computed by the core package. It is told not to
invent figures, and the reply must match a small JSON schema. If no API key is
set or the call fails, a deterministic template is used instead.
"""
from __future__ import annotations

import json
import os
from typing import Dict
from urllib.error import URLError
from urllib.request import Request, urlopen

REQUIRED_KEYS = ("summary", "kid_note", "elder_note")

SYSTEM_RULES = (
    "You are AirNest, a calm assistant for families in small Delhi homes. "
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


def explain(facts: Dict[str, object], language: str = "English",
            timeout: float = 15.0) -> Dict[str, str]:
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        return fallback_explanation(facts)
    model = os.environ.get("GEMINI_MODEL", "gemini-2.0-flash")
    url = ("https://generativelanguage.googleapis.com/v1beta/models/"
           f"{model}:generateContent")
    body = json.dumps({
        "contents": [{"parts": [{"text": build_prompt(facts, language)}]}],
        "generationConfig": {"responseMimeType": "application/json",
                             "temperature": 0.3},
    }).encode("utf-8")
    req = Request(url, data=body, method="POST", headers={
        "Content-Type": "application/json", "x-goog-api-key": key})
    try:
        with urlopen(req, timeout=timeout) as resp:  # nosec B310
            raw = json.loads(resp.read().decode("utf-8"))
        text = raw["candidates"][0]["content"]["parts"][0]["text"]
        return validate_reply(json.loads(text))
    except (URLError, TimeoutError, OSError, KeyError, IndexError, ValueError):
        return fallback_explanation(facts)
