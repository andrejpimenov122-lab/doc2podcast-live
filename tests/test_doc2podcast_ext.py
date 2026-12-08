"""Deterministic offline unit tests for doc2podcast_ext (SSML, Deepgram Aura, RSS)."""

from __future__ import annotations

import copy
from datetime import datetime, timezone
import json
import xml.etree.ElementTree as ET

import pytest

from doc2podcast_ext.deepgram_aura_client import (
    AURA_VOICES,
    DEEPGRAM_FREE_CREDIT_USD,
    DEEPGRAM_SPEAK_ENDPOINT,
    estimate_deepgram_tts_cost,
    synthesize_turn_aura,
)
from doc2podcast_ext.podcast_rss import (
    build_podcast_rss_xml,
    turns_to_json_chapters,
    turns_to_srt,
)
from doc2podcast_ext.ssml_builder import (
    dialogue_to_ssml_document,
    escape_ssml,
    turn_to_ssml,
)

SSML_NS = {"s": "http://www.w3.org/2001/10/synthesis"}
PODCAST_NS = {"podcast": "https://podcastindex.org/namespace/1.0"}


# ---------------------------------------------------------------------------
# SSML Builder Tests
# ---------------------------------------------------------------------------


def test_escape_ssml_metacharacters_and_invalid_xml_chars() -> None:
    raw = 'Tom & Jerry <"quote"> \'single\'\r\x00\x07\x1f!'
    escaped = escape_ssml(raw)
    assert escaped == (
        "Tom &amp; Jerry &lt;&quot;quote&quot;&gt; &apos;single&apos;&#13;"
        "\ufffd\ufffd\ufffd!"
    )


def test_turn_to_ssml_normal_and_zero_pause_boundary() -> None:
    fragment = turn_to_ssml(
        speaker="aura-asteria-en",
        text="Welcome to Doc2Podcast!",
        rate="fast",
        pitch="+5%",
        pause_ms=0,
    )
    assert fragment == (
        '<voice name="aura-asteria-en">'
        '<prosody rate="fast" pitch="+5%">Welcome to Doc2Podcast!</prosody>'
        "</voice>"
        '<break time="0ms"/>'
    )


def test_turn_to_ssml_rejects_negative_pause() -> None:
    with pytest.raises(ValueError, match="nonnegative"):
        turn_to_ssml(speaker="Host", text="Hello", pause_ms=-1)


def test_dialogue_to_ssml_document_valid_xml_and_attribute_injection_defense() -> None:
    turns = [
        {
            "speaker": 'host" ><audio src="evil"/>',
            "text": "5 < 10 & 10 > 3\x00",
            "rate": "slow\t\n",
            "pitch": "low'\"",
            "pause_ms": 500,
        },
        {
            "speaker": "cohost",
            "text": "Default prosody turn.",
        },
    ]
    doc = dialogue_to_ssml_document(turns, lang='en-US"><bad/>')
    root = ET.fromstring(doc)

    assert root.tag == f"{{{SSML_NS['s']}}}speak"
    assert root.attrib["version"] == "1.1"
    assert root.findall(".//s:audio", SSML_NS) == []
    assert root.findall(".//bad") == []

    voices = root.findall("s:voice", SSML_NS)
    breaks = root.findall("s:break", SSML_NS)
    assert len(voices) == 2
    assert len(breaks) == 2
    assert voices[0].attrib["name"] == 'host" ><audio src="evil"/>'
    prosody0 = voices[0].find("s:prosody", SSML_NS)
    assert prosody0 is not None
    assert prosody0.attrib["rate"] == "slow\t\n"
    assert prosody0.text == "5 < 10 & 10 > 3\ufffd"
    assert breaks[0].attrib["time"] == "500ms"
    assert breaks[1].attrib["time"] == "350ms"


def test_dialogue_to_ssml_document_empty_turns() -> None:
    doc = dialogue_to_ssml_document([])
    root = ET.fromstring(doc)
    assert list(root) == []


# ---------------------------------------------------------------------------
# Deepgram Aura Client Tests
# ---------------------------------------------------------------------------


