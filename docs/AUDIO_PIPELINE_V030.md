# Doc2Podcast v0.3.0 Audio Pipeline

Doc2Podcast (`doc2podcast.py` + `doc2podcast_ext/`) is a zero-dependency Python 3.11+ pipeline that converts Markdown or arXiv LaTeX technical documents into two-host podcast dialogues, SSML 1.1 scripts, W3C PLS 1.0 pronunciation lexicons, $0 out-of-pocket multi-provider TTS audio (ElevenLabs + Deepgram Aura), and Podcasting 2.0 RSS feeds with subtitles and JSON chapters.

All modules use the Python 3.11+ standard library only (`dependencies = []` in `pyproject.toml`).

---

## Architecture Overview

```mermaid
flowchart LR
    A["Input Document<br/>(Markdown / arXiv LaTeX)"] --> B["arxiv_cleaner.py<br/>clean_latex_for_tts()"]
    B --> C["doc2podcast.py<br/>generate_dialogue()"]
    C --> D["DialogueManifest<br/>(turns, stats, timing)"]

    D --> E["audio_budget_planner.py<br/>plan_episode_tts_allocation()"]
    E -->|Narration| F["doc2podcast.py<br/>synthesize_turn_elevenlabs()"]
    E -->|Dialogue| G["deepgram_aura_client.py<br/>synthesize_turn_aura()"]

    D --> H["ssml_builder.py<br/>dialogue_to_ssml_document()"]
    D --> I["podcast_rss.py<br/>turns_to_srt() / turns_to_json_chapters()"]
    I --> J["podcast_rss.py<br/>build_podcast_rss_xml()"]

    K["pronunciation_lexicon.py<br/>export_w3c_pls_xml()"] --> H
```

---

## 1. Core Dialogue Engine (`doc2podcast.py`)

`doc2podcast.py` (v0.2.0 core) handles Markdown parsing, two-host dialogue generation, WebVTT/JSON export, and ElevenLabs Multilingual v2 synthesis.

### Key Constants & Defaults

| Constant | Value | Purpose |
| :--- | :--- | :--- |
| `ELEVENLABS_MODEL_ID` | `"eleven_multilingual_v2"` | Default ElevenLabs TTS model (1 credit/char) |
| `ELEVENLABS_API_BASE` | `"https://api.elevenlabs.io/v1/text-to-speech"` | ElevenLabs REST endpoint |
| `MAX_INPUT_CHARS` | `200_000` | Input character limit |
| `DEFAULT_WPM` | `155` | Words-per-minute timing basis for VTT/turn durations |
| `INTER_TURN_PAUSE_SEC` | `0.35` | Default pause between turns (350 ms) |
| `DEFAULT_VOICES` | `Alex: 21m00Tcm4TlvDq8ikWAM`, `Sam: AZnzlk1XvdvUeBnXmlld` | Default ElevenLabs voice IDs |
| `HOST_ROLES` | `Alex: Release Narrator`, `Sam: Skeptical Reviewer` | Two-host persona mapping |

### Core Data Models & Functions

