"""Offline tests for dialogue pacing and positional transcript search."""

import pytest

from doc2podcast_ext.pacing_qa import audit_dialogue_pacing
from doc2podcast_ext.transcript_search import (
    build_chapter_index,
    build_inverted_transcript_index,
    build_jump_link,
    format_timestamp_mmss,
    search_transcript,
    tokenize_transcript_text,
)


def test_pacing_empty_and_nonspoken_turns_pass():
    assert audit_dialogue_pacing([{}, {"text": " ... — ", "duration_sec": 90}]) == {
        "passed": True,
        "long_monologues": [],
        "rapid_fire_turns": [],
        "acronym_dense_turns": [],
    }


def test_pacing_groups_consecutive_turns_and_sums_speaking_time():
    turns = [
        {"speaker": " Host ", "text": "First", "duration_sec": 23, "start_sec": 0, "end_sec": 24},
        {"text": "..."},
        {"speaker": "Host", "text": "Second", "start": 30, "end": 53},
        {"speaker": "Guest", "text": "Third", "duration_sec": 3},
        {"speaker": "Host", "text": "Fourth", "duration_sec": 23},
    ]

    result = audit_dialogue_pacing(turns)

    assert result["passed"] is False
    assert result["long_monologues"] == [
        {"speaker": "Host", "start_turn_index": 0, "end_turn_index": 2, "duration_sec": 46.0}
    ]


def test_pacing_monologue_at_limit_passes():
    assert audit_dialogue_pacing([{"text": "Intro", "duration_sec": 45}])["passed"] is True


@pytest.mark.parametrize(("last_start", "expected_positions"), [(6, [0, 1, 2]), (6.01, [])])
def test_pacing_quick_handoffs_include_one_second_gap(last_start, expected_positions):
    turns = [
        {"speaker": "Host", "text": "Ready?", "start_sec": 0, "end_sec": 2},
        {"speaker": "Guest", "text": "Yes.", "start_sec": 3, "end_sec": 5},
        {"speaker": "Host", "text": "Go.", "start_sec": last_start, "duration_sec": 2},
    ]

    result = audit_dialogue_pacing(turns)
    findings = result["rapid_fire_turns"]

    assert [finding["turn_index"] for finding in findings] == expected_positions
    assert all(finding["in_quick_exchange"] for finding in findings)
    assert all(not finding["above_target_wpm"] for finding in findings)
    assert result["passed"] is (not expected_positions)


def test_pacing_estimates_missing_and_unusable_timing_from_word_count():
    turns = [
        {"speaker": "Host", "text": "one two three four"},
        {
            "speaker": "Host",
            "text": "   ",
            "tts_text": "five six ...",
            "duration_sec": -1,
            "start_sec": 5,
            "end_sec": 4,
        },
    ]

    result = audit_dialogue_pacing(turns, max_monologue_sec=5, target_wpm=60)

    assert result["long_monologues"] == [
        {"speaker": "Host", "start_turn_index": 0, "end_turn_index": 1, "duration_sec": 6.0}
    ]
    assert result["rapid_fire_turns"] == []


def test_pacing_allows_centisecond_rounding_but_flags_faster_turn():
    turns = [
        {"speaker": "Host", "text": "one two", "duration_sec": 1.99},
        {"speaker": "Guest", "text": "one two", "duration_sec": 1.98},
    ]

    assert audit_dialogue_pacing(turns, target_wpm=60)["rapid_fire_turns"] == [
        {
            "turn_index": 1,
            "speaker": "Guest",
            "duration_sec": 1.98,
            "wpm": 60.61,
            "above_target_wpm": True,
            "in_quick_exchange": False,
        }
    ]


def test_pacing_reports_acronym_density_from_display_text():
    turns = [
        {"text": "API, GPUs and CPU.", "tts_text": "expanded terminology"},
        {"text": "API and CPU.", "tts_text": "API CPU GPU"},
    ]

    result = audit_dialogue_pacing(turns)

    assert result["passed"] is False
    assert result["acronym_dense_turns"] == [
        {
            "turn_index": 0,
            "speaker": None,
            "acronym_count": 3,
            "word_count": 4,
            "acronym_density": 0.75,
        }
    ]


@pytest.mark.parametrize(("field", "value"), [("max_monologue_sec", 0), ("target_wpm", float("inf"))])
def test_pacing_rejects_invalid_configuration(field, value):
    with pytest.raises(ValueError, match=f"{field} must be positive and finite"):
        audit_dialogue_pacing([], **{field: value})


@pytest.mark.parametrize(
    ("seconds", "timestamp"),
    [(0, "00:00"), (59.999, "00:59"), (3665.8, "61:05")],
)
def test_timestamp_floors_fractional_seconds_and_keeps_total_minutes(seconds, timestamp):
    assert format_timestamp_mmss(seconds) == timestamp


@pytest.mark.parametrize("seconds", [-0.01, True])
def test_timestamp_rejects_invalid_seconds(seconds):
    with pytest.raises(ValueError, match="seconds must be a finite, non-negative number"):
        format_timestamp_mmss(seconds)


def test_jump_link_uses_fragment_without_base_url():
    assert build_jump_link(62.75) == "#t=01:02"


def test_jump_link_preserves_query_and_replaces_fragment():
    assert (
        build_jump_link(62.75, " https://example.com/audio.mp3?episode=2#old ")
        == "https://example.com/audio.mp3?episode=2#t=01:02"
    )


def test_jump_link_rejects_unsafe_scheme():
    with pytest.raises(ValueError, match="unsafe URI scheme"):
        build_jump_link(0, "JaVaScRiPt:alert(1)")


