"""Deterministic, offline regression tests for LaTeX, PLS and TTS grants."""

from copy import deepcopy
from xml.etree import ElementTree as ET

import pytest

from doc2podcast_ext.arxiv_cleaner import clean_latex_for_tts, latex_math_to_speech
from doc2podcast_ext.audio_budget_planner import (
    DEEPGRAM_DEFAULT_VOICES,
    ELEVENLABS_DEFAULT_VOICES,
    classify_turn_kind,
    extract_turn_char_count,
    plan_episode_tts_allocation,
)
from doc2podcast_ext.pronunciation_lexicon import (
    AI_PHONETIC_LEXICON,
    export_w3c_pls_xml,
)


PLS_NS = {"p": "http://www.w3.org/2005/01/pronunciation-lexicon"}
XML_LANG = "{http://www.w3.org/XML/1998/namespace}lang"


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        (r"\frac{a}{b}", "a over b"),
        (r"\alpha + \beta = \gamma", "alpha plus beta equals gamma"),
        (r"x^2 + y_1", "x squared plus y sub 1"),
        (r"\sqrt{x}", "square root of x"),
        (r"\sum_{i=1}^{n} x_i", "sum from i equals 1 to n x sub i"),
        ("", ""),
    ],
)
def test_math_to_speech(source, expected):
    assert latex_math_to_speech(source) == expected


@pytest.mark.parametrize("cleaner", [clean_latex_for_tts, latex_math_to_speech])
@pytest.mark.parametrize("value", [None, 123, ["text"]])
def test_latex_public_functions_reject_non_strings(cleaner, value):
    with pytest.raises(TypeError, match="must be a string"):
        cleaner(value)


def test_document_body_retains_title_and_headings_without_preamble():
    source = (
        "\\documentclass{article}\n\\title{A Study}\n"
        "\\author{Hidden Author}\n\\begin{document}\\maketitle\n"
        "\\section{Results}\nUseful prose.\\end{document}\nTRAILER"
    )
    assert clean_latex_for_tts(source) == "# A Study\n\n## Results\n\nUseful prose."


def test_prose_formatting_preserves_words_and_headings():
    assert clean_latex_for_tts(
        r"\section{Introduction} We use \textbf{bold} and \emph{clear} words."
    ) == "## Introduction\n\nWe use bold and clear words."


def test_citations_labels_and_figure_contents_are_not_spoken():
    assert clean_latex_for_tts(r"Result \cite{secret} holds.\label{hidden}") == "Result holds."
    assert clean_latex_for_tts(
        r"Before \begin{figure}HIDDEN\caption{CAPTION}\end{figure} after."
    ).split() == ["Before", "after."]


def test_comments_removed_but_escaped_percent_retained():
    assert clean_latex_for_tts(
        "Keep this. % discard\r\nSuccess is 95\\%."
    ) == "Keep this.\nSuccess is 95%."


def test_inline_and_display_math_are_spoken_in_context():
    assert clean_latex_for_tts(
        r"Let $\frac{a}{b}$ and \[x^2\] hold."
    ) == "Let a over b and x squared hold."


@pytest.mark.parametrize("source", ["", " \t\r\n"])
def test_empty_latex_returns_empty_text(source):
    assert clean_latex_for_tts(source) == ""


def test_default_pls_has_required_metadata_and_all_ipa_entries():
    xml = export_w3c_pls_xml()
    root = ET.fromstring(xml)
    assert xml.startswith("<?xml")
    assert root.tag == f"{{{PLS_NS['p']}}}lexicon"
    assert root.attrib == {"version": "1.0", "alphabet": "ipa", XML_LANG: "en-US"}
    entries = {
        lexeme.find("p:grapheme", PLS_NS).text:
        lexeme.find("p:phoneme", PLS_NS).text
        for lexeme in root.findall("p:lexeme", PLS_NS)
    }
    assert entries == AI_PHONETIC_LEXICON
    assert {"MCP", "PyPI", "JSON-RPC", "SARIF", "OWASP", "ZeroGPU", "gguf", "LoRA"} <= entries.keys()
    assert all(entries.values())