- **`MarkdownSection`**: Parsed section (`level`, `heading`, `start_line`, `end_line`, `paragraphs`, `bullets`, `code_blocks`, `refs`).
- **`DialogueTurn`**: Individual turn (`index`, `speaker`, `role`, `voice_id`, `text`, `tts_text`, `char_count`, `source_heading`, `source_lines`, `source_refs`, `start_sec`, `end_sec`, `glossary_applied`).
- **`DialogueManifest`**: Full episode container (`version`, `title`, `model_id`, `source_sha256`, `timing_basis`, `voices`, `glossary`, `turns`, `stats`) with `.to_dict()`.
- **`parse_markdown_sections(markdown_text)`**: Extracts headings, paragraphs, bullet/numbered lists, fenced code block counts, and version/PR/RFC references.
- **`apply_glossary(text, glossary)`**: Rewrites acronyms/terms (e.g., `DEFAULT_GLOSSARY` maps `API -> "A P I"`, `JSON -> "Jason"`, `PR -> "pull request"`) into `tts_text` while keeping display `text` unchanged.
- **`generate_dialogue(markdown_text, *, voices=None, glossary=None, wpm=155, max_turns=None, model_id=ELEVENLABS_MODEL_ID)`**: Produces a `DialogueManifest` with alternating Alex/Sam turns, estimated timestamps, and usage statistics via `compute_usage_stats()`.
- **`export_vtt(manifest)` / `export_json(manifest, indent=2)`**: Exports speaker-tagged WebVTT (`<v Speaker>...`) and JSON manifests.
- **`synthesize_turn_elevenlabs(turn, api_key, *, model_id=..., timeout=30, opener=urllib.request.urlopen)`**: Calls `POST /v1/text-to-speech/{voice_id}` with `stability=0.5`, `similarity_boost=0.75`, returning MP3 bytes. Supports `opener` injection for offline tests.
- **`synthesize_dialogue(manifest, output_mp3_path, *, api_key=None, cache_dir=None, opener=...)`**: Synthesizes all turns with SHA-256 turn-level caching (`{model_id}:{voice_id}:{tts_text}`) and concatenates chunks into `output_mp3_path`.

### CLI Usage

```bash
python3 doc2podcast.py CHANGELOG.md --out-dir dist --wpm 155 --no-tts
# Or synthesize MP3 when ELEVENLABS_API_KEY is set:
python3 doc2podcast.py CHANGELOG.md --out-dir dist --synthesize --cache-dir .cache/doc2podcast
```

---

## 2. LaTeX & Math-to-Speech Cleaner (`doc2podcast_ext/arxiv_cleaner.py`)

Prepares arXiv `.tex` sources for `generate_dialogue()` and TTS engines.

### Public API

- **`clean_latex_for_tts(latex_text: str) -> str`**
  Runs an ordered cleaning pipeline:
  1. Normalizes line endings (`\r\n` / `\r` to `\n`).
  2. Strips unescaped `%` comments while preserving `\%`.
  3. Extracts `\begin{document}...\end{document}` (if present) and recovers `\title{...}`.
  4. Strips non-spoken environments (`figure`, `table`, `tikzpicture`, `algorithm`, `bibliography`, etc.).
  5. Converts structural environments (`abstract`, theorem/lemma/proof environments, `itemize`/`enumerate` items).
  6. Strips `\cite{...}`, `\label{...}`, `\ref{...}`, etc., and converts `\section` / `\subsection` / `\subsubsection` into Markdown headings (`#`, `##`, `###`).
  7. Converts display and inline math regions (`$$...$$`, `\[...\]`, `$...$`, `\( ... \)`, `equation`, `align`, etc.) to spoken English.
  8. Cleans inline prose formatting, LaTeX accents, and whitespace.

- **`latex_math_to_speech(math_expr: str) -> str`**
  Converts standalone LaTeX math expressions into spoken English (e.g., `\frac{a}{b}` → `a over b`, Greek macros, Unicode Greek, superscripts/subscripts, roots, big operators like `\sum`/`\int`, and norm delimiters).

---

## 3. SSML 1.1 Builder (`doc2podcast_ext/ssml_builder.py`)

Generates W3C SSML 1.1 (`xmlns="http://www.w3.org/2001/10/synthesis"`) documents from dialogue turns.

- **`escape_ssml(text: str) -> str`**: Escapes XML metacharacters (`&`, `<`, `>`, `"`, `'`, `\r`) and replaces characters excluded by XML 1.0 with `\uFFFD`.
- **`turn_to_ssml(speaker: str, text: str, rate: str = "medium", pitch: str = "default", pause_ms: int = 350) -> str`**: Wraps a turn in `<voice name="...">`, `<prosody rate="..." pitch="...">`, and appends `<break time="{pause_ms}ms"/>`. Raises `ValueError` if `pause_ms < 0`.
- **`dialogue_to_ssml_document(turns: list[dict], lang: str = "en-US") -> str`**: Serializes a list of turn dicts (supporting optional per-turn `rate`, `pitch`, and `pause_ms` overrides) into a `<speak version="1.1" ...>` document.

---

