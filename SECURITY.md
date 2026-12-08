# Security Policy

Security policy for **doc2podcast-live** (`0.3.0`, MIT License).

## Supported Versions

| Version | Supported | Notes |
| ------- | --------- | ----- |
| `0.3.x` | Yes       | Active release line (`pyproject.toml` & `doc2podcast_ext` `0.3.0`; standalone `doc2podcast.py`/`index.html` carry module header `0.2.0`) |
| `< 0.3` | No        | Unsupported (`0.1.x`, `0.2.x`); upgrade to `0.3.0` |

## How to Report a Vulnerability

If you discover a security vulnerability in **doc2podcast-live**, please do **not** open a public issue or post live exploit payloads targeting third-party TTS APIs.

- **Primary (planned GitHub Security Advisories):** `https://github.com/andrejpimenov122-lab/doc2podcast-live/security/advisories/new` _(planned, published after the owner pushes — returns HTTP `404` as of 2026-11-22)_.
- **Fallback email (active now):** `andreyy.2200223@gmail.com`
- **What to include:** Affected version/module, a minimal reproducible Markdown, arXiv LaTeX, or turn-dictionary input, and expected vs. actual behavior. Never include live `ELEVENLABS_API_KEY` or `DEEPGRAM_API_KEY` secrets.
- **Response targets:** **72-hour** initial acknowledgement and a **14-day** coordinated disclosure target for triage, patch, and release.

## Scope

### In Scope

- **Core CLI, library & packaging:** `doc2podcast.py` (`doc2podcast-live` entrypoint) and `pyproject.toml`.
- **Browser Studio:** `index.html` (client-side Markdown parser, script editor, `window.speechSynthesis` preview, `.vtt`/`.json` export, and optional browser-to-ElevenLabs synthesis).
- **Audio pipeline extensions (`doc2podcast_ext/`):**
  - `arxiv_cleaner.py` — LaTeX/math-to-speech sanitizer (`clean_latex_for_tts`, `latex_math_to_speech`).
  - `ssml_builder.py` — W3C SSML 1.1 serializer and XML character/attribute escaper (`escape_ssml`, `dialogue_to_ssml_document`).
  - `pronunciation_lexicon.py` — IPA lexicon and W3C PLS 1.0 XML serializer (`export_w3c_pls_xml`).
  - `deepgram_aura_client.py` — Deepgram Aura HTTPS client (`synthesize_turn_aura`) and `$200` grant estimator.
  - `audio_budget_planner.py` — Multi-grant router enforcing `$0.00` out-of-pocket TTS spend (`plan_episode_tts_allocation`).
  - `podcast_rss.py` — SubRip (`.srt`), Podcasting 2.0 JSON Chapters, and RSS 2.0 XML exporter (`build_podcast_rss_xml`).
  - `pacing_qa.py` & `transcript_search.py` — Pacing auditor and positional search/jump-link builder (`0.4.0` candidate modules present in the source tree).

### Out of Scope

- Upstream availability or vulnerabilities in third-party TTS services (`api.elevenlabs.io`, `api.deepgram.com`) or browser speech engines.
- Third-party forks or external servers hosting user-supplied RSS enclosure, chapter, or subtitle URLs.

## Threat Model