def test_custom_pls_roundtrips_unicode_and_xml_metacharacters():
    entries = {"A&B <tag>": "ɑ & < β", '"quoted"': "ˈlɔɹə"}
    original = deepcopy(entries)
    root = ET.fromstring(export_w3c_pls_xml(entries, lang='fr-FR" & <'))
    assert root.attrib[XML_LANG] == 'fr-FR" & <'
    assert [node.text for node in root.findall("p:lexeme/p:grapheme", PLS_NS)] == list(entries)
    assert [node.text for node in root.findall("p:lexeme/p:phoneme", PLS_NS)] == list(entries.values())
    assert entries == original
    assert len(list(root.iter())) == 7


def test_empty_pls_mapping_is_rejected_instead_of_using_defaults():
    with pytest.raises(ValueError, match="at least one entry"):
        export_w3c_pls_xml({})


@pytest.mark.parametrize(
    ("turn", "expected"),
    [
        ({"turn_type": " INTRO ", "type": "interview", "role": "guest"}, "narration"),
        ({"type": "interview", "role": "narrator"}, "dialogue"),
        ({"kind": "summary"}, "narration"),
        ({"role": "voiceover"}, "narration"),
        ({"speaker": "Narrator"}, "narration"),
        ({"speaker": "Alex"}, "dialogue"),
        ({"type": None, "role": None}, "dialogue"),
        ({}, "dialogue"),
    ],
)
def test_turn_classification_precedence_and_fallbacks(turn, expected):
    assert classify_turn_kind(turn) == expected


@pytest.mark.parametrize(
    ("turn", "expected"),
    [
        ({"tts_text": "αβ", "text": "longer", "char_count": 99}, 2),
        ({"tts_text": "", "text": "abc", "char_count": 99}, 3),
        ({"text": "", "char_count": 99}, 0),
        ({"text": None, "char_count": 12}, 12),
        ({"char_count": True}, 0),
        ({"char_count": "12"}, 0),
        ({}, 0),
    ],
)
def test_character_count_precedence_and_unicode(turn, expected):
    assert extract_turn_char_count(turn) == expected


def test_negative_explicit_character_count_is_rejected():
    with pytest.raises(ValueError, match="non-negative"):
        extract_turn_char_count({"char_count": -1})


def test_empty_plan_preserves_default_grants_and_zero_cost():
    plan = plan_episode_tts_allocation([])
    assert plan["allocations"] == []
    assert plan["provider_batches"] == {"elevenlabs": [], "deepgram": [], "unallocated": []}
    assert plan["warnings"] == []
    assert plan["within_free_grants"] is True
    assert plan["out_of_pocket_usd"] == 0.0
    assert plan["summary"]["total_chars"] == 0
    assert plan["grants"]["elevenlabs"]["remaining_chars"] == 33_000_000
    assert plan["grants"]["deepgram"]["remaining_usd"] == 200.0


def test_preferred_routing_voices_and_grant_accounting_do_not_mutate_turns():
    turns = [
        {"index": 42, "speaker": "Alex", "role": "narrator", "char_count": 1000},
        {"speaker": "Sam", "role": "guest", "char_count": 2000},
    ]
    original = deepcopy(turns)
    plan = plan_episode_tts_allocation(turns, 2000, 0.06)
    el, dg = plan["allocations"]
    assert (el["index"], el["provider"], el["voice"]) == (42, "elevenlabs", ELEVENLABS_DEFAULT_VOICES["Alex"])
    assert (dg["index"], dg["provider"], dg["voice"]) == (1, "deepgram", DEEPGRAM_DEFAULT_VOICES["Sam"])
    assert not el["spillover"] and not dg["spillover"]
    assert dg["grant_cost_usd"] == pytest.approx(0.03)
    assert plan["grants"]["elevenlabs"]["remaining_chars"] == 1000
    assert plan["grants"]["elevenlabs"]["utilization_pct"] == 50.0
    assert plan["grants"]["deepgram"]["remaining_usd"] == pytest.approx(0.03)
    assert plan["grants"]["deepgram"]["utilization_pct"] == 50.0
    assert plan["summary"]["estimated_value_saved_usd"] == pytest.approx(0.27)
    assert plan["summary"]["allocated_chars"] == 3000
    assert turns == original


