#!/usr/bin/env python3
"""Doc2Podcast Live v0.2.0 — Zero-dependency Markdown-to-2-Host Podcast CLI & Library.

Parses Markdown headings, prose, and bullet/numbered lists into a source-linked
two-host technical briefing (Alex: Release Narrator, Sam: Skeptical Reviewer),
computes exact ElevenLabs Multilingual v2 character counts and credit estimates,
exports WebVTT (.vtt) subtitles and a structured JSON (.json) dialogue manifest,
and optionally synthesizes MP3 audio via ElevenLabs when ELEVENLABS_API_KEY is set.
"""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

__version__ = "0.2.0"

ELEVENLABS_MODEL_ID = "eleven_multilingual_v2"
ELEVENLABS_API_BASE = "https://api.elevenlabs.io/v1/text-to-speech"
MAX_INPUT_CHARS = 200_000
DEFAULT_WPM = 155
INTER_TURN_PAUSE_SEC = 0.35

DEFAULT_VOICES: dict[str, str] = {
    "Alex": "21m00Tcm4TlvDq8ikWAM",
    "Sam": "AZnzlk1XvdvUeBnXmlld",
}

HOST_ROLES: dict[str, str] = {
    "Alex": "Release Narrator",
    "Sam": "Skeptical Reviewer",
}

DEFAULT_GLOSSARY: dict[str, str] = {
    "RFC": "R F C",
    "API": "A P I",
    "CLI": "C L I",
    "SDK": "S D K",
    "WebVTT": "Web V T T",
    "TTS": "T T S",
    "SSRF": "S S R F",
    "JSON": "Jason",
    "PR": "pull request",
    "PRs": "pull requests",
}

_REF_RE = re.compile(
    r"\b(?:v\d+\.\d+(?:\.\d+)?(?:-[A-Za-z0-9.]+)?|PR\s*#\d+|RFC[- ]\d+)\b|#[0-9]+\b"
)
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
_BULLET_RE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(.+?)\s*$")
_INLINE_CODE_RE = re.compile(r"`([^`]+)`")
_MD_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]+\)")
_MD_EMPHASIS_RE = re.compile(r"(\*\*|__|\*|_)([^\s*_].*?[^\s*_]|[^\s*_])\1")


@dataclass
class MarkdownSection:
    level: int
    heading: str
    start_line: int
    end_line: int
    paragraphs: list[str] = field(default_factory=list)
    bullets: list[str] = field(default_factory=list)
    code_blocks: int = 0
    refs: list[str] = field(default_factory=list)


@dataclass
class DialogueTurn:
    index: int
    speaker: str
    role: str
    voice_id: str
    text: str
    tts_text: str
    char_count: int
    source_heading: str
    source_lines: list[int]
    source_refs: list[str]
    start_sec: float
    end_sec: float
    glossary_applied: list[str] = field(default_factory=list)


@dataclass
class DialogueManifest:
    version: str
    title: str
    model_id: str
    source_sha256: str
    timing_basis: str
    voices: dict[str, str]
    glossary: dict[str, str]
    turns: list[DialogueTurn]
    stats: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "title": self.title,
            "model_id": self.model_id,
            "source_sha256": self.source_sha256,
            "timing_basis": self.timing_basis,
            "voices": dict(self.voices),
            "glossary": dict(self.glossary),
            "stats": dict(self.stats),
            "turns": [dataclasses.asdict(t) for t in self.turns],
        }


