"""Multi-grant TTS audio credit optimizer for Doc2Podcast Live.

Routes podcast episode turns (narration vs. dialogue) across ElevenLabs
free-character grants (default: 33,000,000 chars) and Deepgram Aura signup
credit grants (default: $200.00 USD) while strictly enforcing $0.00
out-of-pocket spend.

Uses Python 3.11+ standard library only with zero external HTTP calls.
"""

from __future__ import annotations

import math
from typing import Any

DEFAULT_ELEVENLABS_FREE_CHARS: int = 33_000_000
DEFAULT_DEEPGRAM_CREDIT_USD: float = 200.0
DEEPGRAM_RATE_PER_1K_CHARS: float = 0.015
ELEVENLABS_REFERENCE_RATE_PER_1K_CHARS: float = 0.24

ELEVENLABS_DEFAULT_VOICES: dict[str, str] = {
    "Alex": "21m00Tcm4TlvDq8ikWAM",
    "Sam": "AZnzlk1XvdvUeBnXmlld",
    "narrator": "21m00Tcm4TlvDq8ikWAM",
    "dialogue": "AZnzlk1XvdvUeBnXmlld",
}

DEEPGRAM_DEFAULT_VOICES: dict[str, str] = {
    "Alex": "aura-perseus-en",
    "Sam": "aura-luna-en",
    "narrator": "aura-stella-en",
    "dialogue": "aura-asteria-en",
}

_NARRATION_KEYWORDS: tuple[str, ...] = (
    "narration",
    "narrator",
    "monologue",
    "intro",
    "outro",
    "summary",
    "announcer",
    "voiceover",
    "recap",
    "briefing",
)

_DIALOGUE_KEYWORDS: tuple[str, ...] = (
    "dialogue",
    "dialog",
    "conversation",
    "banter",
    "discussion",
    "interview",
    "qa",
    "q&a",
    "reviewer",
    "co-host",
    "cohost",
    "guest",
)


def classify_turn_kind(turn: dict[str, Any]) -> str:
    """Classify a podcast turn as ``'narration'`` or ``'dialogue'``.

    Checks explicit type markers (``type``, ``turn_type``, ``kind``) first,
    then falls back to ``role`` and ``speaker`` heuristics. Defaults to
    ``'dialogue'`` when no narration signal is present.
    """
    for key in ("turn_type", "type", "kind"):
        raw = turn.get(key)
        if isinstance(raw, str) and raw.strip():
            lowered = raw.strip().lower()
            if any(token in lowered for token in _NARRATION_KEYWORDS):
                return "narration"
            if any(token in lowered for token in _DIALOGUE_KEYWORDS):
                return "dialogue"

    role = str(turn.get("role", "") or "").strip().lower()
    if role:
        if any(token in role for token in _NARRATION_KEYWORDS):
            return "narration"
        if any(token in role for token in _DIALOGUE_KEYWORDS):
            return "dialogue"

    speaker = str(turn.get("speaker", "") or "").strip().lower()
    if speaker and any(token in speaker for token in _NARRATION_KEYWORDS):
        return "narration"

    return "dialogue"


def extract_turn_char_count(turn: dict[str, Any]) -> int:
    """Extract the TTS character count for a turn dictionary."""
    tts_text = turn.get("tts_text")
    if isinstance(tts_text, str) and tts_text:
        return len(tts_text)

    text = turn.get("text")
    if isinstance(text, str):
        return len(text)

    char_count = turn.get("char_count")
    if isinstance(char_count, int) and not isinstance(char_count, bool):
        if char_count < 0:
            raise ValueError("turn char_count must be non-negative")
        return char_count

    return 0


def _resolve_voice(provider: str, speaker: str, turn_kind: str, turn: dict[str, Any]) -> str:
    """Select an appropriate voice identifier for the assigned provider."""
    if provider == "elevenlabs":
        explicit = turn.get("voice_id")
        if isinstance(explicit, str) and explicit.strip():
            return explicit.strip()
        return ELEVENLABS_DEFAULT_VOICES.get(
            speaker,
            ELEVENLABS_DEFAULT_VOICES["narrator" if turn_kind == "narration" else "dialogue"],
        )

    explicit_dg = turn.get("deepgram_voice")
    if isinstance(explicit_dg, str) and explicit_dg.strip():
        return explicit_dg.strip()
    return DEEPGRAM_DEFAULT_VOICES.get(
        speaker,
        DEEPGRAM_DEFAULT_VOICES["narrator" if turn_kind == "narration" else "dialogue"],
    )