@pytest.mark.parametrize(
    ("kind", "el_chars", "dg_credit", "provider", "voice_key"),
    [
        ("narration", 0, 1.0, "deepgram", "deepgram_voice"),
        ("dialogue", 1000, 0.0, "elevenlabs", "voice_id"),
    ],
)
def test_spillover_uses_secondary_provider_and_its_voice(kind, el_chars, dg_credit, provider, voice_key):
    turn = {"kind": kind, "char_count": 1000, voice_key: " custom-voice "}
    allocation = plan_episode_tts_allocation([turn], el_chars, dg_credit)["allocations"][0]
    assert allocation["provider"] == provider
    assert allocation["spillover"] is True
    assert allocation["voice"] == "custom-voice"
    assert allocation["reason"] == f"spillover_from_{allocation['preferred_provider']}_to_{provider}"


def test_exact_capacity_then_exhaustion_defers_without_paid_overage():
    turns = [
        {"kind": "narration", "char_count": 1000},
        {"kind": "dialogue", "char_count": 1000},
        {"index": 99, "speaker": "Guest", "char_count": 1},
    ]
    plan = plan_episode_tts_allocation(turns, 1000, 0.015)
    assert [a["provider"] for a in plan["allocations"]] == ["elevenlabs", "deepgram", "unallocated"]
    deferred = plan["allocations"][-1]
    assert deferred["voice"] is None
    assert deferred["reason"] == "grants_exhausted_zero_oop_guard"
    assert plan["within_free_grants"] is False
    assert plan["summary"]["zero_out_of_pocket_guaranteed"] is True
    assert plan["summary"]["unallocated_chars"] == 1
    assert plan["summary"]["total_chars"] == plan["summary"]["allocated_chars"] + 1
    assert len(plan["warnings"]) == 1 and "Turn 99" in plan["warnings"][0]
    assert plan["provider_batches"]["unallocated"] == [deferred]
    assert all(a["out_of_pocket_usd"] == 0.0 for a in plan["allocations"])
    assert all(g["remaining_chars"] == 0 for g in plan["grants"].values())
    assert plan["grants"]["deepgram"]["used_usd"] == 0.015


def test_turns_are_not_split_even_when_combined_grants_could_cover_them():
    plan = plan_episode_tts_allocation(
        [{"kind": "dialogue", "char_count": 1000}],
        600, 0.6, deepgram_rate_per_1k_chars=1.0,
    )
    assert plan["allocations"][0]["provider"] == "unallocated"
    assert plan["grants"]["elevenlabs"]["used_chars"] == 0
    assert plan["grants"]["deepgram"]["used_usd"] == 0.0


def test_custom_rate_floors_fractional_capacity_and_conserves_credit():
    plan = plan_episode_tts_allocation(
        [{"char_count": 3}, {"char_count": 1}],
        0, 0.01, deepgram_rate_per_1k_chars=3.0,
    )
    grant = plan["grants"]["deepgram"]
    assert grant["grant_chars"] == 3
    assert grant["used_chars"] == 3
    assert grant["used_usd"] == pytest.approx(0.009)
    assert grant["remaining_usd"] == pytest.approx(0.001)
    assert [a["provider"] for a in plan["allocations"]] == ["deepgram", "unallocated"]


def test_zero_character_turns_fit_zero_grants_with_default_kind_voices():
    plan = plan_episode_tts_allocation([{"kind": "narration"}, {}], 0, 0)
    assert plan["within_free_grants"] is True
    assert plan["allocations"][0]["voice"] == ELEVENLABS_DEFAULT_VOICES["narrator"]
    assert plan["allocations"][1]["voice"] == DEEPGRAM_DEFAULT_VOICES["dialogue"]
    assert plan["summary"]["allocated_turns"] == 2


@pytest.mark.parametrize(
    "kwargs",
    [
        {"elevenlabs_free_chars": -1},
        {"elevenlabs_free_chars": True},
        {"deepgram_credit_usd": -0.01},
        {"deepgram_credit_usd": False},
        {"deepgram_rate_per_1k_chars": 0},
        {"deepgram_rate_per_1k_chars": -1},
        {"deepgram_rate_per_1k_chars": True},
    ],
)
def test_invalid_grants_and_rates_are_rejected(kwargs):
    with pytest.raises(ValueError):
        plan_episode_tts_allocation([], **kwargs)


def test_invalid_turn_reports_its_position():
    with pytest.raises(TypeError, match="turn at index 1 must be a dict"):
        plan_episode_tts_allocation([{}, "not a turn"])
