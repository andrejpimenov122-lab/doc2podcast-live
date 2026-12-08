# Changelog

All notable changes to `doc2podcast-live` are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased] - 0.4.0 candidate

### Added
- `doc2podcast_ext/__init__.py` — Package namespace for Doc2Podcast extensions.
- `doc2podcast_ext/arxiv_cleaner.py` — arXiv LaTeX and equation-to-speech cleaner for TTS preparation (`clean_latex_for_tts`, `latex_math_to_speech`).
- `doc2podcast_ext/audio_budget_planner.py` — Multi-grant TTS audio credit optimizer routing narration and dialogue turns across ElevenLabs free-character grants and Deepgram Aura signup credit grants with strict `$0.00` out-of-pocket enforcement.
- `doc2podcast_ext/deepgram_aura_client.py` — Standard-library Deepgram Aura TTS client and `$200` free-credit cost estimator with dependency-injected transport support for offline testing.
- `doc2podcast_ext/pacing_qa.py` — Dialogue pacing and acronym density checker from turn text and timings.
- `doc2podcast_ext/podcast_rss.py` — Standard-library SubRip (`.srt`) subtitle, Podcasting 2.0 JSON chapter, and RSS 2.0 feed exporters.
- `doc2podcast_ext/pronunciation_lexicon.py` — IPA pronunciation lexicon provider and W3C PLS 1.0 XML serializer.
- `doc2podcast_ext/ssml_builder.py` — W3C SSML 1.1 document builder from dialogue turns.
- `doc2podcast_ext/transcript_search.py` — JSON-serializable positional inverted transcript search index and chapter directory returning exact timestamped `MM:SS` media jump links.

## [0.3.0] - 2026-11-21

_Release channel: GitHub + HF Space (not on PyPI yet due to the PyPI 24h new-project limit)._

### Added
- `pyproject.toml` packaging for `doc2podcast-live` (`0.3.0`), Python `>=3.11`, zero external dependencies (`dependencies = []`), and `doc2podcast-live` console script entrypoint (`doc2podcast:main`).
- `doc2podcast_ext/arxiv_cleaner.py` for stripping non-spoken LaTeX environments/commands and converting LaTeX math expressions to spoken English.
- `doc2podcast_ext/ssml_builder.py` for serializing dialogue turns into W3C SSML 1.1 (`<speak version="1.1">`).
- `doc2podcast_ext/pronunciation_lexicon.py` with `AI_PHONETIC_LEXICON` IPA entries and W3C PLS 1.0 XML export.
- `doc2podcast_ext/deepgram_aura_client.py` with 12 built-in English Aura voices, `$200` grant cost estimation, and injectable offline transport.
- `doc2podcast_ext/audio_budget_planner.py` for routing narration (ElevenLabs) and dialogue (Deepgram Aura) turns with spillover and `$0.00` out-of-pocket enforcement.
- `doc2podcast_ext/podcast_rss.py` for SubRip (`.srt`), Podcasting 2.0 JSON Chapters (`1.2.0`), and RSS 2.0 (`xmlns:podcast`) feed generation.
- `docs/AUDIO_PIPELINE_V030.md` documenting the end-to-end v0.3.0 audio pipeline architecture and APIs.
- Unit test suites `tests/test_doc2podcast_ext.py` and `tests/test_wave9_arxiv_pls_budget.py`.

## [0.2.0] - 2026-11-19

### Added
- `doc2podcast.py`: zero-dependency Python CLI and library converting Markdown headings, prose, and lists into a 2-host dialogue (`Alex` as Release Narrator, `Sam` as Skeptical Reviewer).
- Source-linked transcript provenance recording `source_heading`, `source_lines`, and tracked version/PR/RFC identifiers per turn.
- Exact TTS character count and `eleven_multilingual_v2` credit estimator after technical pronunciation glossary expansion.
- Speaker-labelled WebVTT (`.vtt`) and JSON (`.json`) manifest exporters.
- Optional ElevenLabs Multilingual v2 MP3 synthesis with SHA-256 content-addressed turn caching.
- Upgraded Browser Studio (`index.html`) with `window.speechSynthesis` preview, editable turns, live character/credit counter, `.vtt`/`.json` downloads, and client-side ElevenLabs synthesis.
- Core unit test suite (`tests/test_doc2podcast.py`) and example CI workflow (`docs/ci-workflow-example.yml`).

## [0.1.0] - 2026-11-18

### Added
- Initial `doc2podcast-live` release (`index.html`, `README.md`, MIT `LICENSE`).
- Community documentation (`CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `ISSUES_SEED.md`), GitHub issue/PR templates, and CI workflow.

---

## GitHub Release notes (copy-paste for v0.4.0)

**Title:** `v0.4.0 — doc2podcast-live: Pacing QA, Transcript Search, and Zero-Dependency Audio Pipeline`

### Highlights
- **Dialogue pacing & acronym QA (`doc2podcast_ext/pacing_qa.py`):** Flags pacing issues and acronym density directly from dialogue turn text and timings.
- **Timestamped transcript & chapter search (`doc2podcast_ext/transcript_search.py`):** Builds a JSON-serializable positional inverted index and chapter directory supporting ranked full-text, phrase, and chapter queries with `MM:SS` jump links.
- **Full zero-dependency v0.3.0+ audio pipeline (`doc2podcast_ext/`):** Includes arXiv LaTeX/math-to-speech cleaning, W3C SSML 1.1 generation, W3C PLS 1.0 IPA pronunciation lexicons, Deepgram Aura TTS client, multi-grant `$0.00` out-of-pocket budget routing, and Podcasting 2.0 RSS/SRT/JSON Chapters export.
- **Standard-library only:** Requires Python `>=3.11` with `dependencies = []` and exposes the `doc2podcast-live` CLI entrypoint (`doc2podcast:main`).
- **Offline-testable design:** Covered by `tests/test_doc2podcast.py`, `tests/test_doc2podcast_ext.py`, and `tests/test_wave9_arxiv_pls_budget.py` using dependency-injected transports and local Markdown/LaTeX inputs.

### Install

```bash
pip install git+https://github.com/andrejpimenov122-lab/doc2podcast-live.git
```

### Links
- **GitHub:** https://github.com/andrejpimenov122-lab/doc2podcast-live
- **PyPI:** https://pypi.org/project/doc2podcast-live/ _(pending PyPI 24h new-project limit)_
- **HF Space:** Published via Hugging Face Spaces _(add Space URL on release)_
- **Homepage:** https://mcpshieldwall.dpdns.org