def _clean_markdown_inline(text: str) -> str:
    text = _MD_LINK_RE.sub(r"\1", text)
    text = _INLINE_CODE_RE.sub(r"\1", text)
    text = _MD_EMPHASIS_RE.sub(r"\2", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _extract_refs(text: str) -> list[str]:
    seen: list[str] = []
    for match in _REF_RE.findall(text):
        cleaned = re.sub(r"\s+", " ", match.strip())
        if cleaned not in seen:
            seen.append(cleaned)
    return seen


def parse_markdown_sections(markdown_text: str) -> list[MarkdownSection]:
    """Parse Markdown into structured sections with headings, paragraphs, and bullets."""
    if not isinstance(markdown_text, str):
        raise TypeError("markdown_text must be a string")
    if len(markdown_text) > MAX_INPUT_CHARS:
        raise ValueError(
            f"Input exceeds MAX_INPUT_CHARS ({len(markdown_text)} > {MAX_INPUT_CHARS})"
        )

    lines = markdown_text.splitlines()
    sections: list[MarkdownSection] = []
    current: MarkdownSection | None = None
    para_buf: list[str] = []
    in_fence = False

    def flush_para() -> None:
        nonlocal para_buf
        if para_buf and current is not None:
            joined = _clean_markdown_inline(" ".join(para_buf))
            if joined:
                current.paragraphs.append(joined)
                for ref in _extract_refs(joined):
                    if ref not in current.refs:
                        current.refs.append(ref)
        para_buf = []

    def ensure_section(line_no: int) -> MarkdownSection:
        nonlocal current
        if current is None:
            current = MarkdownSection(
                level=1,
                heading="Overview",
                start_line=line_no,
                end_line=line_no,
            )
            sections.append(current)
        return current

    for idx, raw_line in enumerate(lines, start=1):
        stripped = raw_line.strip()

        if stripped.startswith("```") or stripped.startswith("~~~"):
            flush_para()
            sec = ensure_section(idx)
            if not in_fence:
                sec.code_blocks += 1
            in_fence = not in_fence
            sec.end_line = idx
            continue

        if in_fence:
            if current is not None:
                current.end_line = idx
            continue

        heading_match = _HEADING_RE.match(stripped)
        if heading_match:
            flush_para()
            level = len(heading_match.group(1))
            title = _clean_markdown_inline(heading_match.group(2))
            current = MarkdownSection(
                level=level,
                heading=title or "Untitled Section",
                start_line=idx,
                end_line=idx,
                refs=_extract_refs(title),
            )
            sections.append(current)
            continue

        if not stripped:
            flush_para()
            if current is not None:
                current.end_line = idx
            continue

        bullet_match = _BULLET_RE.match(raw_line)
        if bullet_match:
            flush_para()
            sec = ensure_section(idx)
            item = _clean_markdown_inline(bullet_match.group(1))
            if item:
                sec.bullets.append(item)
                for ref in _extract_refs(item):
                    if ref not in sec.refs:
                        sec.refs.append(ref)
            sec.end_line = idx
            continue

        # Blockquote / horizontal rule handling
        if re.match(r"^[-*_]{3,}$", stripped):
            flush_para()
            continue

        content_line = re.sub(r"^>\s*", "", stripped)
        sec = ensure_section(idx)
        para_buf.append(content_line)
        sec.end_line = idx

    flush_para()

    # Drop completely empty placeholder sections unless it's the only title section
    non_empty = [
        s for s in sections
        if s.paragraphs or s.bullets or s.code_blocks or s.level == 1
    ]
    return non_empty


def apply_glossary(
    text: str,
    glossary: dict[str, str] | None = None,
) -> tuple[str, list[str]]:
    """Replace technical acronyms/tokens using whole-token boundaries for TTS clarity."""
    active = DEFAULT_GLOSSARY if glossary is None else glossary
    if not active:
        return text, []

    applied: list[str] = []
    out = text
    # Sort longest keys first so plural/compound keys match before shorter prefixes
    for term in sorted(active.keys(), key=len, reverse=True):
        replacement = active[term]
        pattern = re.compile(rf"(?<![A-Za-z0-9_]){re.escape(term)}(?![A-Za-z0-9_])")
        if pattern.search(out):
            out = pattern.sub(replacement, out)
            applied.append(term)
    return out, applied


def _estimate_turn_duration(text: str, wpm: int = DEFAULT_WPM) -> float:
    words = max(1, len(text.split()))
    return round(max(1.5, (words / max(60, wpm)) * 60.0), 2)


def _format_bullet_summary(bullets: list[str], limit: int = 3) -> str:
    chosen = [b.rstrip(".") for b in bullets[:limit]]
    if not chosen:
        return ""
    if len(chosen) == 1:
        return chosen[0] + "."
    if len(chosen) == 2:
        return f"{chosen[0]}, and {chosen[1]}."
    return f"{'; '.join(chosen[:-1])}; and {chosen[-1]}."


def _classify_reviewer_prompt(section: MarkdownSection) -> str:
    lower_heading = section.heading.lower()
    joined = " ".join(section.paragraphs + section.bullets).lower()
    if "break" in lower_heading or "breaking" in joined or "deprecated" in joined:
        return "Let's check the breaking impact here"
    if "migrat" in lower_heading or "upgrade" in joined or "migration" in joined:
        return "From an upgrade standpoint, here is what teams need to change"
    if "question" in lower_heading or "open" in lower_heading or "?" in joined:
        return "There is still an open decision to flag"
    if "security" in lower_heading or "auth" in joined or "ssrf" in joined:
        return "On the security boundary side"
    return "Looking closely at the implementation details"


def compute_usage_stats(
    turns: list[DialogueTurn],
    model_id: str = ELEVENLABS_MODEL_ID,
) -> dict[str, Any]:
    """Compute exact TTS character counts and ElevenLabs Multilingual v2 credit estimates."""
    total_chars = sum(t.char_count for t in turns)
    per_speaker: dict[str, int] = {}
    for turn in turns:
        per_speaker[turn.speaker] = per_speaker.get(turn.speaker, 0) + turn.char_count

    total_duration_sec = round(turns[-1].end_sec, 2) if turns else 0.0
    # ElevenLabs Multilingual v2 consumes 1 credit per character.
    credits_per_char = 1 if model_id == "eleven_multilingual_v2" else 0.5
    estimated_credits = int(round(total_chars * credits_per_char))

    return {
        "turn_count": len(turns),
        "total_characters": total_chars,
        "per_speaker_characters": per_speaker,
        "model_id": model_id,
        "credits_per_character": credits_per_char,
        "estimated_elevenlabs_credits": estimated_credits,
        "estimated_duration_sec": total_duration_sec,
    }


def generate_dialogue(
    markdown_text: str,
    *,
    voices: dict[str, str] | None = None,
    glossary: dict[str, str] | None = None,
    wpm: int = DEFAULT_WPM,
    max_turns: int | None = None,
    model_id: str = ELEVENLABS_MODEL_ID,
) -> DialogueManifest:
    """Convert Markdown text into a structured, source-linked 2-host dialogue manifest."""
    if not markdown_text or not markdown_text.strip():
        raise ValueError("Input Markdown text is empty.")

    active_voices = {**DEFAULT_VOICES, **(voices or {})}
    active_glossary = dict(DEFAULT_GLOSSARY) if glossary is None else dict(glossary)
    sections = parse_markdown_sections(markdown_text)
    if not sections:
        raise ValueError("No readable Markdown sections found in input.")

    doc_title = sections[0].heading if sections else "Technical Briefing"
    source_sha256 = hashlib.sha256(markdown_text.encode("utf-8")).hexdigest()

    raw_turns: list[dict[str, Any]] = []

    def add_raw(speaker: str, text: str, section: MarkdownSection) -> None:
        cleaned = re.sub(r"\s+", " ", text).strip()
        if not cleaned:
            return
        raw_turns.append(
            {
                "speaker": speaker,
                "text": cleaned,
                "source_heading": section.heading,
                "source_lines": [section.start_line, section.end_line],
                "source_refs": list(section.refs),
            }
        )

    # Opening turn
    first = sections[0]
    if first.paragraphs:
        intro_detail = first.paragraphs[0]
    elif first.bullets:
        intro_detail = _format_bullet_summary(first.bullets, limit=2)
    else:
        intro_detail = f"covering {len(sections)} section(s) of technical notes."
    add_raw(
        "Alex",
        f"Welcome to Doc2Podcast Live. Today we are reviewing {doc_title}. {intro_detail}",
        first,
    )

    # If the first section also had bullets (beyond intro paragraph), let Sam unpack them
    if first.paragraphs and first.bullets:
        lead = _classify_reviewer_prompt(first)
        add_raw(
            "Sam",
            f"{lead}: {_format_bullet_summary(first.bullets)}",
            first,
        )
    elif len(first.paragraphs) > 1:
        add_raw("Sam", first.paragraphs[1], first)

    # Subsequent sections
    speaker_toggle = "Sam" if raw_turns[-1]["speaker"] == "Alex" else "Alex"
    for sec in sections[1:]:
        has_para = bool(sec.paragraphs)
        has_bullets = bool(sec.bullets)

        if has_para and has_bullets:
            add_raw(
                "Alex",
                f"Moving to {sec.heading}: {' '.join(sec.paragraphs[:2])}",
                sec,
            )
            lead = _classify_reviewer_prompt(sec)
            add_raw(
                "Sam",
                f"{lead} in {sec.heading}: {_format_bullet_summary(sec.bullets)}",
                sec,
            )
            speaker_toggle = "Alex"
        elif has_bullets:
            if speaker_toggle == "Alex":
                add_raw(
                    "Alex",
                    f"Under {sec.heading}, key points include: {_format_bullet_summary(sec.bullets)}",
                    sec,
                )
                if len(sec.bullets) > 3:
                    add_raw(
                        "Sam",
                        f"Also worth noting in {sec.heading}: {_format_bullet_summary(sec.bullets[3:], limit=3)}",
                        sec,
                    )
                    speaker_toggle = "Alex"
                else:
                    speaker_toggle = "Sam"
            else:
                lead = _classify_reviewer_prompt(sec)
                add_raw(
                    "Sam",
                    f"{lead} for {sec.heading}: {_format_bullet_summary(sec.bullets)}",
                    sec,
                )
                speaker_toggle = "Alex"
        elif has_para:
            if speaker_toggle == "Alex":
                add_raw("Alex", f"In {sec.heading}, {' '.join(sec.paragraphs[:2])}", sec)
                speaker_toggle = "Sam"
            else:
                lead = _classify_reviewer_prompt(sec)
                add_raw("Sam", f"{lead} under {sec.heading}: {' '.join(sec.paragraphs[:2])}", sec)
                speaker_toggle = "Alex"
        elif sec.code_blocks:
            add_raw(
                speaker_toggle,
                f"Section {sec.heading} includes {sec.code_blocks} code example(s) for reference.",
                sec,
            )
            speaker_toggle = "Sam" if speaker_toggle == "Alex" else "Alex"

    # Ensure at least 2 turns for a true 2-host dialogue
    if len(raw_turns) == 1:
        add_raw(
            "Sam",
            f"That wraps up the core summary for {doc_title}. Review the source lines before shipping or synthesizing audio.",
            first,
        )
    else:
        closing_speaker = "Sam" if raw_turns[-1]["speaker"] == "Alex" else "Alex"
        last_sec = sections[-1]
        all_refs: list[str] = []
        for s in sections:
            for r in s.refs:
                if r not in all_refs:
                    all_refs.append(r)
        ref_note = (
            f" Key tracked identifiers: {', '.join(all_refs[:5])}."
            if all_refs
            else ""
        )
        add_raw(
            closing_speaker,
            f"That concludes our walkthrough of {doc_title}.{ref_note}",
            last_sec,
        )

    if max_turns is not None and max_turns > 0:
        raw_turns = raw_turns[:max_turns]

    turns: list[DialogueTurn] = []
    cursor = 0.0
    for idx, item in enumerate(raw_turns, start=1):
        tts_text, applied = apply_glossary(item["text"], active_glossary)
        duration = _estimate_turn_duration(item["text"], wpm=wpm)
        start_sec = round(cursor, 2)
        end_sec = round(cursor + duration, 2)
        cursor = end_sec + INTER_TURN_PAUSE_SEC
        speaker = item["speaker"]
        turns.append(
            DialogueTurn(
                index=idx,
                speaker=speaker,
                role=HOST_ROLES.get(speaker, "Host"),
                voice_id=active_voices.get(speaker, DEFAULT_VOICES["Alex"]),
                text=item["text"],
                tts_text=tts_text,
                char_count=len(tts_text),
                source_heading=item["source_heading"],
                source_lines=item["source_lines"],
                source_refs=item["source_refs"],
                start_sec=start_sec,
                end_sec=end_sec,
                glossary_applied=applied,
            )
        )

    stats = compute_usage_stats(turns, model_id=model_id)
    return DialogueManifest(
        version=__version__,
        title=doc_title,
        model_id=model_id,
        source_sha256=source_sha256,
        timing_basis="estimated_wpm",
        voices=active_voices,
        glossary=active_glossary,
        turns=turns,
        stats=stats,
    )


def _format_vtt_timestamp(seconds: float) -> str:
    total_ms = max(0, int(round(seconds * 1000)))
    hours, rem = divmod(total_ms, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}.{ms:03d}"


def export_vtt(manifest: DialogueManifest) -> str:
    """Export speaker-labelled WebVTT (.vtt) subtitles from a DialogueManifest."""
    lines = ["WEBVTT", f"Kind: captions", f"Language: en", ""]
    for turn in manifest.turns:
        start_ts = _format_vtt_timestamp(turn.start_sec)
        end_ts = _format_vtt_timestamp(turn.end_sec)
        safe_text = turn.text.replace("-->", "->").replace("\n", " ").strip()
        lines.append(str(turn.index))
        lines.append(f"{start_ts} --> {end_ts}")
        lines.append(f"<v {turn.speaker}>{safe_text}</v>")
        lines.append("")
    return "\n".join(lines)


def export_json(manifest: DialogueManifest, indent: int = 2) -> str:
    """Export the full DialogueManifest as formatted JSON."""
    return json.dumps(manifest.to_dict(), indent=indent, ensure_ascii=False) + "\n"


def synthesize_turn_elevenlabs(
    turn: DialogueTurn,
    api_key: str,
    *,
    model_id: str = ELEVENLABS_MODEL_ID,
    timeout: int = 30,
    opener: Callable[..., Any] = urllib.request.urlopen,
) -> bytes:
    """Call ElevenLabs Text-to-Speech API for a single DialogueTurn and return MP3 bytes."""
    url = f"{ELEVENLABS_API_BASE}/{turn.voice_id}"
    payload = json.dumps(
        {
            "text": turn.tts_text,
            "model_id": model_id,
            "voice_settings": {
                "stability": 0.5,
                "similarity_boost": 0.75,
            },
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        method="POST",
        headers={
            "xi-api-key": api_key,
            "Content-Type": "application/json",
            "Accept": "audio/mpeg",
        },
    )
    try:
        with opener(req, timeout=timeout) as resp:
            return resp.read()
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")[:300]
        raise RuntimeError(
            f"ElevenLabs API error HTTP {exc.code} on turn {turn.index}: {body}"
        ) from exc


def synthesize_dialogue(
    manifest: DialogueManifest,
    output_mp3_path: str | Path,
    *,
    api_key: str | None = None,
    cache_dir: str | Path | None = None,
    opener: Callable[..., Any] = urllib.request.urlopen,
) -> dict[str, Any]:
    """Synthesize all dialogue turns via ElevenLabs Multilingual v2 with turn-level caching."""
    key = (api_key or os.environ.get("ELEVENLABS_API_KEY", "")).strip()
    if not key:
        raise RuntimeError(
            "ELEVENLABS_API_KEY is not set; cannot synthesize audio."
        )

    cache_path = Path(cache_dir) if cache_dir else None
    if cache_path:
        cache_path.mkdir(parents=True, exist_ok=True)

    audio_chunks: list[bytes] = []
    turns_synthesized = 0
    turns_cached = 0
    characters_billed = 0

    for turn in manifest.turns:
        cache_key = hashlib.sha256(
            f"{manifest.model_id}:{turn.voice_id}:{turn.tts_text}".encode("utf-8")
        ).hexdigest()
        cached_file = cache_path / f"{cache_key}.mp3" if cache_path else None

        if cached_file and cached_file.exists():
            chunk = cached_file.read_bytes()
            turns_cached += 1
        else:
            chunk = synthesize_turn_elevenlabs(
                turn,
                key,
                model_id=manifest.model_id,
                opener=opener,
            )
            turns_synthesized += 1
            characters_billed += turn.char_count
            if cached_file:
                cached_file.write_bytes(chunk)

        audio_chunks.append(chunk)

    out_path = Path(output_mp3_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(b"".join(audio_chunks))

    return {
        "output_mp3": str(out_path),
        "bytes_written": sum(len(c) for c in audio_chunks),
        "turns_synthesized": turns_synthesized,
        "turns_cached": turns_cached,
        "characters_billed": characters_billed,
        "model_id": manifest.model_id,
    }


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="doc2podcast",
        description="Convert Markdown technical docs/changelogs into a 2-host dialogue, .vtt, .json, and optional ElevenLabs MP3.",
    )
    parser.add_argument("input", help="Path to Markdown file, or '-' to read stdin.")
    parser.add_argument("--out-dir", default="dist", help="Output directory (default: dist).")
    parser.add_argument("--stem", default=None, help="Output filename stem (default: input stem).")
    parser.add_argument("--voice-alex", default=DEFAULT_VOICES["Alex"], help="ElevenLabs voice ID for Alex.")
    parser.add_argument("--voice-sam", default=DEFAULT_VOICES["Sam"], help="ElevenLabs voice ID for Sam.")
    parser.add_argument("--glossary", default=None, help="Path to JSON dictionary of pronunciation overrides.")
    parser.add_argument("--max-turns", type=int, default=None, help="Maximum number of dialogue turns.")
    parser.add_argument("--wpm", type=int, default=DEFAULT_WPM, help="Words per minute for VTT estimation (default: 155).")
    parser.add_argument("--synthesize", action="store_true", help="Require ElevenLabs MP3 synthesis.")
    parser.add_argument("--no-tts", action="store_true", help="Skip ElevenLabs synthesis even if ELEVENLABS_API_KEY is set.")
    parser.add_argument("--cache-dir", default=".cache/doc2podcast", help="Turn audio cache directory.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.input == "-":
        raw_md = sys.stdin.read()
        stem = args.stem or "briefing"
    else:
        in_path = Path(args.input)
        if not in_path.is_file():
            print(f"Error: input file not found: {in_path}", file=sys.stderr)
            return 2
        raw_md = in_path.read_text(encoding="utf-8")
        stem = args.stem or in_path.stem

    glossary: dict[str, str] | None = None
    if args.glossary:
        glossary_path = Path(args.glossary)
        glossary_overrides = json.loads(glossary_path.read_text(encoding="utf-8"))
        glossary = {**DEFAULT_GLOSSARY, **glossary_overrides}

    manifest = generate_dialogue(
        raw_md,
        voices={"Alex": args.voice_alex, "Sam": args.voice_sam},
        glossary=glossary,
        wpm=args.wpm,
        max_turns=args.max_turns,
    )

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    vtt_path = out_dir / f"{stem}.vtt"
    json_path = out_dir / f"{stem}.json"

    vtt_path.write_text(export_vtt(manifest), encoding="utf-8")
    json_path.write_text(export_json(manifest), encoding="utf-8")

    stats = manifest.stats
    print(f"Doc2Podcast v{__version__} — {manifest.title}")
    print(f"Turns: {stats['turn_count']} | Characters: {stats['total_characters']} | Est. ElevenLabs credits (Multilingual v2): {stats['estimated_elevenlabs_credits']}")
    print(f"Exported VTT:  {vtt_path}")
    print(f"Exported JSON: {json_path}")

    env_key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    if not args.no_tts and (args.synthesize or env_key):
        if not env_key:
            print("Error: --synthesize requested but ELEVENLABS_API_KEY is not set.", file=sys.stderr)
            return 1
        mp3_path = out_dir / f"{stem}.mp3"
        tts_result = synthesize_dialogue(
            manifest,
            mp3_path,
            api_key=env_key,
            cache_dir=args.cache_dir,
        )
        print(
            f"Synthesized MP3: {tts_result['output_mp3']} "
            f"(new turns={tts_result['turns_synthesized']}, cached={tts_result['turns_cached']}, chars billed={tts_result['characters_billed']})"
        )
    else:
        print("TTS skipped (set ELEVENLABS_API_KEY to synthesize MP3).")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