def test_tokenizer_casefolds_unicode_and_splits_punctuation():
    assert tokenize_transcript_text("Straße, CAFÉ! API_v2; rock'n-roll.") == [
        "strasse", "café", "api", "v2", "rock", "n", "roll"
    ]


def test_tokenizer_rejects_non_string():
    with pytest.raises(TypeError, match="text must be a string"):
        tokenize_transcript_text(None)


def test_chapter_index_groups_repeated_and_untitled_turns_until_new_heading():
    turns = [
        {"text": "Preface"},
        {"sourceHeading": " First   Chapter ", "startSec": 61.2, "endSec": 69},
        {"chapter": "First Chapter", "start": 69, "end": 75},
        {"start": 75, "end": 80.5},
        {"title": "Second Chapter", "start": 81},
    ]

    first, second = build_chapter_index(turns, base_url="/audio.mp3")

    assert first["title"] == "First Chapter"
    assert first["start_turn_position"] == 1
    assert first["turn_positions"] == [1, 2, 3]
    assert first["end_sec"] == 80.5
    assert first["end_timestamp"] == "01:20"
    assert first["markdown_jump_link"] == "[01:01](/audio.mp3#t=01:01)"
    assert second["title"] == "Second Chapter"
    assert second["turn_positions"] == [4]
    assert second["end_sec"] == 81


def test_inverted_index_records_positions_frequency_and_corpus_counts():
    index = build_inverted_transcript_index([
        {"index": 17, "transcript": " Echo,   beta ECHO! ", "startTime": 7.9},
        {"text": "..."},
        {"ttsText": "Beta echo"},
    ])

    assert index["inverted_index"]["echo"] == [
        {
            "turn_position": 0,
            "turn_index": 17,
            "tf": 2,
            "positions": [0, 2],
            "start_sec": 7.9,
            "timestamp": "00:07",
            "jump_link": "#t=00:07",
        },
        {
            "turn_position": 2,
            "turn_index": 2,
            "tf": 1,
            "positions": [1],
            "start_sec": 0.0,
            "timestamp": "00:00",
            "jump_link": "#t=00:00",
        },
    ]
    assert index["turns"][0]["text"] == "Echo, beta ECHO!"
    assert index["doc_freq"] == {"echo": 2, "beta": 2}
    assert index["turn_count"] == 3
    assert index["indexed_turn_count"] == 2
    assert index["total_tokens"] == 5
    assert index["avg_turn_tokens"] == 2.5


def test_index_rejects_non_dictionary_turn():
    with pytest.raises(TypeError, match="turn at index 1 must be a dict"):
        build_inverted_transcript_index([{}, "text"])


def test_index_rejects_end_before_start():
    with pytest.raises(ValueError, match="must not precede start_sec"):
        build_inverted_transcript_index([{"start": 8, "end": 7}])


def test_search_ranks_phrase_matches_first_and_breaks_ties_by_timestamp_then_position():
    index = build_inverted_transcript_index([
        {"text": "solar bright wind", "start": 1},
        {"text": "solar wind bright", "start": 8},
        {"text": "solar wind bright", "start": 4},
        {"text": "solar wind bright", "start": 4},
    ])

    hits = search_transcript(index, "Solar Wind")

    assert [hit["turn_position"] for hit in hits] == [2, 3, 1, 0]
    assert hits[0]["score"] > hits[-1]["score"]
    assert hits[0]["exact_phrase"] is True
    assert hits[0]["matched_terms"] == ["solar", "wind"]
    assert hits[0]["match_positions"] == [0, 1]
    assert search_transcript(index, "Solar Wind", limit=2) == hits[:2]


def test_search_quoted_phrase_requires_adjacent_tokens():
    index = build_inverted_transcript_index([
        {"text": "wind solar"},
        {"text": "solar bright wind"},
        {"text": "solar, wind"},
    ])

    hits = search_transcript(index, '"solar wind"')

    assert [hit["turn_position"] for hit in hits] == [2]


def test_search_combines_chapter_terms_with_speech_and_overrides_jump_links():
    index = build_inverted_transcript_index([
        {"chapter": "Deep Space", "speaker": "Host", "text": "Welcome", "start": 60},
        {"speaker": "Guest  One", "text": "Comets", "start": 66},
    ], base_url="/original.mp3")

    chapter_hit, = search_transcript(index, '"deep space"')
    assert chapter_hit["match_source"] == "chapter"
    assert chapter_hit["jump_link"] == "/original.mp3#t=01:00"

    hit, = search_transcript(
        index, "space comets", speaker=" GUEST one ", chapter="DEEP", base_url="/new.mp3"
    )
    assert hit["match_source"] == "transcript+chapter"
    assert hit["jump_link"] == "/new.mp3#t=01:06"
    assert hit["chapter_jump_link"] == "/new.mp3#t=01:00"
    assert search_transcript(index, "deep space", include_chapters=False) == []


def test_search_returns_empty_for_no_candidates_and_respects_match_mode():
    index = build_inverted_transcript_index([{"text": "solar wind"}])

    assert search_transcript(index, "nebula") == []
    assert search_transcript(index, "...") == []
    assert search_transcript(index, "solar nebula") == []
    hit, = search_transcript(index, "solar nebula", match_mode="any")
    assert hit["matched_terms"] == ["solar"]


def test_search_rejects_malformed_index():
    with pytest.raises(ValueError, match="index must contain"):
        search_transcript({"turns": []}, "solar")


def test_search_rejects_negative_limit():
    index = build_inverted_transcript_index([])

    with pytest.raises(ValueError, match="limit must be non-negative"):
        search_transcript(index, "solar", limit=-1)