## 4. W3C PLS 1.0 Pronunciation Lexicon (`doc2podcast_ext/pronunciation_lexicon.py`)

Provides IPA phonetic mappings for technical/AI terms and exports W3C Pronunciation Lexicon Specification (PLS) 1.0 XML (`xmlns="http://www.w3.org/2005/01/pronunciation-lexicon"`, `alphabet="ipa"`).

- **`AI_PHONETIC_LEXICON`**: Built-in IPA dictionary covering `MCP`, `PyPI`, `JSON-RPC`, `SARIF`, `OWASP`, `ZeroGPU`, `gguf`, and `LoRA`.
- **`export_w3c_pls_xml(lexicon: dict[str, str] | None = None, lang: str = "en-US") -> str`**: Exports `lexicon` (defaulting to `AI_PHONETIC_LEXICON`) as UTF-8 XML with `<lexeme><grapheme>...</grapheme><phoneme>...</phoneme></lexeme>` entries. Raises `ValueError` if `lexicon` is empty.

---

## 5. Deepgram Aura TTS Client (`doc2podcast_ext/deepgram_aura_client.py`)

Standard-library client for Deepgram Aura TTS (`https://api.deepgram.com/v1/speak`) with offline transport injection and $200 signup grant tracking.

- **`AURA_VOICES`**: 12 built-in English voices with `gender`, `accent` (US, UK, Irish), `style`, and `role` metadata (`aura-asteria-en`, `aura-luna-en`, `aura-stella-en`, `aura-athena-en`, `aura-hera-en`, `aura-orion-en`, `aura-arcas-en`, `aura-perseus-en`, `aura-angus-en`, `aura-orpheus-en`, `aura-helios-en`, `aura-zeus-en`).
- **`estimate_deepgram_tts_cost(char_count: int, rate_per_1k_chars: float = 0.015) -> dict[str, Any]`**: Computes `estimated_cost_usd`, `grant_covered_chars` (at `DEEPGRAM_FREE_CREDIT_USD = 200.0`, ~13,333,333 chars at `$0.015/1k`), `remaining_grant_usd`, `out_of_pocket_usd`, `grant_utilization_pct`, and `covered_by_grant`.
- **`synthesize_turn_aura(text: str, voice: str = "aura-asteria-en", api_key: str | None = None, transport: TransportFn | None = None) -> bytes`**: Sends `POST https://api.deepgram.com/v1/speak?model={voice}` with `Accept: audio/mpeg` and `Authorization: Token {api_key}` (falls back to `DEEPGRAM_API_KEY`). Accepts `transport(url, headers, payload) -> bytes` for offline testing.

---

## 6. Multi-Grant Audio Budget Planner (`doc2podcast_ext/audio_budget_planner.py`)

Routes episode turns across ElevenLabs and Deepgram Aura free grants while enforcing a strict `$0.00` out-of-pocket policy.

### Defaults & Routing Policy

- **Defaults**: `DEFAULT_ELEVENLABS_FREE_CHARS = 33_000_000`, `DEFAULT_DEEPGRAM_CREDIT_USD = 200.0`, `DEEPGRAM_RATE_PER_1K_CHARS = 0.015`, `ELEVENLABS_REFERENCE_RATE_PER_1K_CHARS = 0.24`.
- **Voice Maps**: `ELEVENLABS_DEFAULT_VOICES` and `DEEPGRAM_DEFAULT_VOICES` (keyed by `Alex`, `Sam`, `narrator`, `dialogue`).
- **Turn Classification (`classify_turn_kind(turn)`)**: Inspects `turn_type`/`type`/`kind`, `role`, and `speaker` for narration keywords (`narration`, `narrator`, `monologue`, `intro`, `outro`, `summary`, `announcer`, `voiceover`, `recap`, `briefing`) vs. dialogue keywords (`dialogue`, `dialog`, `conversation`, `banter`, `discussion`, `interview`, `qa`, `q&a`, `reviewer`, `co-host`, `cohost`, `guest`), defaulting to `'dialogue'`.
- **Character Extraction (`extract_turn_char_count(turn)`)**: Prefers `len(tts_text)`, then `len(text)`, then integer `char_count`.
- **Routing (`plan_episode_tts_allocation(turns, elevenlabs_free_chars=..., deepgram_credit_usd=..., *, deepgram_rate_per_1k_chars=0.015)`)**:
  1. Narration turns prefer **ElevenLabs**; dialogue turns prefer **Deepgram Aura**.
  2. If the preferred grant lacks capacity, the turn spills over to the secondary grant (`spillover=True`).
  3. If neither grant can cover the turn, it is placed in `provider_batches["unallocated"]` with a warning, guaranteeing `out_of_pocket_usd == 0.0` and `zero_out_of_pocket_guaranteed == True`.

