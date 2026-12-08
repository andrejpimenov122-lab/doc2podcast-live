"""Podcast episode chapter and inverted transcript search index.

Builds a JSON-serializable positional inverted index and chapter directory from
Doc2Podcast episode dialogue turns, and executes ranked full-text / phrase /
chapter search returning exact timestamped ``MM:SS`` media jump links.

Uses Python 3.11+ standard library only with zero external dependencies.
"""

from __future__ import annotations

import math
import re
from typing import Any
from urllib.parse import urlsplit

__all__ = [
    "BM25_B",
    "BM25_K1",
    "DEFAULT_SNIPPET_MAX_CHARS",
    "INDEX_SCHEMA_VERSION",
    "build_chapter_index",
    "build_inverted_transcript_index",
    "build_jump_link",
    "format_timestamp_mmss",
    "search_transcript",
    "tokenize_transcript_text",
]

INDEX_SCHEMA_VERSION: str = "1.0"
BM25_K1: float = 1.5
BM25_B: float = 0.75
DEFAULT_SNIPPET_MAX_CHARS: int = 160

_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
_QUOTED_PHRASE_RE = re.compile(r'"([^"]+)"')
_UNSAFE_SCHEMES: frozenset[str] = frozenset({"javascript", "vbscript", "data"})

_START_TIME_KEYS: tuple[str, ...] = (
    "start_sec",
    "startSec",
    "start",
    "start_time",
    "startTime",
)
_END_TIME_KEYS: tuple[str, ...] = (
    "end_sec",
    "endSec",
    "end",
    "end_time",
    "endTime",
)
_HEADING_KEYS: tuple[str, ...] = (
    "source_heading",
    "sourceHeading",
    "chapter",
    "title",
)
_TEXT_KEYS: tuple[str, ...] = (
    "text",
    "transcript",
    "tts_text",
    "ttsText",
)


def _validate_seconds(value: Any, field_name: str = "seconds") -> float:
    """Validate that ``value`` is a finite, non-negative numeric time in seconds."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field_name} must be a finite, non-negative number in seconds")
    seconds = float(value)
    if not math.isfinite(seconds) or seconds < 0.0:
        raise ValueError(f"{field_name} must be a finite, non-negative number in seconds")
    return 0.0 if seconds == 0.0 else seconds


def _extract_turn_time(
    turn: dict[str, Any],
    keys: tuple[str, ...],
    field_name: str,
    default: float,
) -> float:
    """Extract and validate a timestamp from the first populated candidate key."""
    for key in keys:
        if key in turn and turn[key] is not None:
            return _validate_seconds(turn[key], field_name)
    return default


def _normalize_base_url(base_url: str) -> str:
    """Validate and normalize an optional base URL before appending ``#t=MM:SS``."""
    if not isinstance(base_url, str):
        raise TypeError("base_url must be a string")
    cleaned = base_url.strip()
    if not cleaned:
        return ""
    if any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in cleaned):
        raise ValueError("base_url must not contain control characters")
    without_fragment = cleaned.split("#", 1)[0]
    parsed = urlsplit(without_fragment)
    if parsed.scheme and parsed.scheme.lower() in _UNSAFE_SCHEMES:
        raise ValueError(f"Unsupported or unsafe URI scheme in base_url: {parsed.scheme!r}")
    return without_fragment


def format_timestamp_mmss(seconds: float) -> str:
    """Format non-negative seconds as an exact ``MM:SS`` timestamp string.

    Fractional seconds floor to the enclosing whole second so media jump links
    seek to the beginning of the spoken cue rather than clipping its opening
    syllables. Episodes reaching 60 minutes or longer continue using two-field
    ``MM:SS`` formatting (e.g. ``61:05``).
    """
    validated = _validate_seconds(seconds, "seconds")
    total_seconds = int(math.floor(validated + 1e-9))
    minutes, secs = divmod(total_seconds, 60)
    return f"{minutes:02d}:{secs:02d}"


def build_jump_link(seconds: float, base_url: str = "") -> str:
    """Build an exact timestamped ``MM:SS`` media fragment jump link."""
    mmss = format_timestamp_mmss(seconds)
    normalized_base = _normalize_base_url(base_url)
    return f"{normalized_base}#t={mmss}"