1. **Untrusted Markdown & arXiv LaTeX inputs (`doc2podcast.py`, `arxiv_cleaner.py`):** Crafted documents may attempt regex complexity exhaustion or memory spikes. `parse_markdown_sections()` enforces `MAX_INPUT_CHARS = 200_000` on Markdown; callers feeding untrusted `.tex` files to `clean_latex_for_tts()` should enforce comparable upstream size limits.
2. **Markup & subtitle cue injection (`ssml_builder.py`, `podcast_rss.py`, `pronunciation_lexicon.py`, `doc2podcast.py`):** Untrusted headings, speaker names, turn text, or episode metadata could inject XML tags/attributes or corrupt subtitle cues. Mitigated via `xml.sax.saxutils.escape` plus XML 1.0 illegal-codepoint stripping (`escape_ssml`, `_xml_text`), `xml.etree.ElementTree` serialization, WebVTT `-->` replacement, and SRT blank-line normalization.
3. **DOM XSS & unsafe jump-link URI schemes (`index.html`, `transcript_search.py`):** Malicious Markdown rendered in Browser Studio is escaped via `escapeHtml()`. Timestamped jump links in `build_jump_link()` strip fragments, reject ASCII control characters, and block `javascript:`, `vbscript:`, and `data:` schemes (`_UNSAFE_SCHEMES`).
4. **API credential exposure & outbound network boundaries (`doc2podcast.py`, `deepgram_aura_client.py`, `index.html`):** `ELEVENLABS_API_KEY` and `DEEPGRAM_API_KEY` are read from arguments/environment (or a volatile `type="password"` field in `index.html`, never `localStorage`) and are never written to `.json`, `.vtt`, `.srt`, or `.xml` exports. No module fetches remote Markdown or RSS enclosure URLs (preventing document-driven SSRF). Network calls occur only when TTS synthesis is explicitly invoked over HTTPS to `api.elevenlabs.io` or `api.deepgram.com` (`AURA_VOICES` allowlist enforced for Deepgram; callers wrapping `doc2podcast.py` should not pass untrusted user input as `voice_id` URL segments).
5. **Unintended TTS quota/billing exhaustion (`audio_budget_planner.py`, `doc2podcast.py`):** Glossary expansion can increase billable character counts. Mitigated by pre-flight character/credit calculation (`compute_usage_stats`, `estimate_deepgram_tts_cost`), `--no-tts` mode, SHA-256 turn caching, and `plan_episode_tts_allocation()` routing excess turns to `unallocated` to preserve `$0.00` out-of-pocket spend.
6. **Local filesystem paths (`doc2podcast.py`):** CLI flags (`--out-dir`, `--stem`, `--cache-dir`, `--glossary`) read/write under the invoking user's permissions; multi-tenant wrappers must sanitize caller-supplied filenames.

## Security Practices

- **Zero runtime dependencies:** `pyproject.toml` declares `dependencies = []` on Python `>=3.11` (100% standard library), eliminating third-party runtime dependency chains; no runtime lockfile is required.
- **SHA-256 provenance & content-addressed caching:** `DialogueManifest.source_sha256` records the UTF-8 SHA-256 digest of input Markdown, and `synthesize_dialogue()` caches MP3 chunks under `sha256("{model_id}:{voice_id}:{tts_text}").mp3` without storing credentials.
- **Zero telemetry & offline testability:** Neither the Python package nor `index.html` emits telemetry, analytics, or background requests. Unit tests (`tests/`) run offline via injected HTTP transports (`opener` / `transport`), and `docs/workflows/ci.yml` restricts GitHub Actions permissions to `contents: read`.
- **Publication verification (checked 2026-11-22):**
  - Homepage `https://mcpshieldwall.dpdns.org` and sibling repo `https://github.com/andrejpimenov122-lab/mcp-shieldwall`: HTTP `200` (verified).
  - PyPI `https://pypi.org/project/doc2podcast-live/`: HTTP `200` status code (`Client Challenge` interstitial on plain `curl` HTML — page text not verified via `curl`).
  - GitHub `https://github.com/andrejpimenov122-lab/doc2podcast-live`: HTTP `404` (planned, published after the owner pushes).
  - Hugging Face Space `https://snsnshnwh-doc2podcast-live.static.hf.space/index.html`: HTTP `401` (not verified; sibling Space `https://snsnshnwh-mcp-shieldwall.static.hf.space/index.html` returns HTTP `200`).

## Coordinated Vulnerability Disclosure & Credit Policy

- We follow a **14-day coordinated disclosure** process (with **72-hour** acknowledgement): once a report is validated, we prepare a fix and regression test before publishing an advisory and patched `0.3.x` release.
- Good-faith security research conducted locally against your own files and mocked transports is welcomed; never test against third-party APIs without authorization.
- Reporters who follow coordinated disclosure are credited in `CHANGELOG.md` and release/advisory notes unless anonymity is requested.