---

## 7. Subtitles, Chapters & Podcasting 2.0 RSS (`doc2podcast_ext/podcast_rss.py`)

Exports episode metadata in standard podcast distribution formats:

- **`turns_to_srt(turns: list[dict]) -> str`**: Formats numbered SubRip (`.srt`) cues with `HH:MM:SS,mmm --> HH:MM:SS,mmm` timestamps and `Speaker: text` payloads. Accepts `start_sec`/`end_sec` or `start`/`end`.
- **`turns_to_json_chapters(turns: list[dict]) -> dict`**: Emits Podcasting 2.0 JSON Chapters (`{"version": "1.2.0", "chapters": [{"startTime": ..., "title": ...}]}`) at each `source_heading` (or `title`) transition. Enforces strictly increasing chapter start times.
- **`build_podcast_rss_xml(feed_title: str, site_url: str, episodes: list[dict]) -> str`**: Builds an RSS 2.0 feed with `xmlns:podcast="https://podcastindex.org/namespace/1.0"`, `<enclosure>`, `<guid isPermaLink="false">`, RFC 2822 `<pubDate>`, optional `<podcast:transcript>` (default type `application/x-subrip`), and optional `<podcast:chapters type="application/json+chapters">`.

---

## End-to-End Pipeline Example (Offline / Zero-Dependency)

```python
import dataclasses
import json
from doc2podcast import generate_dialogue, export_vtt
from doc2podcast_ext.arxiv_cleaner import clean_latex_for_tts
from doc2podcast_ext.audio_budget_planner import plan_episode_tts_allocation
from doc2podcast_ext.podcast_rss import (
    build_podcast_rss_xml,
    turns_to_json_chapters,
    turns_to_srt,
)
from doc2podcast_ext.pronunciation_lexicon import export_w3c_pls_xml
from doc2podcast_ext.ssml_builder import dialogue_to_ssml_document

# 1. Clean LaTeX (skip if input is already Markdown)
markdown_doc = clean_latex_for_tts(r"\section{Intro} We compute $\frac{\alpha}{\beta}$.")

# 2. Generate 2-host dialogue manifest
manifest = generate_dialogue(markdown_doc)
turn_dicts = [dataclasses.asdict(t) for t in manifest.turns]

# 3. Plan $0 out-of-pocket TTS allocation
plan = plan_episode_tts_allocation(turn_dicts)
assert plan["out_of_pocket_usd"] == 0.0

# 4. Build SSML 1.1 & W3C PLS 1.0 lexicon
ssml_xml = dialogue_to_ssml_document(turn_dicts, lang="en-US")
pls_xml = export_w3c_pls_xml(lang="en-US")

# 5. Export subtitles, chapters, and Podcasting 2.0 RSS
vtt_text = export_vtt(manifest)
srt_text = turns_to_srt(turn_dicts)
chapters_json = json.dumps(turns_to_json_chapters(turn_dicts), indent=2)
rss_xml = build_podcast_rss_xml(
    feed_title="Doc2Podcast Briefing",
    site_url="https://example.org/podcast",
    episodes=[
        {
            "title": manifest.title,
            "description": "Automated technical briefing",
            "audio_url": "https://example.org/episodes/ep01.mp3",
            "audio_length": 123456,
            "transcript_url": "https://example.org/episodes/ep01.srt",
            "chapters_url": "https://example.org/episodes/ep01.chapters.json",
        }
    ],
)
```
