"""Build SSML 1.1 documents from dialogue turns."""

import re
from xml.sax.saxutils import escape


_INVALID_XML_CHARS = re.compile(
    r"[^\x09\x0A\x0D\x20-\uD7FF\uE000-\uFFFD\U00010000-\U0010FFFF]"
)


def escape_ssml(text: str) -> str:
    """Escape XML metacharacters and replace characters excluded by XML 1.0."""
    return escape(
        _INVALID_XML_CHARS.sub("\uFFFD", text),
        {'"': "&quot;", "'": "&apos;", "\r": "&#13;"},
    )


def _escape_attribute(value: str) -> str:
    """Preserve tabs and newlines through XML attribute normalization."""
    return escape_ssml(value).replace("\t", "&#9;").replace("\n", "&#10;")


def turn_to_ssml(
    speaker: str,
    text: str,
    rate: str = "medium",
    pitch: str = "default",
    pause_ms: int = 350,
) -> str:
    """Wrap a turn in voice and prosody tags, followed by a timed break."""
    if pause_ms < 0:
        raise ValueError("pause_ms must be nonnegative")

    return (
        f'<voice name="{_escape_attribute(speaker)}">'
        f'<prosody rate="{_escape_attribute(rate)}" pitch="{_escape_attribute(pitch)}">'
        f"{escape_ssml(text)}</prosody></voice>"
        f'<break time="{pause_ms:d}ms"/>'
    )


def dialogue_to_ssml_document(turns: list[dict], lang: str = "en-US") -> str:
    """Serialize turns in order using any per-turn prosody or pause overrides."""
    fragments = (
        turn_to_ssml(
            turn["speaker"],
            turn["text"],
            rate=turn.get("rate", "medium"),
            pitch=turn.get("pitch", "default"),
            pause_ms=turn.get("pause_ms", 350),
        )
        for turn in turns
    )
    return (
        '<speak version="1.1" xmlns="http://www.w3.org/2001/10/synthesis" '
        f'xml:lang="{_escape_attribute(lang)}">'
        f'{"".join(fragments)}</speak>'
    )