def test_estimate_deepgram_tts_cost_within_and_beyond_grant() -> None:
    zero = estimate_deepgram_tts_cost(0)
    assert zero["estimated_cost_usd"] == 0.0
    assert zero["remaining_grant_usd"] == DEEPGRAM_FREE_CREDIT_USD
    assert zero["out_of_pocket_usd"] == 0.0
    assert zero["covered_by_grant"] is True

    within = estimate_deepgram_tts_cost(100_000, rate_per_1k_chars=0.015)
    assert within["estimated_cost_usd"] == 1.5
    assert within["remaining_grant_usd"] == 198.5
    assert within["out_of_pocket_usd"] == 0.0
    assert within["grant_covered_chars"] == 13_333_333
    assert within["covered_by_grant"] is True

    beyond = estimate_deepgram_tts_cost(20_000_000, rate_per_1k_chars=0.015)
    assert beyond["estimated_cost_usd"] == 300.0
    assert beyond["remaining_grant_usd"] == 0.0
    assert beyond["out_of_pocket_usd"] == 100.0
    assert beyond["grant_utilization_pct"] == 100.0
    assert beyond["covered_by_grant"] is False


@pytest.mark.parametrize(
    ("char_count", "rate"),
    [(-1, 0.015), (100, 0.0), (100, -0.01)],
)
def test_estimate_deepgram_tts_cost_invalid_inputs(char_count: int, rate: float) -> None:
    with pytest.raises(ValueError):
        estimate_deepgram_tts_cost(char_count, rate_per_1k_chars=rate)


def test_synthesize_turn_aura_with_mock_transport_and_env_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert "aura-orion-en" in AURA_VOICES
    monkeypatch.setenv("DEEPGRAM_API_KEY", "dg-test-secret")
    captured: dict[str, object] = {}

    def fake_transport(url: str, headers: dict[str, str], payload: bytes) -> bytes:
        captured["url"] = url
        captured["headers"] = headers
        captured["payload"] = json.loads(payload.decode("utf-8"))
        return bytearray(b"ID3-FAKE-MP3")

    audio = synthesize_turn_aura(
        "  Hello listener!  ",
        voice="aura-orion-en",
        transport=fake_transport,
    )

    assert isinstance(audio, bytes)
    assert audio == b"ID3-FAKE-MP3"
    assert captured["url"] == f"{DEEPGRAM_SPEAK_ENDPOINT}?model=aura-orion-en"
    assert captured["headers"] == {
        "Content-Type": "application/json",
        "Accept": "audio/mpeg",
        "Authorization": "Token dg-test-secret",
    }
    assert captured["payload"] == {"text": "Hello listener!"}


