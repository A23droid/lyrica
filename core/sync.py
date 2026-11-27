from __future__ import annotations

import re
from bisect import bisect_right


TIMESTAMP_PATTERN = re.compile(
    r"\[(\d{1,3}):(\d{2})(?:[.,](\d{1,3}))?\]"
)
OFFSET_PATTERN = re.compile(
    r"^\s*\[offset:\s*([+-]?\d+)\s*\]\s*$",
    re.IGNORECASE,
)
INLINE_WORD_TIMESTAMP_PATTERN = re.compile(
    r"<\d{1,3}:\d{2}(?:[.,]\d{1,3})?>"
)
INSTRUMENTAL_LINE_PATTERN = re.compile(
    r"^(?:[\s♪♫♬♩\-–—•.*_~]*|[\[\(]?\s*instrumental(?:\s+break)?\s*[\]\)]?)$",
    re.IGNORECASE,
)


def parse_timestamp(timestamp: str) -> float:
    minutes, seconds = timestamp.replace(",", ".").split(":")
    return int(minutes) * 60 + float(seconds)


def parse_lrc_offset_ms(lyrics: str) -> int:
    """Extract LRC [offset:+/-ms] header value in milliseconds, defaulting to 0."""
    for line in lyrics.splitlines():
        match = OFFSET_PATTERN.match(line)
        if match:
            try:
                return int(match.group(1))
            except ValueError:
                return 0
    return 0


def is_instrumental_line(text: str | None) -> bool:
    """Return True if a synced lyric line represents silence or an instrumental break."""
    if text is None:
        return False
    return bool(INSTRUMENTAL_LINE_PATTERN.match(text.strip()))


def parse_synced_lyrics(lyrics: str) -> list[dict[str, object]]:
    if not lyrics:
        return []

    offset_seconds = parse_lrc_offset_ms(lyrics) / 1000.0
    lines: list[dict[str, object]] = []

    for line in lyrics.splitlines():
        timestamps = TIMESTAMP_PATTERN.findall(line)
        if not timestamps:
            continue

        text = TIMESTAMP_PATTERN.sub("", line)
        text = INLINE_WORD_TIMESTAMP_PATTERN.sub("", text)
        text = " ".join(text.split())

        for minutes, seconds, fraction in timestamps:
            fraction = (fraction or "0").ljust(3, "0")
            raw_time = int(minutes) * 60 + int(seconds) + int(fraction) / 1000.0
            # Positive LRC offset shifts lyrics earlier (subtracted from raw tag time).
            timestamp = max(0.0, raw_time - offset_seconds)

            lines.append({
                "time": timestamp,
                "text": text,
            })

    return sorted(lines, key=lambda item: float(item["time"]))


def get_current_index(lines: list[dict[str, object]], position_seconds: float) -> int:
    if not lines:
        return -1

    timestamps = [float(line["time"]) for line in lines]
    return bisect_right(timestamps, position_seconds) - 1


def get_current_lyric(lines: list[dict[str, object]], position_seconds: float) -> str | None:
    index = get_current_index(lines, position_seconds)
    if index < 0:
        return None
    return str(lines[index]["text"])


def get_lyric_context(
    lines: list[dict[str, object]],
    position_seconds: float,
) -> dict[str, str | None]:
    """Return the previous, current and next timed lyric lines."""
    index = get_current_index(lines, position_seconds)

    if index < 0:
        return {
            "previous_lyric": None,
            "current_lyric": None,
            "next_lyric": str(lines[0]["text"]) if lines else None,
        }

    return {
        "previous_lyric": str(lines[index - 1]["text"]) if index > 0 else None,
        "current_lyric": str(lines[index]["text"]),
        "next_lyric": (
            str(lines[index + 1]["text"])
            if index + 1 < len(lines)
            else None
        ),
    }


if __name__ == "__main__":
    sample = """
[01:04.05] Come in here, dear boy, have a cigar
[01:08.04] You're gonna go far, you're gonna fly high
[01:14.70] You're never gonna die, you're gonna make it if you try
"""

    parsed = parse_synced_lyrics(sample)
    for position in [64.05, 66.0, 68.04, 75.0]:
        print(f"{position}s -> {get_current_lyric(parsed, position)}")
