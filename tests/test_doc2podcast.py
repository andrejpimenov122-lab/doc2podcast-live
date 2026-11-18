"""Unit tests for doc2podcast v0.2.0."""

from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import doc2podcast


SAMPLE_MD = """# Release v2.4.0: Zero-Copy Streaming Parser
We reduced memory overhead by 62% using ring buffers (PR #128).

## Breaking Changes
- Removed legacy `parseSync()` entrypoint; migrate to `StreamingParser.open()`.
- Default WebVTT timeout changed to 250ms.

## Open RFC Questions
- Should the CLI cache TTS turns by SHA-256 hash?
"""


class DummyResponse:
    def __init__(self, payload: bytes) -> None:
        self._payload = payload

    def read(self) -> bytes:
        return self._payload

    def __enter__(self) -> "DummyResponse":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        return None


class TestDoc2Podcast(unittest.TestCase):
    def test_markdown_section_and_bullet_parsing(self) -> None:
        sections = doc2podcast.parse_markdown_sections(SAMPLE_MD)
        self.assertEqual(len(sections), 3)
        self.assertEqual(sections[0].heading, "Release v2.4.0: Zero-Copy Streaming Parser")
        self.assertIn("PR #128", sections[0].refs)
        self.assertIn("v2.4.0", sections[0].refs)
        self.assertEqual(sections[1].heading, "Breaking Changes")
        self.assertEqual(len(sections[1].bullets), 2)
        self.assertEqual(sections[2].heading, "Open RFC Questions")
        self.assertEqual(len(sections[2].bullets), 1)

    def test_dialogue_character_count_and_credits(self) -> None:
        manifest = doc2podcast.generate_dialogue(SAMPLE_MD)
        self.assertEqual(manifest.version, "0.2.0")
        self.assertGreaterEqual(len(manifest.turns), 4)
        speakers = {t.speaker for t in manifest.turns}
        self.assertEqual(speakers, {"Alex", "Sam"})

        expected_chars = sum(len(t.tts_text) for t in manifest.turns)
        self.assertEqual(manifest.stats["total_characters"], expected_chars)
        self.assertEqual(manifest.stats["estimated_elevenlabs_credits"], expected_chars)
        self.assertEqual(manifest.stats["model_id"], "eleven_multilingual_v2")
        for t in manifest.turns:
            self.assertEqual(t.char_count, len(t.tts_text))
            self.assertEqual(len(t.source_lines), 2)
            self.assertLessEqual(t.source_lines[0], t.source_lines[1])

    def test_glossary_expansion_respects_boundaries(self) -> None:
        expanded, applied = doc2podcast.apply_glossary(
            "The RFC defines an API and WebVTT format, not TRAFFIC."
        )
        self.assertIn("R F C", expanded)
        self.assertIn("A P I", expanded)
        self.assertIn("Web V T T", expanded)
        self.assertIn("TRAFFIC", expanded)
        self.assertIn("RFC", applied)

    def test_vtt_and_json_exports(self) -> None:
        manifest = doc2podcast.generate_dialogue(SAMPLE_MD)
        vtt = doc2podcast.export_vtt(manifest)
        self.assertTrue(vtt.startswith("WEBVTT\n"))
        self.assertIn(" --> ", vtt)
        self.assertIn("<v Alex>", vtt)
        self.assertIn("<v Sam>", vtt)

        parsed_json = json.loads(doc2podcast.export_json(manifest))
        self.assertEqual(parsed_json["version"], "0.2.0")
        self.assertEqual(parsed_json["stats"]["total_characters"], manifest.stats["total_characters"])
        self.assertEqual(len(parsed_json["turns"]), len(manifest.turns))

    def test_elevenlabs_synthesis_and_turn_caching(self) -> None:
        manifest = doc2podcast.generate_dialogue("# Tiny Note\n- One bullet for TTS.")
        calls: list[str] = []

        def fake_urlopen(req, timeout=30):
            calls.append(req.full_url)
            self.assertEqual(req.headers.get("Xi-api-key"), "xi-test-key")
            body = json.loads(req.data.decode("utf-8"))
            self.assertEqual(body["model_id"], "eleven_multilingual_v2")
            return DummyResponse(b"FAKE_MP3_CHUNK")

        with tempfile.TemporaryDirectory() as tmpdir:
            out_mp3 = Path(tmpdir) / "out.mp3"
            cache_dir = Path(tmpdir) / "cache"
            res1 = doc2podcast.synthesize_dialogue(
                manifest,
                out_mp3,
                api_key="xi-test-key",
                cache_dir=cache_dir,
                opener=fake_urlopen,
            )
            self.assertTrue(out_mp3.exists())
            self.assertEqual(res1["turns_synthesized"], len(manifest.turns))
            self.assertEqual(res1["turns_cached"], 0)
            self.assertEqual(len(calls), len(manifest.turns))

            # Second run with identical turns should hit turn cache with zero API calls
            res2 = doc2podcast.synthesize_dialogue(
                manifest,
                out_mp3,
                api_key="xi-test-key",
                cache_dir=cache_dir,
                opener=fake_urlopen,
            )
            self.assertEqual(res2["turns_synthesized"], 0)
            self.assertEqual(res2["turns_cached"], len(manifest.turns))
            self.assertEqual(len(calls), len(manifest.turns))

    def test_cli_exports_without_api_key(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            md_path = Path(tmpdir) / "notes.md"
            out_dir = Path(tmpdir) / "dist"
            md_path.write_text(SAMPLE_MD, encoding="utf-8")

            env = {k: v for k, v in os.environ.items() if k != "ELEVENLABS_API_KEY"}
            with mock.patch.dict(os.environ, env, clear=True):
                buf = io.StringIO()
                with mock.patch.object(sys, "stdout", buf):
                    rc = doc2podcast.main([str(md_path), "--out-dir", str(out_dir)])

            self.assertEqual(rc, 0)
            self.assertTrue((out_dir / "notes.vtt").is_file())
            self.assertTrue((out_dir / "notes.json").is_file())
            self.assertIn("TTS skipped", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