def test_synthesize_turn_aura_validation_and_security_boundaries(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("DEEPGRAM_API_KEY", raising=False)

    # Blank text rejected
    with pytest.raises(ValueError, match="non-empty"):
        synthesize_turn_aura("   \n\t  ", transport=lambda u, h, p: b"ok")

    # Voice allowlist prevents unknown models and query-string injection
    with pytest.raises(ValueError, match="Unsupported Aura voice"):
        synthesize_turn_aura(
            "Hello",
            voice="aura-asteria-en&callback=https://evil.example",
            transport=lambda u, h, p: b"ok",
        )

    # Missing API key rejected before default HTTP transport runs
    with pytest.raises(ValueError, match="Deepgram API key is required"):
        synthesize_turn_aura("Hello", voice="aura-asteria-en", api_key=None, transport=None)

    # Transport returning non-bytes rejected
    with pytest.raises(TypeError, match="bytes"):
        synthesize_turn_aura(
            "Hello",
            voice="aura-asteria-en",
            transport=lambda u, h, p: "not-bytes",  # type: ignore[return-value]
        )


# ---------------------------------------------------------------------------
# Podcast RSS, SRT & Chapters Tests
# ---------------------------------------------------------------------------


def test_turns_to_srt_formatting_skip_empty_and_cue_injection_safety() -> None:
    turns = [
        {"speaker": "  Host\nOne ", "text": "Intro line 1\n\n\nIntro line 2", "start_sec": 0, "end_sec": 2.5},
        {"speaker": "Ghost", "text": "   ", "start_sec": 2.5, "end_sec": 3.0},
        {"text": "Unattributed closing", "start": 61.234, "end": 65.999},
    ]
    srt = turns_to_srt(turns)
    expected = (
        "1\n"
        "00:00:00,000 --> 00:00:02,500\n"
        "Host One: Intro line 1\n"
        "Intro line 2\n\n"
        "2\n"
        "00:01:01,234 --> 00:01:05,999\n"
        "Unattributed closing\n\n"
    )
    assert srt == expected
    assert turns_to_srt([]) == ""


@pytest.mark.parametrize(
    "bad_turn",
    [
        {"text": "Reversed", "start_sec": 5.0, "end_sec": 4.9},
        {"text": "Negative", "start_sec": -0.1, "end_sec": 1.0},
        {"text": "NaN", "start_sec": float("nan"), "end_sec": 1.0},
        {"text": "Inf", "start_sec": 0.0, "end_sec": float("inf")},
    ],
)
def test_turns_to_srt_rejects_invalid_timestamps(bad_turn: dict) -> None:
    with pytest.raises(ValueError):
        turns_to_srt([bad_turn])


def test_turns_to_json_chapters_transitions_and_monotonic_check() -> None:
    turns = [
        {"source_heading": "Introduction", "start_sec": 0.0, "text": "A"},
        {"source_heading": "Introduction", "start_sec": 12.0, "text": "B"},
        {"source_heading": "", "start_sec": 20.0, "text": "Unlabelled"},
        {"source_heading": "Deep Dive", "start_sec": 35.5, "text": "C"},
        {"title": "Introduction", "start": 90.0, "text": "Reprise"},
    ]
    doc = turns_to_json_chapters(turns)
    assert doc == {
        "version": "1.2.0",
        "chapters": [
            {"startTime": 0.0, "title": "Introduction"},
            {"startTime": 35.5, "title": "Deep Dive"},
            {"startTime": 90.0, "title": "Introduction"},
        ],
    }

    with pytest.raises(ValueError, match="strictly increase"):
        turns_to_json_chapters(
            [
                {"source_heading": "Part 1", "start_sec": 10.0},
                {"source_heading": "Part 2", "start_sec": 10.0},
            ]
        )


def test_build_podcast_rss_xml_complete_and_input_immutability() -> None:
    episodes = [
        {
            "title": "Ep 1: <Architecture & Scale>\x00",
            "description": "Summary ]]> <script>alert(1)</script>",
            "audio_url": "https://cdn.example.com/ep1.mp3?token=1&v=2",
            "audio_length": 4_200_000,
            "audio_type": "audio/mpeg",
            "pub_date": datetime(2026, 5, 1, 12, 30),  # naive -> UTC
            "transcript_url": "https://cdn.example.com/ep1.srt",
            "transcript_language": "en",
            "chapters_url": "https://cdn.example.com/ep1.chapters.json",
        },
        {
            # Minimal fallback episode with aware datetime
            "pubDate": datetime(2026, 5, 2, 8, 0, tzinfo=timezone.utc),
        },
    ]
    snapshot = copy.deepcopy(episodes)

    rss_xml = build_podcast_rss_xml(
        feed_title="Doc2Podcast Feed",
        site_url="https://example.com/podcast",
        episodes=episodes,
    )

    assert episodes == snapshot
    root = ET.fromstring(rss_xml)
    assert root.tag == "rss"
    assert root.attrib["version"] == "2.0"

    items = root.findall("./channel/item")
    assert len(items) == 2

    ep1 = items[0]
    assert ep1.findtext("title") == "Ep 1: <Architecture & Scale>"
    assert ep1.findtext("description") == "Summary ]]> <script>alert(1)</script>"
    assert ep1.find("script") is None
    assert ep1.findtext("pubDate") == "Fri, 01 May 2026 12:30:00 +0000"

    guid = ep1.find("guid")
    assert guid is not None and guid.attrib["isPermaLink"] == "false"

    enclosure = ep1.find("enclosure")
    assert enclosure is not None
    assert enclosure.attrib == {
        "url": "https://cdn.example.com/ep1.mp3?token=1&v=2",
        "length": "4200000",
        "type": "audio/mpeg",
    }

    transcript = ep1.find("podcast:transcript", PODCAST_NS)
    assert transcript is not None
    assert transcript.attrib == {
        "url": "https://cdn.example.com/ep1.srt",
        "type": "application/x-subrip",
        "language": "en",
    }

    chapters = ep1.find("podcast:chapters", PODCAST_NS)
    assert chapters is not None
    assert chapters.attrib == {
        "url": "https://cdn.example.com/ep1.chapters.json",
        "type": "application/json+chapters",
    }

    ep2 = items[1]
    assert ep2.findtext("title") == "Untitled episode"
    assert ep2.findtext("link") == "https://example.com/podcast"
    assert ep2.find("enclosure") is None


def test_build_podcast_rss_xml_rejects_negative_audio_length() -> None:
    with pytest.raises(ValueError, match="nonnegative"):
        build_podcast_rss_xml(
            "Feed",
            "https://example.com",
            [{"audio_url": "https://example.com/a.mp3", "audio_length": -10}],
        )
