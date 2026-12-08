"""Flag dialogue pacing and acronym density from turn text and timings."""

import math
import re
from itertools import groupby


_ACRONYM = re.compile(r"\b[A-Z][A-Z0-9]*[A-Z][A-Z0-9]*s?\b")
_SHORT_TURN_SEC = 2.0
_QUICK_EXCHANGE_GAP_SEC = 1.0
_MIN_ACRONYM_WORDS = 3
_MIN_ACRONYM_DENSITY = 0.15
_TIMESTAMP_PRECISION_SEC = 0.01


def _seconds(value: object) -> float | None:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if math.isfinite(value) and value >= 0:
            return float(value)
    return None


def _timed_duration(turn: dict, start: float | None, end: float | None) -> float | None:
    duration = _seconds(turn.get("duration_sec"))
    if duration:
        return duration
    if start is not None and end is not None and end > start:
        return end - start
    return None


def _has_quick_handoff(previous: dict, following: dict) -> bool:
    end = previous["end_sec"]
    start = following["start_sec"]
    return end is None or start is None or start - end <= _QUICK_EXCHANGE_GAP_SEC


def audit_dialogue_pacing(
    turns: list[dict], max_monologue_sec: float = 45.0, target_wpm: int = 155
) -> dict:
    """Return ``passed`` and three lists of findings, in input order.

    Findings use zero-based input positions. Consecutive turns from a known
    speaker count as one monologue, with durations summed without pauses.
    Timings come from ``duration_sec`` or the difference between start and end.
    Missing or unusable timings are estimated from the target speaking rate.

    A timed turn is rapid-fire if it exceeds the target speaking rate after
    allowing for centisecond rounding. Three or more short turns also qualify
    if each lasts at most two seconds, each handoff changes speakers, and any
    known gaps are at most one second. Acronym density is the share of words
    that contain an uppercase initialism, with at least three such words and
    a minimum density of 15%. The display text is used when available, with
    ``tts_text`` as a fallback.
    """
    if not _seconds(max_monologue_sec):
        raise ValueError("max_monologue_sec must be positive and finite")
    if not _seconds(target_wpm):
        raise ValueError("target_wpm must be positive and finite")

    speech = []
    acronym_dense_turns = []
    for position, turn in enumerate(turns):
        display_text = turn.get("text")
        if not isinstance(display_text, str) or not display_text.strip():
            display_text = turn.get("tts_text")
        if not isinstance(display_text, str):
            continue
        words = [word for word in display_text.split() if any(c.isalnum() for c in word)]
        if not words:
            continue

        target_duration = len(words) * 60 / target_wpm
        start = _seconds(turn.get("start_sec", turn.get("start")))
        end = _seconds(turn.get("end_sec", turn.get("end")))
        timed_duration = _timed_duration(turn, start, end)
        duration = timed_duration if timed_duration is not None else target_duration
        raw_speaker = turn.get("speaker")
        speaker = raw_speaker.strip() if isinstance(raw_speaker, str) else ""
        speech.append({
            "turn_index": position,
            "speaker": speaker or None,
            "duration_sec": duration,
            "start_sec": start,
            "end_sec": end,
            "wpm": len(words) * 60 / duration,
            "above_target_wpm": (
                timed_duration is not None
                and timed_duration + _TIMESTAMP_PRECISION_SEC < target_duration
            ),
        })

        acronym_count = sum(bool(_ACRONYM.search(word)) for word in words)
        density = acronym_count / len(words)
        if acronym_count >= _MIN_ACRONYM_WORDS and density >= _MIN_ACRONYM_DENSITY:
            acronym_dense_turns.append({
                "turn_index": position,
                "speaker": speaker or None,
                "acronym_count": acronym_count,
                "word_count": len(words),
                "acronym_density": round(density, 4),
            })

    long_monologues = []
    for _, group in groupby(speech, key=lambda turn: turn["speaker"] or turn["turn_index"]):
        run = list(group)
        duration = math.fsum(turn["duration_sec"] for turn in run)
        if round(duration, 9) > max_monologue_sec:
            long_monologues.append({
                "speaker": run[0]["speaker"],
                "start_turn_index": run[0]["turn_index"],
                "end_turn_index": run[-1]["turn_index"],
                "duration_sec": round(duration, 3),
            })

    quick_exchange_indices = set()
    for offset in range(len(speech) - 2):
        first, middle, last = speech[offset:offset + 3]
        speakers = first["speaker"], middle["speaker"], last["speaker"]
        if (
            all(speakers)
            and speakers[0] != speakers[1] != speakers[2]
            and all(turn["duration_sec"] <= _SHORT_TURN_SEC for turn in (first, middle, last))
            and _has_quick_handoff(first, middle)
            and _has_quick_handoff(middle, last)
        ):
            quick_exchange_indices.update(turn["turn_index"] for turn in (first, middle, last))

    rapid_fire_turns = []
    for turn in speech:
        in_quick_exchange = turn["turn_index"] in quick_exchange_indices
        if turn["above_target_wpm"] or in_quick_exchange:
            rapid_fire_turns.append({
                "turn_index": turn["turn_index"],
                "speaker": turn["speaker"],
                "duration_sec": round(turn["duration_sec"], 3),
                "wpm": round(turn["wpm"], 2),
                "above_target_wpm": turn["above_target_wpm"],
                "in_quick_exchange": in_quick_exchange,
            })

    return {
        "passed": not (long_monologues or rapid_fire_turns or acronym_dense_turns),
        "long_monologues": long_monologues,
        "rapid_fire_turns": rapid_fire_turns,
        "acronym_dense_turns": acronym_dense_turns,
    }
