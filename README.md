# 🎙️ Doc2Podcast Live (`v0.3.1`)

> [![PyPI](https://img.shields.io/pypi/v/doc2podcast-live.svg)](https://pypi.org/project/doc2podcast-live/) [![MIT License](https://img.shields.io/badge/License-MIT-blue.svg)](https://opensource.org/license/mit)
>
> ⭐ **Part of the [MCP Shieldwall Open-Source AI Security & FinOps Suite](https://github.com/andrejpimenov122-lab/mcp-shieldwall)** — if this tool saves you time or API spend, please **[star our main repository on GitHub](https://github.com/andrejpimenov122-lab/mcp-shieldwall)**!

**Open-source zero-dependency studio and Python CLI that turns engineering RFCs, changelogs, and Markdown release notes into source-linked two-host audio briefings using ElevenLabs Multilingual v2 — with zero-key browser voice preview and WebVTT export.**

## Features (`v0.2.0`)

- **Zero-dependency Python CLI & library (`doc2podcast.py`)**: Parses Markdown headings, prose, and bullet/numbered lists into a structured 2-host dialogue (`Alex` as Release Narrator, `Sam` as Skeptical Reviewer).
- **Source-linked transcript provenance**: Every dialogue turn records its `source_heading`, `source_lines` span, and tracked version/PR identifiers (`v2.4.0`, `PR #128`, `RFC-42`).
- **Exact character count & ElevenLabs credit estimator**: Computes exact TTS characters (after technical pronunciation glossary expansion) and estimated `eleven_multilingual_v2` credits before spending quota.
- **WebVTT (`.vtt`) & JSON (`.json`) export**: Speaker-labelled WebVTT cues (`<v Alex>...</v>`) plus a full JSON manifest.
- **Optional ElevenLabs Multilingual v2 MP3 synthesis**: Calls ElevenLabs when `ELEVENLABS_API_KEY` is set, with SHA-256 content-addressed turn caching so unchanged turns are not re-billed.
- **Browser Studio (`index.html`)**: Instant zero-key `window.speechSynthesis` playback, editable script turns, live character/credit counter, `.vtt`/`.json` downloads, and client-side ElevenLabs MP3 synthesis.

## Quickstart

### Browser Studio (No Backend Required)

```bash
python3 -m http.server 8080
```

Open `http://localhost:8080/index.html` in your browser.

### Python CLI

```bash
# Export .vtt and .json without spending TTS credits
python3 doc2podcast.py README.md --out-dir dist

# Synthesize MP3 when ELEVENLABS_API_KEY is set
ELEVENLABS_API_KEY="xi-..." python3 doc2podcast.py CHANGELOG.md --out-dir dist
```

### Python Library

```python
from doc2podcast import generate_dialogue, export_vtt, export_json

manifest = generate_dialogue("# Release v2.4.0\n- Fixed ring buffer overflow (PR #42).")
vtt_text = export_vtt(manifest)
json_text = export_json(manifest)
```

## Running Tests

```bash
python3 -m unittest discover -s tests -v
```

## Limitations & Scope

- Accepts pasted or local Markdown files only; does not fetch arbitrary remote URLs.
- `.vtt` cue timestamps are estimated from words-per-minute (`155` WPM default) unless replaced with measured audio durations.
- Licensed under MIT (`LICENSE`).