def plan_episode_tts_allocation(
    turns: list[dict[str, Any]],
    elevenlabs_free_chars: int = DEFAULT_ELEVENLABS_FREE_CHARS,
    deepgram_credit_usd: float = DEFAULT_DEEPGRAM_CREDIT_USD,
    *,
    deepgram_rate_per_1k_chars: float = DEEPGRAM_RATE_PER_1K_CHARS,
) -> dict[str, Any]:
    """Plan TTS provider routing across ElevenLabs and Deepgram grants at $0 cost.

    Routing policy:
      1. Narration turns prefer ElevenLabs (high-expressiveness long-form grant).
      2. Dialogue turns prefer Deepgram Aura (low-latency conversational credit).
      3. If a turn's preferred grant lacks sufficient remaining capacity, it
         automatically spills over to the secondary grant.
      4. If neither grant can cover the turn, it is marked ``'unallocated'``
         rather than incurring paid overage, guaranteeing $0.00 out-of-pocket.

    Args:
        turns: Sequence of turn dictionaries (e.g. ``{"speaker": ..., "text": ...}``
            or serialized ``DialogueTurn`` dicts from ``doc2podcast.py``).
        elevenlabs_free_chars: Available ElevenLabs free character grant.
        deepgram_credit_usd: Available Deepgram credit balance in USD.
        deepgram_rate_per_1k_chars: Deepgram Aura USD cost per 1,000 characters.

    Returns:
        Structured allocation plan with per-turn routing, provider batches,
        grant utilization metrics, warnings, and a guaranteed ``0.0``
        out-of-pocket total.
    """
    if isinstance(elevenlabs_free_chars, bool) or elevenlabs_free_chars < 0:
        raise ValueError("elevenlabs_free_chars must be a non-negative integer")
    if isinstance(deepgram_credit_usd, bool) or deepgram_credit_usd < 0:
        raise ValueError("deepgram_credit_usd must be non-negative")
    if isinstance(deepgram_rate_per_1k_chars, bool) or deepgram_rate_per_1k_chars <= 0:
        raise ValueError("deepgram_rate_per_1k_chars must be positive")

    el_grant_chars = int(elevenlabs_free_chars)
    dg_grant_usd = float(deepgram_credit_usd)
    dg_grant_chars = math.floor((dg_grant_usd / deepgram_rate_per_1k_chars) * 1000.0)

    el_remaining_chars = el_grant_chars
    dg_remaining_chars = dg_grant_chars
    el_used_chars = 0
    dg_used_chars = 0
    dg_used_usd = 0.0

    el_turns_assigned = 0
    dg_turns_assigned = 0
    narration_turns = 0
    dialogue_turns = 0
    total_chars = 0
    allocated_chars = 0
    unallocated_chars = 0

    allocations: list[dict[str, Any]] = []
    provider_batches: dict[str, list[dict[str, Any]]] = {
        "elevenlabs": [],
        "deepgram": [],
        "unallocated": [],
    }
    warnings: list[str] = []

    for idx, turn in enumerate(turns):
        if not isinstance(turn, dict):
            raise TypeError(f"turn at index {idx} must be a dict")

        turn_index = turn.get("index", idx)
        speaker = str(turn.get("speaker", "Speaker") or "Speaker")
        role = str(turn.get("role", "") or "")
        turn_kind = classify_turn_kind(turn)
        char_count = extract_turn_char_count(turn)

        total_chars += char_count
        if turn_kind == "narration":
            narration_turns += 1
            preferred = "elevenlabs"
            secondary = "deepgram"
        else:
            dialogue_turns += 1
            preferred = "deepgram"
            secondary = "elevenlabs"

        def _can_fit(provider: str, chars: int) -> bool:
            if provider == "elevenlabs":
                return chars <= el_remaining_chars
            # Verify both char budget and USD credit cap to avoid float overruns.
            turn_usd = (chars / 1000.0) * deepgram_rate_per_1k_chars
            return chars <= dg_remaining_chars and (dg_used_usd + turn_usd) <= dg_grant_usd + 1e-9

        assigned_provider: str
        spillover = False
        grant_cost_usd = 0.0
        reason: str

        if _can_fit(preferred, char_count):
            assigned_provider = preferred
            reason = f"preferred_{preferred}_grant"
        elif _can_fit(secondary, char_count):
            assigned_provider = secondary
            spillover = True
            reason = f"spillover_from_{preferred}_to_{secondary}"
        else:
            assigned_provider = "unallocated"
            reason = "grants_exhausted_zero_oop_guard"

        voice: str | None = None
        if assigned_provider == "elevenlabs":
            el_remaining_chars -= char_count
            el_used_chars += char_count
            el_turns_assigned += 1
            allocated_chars += char_count
            voice = _resolve_voice("elevenlabs", speaker, turn_kind, turn)
        elif assigned_provider == "deepgram":
            turn_usd = (char_count / 1000.0) * deepgram_rate_per_1k_chars
            dg_remaining_chars -= char_count
            dg_used_chars += char_count
            dg_used_usd = min(dg_grant_usd, dg_used_usd + turn_usd)
            dg_turns_assigned += 1
            allocated_chars += char_count
            grant_cost_usd = round(turn_usd, 6)
            voice = _resolve_voice("deepgram", speaker, turn_kind, turn)
        else:
            unallocated_chars += char_count
            warnings.append(
                f"Turn {turn_index} ({speaker}, {char_count} chars) deferred: "
                "both ElevenLabs and Deepgram grants exhausted under $0 out-of-pocket policy."
            )

        allocation_entry: dict[str, Any] = {
            "index": turn_index,
            "speaker": speaker,
            "role": role,
            "turn_kind": turn_kind,
            "char_count": char_count,
            "preferred_provider": preferred,
            "provider": assigned_provider,
            "voice": voice,
            "spillover": spillover,
            "grant_cost_usd": grant_cost_usd,
            "out_of_pocket_usd": 0.0,
            "reason": reason,
        }
        allocations.append(allocation_entry)
        provider_batches[assigned_provider].append(allocation_entry)

    el_utilization_pct = (
        round((el_used_chars / el_grant_chars) * 100.0, 4) if el_grant_chars > 0 else 0.0
    )
    dg_utilization_pct = (
        round((dg_used_usd / dg_grant_usd) * 100.0, 4) if dg_grant_usd > 0 else 0.0
    )
    dg_used_usd_rounded = round(dg_used_usd, 6)
    dg_remaining_usd = round(max(0.0, dg_grant_usd - dg_used_usd), 6)

    el_reference_value_usd = (el_used_chars / 1000.0) * ELEVENLABS_REFERENCE_RATE_PER_1K_CHARS
    estimated_value_saved_usd = round(el_reference_value_usd + dg_used_usd, 6)
    within_free_grants = len(provider_batches["unallocated"]) == 0

    return {
        "out_of_pocket_usd": 0.0,
        "within_free_grants": within_free_grants,
        "summary": {
            "total_turns": len(turns),
            "allocated_turns": el_turns_assigned + dg_turns_assigned,
            "unallocated_turns": len(provider_batches["unallocated"]),
            "narration_turns": narration_turns,
            "dialogue_turns": dialogue_turns,
            "total_chars": total_chars,
            "allocated_chars": allocated_chars,
            "unallocated_chars": unallocated_chars,
            "out_of_pocket_usd": 0.0,
            "estimated_value_saved_usd": estimated_value_saved_usd,
            "within_free_grants": within_free_grants,
            "zero_out_of_pocket_guaranteed": True,
        },
        "grants": {
            "elevenlabs": {
                "grant_chars": el_grant_chars,
                "used_chars": el_used_chars,
                "remaining_chars": el_remaining_chars,
                "utilization_pct": el_utilization_pct,
                "turns_assigned": el_turns_assigned,
                "out_of_pocket_usd": 0.0,
            },
            "deepgram": {
                "grant_usd": round(dg_grant_usd, 6),
                "grant_chars": dg_grant_chars,
                "rate_per_1k_chars": deepgram_rate_per_1k_chars,
                "used_chars": dg_used_chars,
                "remaining_chars": dg_remaining_chars,
                "used_usd": dg_used_usd_rounded,
                "remaining_usd": dg_remaining_usd,
                "utilization_pct": dg_utilization_pct,
                "turns_assigned": dg_turns_assigned,
                "out_of_pocket_usd": 0.0,
            },
        },
        "allocations": allocations,
        "provider_batches": provider_batches,
        "warnings": warnings,
    }