def tokenize_transcript_text(text: str) -> list[str]:
    """Tokenize transcript or query text into normalized Unicode word tokens."""
    if not isinstance(text, str):
        raise TypeError("text must be a string")
    return [match.group(0).casefold() for match in _TOKEN_RE.finditer(text)]


def _extract_turn_text(turn: dict[str, Any], pos: int) -> str:
    """Extract and whitespace-normalize spoken transcript text from a turn dict."""
    for key in _TEXT_KEYS:
        if key in turn and turn[key] is not None:
            raw = turn[key]
            if not isinstance(raw, str):
                raise TypeError(f"turn {key} at index {pos} must be a string")
            return " ".join(raw.split())
    return ""


def _extract_turn_heading(turn: dict[str, Any], pos: int) -> str:
    """Extract and whitespace-normalize a section/chapter heading from a turn dict."""
    for key in _HEADING_KEYS:
        if key in turn and turn[key] is not None:
            raw = turn[key]
            if not isinstance(raw, str):
                raise TypeError(f"turn {key} at index {pos} must be a string")
            cleaned = " ".join(raw.split())
            if cleaned:
                return cleaned
    return ""


def _copy_int_list(value: Any) -> list[int]:
    if not isinstance(value, (list, tuple)):
        return []
    out: list[int] = []
    for item in value:
        if isinstance(item, int) and not isinstance(item, bool):
            out.append(item)
    return out


def _copy_str_list(value: Any) -> list[str]:
    if not isinstance(value, (list, tuple)):
        return []
    return [str(item) for item in value if isinstance(item, str) and item]


def _has_contiguous_phrase(
    phrase_tokens: list[str],
    positions_by_term: dict[str, list[int]],
) -> bool:
    """Check whether ``phrase_tokens`` appear at consecutive token positions."""
    if not phrase_tokens:
        return False
    first_positions = positions_by_term.get(phrase_tokens[0])
    if not first_positions:
        return False
    if len(phrase_tokens) == 1:
        return True
    subsequent_sets = [
        set(positions_by_term.get(token, ())) for token in phrase_tokens[1:]
    ]
    if any(not pos_set for pos_set in subsequent_sets):
        return False
    for start_pos in first_positions:
        if all((start_pos + offset) in subsequent_sets[offset - 1] for offset in range(1, len(phrase_tokens))):
            return True
    return False


