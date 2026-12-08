"""Provide IPA pronunciations and serialize them as W3C PLS 1.0."""

from xml.etree import ElementTree as ET


AI_PHONETIC_LEXICON: dict[str, str] = {
    "MCP": "ɛm siː piː",
    "PyPI": "paɪ piː aɪ",
    "JSON-RPC": "ˈdʒeɪsən ɑɹ piː siː",
    "SARIF": "ˈsɛɹɪf",
    "OWASP": "oʊ ˈwɑsp",
    "ZeroGPU": "ˈzɪɹoʊ dʒiː piː juː",
    "gguf": "dʒiː dʒiː juː ɛf",
    "LoRA": "ˈlɔɹə",
}


def export_w3c_pls_xml(
    lexicon: dict[str, str] | None = None, lang: str = "en-US"
) -> str:
    """Export grapheme-to-IPA pairs as PLS, using the AI lexicon by default.

    PLS requires at least one lexeme, so an empty mapping raises ValueError.
    """
    entries = AI_PHONETIC_LEXICON if lexicon is None else lexicon
    if not entries:
        raise ValueError("A PLS lexicon requires at least one entry")

    root = ET.Element(
        "lexicon",
        {
            "xmlns": "http://www.w3.org/2005/01/pronunciation-lexicon",
            "version": "1.0",
            "alphabet": "ipa",
            "xml:lang": lang,
        },
    )
    for grapheme, phoneme in entries.items():
        lexeme = ET.SubElement(root, "lexeme")
        ET.SubElement(lexeme, "grapheme").text = grapheme
        ET.SubElement(lexeme, "phoneme").text = phoneme

    return ET.tostring(root, encoding="utf-8", xml_declaration=True).decode("utf-8")
