"""Deepgram Aura TTS client and $200 free-credit cost estimator.

Uses Python 3.11+ standard library only and supports dependency-injected
transports for offline testing.
"""

from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request
from typing import Any, Callable

DEEPGRAM_SPEAK_ENDPOINT = "https://api.deepgram.com/v1/speak"
DEEPGRAM_FREE_CREDIT_USD = 200.0

AURA_VOICES: dict[str, dict[str, str]] = {
    "aura-asteria-en": {
        "gender": "female",
        "accent": "US",
        "style": "conversational, warm, clear",
        "role": "host",
    },
    "aura-luna-en": {
        "gender": "female",
        "accent": "US",
        "style": "friendly, natural, engaging",
        "role": "co-host",
    },
    "aura-stella-en": {
        "gender": "female",
        "accent": "US",
        "style": "clear, professional, articulate",
        "role": "narrator",
    },
    "aura-athena-en": {
        "gender": "female",
        "accent": "UK",
        "style": "calm, smooth, authoritative",
        "role": "analyst",
    },
    "aura-hera-en": {
        "gender": "female",
        "accent": "US",
        "style": "smooth, warm, informative",
        "role": "explainer",
    },
    "aura-orion-en": {
        "gender": "male",
        "accent": "US",
        "style": "approachable, comfortable, calm",
        "role": "host",
    },
    "aura-arcas-en": {
        "gender": "male",
        "accent": "US",
        "style": "natural, smooth, clear",
        "role": "co-host",
    },
    "aura-perseus-en": {
        "gender": "male",
        "accent": "US",
        "style": "confident, professional, clear",
        "role": "narrator",
    },
    "aura-angus-en": {
        "gender": "male",
        "accent": "Irish",
        "style": "warm, friendly, natural",
        "role": "storyteller",
    },
    "aura-orpheus-en": {
        "gender": "male",
        "accent": "US",
        "style": "professional, clear, trustworthy",
        "role": "analyst",
    },
    "aura-helios-en": {
        "gender": "male",
        "accent": "UK",
        "style": "professional, clear, confident",
        "role": "commentator",
    },
    "aura-zeus-en": {
        "gender": "male",
        "accent": "US",
        "style": "deep, trustworthy, smooth",
        "role": "announcer",
    },
}

TransportFn = Callable[[str, dict[str, str], bytes], bytes]


def estimate_deepgram_tts_cost(
    char_count: int,
    rate_per_1k_chars: float = 0.015,
) -> dict[str, Any]:
    """Estimate Deepgram Aura TTS cost and coverage under the $200 signup grant.

    Args:
        char_count: Number of text characters to synthesize.
        rate_per_1k_chars: Price in USD per 1,000 characters (default: $0.015).

    Returns:
        Dictionary with cost breakdown, characters covered by the $200 grant,
        remaining credit, and out-of-pocket estimate.
    """
    if char_count < 0:
        raise ValueError("char_count must be non-negative")
    if rate_per_1k_chars <= 0:
        raise ValueError("rate_per_1k_chars must be positive")

    estimated_cost_usd = round((char_count / 1000.0) * rate_per_1k_chars, 6)
    grant_usd = DEEPGRAM_FREE_CREDIT_USD
    grant_covered_chars = int((grant_usd / rate_per_1k_chars) * 1000)
    remaining_grant_usd = round(max(0.0, grant_usd - estimated_cost_usd), 6)
    out_of_pocket_usd = round(max(0.0, estimated_cost_usd - grant_usd), 6)
    grant_utilization_pct = round(min(100.0, (estimated_cost_usd / grant_usd) * 100.0), 4)

    return {
        "char_count": char_count,
        "rate_per_1k_chars": rate_per_1k_chars,
        "estimated_cost_usd": estimated_cost_usd,
        "grant_usd": grant_usd,
        "grant_covered_chars": grant_covered_chars,
        "remaining_grant_usd": remaining_grant_usd,
        "out_of_pocket_usd": out_of_pocket_usd,
        "grant_utilization_pct": grant_utilization_pct,
        "covered_by_grant": estimated_cost_usd <= grant_usd,
    }


def _default_transport(url: str, headers: dict[str, str], payload: bytes) -> bytes:
    request = urllib.request.Request(url, data=payload, headers=headers, method="POST")
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read()


def synthesize_turn_aura(
    text: str,
    voice: str = "aura-asteria-en",
    api_key: str | None = None,
    transport: TransportFn | None = None,
) -> bytes:
    """Synthesize a single podcast turn using Deepgram Aura TTS.

    Args:
        text: Spoken turn text.
        voice: Deepgram Aura voice model key from ``AURA_VOICES``.
        api_key: Deepgram API key; falls back to ``DEEPGRAM_API_KEY`` env var.
        transport: Optional callable ``(url, headers, payload) -> bytes`` for
            offline testing without making network requests.

    Returns:
        Raw audio bytes returned by Deepgram (or the injected transport).
    """
    cleaned_text = text.strip()
    if not cleaned_text:
        raise ValueError("text must be non-empty")
    if voice not in AURA_VOICES:
        raise ValueError(
            f"Unsupported Aura voice {voice!r}. Available voices: {sorted(AURA_VOICES)}"
        )

    resolved_key = api_key if api_key is not None else os.environ.get("DEEPGRAM_API_KEY")
    if transport is None and not resolved_key:
        raise ValueError(
            "Deepgram API key is required when using the default HTTP transport "
            "(pass api_key or set DEEPGRAM_API_KEY)"
        )

    query = urllib.parse.urlencode({"model": voice})
    url = f"{DEEPGRAM_SPEAK_ENDPOINT}?{query}"
    headers: dict[str, str] = {
        "Content-Type": "application/json",
        "Accept": "audio/mpeg",
    }
    if resolved_key:
        headers["Authorization"] = f"Token {resolved_key}"

    payload = json.dumps({"text": cleaned_text}).encode("utf-8")
    send = transport if transport is not None else _default_transport
    audio = send(url, headers, payload)
    if not isinstance(audio, (bytes, bytearray)):
        raise TypeError("transport must return bytes")
    return bytes(audio)


__all__ = [
    "AURA_VOICES",
    "DEEPGRAM_FREE_CREDIT_USD",
    "DEEPGRAM_SPEAK_ENDPOINT",
    "TransportFn",
    "estimate_deepgram_tts_cost",
    "synthesize_turn_aura",
]