def _build_snippet(
    text: str,
    matched_terms: list[str],
    max_chars: int = DEFAULT_SNIPPET_MAX_CHARS,
) -> str:
    """Extract a word-aligned transcript excerpt centered around the first match."""
    cleaned = " ".join(text.split())
    if not cleaned or len(cleaned) <= max_chars:
        return cleaned

    term_set = set(matched_terms)
    anchor_start = 0
    for match in _TOKEN_RE.finditer(cleaned):
        if match.group(0).casefold() in term_set:
            anchor_start = match.start()
            break

    half_window = max(20, max_chars // 2)
    win_start = max(0, anchor_start - half_window)
    win_end = min(len(cleaned), win_start + max_chars)
    if win_end - win_start < max_chars:
        win_start = max(0, win_end - max_chars)

    if win_start > 0:
        next_space = cleaned.find(" ", win_start)
        if 0 <= next_space < anchor_start:
            win_start = next_space + 1

    if win_end < len(cleaned):
        prev_space = cleaned.rfind(" ", anchor_start, win_end)
        if prev_space > win_start:
            win_end = prev_space

    excerpt = cleaned[win_start:win_end].strip()
    prefix = "..." if win_start > 0 else ""
    suffix = "..." if win_end < len(cleaned) else ""
    return f"{prefix}{excerpt}{suffix}"


def build_chapter_index(
    turns: list[dict[str, Any]],
    *,
    base_url: str = "",
) -> list[dict[str, Any]]:
    """Extract episode chapters with ``MM:SS`` timestamps and jump links."""
    return build_inverted_transcript_index(turns, base_url=base_url)["chapters"]


def build_inverted_transcript_index(
    turns: list[dict[str, Any]],
    *,
    base_url: str = "",
) -> dict[str, Any]:
    """Build a positional inverted transcript and chapter index from episode turns.

    Args:
        turns: List of dialogue turn dictionaries (e.g. serialized
            ``DialogueTurn`` objects from ``doc2podcast.py``). Supports
            ``start_sec``/``end_sec`` (or ``start``/``end``), ``text``,
            ``speaker``, ``role``, and ``source_heading``/``chapter``/``title``.
        base_url: Optional audio/page URL prefix prepended before ``#t=MM:SS``.

    Returns:
        JSON-serializable dictionary containing episode ``chapters``, normalized
        ``turns``, ``inverted_index`` postings, ``chapter_inverted_index``
        postings, ``doc_freq``, and corpus token statistics.
    """
    if not isinstance(turns, list):
        raise TypeError("turns must be a list of dicts")
    normalized_base = _normalize_base_url(base_url)

    chapters: list[dict[str, Any]] = []
    normalized_turns: list[dict[str, Any]] = []
    inverted_index: dict[str, list[dict[str, Any]]] = {}
    chapter_inverted_index: dict[str, list[dict[str, Any]]] = {}

    active_chapter_idx: int | None = None
    active_chapter_title: str = ""
    total_tokens = 0
    indexed_turn_count = 0

    for pos, turn in enumerate(turns):
        if not isinstance(turn, dict):
            raise TypeError(f"turn at index {pos} must be a dict")

        start_sec = _extract_turn_time(turn, _START_TIME_KEYS, "start_sec", 0.0)
        end_sec = _extract_turn_time(turn, _END_TIME_KEYS, "end_sec", start_sec)
        if end_sec < start_sec:
            raise ValueError(
                f"end_sec ({end_sec}) must not precede start_sec ({start_sec}) at turn index {pos}"
            )

        text = _extract_turn_text(turn, pos)
        heading = _extract_turn_heading(turn, pos)
        speaker = " ".join(str(turn.get("speaker") or "").split())
        role = " ".join(str(turn.get("role") or "").split())
        turn_id = turn.get("index", pos)

        timestamp = format_timestamp_mmss(start_sec)
        end_timestamp = format_timestamp_mmss(end_sec)
        jump_link = build_jump_link(start_sec, normalized_base)
        markdown_jump_link = f"[{timestamp}]({jump_link})"

        is_chapter_start = False
        if heading and heading != active_chapter_title:
            active_chapter_idx = len(chapters)
            active_chapter_title = heading
            is_chapter_start = True
            chapters.append(
                {
                    "chapter_index": active_chapter_idx,
                    "title": heading,
                    "start_sec": start_sec,
                    "end_sec": end_sec,
                    "timestamp": timestamp,
                    "jump_link": jump_link,
                    "markdown_jump_link": markdown_jump_link,
                    "start_turn_position": pos,
                    "turn_positions": [pos],
                }
            )
        elif active_chapter_idx is not None:
            chapters[active_chapter_idx]["turn_positions"].append(pos)
            if end_sec > chapters[active_chapter_idx]["end_sec"]:
                chapters[active_chapter_idx]["end_sec"] = end_sec

        tokens = tokenize_transcript_text(text)
        positions_by_term: dict[str, list[int]] = {}
        for tok_pos, token in enumerate(tokens):
            positions_by_term.setdefault(token, []).append(tok_pos)

        if tokens:
            indexed_turn_count += 1
            total_tokens += len(tokens)
            for term, positions in positions_by_term.items():
                inverted_index.setdefault(term, []).append(
                    {
                        "turn_position": pos,
                        "turn_index": turn_id,
                        "tf": len(positions),
                        "positions": positions,
                        "start_sec": start_sec,
                        "timestamp": timestamp,
                        "jump_link": jump_link,
                    }
                )

        source_lines = _copy_int_list(
            turn.get("source_lines", turn.get("sourceLines"))
        )
        source_refs = _copy_str_list(
            turn.get("source_refs", turn.get("sourceRefs"))
        )

        normalized_turns.append(
            {
                "turn_position": pos,
                "turn_index": turn_id,
                "speaker": speaker,
                "role": role,
                "text": text,
                "chapter": active_chapter_title,
                "chapter_index": active_chapter_idx,
                "is_chapter_start": is_chapter_start,
                "start_sec": start_sec,
                "end_sec": end_sec,
                "timestamp": timestamp,
                "end_timestamp": end_timestamp,
                "jump_link": jump_link,
                "markdown_jump_link": markdown_jump_link,
                "token_count": len(tokens),
                "tokens": tokens,
                "source_lines": source_lines,
                "source_refs": source_refs,
            }
        )

    for chapter in chapters:
        chapter["end_timestamp"] = format_timestamp_mmss(chapter["end_sec"])
        ch_tokens = tokenize_transcript_text(chapter["title"])
        chapter["tokens"] = ch_tokens
        ch_positions_by_term: dict[str, list[int]] = {}
        for tok_pos, token in enumerate(ch_tokens):
            ch_positions_by_term.setdefault(token, []).append(tok_pos)
        for term, ch_positions in ch_positions_by_term.items():
            chapter_inverted_index.setdefault(term, []).append(
                {
                    "chapter_index": chapter["chapter_index"],
                    "start_turn_position": chapter["start_turn_position"],
                    "tf": len(ch_positions),
                    "positions": ch_positions,
                    "start_sec": chapter["start_sec"],
                    "timestamp": chapter["timestamp"],
                    "jump_link": chapter["jump_link"],
                }
            )

    doc_freq = {term: len(postings) for term, postings in inverted_index.items()}
    avg_turn_tokens = (
        round(total_tokens / indexed_turn_count, 6) if indexed_turn_count > 0 else 0.0
    )

    return {
        "version": INDEX_SCHEMA_VERSION,
        "base_url": normalized_base,
        "turn_count": len(normalized_turns),
        "indexed_turn_count": indexed_turn_count,
        "chapter_count": len(chapters),
        "vocabulary_size": len(inverted_index),
        "total_tokens": total_tokens,
        "avg_turn_tokens": avg_turn_tokens,
        "chapters": chapters,
        "turns": normalized_turns,
        "inverted_index": inverted_index,
        "chapter_inverted_index": chapter_inverted_index,
        "doc_freq": doc_freq,
    }


def _parse_query(query: str) -> tuple[list[str], list[list[str]]]:
    """Extract ordered query tokens and any explicitly double-quoted phrases."""
    quoted_phrases: list[list[str]] = []
    for raw_phrase in _QUOTED_PHRASE_RE.findall(query):
        p_tokens = tokenize_transcript_text(raw_phrase)
        if p_tokens:
            quoted_phrases.append(p_tokens)
    all_tokens = tokenize_transcript_text(query)
    return all_tokens, quoted_phrases


def _dedupe_preserving_order(items: list[str]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            ordered.append(item)
    return ordered


def search_transcript(
    index: dict[str, Any],
    query: str,
    *,
    base_url: str | None = None,
    limit: int | None = None,
    speaker: str | None = None,
    chapter: str | None = None,
    match_mode: str = "all",
    include_chapters: bool = True,
) -> list[dict[str, Any]]:
    """Search an inverted transcript index and return ranked ``MM:SS`` jump links.

    Args:
        index: Index dictionary produced by :func:`build_inverted_transcript_index`.
        query: Search query string. Multi-word queries require all terms by
            default (``match_mode='all'``), boost contiguous phrase matches,
            and enforce exact adjacency for ``"double quoted"`` phrases.
        base_url: Optional URL prefix override for generated ``jump_link`` fields.
        limit: Optional maximum number of ranked hits to return.
        speaker: Optional case-insensitive speaker filter (exact normalized match).
        chapter: Optional case-insensitive chapter substring/title filter.
        match_mode: ``'all'`` (conjunctive AND, default) or ``'any'`` (disjunctive OR).
        include_chapters: Whether chapter headings participate in search matching.

    Returns:
        Ranked list of result dictionaries, each carrying ``timestamp`` (``MM:SS``),
        ``jump_link`` (``#t=MM:SS`` or ``{base_url}#t=MM:SS``),
        ``markdown_jump_link``, chapter metadata, snippet, matched terms, and score.
    """
    if not isinstance(index, dict):
        raise TypeError("index must be a dict")
    turns = index.get("turns")
    inverted_index = index.get("inverted_index")
    if not isinstance(turns, list) or not isinstance(inverted_index, dict):
        raise ValueError(
            "index must contain 'turns' (list) and 'inverted_index' (dict)"
        )
    if not isinstance(query, str):
        raise TypeError("query must be a string")
    if match_mode not in ("all", "any"):
        raise ValueError("match_mode must be 'all' or 'any'")
    if limit is not None:
        if isinstance(limit, bool) or not isinstance(limit, int):
            raise TypeError("limit must be an integer or None")
        if limit < 0:
            raise ValueError("limit must be non-negative")
        if limit == 0:
            return []

    effective_base = (
        _normalize_base_url(base_url)
        if base_url is not None
        else _normalize_base_url(str(index.get("base_url", "") or ""))
    )

    speaker_filter = " ".join(speaker.split()).casefold() if isinstance(speaker, str) and speaker.strip() else None
    if speaker is not None and not isinstance(speaker, str):
        raise TypeError("speaker must be a string or None")
    chapter_filter = " ".join(chapter.split()).casefold() if isinstance(chapter, str) and chapter.strip() else None
    if chapter is not None and not isinstance(chapter, str):
        raise TypeError("chapter must be a string or None")

    query_tokens, quoted_phrases = _parse_query(query)
    if not query_tokens or not turns:
        return []

    unique_terms = _dedupe_preserving_order(query_tokens)
    chapters: list[dict[str, Any]] = (
        index.get("chapters") if isinstance(index.get("chapters"), list) else []
    )
    chapter_inv: dict[str, list[dict[str, Any]]] = (
        index.get("chapter_inverted_index")
        if isinstance(index.get("chapter_inverted_index"), dict)
        else {}
    )

    # Gather per-turn postings from the transcript inverted index.
    # turn_pos -> {term: positions_list}
    turn_text_matches: dict[int, dict[str, list[int]]] = {}
    for term in unique_terms:
        for posting in inverted_index.get(term, ()):
            t_pos = int(posting["turn_position"])
            if 0 <= t_pos < len(turns):
                turn_text_matches.setdefault(t_pos, {})[term] = list(
                    posting.get("positions", ())
                )

    # Gather per-chapter postings for chapter heading lookups and boosts.
    # chapter_idx -> {term: positions_list}
    chapter_title_matches: dict[int, dict[str, list[int]]] = {}
    if include_chapters:
        for term in unique_terms:
            for ch_posting in chapter_inv.get(term, ()):
                c_idx = int(ch_posting["chapter_index"])
                if 0 <= c_idx < len(chapters):
                    chapter_title_matches.setdefault(c_idx, {})[term] = list(
                        ch_posting.get("positions", ())
                    )

    candidate_positions: set[int] = set(turn_text_matches.keys())
    if include_chapters:
        for c_idx in chapter_title_matches:
            start_pos = chapters[c_idx].get("start_turn_position")
            if isinstance(start_pos, int) and 0 <= start_pos < len(turns):
                candidate_positions.add(start_pos)

    if not candidate_positions:
        return []

    corpus_docs = max(
        1,
        int(index.get("indexed_turn_count") or sum(1 for t in turns if t.get("token_count", 0) > 0) or 1),
    )
    avg_dl = float(index.get("avg_turn_tokens") or 0.0)
    if avg_dl <= 0.0:
        total_tok = sum(int(t.get("token_count", 0)) for t in turns)
        avg_dl = max(1.0, total_tok / corpus_docs)

    idf_by_term: dict[str, float] = {}
    for term in unique_terms:
        df = len(inverted_index.get(term, ()))
        idf_by_term[term] = math.log(1.0 + (corpus_docs - df + 0.5) / (df + 0.5))

    results: list[dict[str, Any]] = []
    required_count = len(unique_terms) if match_mode == "all" else 1

    for t_pos in candidate_positions:
        turn_rec = turns[t_pos]
        if speaker_filter is not None and str(turn_rec.get("speaker", "")).casefold() != speaker_filter:
            continue
        turn_chapter_title = str(turn_rec.get("chapter", "") or "")
        if chapter_filter is not None and chapter_filter not in turn_chapter_title.casefold():
            continue

        text_term_pos = turn_text_matches.get(t_pos, {})
        c_idx = turn_rec.get("chapter_index")
        ch_term_pos = (
            chapter_title_matches.get(c_idx, {})
            if include_chapters and isinstance(c_idx, int)
            else {}
        )
        is_chapter_start = bool(turn_rec.get("is_chapter_start", False))

        # Determine matched terms according to transcript + chapter boundary rules:
        # - Any term in spoken text always counts.
        # - Chapter title terms count if the turn already has >=1 spoken text match
        #   OR if this turn is the opening turn of that chapter.
        allow_chapter_terms = include_chapters and (bool(text_term_pos) or is_chapter_start)
        combined_terms = [
            term
            for term in unique_terms
            if term in text_term_pos or (allow_chapter_terms and term in ch_term_pos)
        ]
        if len(combined_terms) < required_count:
            continue

        # Enforce explicit double-quoted phrases when present.
        if quoted_phrases:
            phrases_satisfied = True
            for q_phrase in quoted_phrases:
                in_text = _has_contiguous_phrase(q_phrase, text_term_pos)
                in_ch = allow_chapter_terms and _has_contiguous_phrase(q_phrase, ch_term_pos)
                if not (in_text or in_ch):
                    phrases_satisfied = False
                    break
            if not phrases_satisfied:
                continue

        exact_text_phrase = _has_contiguous_phrase(query_tokens, text_term_pos)
        exact_chapter_phrase = allow_chapter_terms and _has_contiguous_phrase(
            query_tokens, ch_term_pos
        )
        exact_phrase = exact_text_phrase or exact_chapter_phrase

        # Compute deterministic BM25 + structural relevance score.
        doc_len = max(1, int(turn_rec.get("token_count", 0)))
        bm25_score = 0.0
        for term in unique_terms:
            tf = len(text_term_pos.get(term, ()))
            if tf > 0:
                idf = idf_by_term[term]
                denom = tf + BM25_K1 * (1.0 - BM25_B + BM25_B * (doc_len / avg_dl))
                bm25_score += idf * ((tf * (BM25_K1 + 1.0)) / denom)

        chapter_bonus = 0.0
        if allow_chapter_terms and ch_term_pos:
            matched_ch_count = sum(1 for term in unique_terms if term in ch_term_pos)
            if text_term_pos:
                chapter_bonus = 0.35 * matched_ch_count
            else:
                # Chapter-heading-only hit on the chapter's opening turn.
                chapter_bonus = 0.5 * matched_ch_count

        phrase_bonus = 0.0
        if len(query_tokens) > 1:
            if exact_text_phrase:
                phrase_bonus = 2.0
            elif exact_chapter_phrase:
                phrase_bonus = 0.75
        elif exact_text_phrase:
            phrase_bonus = 0.5

        total_score = round(bm25_score + phrase_bonus + chapter_bonus, 6)

        start_sec = float(turn_rec.get("start_sec", 0.0))
        end_sec = float(turn_rec.get("end_sec", start_sec))
        timestamp = format_timestamp_mmss(start_sec)
        end_timestamp = format_timestamp_mmss(end_sec)
        jump_link = build_jump_link(start_sec, effective_base)
        markdown_jump_link = f"[{timestamp}]({jump_link})"

        chapter_jump_link: str | None = None
        if isinstance(c_idx, int) and 0 <= c_idx < len(chapters):
            ch_start_sec = float(chapters[c_idx].get("start_sec", 0.0))
            chapter_jump_link = build_jump_link(ch_start_sec, effective_base)

        match_positions = sorted(
            {pos for term in unique_terms for pos in text_term_pos.get(term, ())}
        )
        full_text = str(turn_rec.get("text", "") or "")
        snippet_source = full_text if full_text else turn_chapter_title
        snippet = _build_snippet(snippet_source, combined_terms)
        match_source = (
            "transcript+chapter"
            if (text_term_pos and allow_chapter_terms and ch_term_pos)
            else ("transcript" if text_term_pos else "chapter")
        )

        results.append(
            {
                "turn_index": turn_rec.get("turn_index", t_pos),
                "turn_position": t_pos,
                "speaker": str(turn_rec.get("speaker", "") or ""),
                "role": str(turn_rec.get("role", "") or ""),
                "chapter": turn_chapter_title,
                "chapter_index": c_idx if isinstance(c_idx, int) else None,
                "chapter_jump_link": chapter_jump_link,
                "start_sec": start_sec,
                "end_sec": end_sec,
                "timestamp": timestamp,
                "end_timestamp": end_timestamp,
                "jump_link": jump_link,
                "markdown_jump_link": markdown_jump_link,
                "text": full_text,
                "snippet": snippet,
                "matched_terms": combined_terms,
                "match_positions": match_positions,
                "match_source": match_source,
                "exact_phrase": exact_phrase,
                "score": total_score,
                "source_lines": list(turn_rec.get("source_lines", ())),
                "source_refs": list(turn_rec.get("source_refs", ())),
            }
        )

    results.sort(
        key=lambda hit: (-hit["score"], hit["start_sec"], hit["turn_position"])
    )
    if limit is not None:
        return results[:limit]
    return results
