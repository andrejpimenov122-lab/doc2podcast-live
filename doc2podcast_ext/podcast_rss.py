"""Standard-library subtitle, Podcasting 2.0 chapter, and RSS exporters.

Turn times are seconds (``start_sec``/``end_sec``, or ``start``/``end``).
Episodes accept title, description, link, guid, pub_date, audio_url,
 audio_length (bytes), audio_type, transcript_url, and chapters_url.
"""

from __future__ import annotations

from datetime import datetime, timezone
from email.utils import format_datetime
import math
import xml.etree.ElementTree as ET


_PODCAST_NS = "https://podcastindex.org/namespace/1.0"


def _seconds(turn: dict, name: str, default: float = 0.0) -> float:
    value = turn.get(f"{name}_sec", turn.get(name, default))
    seconds = float(value)
    if not math.isfinite(seconds) or seconds < 0:
        raise ValueError(f"{name} must be a finite, nonnegative time in seconds")
    return seconds


def _timestamp(seconds: float) -> str:
    milliseconds = int(seconds * 1000 + 0.5)
    hours, remainder = divmod(milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    seconds_part, milliseconds = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{seconds_part:02d},{milliseconds:03d}"


def turns_to_srt(turns: list[dict]) -> str:
    """Return numbered SRT cues, preserving turn order and speaker labels.

    Empty speech is omitted. Invalid or reversed timestamps raise ValueError.
    """
    cues = []
    for turn in turns:
        speech = str(turn.get("text") or "").strip()
        if not speech:
            continue
        start = _seconds(turn, "start")
        end = _seconds(turn, "end", start)
        if end < start:
            raise ValueError("end must not precede start")
        # Blank lines delimit cues and cannot occur inside a cue's payload.
        speech = "\n".join(line.strip() for line in speech.splitlines() if line.strip())
        speaker = " ".join(str(turn.get("speaker") or "").split())
        payload = f"{speaker}: {speech}" if speaker else speech
        cues.append(f"{len(cues) + 1}\n{_timestamp(start)} --> {_timestamp(end)}\n{payload}")
    return "\n\n".join(cues) + ("\n\n" if cues else "")


def turns_to_json_chapters(turns: list[dict]) -> dict:
    """Return Podcasting 2.0 JSON chapters at each section transition.

    Consecutive turns with the same source_heading share a chapter. Unlabelled
    turns do not introduce boundaries; a later return to a section does.
    """
    chapters = []
    previous_title = None
    for turn in turns:
        title = str(turn.get("source_heading") or turn.get("title") or "").strip()
        if not title or title == previous_title:
            continue
        start = _seconds(turn, "start")
        if chapters and start <= chapters[-1]["startTime"]:
            raise ValueError("chapter start times must strictly increase")
        chapters.append({"startTime": start, "title": title})
        previous_title = title
    return {"version": "1.2.0", "chapters": chapters}


def _xml_text(value: object) -> str:
    """Remove characters XML 1.0 cannot represent; ElementTree escapes markup."""
    return "".join(
        character for character in str(value)
        if character in "\t\n\r"
        or 0x20 <= ord(character) <= 0xD7FF
        or 0xE000 <= ord(character) <= 0xFFFD
        or 0x10000 <= ord(character) <= 0x10FFFF
    )


def _element(parent: ET.Element, name: str, value: object) -> ET.Element:
    child = ET.SubElement(parent, name)
    child.text = _xml_text(value)
    return child


def build_podcast_rss_xml(feed_title: str, site_url: str, episodes: list[dict]) -> str:
    """Build RSS 2.0 with optional Podcasting 2.0 transcript/chapter URLs.

    Enclosures default to audio/mpeg and zero bytes when size is unknown.
    pub_date may be an RFC 2822 string or a datetime (naive values use UTC).
    No resources are fetched, and input dictionaries are never modified.
    """
    root = ET.Element("rss", {"version": "2.0", "xmlns:podcast": _PODCAST_NS})
    channel = ET.SubElement(root, "channel")
    _element(channel, "title", feed_title)
    _element(channel, "link", site_url)
    _element(channel, "description", feed_title)
    for episode in episodes:
        item = ET.SubElement(channel, "item")
        _element(item, "title", episode.get("title") or "Untitled episode")
        _element(item, "description", episode.get("description") or "")
        audio_url = episode.get("audio_url") or episode.get("enclosure_url")
        link = episode.get("link") or episode.get("url") or site_url
        _element(item, "link", link)
        guid = episode.get("guid") or episode.get("id") or audio_url or link
        guid_node = _element(item, "guid", guid)
        guid_node.set("isPermaLink", "false")
        publication = episode.get("pub_date") or episode.get("pubDate")
        if publication:
            if isinstance(publication, datetime):
                if publication.tzinfo is None:
                    publication = publication.replace(tzinfo=timezone.utc)
                publication = format_datetime(publication)
            _element(item, "pubDate", publication)
        if audio_url:
            length = int(episode.get("audio_length", episode.get("length", 0)) or 0)
            if length < 0:
                raise ValueError("audio_length must be a nonnegative byte count")
            ET.SubElement(item, "enclosure", {
                "url": _xml_text(audio_url),
                "length": str(length),
                "type": _xml_text(episode.get("audio_type") or "audio/mpeg"),
            })
        transcript_url = episode.get("transcript_url") or episode.get("srt_url")
        if transcript_url:
            attributes = {
                "url": _xml_text(transcript_url),
                "type": _xml_text(episode.get("transcript_type") or "application/x-subrip"),
            }
            if episode.get("transcript_language"):
                attributes["language"] = _xml_text(episode["transcript_language"])
            ET.SubElement(item, "podcast:transcript", attributes)
        if episode.get("chapters_url"):
            ET.SubElement(item, "podcast:chapters", {
                "url": _xml_text(episode["chapters_url"]),
                "type": "application/json+chapters",
            })
    ET.indent(root, space="  ")
    return ET.tostring(root, encoding="utf-8", xml_declaration=True).decode("utf-8") + "\n"
